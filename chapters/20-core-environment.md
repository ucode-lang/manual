# The core environment

## What is always there

A ucode program starts with a single global object, a set of builtin functions, five predefined names
and — depending on how the interpreter was started — a script path and some arguments. Everything else
in the language lives in modules and has to be asked for (chapter 17). This chapter is the inventory of
what does not, and of the command-line machinery that feeds it.

The full reference for the core builtins is generated from the source and published at ucode-lang.org: *[the core functions reference](https://ucode-lang.org/module-core.html)*.

## The predefined names

| Name | Kind | Value |
|---|---|---|
| `ARGV` | array | the arguments after the script name, as strings |
| `SCRIPT_NAME` | string | the script file name, or the interpreter name in `-e` mode |
| `REQUIRE_SEARCH_PATH` | array | the glob patterns `require` searches (chapter 17) |
| `modules` | object | the modules loaded so far, keyed by the name they were loaded under |
| `global` | object | the global object itself |
| `NaN`, `Infinity` | double | the floating-point specials (chapter 4) |

`ARGV` is what a script's arguments become. It is filled in after option parsing, so the options
belong to the interpreter and everything past the script name belongs to the program:

```console
$ ucode -e 'printf("%J\n", ARGV)' one two
[ "one", "two" ]
```

`SCRIPT_NAME` is defined only when a file was loaded; reading it in `-e` mode yields `null`, because an
undefined name reads as `null` outside strict mode (chapter 5):

```console
$ ucode -e 'printf("%J\n", SCRIPT_NAME)'
null
$ printf 'printf("%%J\\n", SCRIPT_NAME)\n' > /tmp/p.uc
$ ucode /tmp/p.uc
"/tmp/p.uc"
```

`REQUIRE_SEARCH_PATH` is an ordinary, writable array of glob patterns — the ones the `-L` option adds,
followed by the compiled-in defaults. Assigning to it, or to elements of it, changes where `require`
looks (chapter 17):

```ucode
printf("patterns: %J, first ends in .so: %J\n", length(REQUIRE_SEARCH_PATH) > 0,
       match(REQUIRE_SEARCH_PATH[0], /\.so$/) != null);
```
```text
patterns: true, first ends in .so: true
```

`modules` is the registry of loaded modules; it starts empty and grows as modules are required. A
module name becomes a property of `modules`, but not a global name (chapter 17):

```ucode
require("math");

printf("modules=%J global.math=%J\n", keys(modules), type(global.math));

let m = require("math");
printf("bound locally=%J, PI present=%J\n", type(m), m.PI > 3);
```
```text
modules=[ "math" ] global.math=null
bound locally="object", PI present=true
```

`global.math` stays `null`: requiring a module registers it under `modules` and *returns*
the module scope, but does not introduce a name of its own. The `import` statement is the
better habit — it binds the names it asks for locally and registers the module in one
statement — while binding a `require()` return value is the legacy form:
`const m = require("math")`, `global.math = require("math")`, or, in lax mode, a bare
`math = require("math")` which becomes an implicit global. Under `-S` the bare form is a
`Reference error` instead — chapters 5 and 17.

Note that a module loaded with `import` is a different animal from a file loaded with
`require()`: the compiler treats an imported source as a *module* (top-level `return`
forbidden, `export` allowed), while a `require`d `.uc` source is compiled as a *script* and
its return value — the file's final `return` — is what the loader hands back. A native
module's scope object happens to be that return value, which is why `require("math")`
yields the namespace the `import` form binds from (chapter 17).

`modules` is also the module cache: any of `import`, `import()` or `require()` that is
asked for a name already in the cache gets the cached scope back, and the module is not
recompiled or re-evaluated. Deleting the entry forces a reload the next time the name is
requested.

`global` is the global object. Names are looked up through it, so a builtin can be replaced through
an assignment to the name — and inspected through the object:

```ucode
let count = 0;
let std_print = global.print;

print = function(...args) { count++; std_print(...args) };

print("counted\n");
printf("count=%d\n", count);
```
```text
counted
count=1
```

Deleting a name goes through the object too, since `delete` needs a property access:

```ucode
printf("%J ", type(ARGV));
delete global.ARGV;
printf("%J\n", exists(global, "ARGV"));
```
```text
"array" false
```

## The builtin functions

The functions in this section are what the standard function set exposes when a script
runs under the ucode interpreter or a host that loads the standard library into the
globals — which is how the `ucode` command itself starts every script. They are
functions like any other — `type(print)` is `"function"` — and none of them are methods on
anything. A different host program can start a script with a smaller or otherwise shaped
globals, so treat this inventory as the set the interpreter provides rather than a feature
of the language itself. The grouping here is by what they operate on; the detailed
behavior is in the chapter named in the right column.

**Output and diagnostics** — chapter 3, chapter 21

| | |
|---|---|
| `print(...)` | write values to stdout, no separators, no newline, `null` omitted |
| `printf(fmt, ...)` | write formatted output; returns the number of bytes written |
| `sprintf(fmt, ...)` | the same, returning a string |
| `warn(...)` | write to stderr, no newline |
| `trace(level)` | turn VM opcode tracing on (`1`) or off (`0`) |

**Control of the program** — chapter 3, chapter 14

| | |
|---|---|
| `exit([code])` | stop, with status 0 when called with no argument |
| `die([msg])` | stop with status 254 after writing `msg` to stderr |
| `assert(cond[, msg])` | `die` unless `cond` is true |
| `sleep(seconds)` | suspend; may be interrupted by a signal |
| `call(fn[, this[, scope[, ...]]])` | invoke a function with an explicit scope (chapter 8) |
| `loadstring(s)`, `loadfile(p)` | compile to a function without running it |
| `render(tpl, data)` | render a template string (chapter 16) |
| `signal(name[, handler])` | install a signal handler (chapter 40) |
| `system(cmd)` | run a command, returning its exit status (chapter 30) |

**Types and values** — chapter 4

| | |
|---|---|
| `type(v)` | the type name, one of ten: `null`, `bool`, `int`, `double`, `string`, `array`, `object`, `regexp`, `function`, `resource` |
| `exists(obj, key)`, `keys(o)`, `values(o)` | presence and contents of objects and arrays |
| `proto(o[, p])`, `rawget`, `rawset`, `rawdelete` | prototype chain and unhooked access (chapter 12) |
| `gc()` | force a garbage collection pass |
| `json(text)` | parse JSON text; it does not serialise — use `sprintf("%J", v)` (chapter 15) |

The names `type()` returns are not the same words the reference manual uses for the types: an integer is
`int`, a boolean is `bool`, and both a script function and a function implemented in C are `function`. A
value of a type the name list does not cover cannot appear in a script.

```ucode
let vals = [null, true, 1, 1.5, "s", [1], {}, regexp("a"), print];
let names = [];
for (let v in vals) {
	push(names, type(v));
}
let fs = require("fs");
let fh = fs.open("/tmp/ucode-ch20-types", "w");
push(names, type(fh));
print(join(" ", names), "\n");
```
```text
null bool int double string array object regexp function resource
```

**Strings** — chapter 9, chapter 13

| | |
|---|---|
| `length`, `substr`, `index`, `rindex`, `split`, `join` | the string basics |
| `trim`, `ltrim`, `rtrim`, `uc`, `lc` | stripping and ASCII case |
| `chr`, `ord`, `uchr` | bytes and code points |
| `hex(s)`, `hexenc`, `hexdec[, skip]`, `b64enc`, `b64dec` | textual number forms; `b64dec` ignores whitespace and yields `null` for undecodable input |
| `regexp(flags)`, `match`, `replace`, `wildcard` | patterns |
| `iptoarr`, `arrtoip` | dotted-quad strings to four-element byte arrays and back |
| `sourcepath()` | the path of the currently running source file |

Those two are the only address helpers in the core; for validating, parsing, or doing CIDR
arithmetic on addresses — IPv4, IPv6 and MAC alike — the `netaddr` module (chapter 33) is the
full tool.

**Containers** — chapter 22

| | |
|---|---|
| `map`, `filter`, `sort`, `reverse`, `uniq` | whole-container transforms |
| `slice`, `splice`, `push`, `pop`, `shift`, `unshift` | element-level edits |
| `min`, `max` | extremes of an array or of the arguments |
| `int(v[, base])` | numeric conversion, with an explicit base for strings |

**Time** — chapter 23

| | |
|---|---|
| `time()`, `clock()` | wall clock and CPU clock |
| `localtime`, `gmtime`, `timelocal`, `timegm` | the broken-down time conversions |

**Modules** — chapter 17

| | |
|---|---|
| `require(name)`, `include(name)` | load a module or source file |

Nothing in this list is defined in a module, so nothing here needs an `import`; conversely, anything
not in this list — file access, sockets, UCI, math — needs `require`.

## How a program reaches the VM

The command line is processed in a fixed order, and understanding it explains a few behaviors that
look odd otherwise.

`ucode` decides what it is from `argv[0]`. Named `ucc` it defaults to compilation mode, named `utpl`
it turns on template mode, and any other name runs programs. The names are symlinks to the same
binary, installed by the build.

Option parsing happens in two passes, with the module search path initialised between them — that is
why `-L` directories precede the compiled-in defaults when `require` searches.

Then the global object is filled: `REQUIRE_SEARCH_PATH`, `modules`, `NaN`, `Infinity` and `global` come
from the VM, the builtin functions come with them, and `ARGV` and `SCRIPT_NAME` are added by the CLI.
`ARGV` is registered as an empty array before the second option pass and filled after it, which is what
makes `-U ARGV` able to remove it before the program starts.

Only then is the source read — a file named on the command line, the script from standard input when
the file is `-`, or the `-e` string — compiled, and executed. An unresolvable name, a failed
compilation or a runtime error ends the program with 255 or 254 (chapter 3, chapter 14).

## Strict mode

The `-S` flag turns on the checks that the language otherwise leaves open: assigning to an
undeclared name becomes an error instead of an implicit global definition, and a few other laxities
are tightened. The details, and the per-source `strict_declarations` form, are in chapter 5. What
matters for the environment is that under `-S`, `SCRIPT_NAME` in an `-e` program is an error rather
than `null`, since the name was never defined.

## The interpreter's own paths

```console
$ ucode -e 'printf("%s\n", sourcepath())'
null
```

`sourcepath()` returns the file a piece of code was compiled from, or `null` for code that came from
`-e` or `loadstring()`. A module can use it to find data files next to itself; the compiled form of a
module reports the compiled path.

## Summary

| Name / group | What it is |
|---|---|
| `ARGV`, `SCRIPT_NAME` | script arguments and script name |
| `REQUIRE_SEARCH_PATH`, `modules` | module loading state |
| `global`, `NaN`, `Infinity` | the global object and the float specials |
| output | `print`, `printf`, `sprintf`, `warn` |
| control | `exit`, `die`, `assert`, `sleep`, `call`, `loadstring`, `loadfile`, `render`, `signal`, `system` |
| values | `type`, `exists`, `keys`, `values`, `proto`, `rawget`, `rawset`, `rawdelete`, `gc`, `json` |
| strings | `length`, `substr`, `index`, `rindex`, `split`, `join`, `trim`, `ltrim`, `rtrim`, `uc`, `lc`, `chr`, `ord`, `uchr`, `hex`, `hexenc`, `hexdec`, `b64enc`, `b64dec`, `regexp`, `match`, `replace`, `wildcard`, `iptoarr`, `arrtoip`, `sourcepath` |
| containers | `map`, `filter`, `sort`, `reverse`, `uniq`, `slice`, `splice`, `push`, `pop`, `shift`, `unshift`, `min`, `max`, `int` |
| time | `time`, `clock`, `localtime`, `gmtime`, `timelocal`, `timegm` |
| modules | `require`, `include` |
