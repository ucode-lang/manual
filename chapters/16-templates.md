# Templates

Alongside ordinary ucode source, the interpreter can process a file in **template mode**: most of the file
is literal text to be emitted, and a few tagged regions are ucode that decides what the text says.
Templates are how a ucode program generates a configuration file, an HTML page or a DHCP lease block, and
the mode is a property of the source file, not of the program.

```console
$ cat > hosts.tpl
127.0.0.1 localhost
{% for (let h in ["router", "switch"]): %}
10.1.0.1 {{ h }}
{% endfor %}
$ ucode -T hosts.tpl
127.0.0.1 localhost
10.1.0.1 router
10.1.0.1 switch
```

`-T` switches the input files to template mode; without it — and with `-R`, which restates the default —
the same file is parsed as raw ucode, and the tags above are syntax errors. There is no file extension
magic: a `.tmpl` file is raw code unless `-T` says otherwise.

The `-T` option's flag list must be attached to the option (`-Tno-lstrip`, not `-T no-lstrip`, because
`getopt` only accepts an attached argument for an optional one):

| Flag | Effect |
|---|---|
| `no-lstrip` | keep whitespace between the start of a line and a statement or comment tag |
| `no-rtrim` | keep the newline following a block tag |

Both behaviours are on by default in template mode and are described under Whitespace below.

## Expression tags

`{{ expression }}` evaluates the expression and writes its value to the output. Values are rendered the
way `sprintf("%J", …)` renders them, with two differences that matter when generating text: `null` and
undefined produce nothing at all, and strings are written as themselves rather than quoted and escaped.

```console
$ cat > values.tpl
n={{ 42 }} f={{ 1.5 }} b={{ true }} nil=[{{ null }}]
arr={{ [1, 2] }} obj={{ { a: 1 } }}
html={{ "<b>note</b>" }}
$ ucode -T values.tpl
n=42 f=1.5 b=true nil=[]
arr=[ 1, 2 ] obj={ "a": 1 }
html=<b>note</b>
```

Arrays and objects therefore arrive as JSON with the spacing `%J` uses, which makes an expression tag a
convenient way to embed structured data in generated JavaScript or in JSON-ish configuration. Note the
space inside `[ 1, 2 ]`; generated documents that must be byte-exact should be written against that
spacing, or serialised explicitly with `sprintf("%J", …)` / `sprintf("%.J", …)` where the compact or
indented form is wanted.

Nothing is escaped for HTML. `{{ "<b>" }}` emits the tag, and a template producing a web page is
responsible for escaping its own data: there is no autoescaping mode and no escaping helper in the core
language. The convention is a helper function defined at the top of the template:

```console
$ cat > esc.tpl
{% function esc(v) {
    return replace(replace(replace(replace("" + v,
        "&", "&amp;"), "<", "&lt;"), ">", "&gt;"), "\"", "&quot;")
} %}<p>{{ esc('a < b & "c"') }}</p>
$ ucode -T esc.tpl
<p>a &lt; b &amp; &quot;c&quot;</p>
```

The ampersand has to be replaced first, or the entities introduced by the later replacements get escaped
in turn.

## Statement tags

`{% statement %}` runs ucode and contributes nothing to the output. Control structures use the colon form
of the body — the same form that lets a multi-line statement fit on one line in raw code (chapter 7):

```template
{% for (let i = 1; i <= 3; i++): %}
line {{ i }}
{% endfor %}
```

With the default whitespace handling, this emits exactly three lines, because the lines holding the tags
disappear. The closing tag is the ordinary terminator — `endfor` for a loop, `endif` for `if`, `endwhile`
for `while` — and `else` / `elif` work between them:

```template
{% if (length(items) == 0): %}
# no entries
{% else %}
# {{ length(items) }} entries
{% endif %}
```

A statement that is not a block needs no terminator, and one with a brace body can be written inline,
which is how a template defines helpers it uses later:

```console
$ cat > list.tpl
{% function li(text) { return "  - " + text + "\n" } %}
{% for (let i = 0; i < 2; i++): %}{{ li("item" + i) }}{% endfor %}
$ ucode -T list.tpl

  - item0
  - item1
```

Function declarations, `let`, `const`, assignments and expression statements all work, and everything the
core provides — `sprintf()`, `join()`, `length()`, `trim()`, `replace()`, the regexp functions — is
available inside both kinds of tag. Modules are the exception: since everything outside a tag is literal
text, an `import` written on a line of its own is printed into the output rather than executed. Put it
inside a statement block:

```console
$ cat > mod.tpl
{% import { readfile } from "fs" %}
{% let m = require("math") %}
lines={{ length(split(trim(readfile("./mod.tpl")), "\n")) }} ceil={{ m.ceil(1.2) }}
$ ucode -T mod.tpl
lines=3 ceil=2
```

`require()` behaves there as it does in raw code, including searching the module path with `-L`.

## Comments

`{# … #}` is removed from the output. Line comments are not valid outside tags, so a template comment is
the only way to annotate the text:

```template
{% let port = 8080 %}
server {
    listen {{ port }}; {# default; overridden with -D port=… #}
}
```

## Whitespace

Template mode applies two whitespace adjustments by default, and the tags carry modifiers that override
them per tag.

- **Whitespace between the start of a line and a block tag is stripped**, so an indented statement tag
  does not leave its indent in the output. `-Tno-lstrip` keeps it everywhere; `{%+` keeps it for one tag.
- **The newline following a block tag is trimmed**, so a tag alone on a line does not leave a blank line
  behind. `-Tno-rtrim` keeps those newlines.
- **`-` at either end of any tag strips the whitespace on that side**, across newlines. This is what makes
  a loop's output contiguous:

```console
$ cat > tight.tpl
{%- for (let i = 1; i <= 3; i++): -%}
line {{ i }}
{%- endfor %}
$ ucode -T tight.tpl
line 1line 2line 3$
```

Every newline in the source around the tags is consumed — including the one at the end of the file, which
is why the output above ends without a newline and the shell prompt returns on the same line. The text
itself has to supply whatever separation is wanted: a space before `line`, or a `{{ "\n" }}` inside the
loop body.

The modifiers apply to expression tags as well, and since leading-whitespace stripping concerns only block
tags, they are the only way to trim whitespace in front of a `{{` tag:

```console
$ cat > mod2.tpl
A   {{- 1 }}   B
C   {{ 2 -}}   D
$ ucode -T mod2.tpl
A1   B
C   2D
```

Comments take the same modifiers, `{#-` and `-#}`.

## Literal text, braces and errors

Outside tags, the document is text, and a `{` that does not begin `{{`, `{%` or `{#` is emitted verbatim, so
JSON and CSS braces need no handling of their own:

```template
server { port = {{ port }}; }
```

A literal `{{` in the output is produced by emitting it from an expression — `{{ "{" }}` — which is also
how a template that generates JavaScript writes a placeholder of its own. Text that merely looks like a tag
inside a string literal is safe for the same reason: `{{ "a {{ b }} c" }}` prints `a {{ b }} c`.

A malformed tag is a compile-time syntax error naming the position:

```console
$ ucode -T broken.tpl
Syntax error: Unterminated template block
In line 1, byte 7:
```

Blocks may not appear inside other blocks:

```console
$ ucode -T nested.tpl
Syntax error: Template blocks may not be nested
In line 1, byte 8:
```

## Rendering a template from a program

`render(path[, scope])` loads a file as a template, runs it, and returns everything it printed as a
string. It is how a raw ucode program uses a template without starting another interpreter:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch16-iface.tpl", "iface {{ name }}\n");

printf("[%s]\n", trim(render("/tmp/ucode-ch16-iface.tpl", { name: "lan" })));
```
```text
[iface lan]
```

The optional second argument is a scope: its properties become global variables inside the template,
layered on top of the caller's own global scope, so a template sees both the values handed to it and
whatever the program holds globally:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch16-scope.tpl", "given={{ name }} ambient={{ zone }}\n");

zone = "fw";

printf("%s", render("/tmp/ucode-ch16-scope.tpl", { name: "lan" }));
```
```text
given=lan ambient=fw
```

Note how `zone` reached the template: a plain assignment creates a global variable, and a template's scope
is the caller's global scope. A `let` declaration would not have been visible, because the template reads
the scope object, not the caller's lexical environment.

`render()` parses the file it is given in template mode, whatever mode the caller is in, while `require()`
and `include()` keep the mode they were called from (chapter 17). Inside a template, then, `include()`
inlines another template — the mechanism by which a page picks up a shared header — and `require()` loads
a raw ucode module. Relative paths for all three resolve against the directory of the file doing the
loading, so a template tree moves as a unit; an absolute path always works.

A scope object with an empty prototype, made with `proto()`, leaves the template with nothing but the
values listed in it:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch16-sandbox.tpl", "only={{ only }} other={{ keys == null }}\n");

printf("%s", render("/tmp/ucode-ch16-sandbox.tpl", proto({ only: 1 }, {})));
```
```text
only=1 other=true
```

`render()` also accepts a function instead of a path. Called that way, it invokes the function with the
remaining arguments, captures its output and returns it, discarding the function's own return value — the
form for a fragment assembled in code rather than in a file:

```ucode
let out = render(function (name, count) {
    for (let i = 0; i < count; i++)
        printf("%s %d\n", name, i);

    return "ignored";
}, "item", 2);

printf("captured=%J\n", out);
```
```text
captured="item 0\nitem 1\n"
```

The capture works by redirecting the VM's output stream, so everything the called code writes ends up in
the returned string: output from a template's statement blocks, from a raw module it `require()`s, and
from nested `render()` calls. Code that should print instead of returning simply does not call `render()`.

## Compiling templates

A template can be compiled to bytecode ahead of time like any source file (chapter 41), and the mode is
resolved at compile time, so the compiled file needs no `-T`:

```console
$ ucode -T -c -o /etc/firewall/config.uc.o config.tpl
$ ucode /etc/firewall/config.uc.o
```

Flags combine as usual (`-Tno-lstrip -cno-interp`), and a template importing a module that is not
installed on the build host compiles with `-cdynlink=name`, described in chapter 17.

## Summary

| | |
|---|---|
| Enable template mode | `ucode -T file`, flags attached: `-Tno-lstrip,no-rtrim` |
| Raw mode (default) | no option, or `-R` |
| Emit a value | `{{ expr }}` — JSON-ish for arrays/objects, nothing for `null` |
| Run code | `{% stmt %}`; control structures take the colon body form |
| Comment | `{# … #}` |
| Trim whitespace on one side | `-` on that side of the tag; `+` on a statement tag keeps it |
| Strip leading whitespace / trim trailing newline | on by default; `no-lstrip` / `no-rtrim` |
| Import a module | inside a statement block: `{% import … %}` |
| Render from a program | `render(path[, scope])`, `render(fn, …)` → captured string |
| Escape HTML | not done automatically; templates escape their own data |
