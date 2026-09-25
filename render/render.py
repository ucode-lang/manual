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
import html
import re
import sys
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


def slugify(name):
    return re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()


def strip_directives(code, info):
    """Drop `//!` directive lines from a ucode or C block's rendered copy."""
    if info not in DIRECTIVE_LANGS:
        return code
    kept = [line for line in code.split("\n") if not DIRECTIVE_LINE.match(line)]
    return "\n".join(kept).rstrip("\n")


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
        code = strip_directives(token.content, info)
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
        return (
            '<div class="codeblock">\n'
            '<div class="codebar"><span class="codelang">%s</span>'
            '<button type="button" class="copybtn" title="Copy to clipboard">Copy</button></div>\n'
            '<pre><code class="language-%s">%s</code></pre>\n'
            '</div>\n'
        ) % (label, html.escape(lexer or "plain"), body)


def render_markdown(md, renderer, source, slug):
    """Markdown source to HTML body, with heading anchors under `slug`."""
    renderer.slug = slug
    renderer.headings = 0
    tokens = sanitise_tokens(md.parse(source, {}))
    return renderer.render(tokens, md.options, {})


def rewrite_links(body, anchors):
    """Point .md links at this page's anchors; leave every other link alone."""
    def swap(match):
        target = match.group(1)
        anchor = anchors.get(target) or anchors.get(target.rsplit("/", 1)[-1])
        return 'href="%s"' % (anchor if anchor else target)
    return re.sub(r'href="([^"]+)"', swap, body)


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

    sections = ['<section class="frontmatter" id="contents">\n%s\n</section>'
                % rewrite_links(render_markdown(md, renderer, CONTENTS.read_text(encoding="utf-8"),
                                                "contents"), anchors)]
    for rel, anchor in files:
        kind = "chapter" if rel.startswith("chapters/") else "appendix"
        source = (ROOT / rel).read_text(encoding="utf-8")
        body = rewrite_links(render_markdown(md, renderer, source, anchor[3:]), anchors)
        sections.append('<section class="%s" id="%s">\n%s\n</section>' % (kind, anchor, body))

    css = (HERE / "style.css").read_text(encoding="utf-8") + "\n" + pygments_css()
    page = ("<!doctype html>\n<html lang=\"en\">\n<head>\n"
            "<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            "<title>ucode: a comprehensive ucode programming manual</title>\n"
            "<style>\n" + css + "\n</style>\n"
            "</head>\n<body>\n<main>\n" + "\n".join(sections) + "\n</main>\n"
            "<script>\n" + COPY_SCRIPT + "\n</script>\n</body>\n</html>\n")

    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "index.html"
    target.write_text(page, encoding="utf-8")
    print("wrote %s (%d sections, %d KiB)" % (target, len(sections), target.stat().st_size // 1024))

    if with_pdf:
        write_pdf(page, out_dir / "ucode-manual.pdf")


def write_pdf(page_html, target):
    from weasyprint import HTML          # imported late: heavy, and optional
    HTML(string=page_html, base_url=str(target.parent)).write_pdf(str(target))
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