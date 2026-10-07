#!/usr/bin/env python3
"""
render.py -- render the ucode manual to a self-contained HTML page and a PDF.

The whole book lives on one page: contents.md is the front matter, every
chapters/*.md follows in reading order, then appendices/*.md. Code fences are
syntax-highlighted, authoring directives are stripped out of the rendered
examples, and every block gets a copy button.

Fence languages: ucode has no Pygments lexer of its own, so it is highlighted
as JavaScript, its closest shipped relative; C blocks use the C lexer; utpl
template blocks use the Jinja lexer, whose `{% %}`/`{{ }}` delimiters they
share; everything unknown renders plain.

The `//!` lines inside ucode and C blocks are authoring directives consumed by
tools/check-examples.py (`//! opts:`, `//! expect:`, ...). They are stripped
from the rendered output: a reader copies a runnable example, not its test
harness.

Usage:
    python3 render/render.py [--out DIR] [--no-pdf]

Dependencies: markdown-it-py and pygments; weasyprint for the PDF.
"""

import argparse
import base64
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.renderer import RendererHTML
from markdown_it.token import Token
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CONTENTS = ROOT / "contents.md"
CHAPTERS = ROOT / "chapters"
APPENDICES = ROOT / "appendices"

#: Fence info string -> Pygments lexer name. None renders the block plain.
#: `text` blocks are expected-output transcripts, `response` blocks are plain
#: HTTP-style transcripts; neither is program text.
LEXERS = {
    "ucode": "javascript",
    "js": "javascript",
    "c": "c",
    "console": "console",
    "sh": "bash",
    "cmake": "cmake",
    "makefile": "makefile",
    "template": "jinja",
    "text": None,
    "response": None,
}

#: Languages whose `//!` lines are authoring directives rather than comments.
DIRECTIVE_LANGS = frozenset({"ucode", "c"})
DIRECTIVE_LINE = re.compile(r"^[ \t]*//!")
#: A leading `//! name` or `//! name: value` line (authoring directive).
DIRECTIVE_KV = re.compile(r"^//!\s*([a-z-]+)\s*(?::\s*(.*))?$")


def slugify(name):
    return re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()


def split_directives(code, info):
    """Split a ucode or C block into (directives, code-without-directives).

    The directives are the leading `//!` lines (the same ones
    tools/check-examples.py reads); the returned code has every `//!` line
    dropped, which is what the reader sees and copies -- and what the Run
    button runs.
    """
    if info not in DIRECTIVE_LANGS:
        return {}, code
    lines = code.split("\n")
    directives = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = DIRECTIVE_KV.match(line)
        if not m:
            break
        directives[m.group(1)] = m.group(2) if m.group(2) is not None else "yes"
        i += 1
    stripped = "\n".join(l for l in lines if not DIRECTIVE_LINE.match(l)).rstrip("\n")
    return directives, stripped


# ---------------------------------------------------------------------------
# web interpreter links
#
# Every runnable example gets a small "Run" button that opens it in the web
# interpreter at try.ucode-lang.org. Plain ucode goes to the stateful REPL
# (`/run/<code>` redirects to `/#code=<code>`, which executes the code and
# leaves it in the input box for tweaking). Templates and multi-file examples
# go to ucodepen (`/pen/#p=<token>`), which renders `.ut` templates against a
# shared scope and can carry several files. Examples that need a module the
# WASM build does not ship (ubus, uci, rtnl, ...) get no button: the service
# cannot run them, and a dead link is worse than none.
# ---------------------------------------------------------------------------

REPL_BASE = "https://try.ucode-lang.org/run/"
PEN_BASE = "https://try.ucode-lang.org/pen/#p="

#: Modules the WASM build does not ship (the web-interpreter links its
#: standard library as io, math, struct, fs, zlib, resolv, socket, digest, plus
#: the core builtins). Examples that import any of these cannot run in the
#: browser, so they get no Run button. Keep in sync with the web-interpreter's
#: WEB_MODULES when that build changes.
UNAVAILABLE_MODULES = frozenset({"ubus", "uci", "rtnl", "nl80211", "uloop",
                                 "log", "serial", "ffi", "debug"})

#: `import * as ns from "mod"` / `import { a } from "mod"` / `import def from "mod"`
IMPORT_RE = re.compile(
    r'''import\s+(?:\*\s*(?:as\s+\w+)?|\{[^}]*\}|\w+)\s+from\s+["']([\w./-]+)["']''')
REQUIRE_RE = re.compile(r'''require\s*\(\s*["']([\w./-]+)["']\s*\)''')

#: A console transcript line that creates a file: `$ cat > name`
CONSOLE_CAT = re.compile(r"^\$ cat > (\S+)\s*$")
CONSOLE_PROMPT = re.compile(r"^\$ ")


def modules_used(code):
    """The module names a block pulls in via import/require."""
    mods = set()
    for m in IMPORT_RE.finditer(code):
        mods.add(m.group(1))
    for m in REQUIRE_RE.finditer(code):
        mods.add(m.group(1))
    return mods


def b64url(data):
    return base64.b64encode(data).decode("ascii") \
        .replace("+", "-").replace("/", "_").rstrip("=")


def pen_token(name, files):
    """A ucodepen share token: `j1` + base64url of the project JSON.

    `files` is a list of (filename, content). The `j1` (uncompressed) form is
    always decodable; the app's own `z1` deflate form is an optimisation only.
    """
    proj = {"v": 1, "name": name,
            "files": [{"name": n, "content": c} for n, c in files]}
    return "j1" + b64url(json.dumps(proj, separators=(",", ":")).encode("utf-8"))


def repl_url(code):
    return REPL_BASE + urllib.parse.quote(code, safe="")


def pen_url(name, files):
    return PEN_BASE + pen_token(name, files)


def d_value_ucode(value):
    """A `-D name=value` value as a ucode literal.

    ucode parses the value as JSON (main.c parse_define_string) and falls back
    to a plain string; JSON literals are valid ucode, so a value that parses is
    emitted as-is and anything else is quoted.
    """
    try:
        json.loads(value)
        return value
    except ValueError:
        return json.dumps(value)


def console_template(code):
    """If a console transcript creates a template and runs it with `-T`, build
    the ucodepen project for it: return (pen_name, files), else None.

    The recognised shape is

        $ cat > name.tpl
        <template body>
        $ ucode -T [-D k=v ...] name.tpl

    The body becomes a `.ut` file (the pen renders `.ut` in template mode); any
    `-D k=v` definitions become a `main.uc` script that sets the globals the
    template reads. A body that refers to its own file name is rewritten to the
    new `.ut` name so a self-`readfile()` keeps working.
    """
    lines = code.split("\n")
    for i, line in enumerate(lines):
        m = CONSOLE_CAT.match(line)
        if not m:
            continue
        name = m.group(1)
        body = []
        j = i + 1
        while j < len(lines) and not CONSOLE_PROMPT.match(lines[j]):
            body.append(lines[j])
            j += 1
        runline = lines[j] if j < len(lines) else ""
        if not re.search(r"(?:^|\s)-T", runline) or name not in runline:
            continue
        stem = name.rsplit(".", 1)[0]
        pen_name = stem + ".ut"
        body_text = "\n".join(body)
        if pen_name != name:
            body_text = body_text.replace(name, pen_name)
        files = []
        defines = re.findall(r"-D\s+([\w.-]+)=(\S+)", runline)
        if defines:
            script = "".join("%s = %s;\n" % (k, d_value_ucode(v))
                             for k, v in defines)
            files.append(("main.uc", script))
        files.append((pen_name, body_text))
        return stem, files
    return None


# ---------------------------------------------------------------------------
# prose markup
#
# Parsing runs with html disabled, because a `<stdio.h>` in a sentence would
# otherwise be taken for an element and carry whole paragraphs away. The price
# of that safety is that the renderer escapes every angle bracket, including
# the rare one a writer genuinely meant, so a pass over the token stream
# separates the two: a run of text is split at each tag in it, tags named in
# INLINE_TAGS go on as raw html and everything else -- an include, an arrow, a
# comparison -- stays text and is escaped as it should be. Comments of the
# `<!-- check: skip -->` kind that check-examples.py leaves behind are dropped
# outright. Code is never reached by any of this: inline code and fences are
# their own token types, so `<b>` inside a code span stays the literal it is.
# ---------------------------------------------------------------------------

#: A tag may be promoted out of a text run only if it is an inline element:
#: text sits inside a paragraph, and a paragraph may not hold a block element.
INLINE_TAGS = frozenset({
    "a", "b", "br", "code", "em", "i", "kbd", "s", "samp", "small", "span",
    "strong", "sub", "sup", "u", "var",
})

#: A tag, or a comment, anywhere it turns up inside a run of text. Attributes
#: are matched loosely on purpose: the chapters use `class=` and nothing
#: wilder, and an over-strict pattern would silently print a tag instead of
#: applying it.
ATTR_BODY = r"[a-zA-Z_:][-a-zA-Z0-9.:]*(?:\s*=\s*(?:[^\s=<]+|\"[^\"]*\"|'[^']*'))?"
ATTRS = r"(?:\s+" + ATTR_BODY + r")*"
TAG_RUN = re.compile(
    r"</?[a-zA-Z][a-zA-Z0-9]*" + ATTRS + r"\s*/?>"
    r"|<!--[\s\S]*?-->"
    r"|<[?](([a-zA-Z][a-zA-Z0-9]*)|[^<>]*)[?]>"
)


def split_markup(token, body):
    """Split one text run at each tag, tagging the intended ones as raw html."""
    pieces, cursor = [], 0
    for match in TAG_RUN.finditer(body):
        run = match.group(0)
        if match.start() > cursor:
            pieces.append(text_token(token, body[cursor:match.start()]))
        cursor = match.end()
        if run.startswith("<!--") or run.startswith("<?"):
            continue                                    # a comment renders to nothing
        name = re.match(r"</?([a-zA-Z][a-zA-Z0-9]*)", run).group(1).lower()
        if name in INLINE_TAGS:
            pieces.append(raw_token(token, run))
        else:
            pieces.append(text_token(token, run))       # prose that only looks like a tag
    if cursor < len(body):
        pieces.append(text_token(token, body[cursor:]))
    return pieces


def text_token(proto, content):
    """A run of ordinary prose: the renderer will escape what is in it."""
    return Token("text", proto.tag, 0, map=proto.map, level=proto.level, content=content)


def raw_token(proto, content):
    """Markup the writer meant. renderToken emits it untouched."""
    return Token("html_inline", proto.tag, 0, map=proto.map, level=proto.level,
                 content=content, markup=content)


def sanitise_tokens(tokens):
    """Turn markup-shaped prose into text, and intended markup into markup."""
    kept = []
    for token in tokens:
        if token.children:
            token.children = sanitise_tokens(token.children)
        if token.type not in ("text", "html_inline", "html_block"):
            kept.append(token)
            continue
        body = token.content
        if not body or ("<" not in body and "&" not in body):
            if token.type == "text" and body:
                kept.append(token)
            elif token.type != "text" and body:
                kept.append(raw_token(token, body))
            continue
        kept.extend(split_markup(token, body))
    return kept


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------

class BookRenderer(RendererHTML):
    """The stock renderer, plus heading anchors and instrumented code blocks."""

    def __init__(self, slug="", *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.slug = slug
        self.headings = 0
        self.source_lines = []   # set per section by render_markdown

    def renderToken(self, tokens, idx, options, env):
        token = tokens[idx]
        # With html disabled the stock renderer would escape these; the
        # sanitise pass has already decided their content is markup meant to
        # be emitted raw.
        if token.type in ("html_inline", "html_block"):
            return token.content
        if token.type == "heading_open":
            self.headings += 1
            token.attrSet("id", "h-%s-%d" % (self.slug, self.headings))
        return super().renderToken(tokens, idx, options, env)

    def fence(self, tokens, idx, options, env):
        token = tokens[idx]
        info = (token.info or "").strip()
        info = info.split(" ", 1)[0] if info else ""
        directives, code = split_directives(token.content, info)
        lexer = LEXERS.get(info)
        body = ""
        if lexer:
            try:
                body = pygments_highlight(code, get_lexer_by_name(lexer),
                                          HtmlFormatter(nowrap=True))
            except ClassNotFound:
                lexer = None
        if not lexer:
            body = html.escape(code)
        label = html.escape(info) if info else ""
        run = self.run_button(info, code, directives, token)
        return (
            '<div class="codeblock">\n'
            '<div class="codebar"><span class="codelang">%s</span>'
            '<span class="codeactions">%s'
            '<button type="button" class="copybtn" title="Copy to clipboard">Copy</button></span></div>\n'
            '<pre><code class="language-%s">%s</code></pre>\n'
            '</div>\n'
        ) % (label, run, html.escape(lexer or "plain"), body)

    # -- Run button --------------------------------------------------------

    def run_button(self, info, code, directives, token):
        """The "Run" link for a code block, or "" if it cannot run in the web
        interpreter (wrong language, a skip directive, or a module the WASM
        build does not ship)."""
        if info not in ("ucode", "template", "console"):
            return ""
        if directives.get("skip") or self._check_skip(token) or not code.strip():
            return ""
        if info == "template":
            return self._run_link(pen_url("template", [("main.ut", code)]))
        if info == "console":
            pen = console_template(code)
            if pen is None:
                return ""
            return self._run_link(pen_url(pen[0], pen[1]))
        # ucode
        if "-T" in (directives.get("opts") or ""):
            return self._run_link(pen_url("template", [("main.ut", code)]))
        mods = modules_used(code)
        if mods & UNAVAILABLE_MODULES:
            return ""
        if any(m.startswith(("./", "../")) for m in mods):
            return ""          # multi-file: the other files are not in the block
        return self._run_link(repl_url(code))

    def _run_link(self, url):
        return ('<a class="runbtn" href="%s" target="_blank" rel="noopener" '
                'title="Open in the ucode web interpreter">Run</a>'
                % html.escape(url, quote=True))

    def _check_skip(self, token):
        """True if the line before this fence is a `<!-- check: skip -->`."""
        lines = self.source_lines
        if not lines or not token.map:
            return False
        prev = token.map[0] - 1
        if 0 <= prev < len(lines):
            return bool(re.match(r"^\s*<!--\s*check:\s*skip", lines[prev]))
        return False


def render_markdown(md, renderer, source, slug):
    """Markdown source to HTML body, with heading anchors under `slug`."""
    renderer.slug = slug
    renderer.headings = 0
    renderer.source_lines = source.split("\n")
    tokens = sanitise_tokens(md.parse(source, {}))
    return renderer.render(tokens, md.options, {})


def rewrite_links(body, anchors):
    """Point .md links at this page's anchors; leave every other link alone."""
    def swap(match):
        target = match.group(1)
        anchor = anchors.get(target) or anchors.get(target.rsplit("/", 1)[-1])
        return 'href="%s"' % (anchor if anchor else target)
    return re.sub(r'href="([^"]+)"', swap, body)


#: Paragraphs wrapped in these comments appear on screen and in the HTML build
#: but are dropped from the PDF edition -- the front matter's pointer at the
#: downloadable PDF itself is the one case: the PDF would be advertising
#: itself.
NO_PDF_OPEN = "<!-- no pdf -->"
NO_PDF_CLOSE = "<!-- /no pdf -->"


def strip_no_pdf(text):
    """Remove `<!-- no pdf -->...<!-- /no pdf -->` spans, for the PDF build.

    Applied to the Markdown source before parsing: the HTML build drops the
    guard comments themselves (they are comments, not content), so by the time
    the page is assembled there is nothing left for a page-level pass to
    match. The guard marks the span in the source, and the source is where it
    is honoured.
    """
    return re.sub(
        r"%s.*?%s\n?" % (re.escape(NO_PDF_OPEN), re.escape(NO_PDF_CLOSE)),
        "", text, flags=re.S)


def pygments_css():
    return HtmlFormatter(style="friendly").get_style_defs(".codeblock")


COPY_SCRIPT = """
(function () {
  "use strict";
  function flash(btn, text) {
    btn.textContent = text;
    if (text !== "Copy") btn.classList.add("done");
    window.setTimeout(function () {
      btn.textContent = "Copy";
      btn.classList.remove("done");
    }, 1200);
  }
  function fallback(text, btn) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    try {
      document.execCommand("copy");
      flash(btn, "Copied!");
    } catch (err) {
      flash(btn, "Failed");
    }
    document.body.removeChild(area);
  }
  function copyText(text, btn) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () {
        flash(btn, "Copied!");
      }, function () {
        fallback(text, btn);
      });
      return;
    }
    fallback(text, btn);
  }
  document.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest(".copybtn") : null;
    if (!btn) return;
    var block = btn.closest(".codeblock");
    var code = block ? block.querySelector("code") : null;
    if (code) copyText(code.textContent.replace(/\\n$/, ""), btn);
  });
})();
"""


def build(out_dir, with_pdf):
    md = MarkdownIt("commonmark", {"html": False}).enable("table").enable("strikethrough")
    renderer = BookRenderer("")

    files = [("chapters/" + path.name, "ch-" + slugify(path.stem))
             for path in sorted(CHAPTERS.iterdir()) if path.suffix == ".md"]
    files += [("appendices/" + path.name, "app-" + slugify(path.stem))
              for path in sorted(APPENDICES.iterdir()) if path.suffix == ".md"]

    anchors = {}
    for rel, anchor in files:
        anchors[rel] = "#" + anchor
        anchors[rel.split("/", 1)[1]] = "#" + anchor

    # The PDF edition drops the spans a `<!-- no pdf -->` guard marks out --
    # applied to the sources, so the guarded content never enters its parse.
    sources = {"contents.md": CONTENTS.read_text(encoding="utf-8")}
    for rel, _ in files:
        sources[rel] = (ROOT / rel).read_text(encoding="utf-8")
    pdf_sources = {name: strip_no_pdf(text) for name, text in sources.items()}

    def render_section(rel, anchor, text):
        body = rewrite_links(render_markdown(md, renderer, text, anchor[3:]), anchors)
        kind = "chapter" if rel.startswith("chapters/") else "appendix"
        return '<section class="%s" id="%s">\n%s\n</section>' % (kind, anchor, body)

    sections = ['<section class="frontmatter" id="contents">\n%s\n</section>'
                % rewrite_links(render_markdown(md, renderer, sources["contents.md"],
                                                "contents"), anchors)]
    for rel, anchor in files:
        sections.append(render_section(rel, anchor, sources[rel]))

    css = (HERE / "style.css").read_text(encoding="utf-8") + "\n" + pygments_css()
    page = ("<!doctype html>\n<html lang=\"en\">\n<head>\n"
            "<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>ucode: a comprehensive ucode programming manual</title>\n"
            "<style>\n" + css + "\n</style>\n"
            "</head>\n<body>\n<main>\n" + "\n".join(sections) + "\n</main>\n"
            "<script>\n" + COPY_SCRIPT + "\n</script>\n</body>\n</html>\n")

    out_dir.mkdir(parents=True, exist_ok=True)
    # Keep GitHub Pages' Jekyll build out of the way should the site ever be
    # published from a branch instead of through the Actions artifact.
    (out_dir / ".nojekyll").write_text("")
    target = out_dir / "index.html"
    target.write_text(page, encoding="utf-8")
    print("wrote %s (%d sections, %d KiB)" % (target, len(sections), target.stat().st_size // 1024))

    if with_pdf:
        pdf_sections = ['<section class="frontmatter" id="contents">\n%s\n</section>'
                        % rewrite_links(render_markdown(md, renderer, pdf_sources["contents.md"],
                                                        "contents"), anchors)]
        for rel, anchor in files:
            pdf_sections.append(render_section(rel, anchor, pdf_sources[rel]))
        pdf_page = ("<!doctype html>\n<html lang=\"en\">\n<head>\n"
                    "<meta charset=\"utf-8\">\n"
                    "<title>ucode: a comprehensive ucode programming manual</title>\n"
                    "<style>\n" + css + "\n</style>\n"
                    "</head>\n<body>\n<main>\n" + "\n".join(pdf_sections) + "\n</main>\n"
                    "</body>\n</html>\n")
        write_pdf(pdf_page, out_dir / "ucode-manual.pdf")


def write_pdf(page_html, target):
    from weasyprint import HTML          # imported late: heavy, and optional
    HTML(string=strip_no_pdf(page_html), base_url=str(target.parent)).write_pdf(str(target))
    print("wrote %s (%d KiB)" % (target, target.stat().st_size // 1024))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--out", default="dist", help="output directory (default: dist)")
    parser.add_argument("--no-pdf", action="store_true", help="skip the PDF build")
    args = parser.parse_args(argv)
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    try:
        build(out_dir, not args.no_pdf)
    except ImportError as exc:
        print("the PDF needs weasyprint (%s); render HTML alone with --no-pdf" % exc,
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())