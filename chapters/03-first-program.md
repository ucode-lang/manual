# A first program

## Getting started

This chapter gets a program on screen and off again. It is deliberately narrow: the interpreter's
command line, the two output functions, how statements end, how a program reports its status, and the
ways a program can be handed to the interpreter. Everything the language itself offers is a chapter
away.

## Printing

`print(...)` writes its arguments to standard output, one after another, with no separators and **no
trailing newline** — a program that wants lines has to write them itself:

```ucode
print("Hello, World!\n");
print("a"); print("b"); print("\n");
print("x", 1, "\n");
```
```text
Hello, World!
ab
x1
```

Values are rendered by the rules of chapter 4 — an array or object in its JSON form, a function as its
source text — with one exception worth knowing early: a `null` (or `undefined`) argument contributes
nothing at all, it is not even written as `null`:

```ucode
let missing = null;

print("before", missing, "after", "\n");
printf("printf %%s: [%s]\n", missing);
printf("printf %%J: [%J]\n", missing);
```
```text
beforeafter
printf %s: [(null)]
printf %J: [null]
```

The same value through `printf` with `%s` becomes `(null)`, and through `%J` becomes `null`; only
`print` and `printf`'s implicit rendering omit it.

`printf(fmt, ...)` is the C function, and like the C function it adds nothing of its own — the format
string carries the newline. The `%J` conversion renders a ucode value in its JSON form and is the most
useful single thing in the language for inspecting data:

```ucode
printf("%s: %d\n", "count", 3);
printf("routes: %J\n", ["default", "lan", "wan"]);
printf("%J %J %J\n", { port: 67, on: true }, null, 1.5);
```
```text
count: 3
routes: [ "default", "lan", "wan" ]
{ "port": 67, "on": true } null 1.5
```

`sprintf()` is the same function returning a string instead of writing it, and `warn(...)` writes to
standard error without a newline, which makes it the place diagnostics go:

```ucode
let line = sprintf("%J\n", { ok: 1 });

printf("formatted %d bytes\n", length(line));
warn("this goes to stderr\n");
```
```text
formatted 12 bytes
```

The whole formatting family — widths, padding, the integer conversions, the `%.J` pretty-printing
variant — is chapter 21.

## Statements and blocks

A statement is terminated by a semicolon, and the semicolon is required between two statements:

```ucode
let a = 1; let b = 2; printf("%d\n", a + b);
```
```text
3
```

Writing the last statement of a block, or of the whole program, without its semicolon is allowed,
which is why the single-statement examples in this book look unterminated:

```ucode
let sum = 0;
for (let i = 1; i <= 4; i++) {
	sum += i
}
printf("%d\n", sum)
```
```text
10
```

Blocks are written in braces, and a block is a scope of its own: `let`, `const` and function
declarations inside it are not visible outside (chapter 5). There are no labels in ucode, so
`outer: { ... }` is a syntax error, and a bare `{` at the start of a statement always opens a block —
an object literal has to be made part of an expression instead, by wrapping it in parentheses,
assigning it, or passing it to a function:

```ucode
({ a: 1 });
let o = { b: 2 };
printf("%J %J\n", { c: 3 }, o)
```
```text
{ "c": 3 } { "b": 2 }
```

Comments are `//` to the end of the line and `/* … */` across lines. Block comments do **not** nest,
so commenting out a region that already contains a `/* … */` ends the comment at the first `*/` and
leaves the rest of the region as code:

```ucode
// a line comment
printf("after comments\n"); /* and a trailing
                                block comment */
```
```text
after comments
```

There is no comment-out-a-region convention beyond deleting the text or wrapping it in `if (false)`.

## Command line

The interpreter is one binary with several personalities:

```
ucode [options] [script.uc [args...]]
ucode -e "expression" [args...]
ucc [options] -o out.uc script.uc
utpl [options] template.uc
```

Run a script file, with the arguments after the script name reaching the program as `ARGV`. The
script's own path is in `SCRIPT_NAME`:

```ucode
printf("script=%J argv=%J\n", SCRIPT_NAME, ARGV);
```

Run an expression straight off the command line — the form this book uses for short examples:

```console
$ ucode -e 'printf("%J\n", 2 ** 10)'
1024
```

`-p` is `-e` with the value of the expression printed afterwards, which makes it a calculator. It adds
no newline either:

```console
$ ucode -p '2 ** 10'
1024$
```

Read the program from standard input by naming the script `-`, which is what lets a pipeline carry a
program and still pass arguments to it:

```console
$ echo 'printf("%J\n", ARGV)' | ucode - one two
[ "one", "two" ]
```

A file is opened once, and only the **first** file name is taken as the program; every later argument
is script data, not another source file to run, despite what `ucode -h` suggests. To run several files
as one program, `require` them (chapter 17) or concatenate them.

Other options worth knowing at this stage:

| Option | Effect |
|---|---|
| `-S` | strict mode: undeclared assignment and a few other laxities become errors (chapter 5) |
| `-D name=value`, `-D name` | define a global from the command line, `value` parsed as JSON |
| `-F name=path` | define a global from the contents of a JSON file |
| `-U name` | remove a global |
| `-l name=lib`, `-L dir` | preload a module; add a directory to the module search path (chapter 17) |
| `-t` | trace every opcode to standard error while running |
| `-c` | compile to bytecode instead of running (see "Precompiling" below) |
| `-T`, `-R` | treat the input as a template, or as plain code (chapter 16) |
| `-x`, `-X` | start inside the debugger, or enable it for later use (chapter 42) |

The full list is in `ucode -h`, and chapter 20 covers the environment these options feed.

## Exit status

A program ends by running out of statements, by `exit(code)`, or by `die(message)`:

```ucode
//! expect: exit=3
printf("about to exit\n");
exit(3);
printf("never printed\n");
```
```text
about to exit
```

The status is what the shell sees:

```console
$ ucode -e 'exit(3)'; echo $?
3
$ ucode -e 'print("done\n")'; echo $?
done
0
```

An uncaught runtime error — a call to something that is not a function, an out-of-range array access,
a failed `require` — ends the program with status **254** and a report on standard error, and a syntax
error with status **255**. `die(message)` is the deliberate version of the same thing: the message on
standard error without a newline, status 254:

```console
$ ucode -e 'let o = null; o.field'; echo $?
Reference error: left-hand side expression is null
In [-e argument], line 1, byte 17:

 `let o = null; o.field`
                ~~^~~~~

254
```

Those error reports come with the offending source line and a caret; the line text is available even
for `-e` arguments, because the source stays resident. The error types themselves are chapter 14, and
`exit`/`die`/`assert` are in chapter 20.

## Shebang scripts

A ucode file can be an executable the way a shell script is. The first line is a comment as far as
ucode is concerned, so nothing special is needed to make it work:

```console
$ cat > leases.uc
#!/usr/bin/env ucode
let fs = require("fs");
let path = ARGV[0] ?? "/tmp/dnsmasq.leases";

if (!fs.access(path))
	die(`no leases at ${path}\n`);

printf("%d leases\n", length(filter(split(fs.readfile(path), "\n"), (l) => l != "")));
$ chmod +x leases.uc
$ ./leases.uc /tmp/dnsmasq.leases
12 leases
```

`#!/usr/bin/env ucode` is the portable form; a hard-coded `#!/usr/bin/ucode` breaks on systems where
the interpreter lives elsewhere, which on a build host it usually does. On a router it does not.

## Precompiling

`ucode -c` (or the `ucc` name for the same binary) turns sources into a bytecode image. The output
begins with an interpreter line, so the compiled file is executable in place:

```console
$ ucc -o leases.bin leases.uc       # or: ucode -c -o leases.bin leases.uc
$ head -1 leases.bin
#!/usr/bin/env ucode
$ chmod +x leases.bin
$ ./leases.bin /tmp/dnsmasq.leases
12 leases
```

A compiled file is loaded by parsing the image rather than by lexing and compiling the source, which is
the difference that matters on a device with a few hundred scripts on it: it saves the compile time and
the text of the source. `loadfile(path)` reads either form and returns a function which, called, runs
the program and returns whatever it returned:

```ucode
let fs = require("fs");

fs.writefile("/tmp/uc3-prog.uc", "return { ok: true };");
let prog = loadfile("/tmp/uc3-prog.uc");
printf("loaded %s as %s, value %J\n", "file", type(prog), prog());
fs.unlink("/tmp/uc3-prog.uc");
```
```text
loaded file as function, value { "ok": true }
```

Compile options go after `-c` as a comma-separated list: `-c,no-interp` omits the interpreter line,
`-c,interp=/usr/bin/ucode` overrides it, `-c,module` produces a loadable module rather than a program,
and `-s` leaves out the debug information that error reports and the debugger use — which is how the
compiled form of a script gets small enough to be worth its flash space:

```console
$ ucode -c,s -o /tmp/tiny.uc /tmp/prog.uc
```

## Templates

The same binary also renders templates, and the `utpl` name enables that mode without an option —
`utpl page.uc` is `ucode -T page.uc`. A template is a file of text with `{{ expression }}` to
interpolate and `{% statement %}` to control it:

```console
$ cat > iface.tpl
Interface {{ name }} is {{ up ? "up" : "down" }}.
{% for (let i = 0; i < 2; i++): %}address {{ i }}
{% endfor %}
$ ucode -T -D name=lan -D up=true iface.tpl
Interface lan is up.
address 0
address 1
```

The block tags use the alternative block syntax of chapter 7 — the opening tag ends in a
colon and the closing tag is `{% endfor %}`, `{% endif %}` and so on — and a name
with no value renders as the empty string. Data comes from `-D name=value` options or
from a JSON file via `-F name=path`; the details, including the whitespace-control
flags, are in chapter 16. This `{{ }}` markup is a different feature from the
backtick template literals of the language itself (chapter 9).

## Summary

| Task | Form |
|---|---|
| Write to stdout | `print(...)` (no newline), `printf(fmt, ...)` |
| Inspect a value | `printf("%J\n", v)`, pretty with `printf("%.J\n", v)` |
| Write to stderr | `warn(...)` |
| Run a file | `ucode script.uc args...` — `ARGV` holds `args...` |
| Run a snippet | `ucode -e '...'`, or `-p` to print the result |
| Read a program from stdin | `ucode -` |
| Define a global | `-D name=json`, `-F name=path.json` |
| Succeed / fail | fall off the end (0), `exit(n)`, `die(msg)` (254), syntax error (255) |
| Make it executable | first line `#!/usr/bin/env ucode`, `chmod +x` |
| Compile it | `ucc -o out.uc in.uc`, `-c,module` for a module, `-s` to strip debug info |
| Render a template | `utpl file.tpl`, `ucode -T` (chapter 16) |
