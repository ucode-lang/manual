# Modules and program organisation

A ucode program lives in one file and a ucode *module* lives in another, and the language has two
mechanisms for crossing that boundary: the `import` statement, which is resolved when the program is
compiled, and the `require()` / `include()` functions, which are resolved while it runs. They are not
interchangeable. Knowing which one a piece of code needs is the first question of program organisation in
ucode, and the answer is nearly always `import`.

## Importing

`import` brings names from another file into the current one:

```ucode
import * as math from "math";

printf("PI=%J, ceil=%J\n", math.PI > 3, type(math.ceil));
```
```text
PI=true, ceil="function"
```

`import * as ns` binds the module's exported namespace to one name. `import { a, b }` picks individual
names, and `as` renames them locally — the form to use when two modules export the same name, or when a
short local name reads better:

```ucode
import { writefile, readfile as slurp, access } from "fs";

writefile("/tmp/ucode-ch17-hosts", "lan\nwan\n");

printf("present=%J, content=%J\n", access("/tmp/ucode-ch17-hosts"), trim(slurp("/tmp/ucode-ch17-hosts")));
```
```text
present=true, content="lan\nwan"
```

An import with no bindings runs the module for its side effects only. The module's own top level stays
private, so the visible effects are what its body does — computes, registers with `uloop`, opens
something — and nothing else:

```ucode
import "math";

printf("modules=%J\n", keys(modules));
```
```text
modules=[ ]
```

A bare import executes the module but does not register it in `modules`, while the two forms that create
bindings do register a native module. That asymmetry is only observable through `modules`, which is a
registry of loaded native modules plus whatever `require()` has loaded; it is not something to build on,
but it is worth knowing when a program inspects `modules` to find out what is available.

## What a module exports

A module is an ordinary source file whose top-level declarations are private unless marked `export`.
This file — call it `greeter.uc` — is the running example of this chapter:

```ucode
//! skip: a module file; exports are only valid in a file that is imported
export function hello(name) {
    return `hello ${name}`;
}

export const version = "1.0";

let secret = 42;

function helper() {
    return secret;
}

export function peek() {
    return helper();
}

printf("[greeter loaded]\n");
```

A consumer sees exactly the three exported names:

```console
$ cat consumer.uc
import { hello, version } from "greeter";
import * as g from "greeter";

printf("hello=%s version=%s peek=%d\n", hello("world"), version, g.peek());
printf("secret visible=%J\n", g.secret);
$ ucode -L . consumer.uc
[greeter loaded]
hello=hello world version=1.0 peek=42
secret visible=null
```

The exported forms are `export function`, `export const`, `export let` and a trailing
`export { a, b, c }` list for naming declarations after the fact:

```ucode
//! skip: a module file; exports are only valid in a file that is imported
function a() { return "a"; }
function b() { return "b"; }

export { a, b };

export const c = 3;
```

`secret` above is not invisible by accident: a module's unexported top level is as private as a function
body, which is what makes a module a unit rather than a global namespace. `g.secret` reads `null` because
undefined names read as `null` in lax mode, not because the file failed to load.

`export` is only allowed at the top level of a module file. Putting one inside a function, or in a file
that is loaded by `require()` rather than imported, is rejected with `Exports may only appear at top level
of a module`.

## How imports are resolved

Names are resolved at compile time, against the module search path (see below). Both failure modes of a
name are therefore compile-time errors, and neither can be caught:

```console
$ ucode -e 'import * as m from "does-not-exist-at-all";'
Syntax error: Unable to resolve path for module 'does-not-exist-at-all'
In [-e argument], line 1, byte 43:

 $ ucode -e 'import { nope } from "greeter";'
Syntax error: Module /tmp/mods/greeter.uc does not export 'nope'
```

The first says the name matched nothing in the search path; the second says the file was found but the
name is not among its exports. A typo in an imported name thus fails when the program is compiled, not
halfway through running — one of the practical advantages of `import` over `require()`.

Absolute paths may be used, which is how code shared between programs on a system refers to itself:

```ucode
//! skip: an OpenWrt device path
import { is_equal, phy_open } from "/usr/share/hostap/common.uc";
```

The file is found at that path directly, without consulting the search path. OpenWrt's wireless scripts
do exactly this, since `wdev.uc` and `wifi-detect.uc` both sit next to `common.uc` but are started from
unpredictable working directories.

A module is loaded and executed **once**, no matter how many files import it, and it is executed before
the importing file's own statements run. Two imports of `greeter.uc` above printed `[greeter loaded]`
once. Consequently, a module body can do setup work — compute a table, open a handle, register a constant
— without a lazy-initialization flag, and two consumers cannot see different versions of it.

Circular imports are rejected at compile time rather than handled with partially initialised modules:

```console
$ ucode -L /tmp/mods c19.uc
Syntax error: Unable to compile module '/tmp/mods/circ1.uc':

  | Syntax error: Unable to compile module '/tmp/mods/circ2.uc':
  |
  |   | Syntax error: Circular dependency
  |   | In /tmp/mods/circ2.uc, line 1, byte 21:
```

The messages nest, one level per module, because the whole import graph is compiled together. The
reporting is not subtle, which is a fair trade for the alternative.

## The search path

The path that `import` and `require()` consult is a list of glob patterns, compiled in at build time
(chapter 2) and exposed to programs as `REQUIRE_SEARCH_PATH`:

```ucode
printf("patterns=%J, first is a .so pattern=%J\n",
       length(REQUIRE_SEARCH_PATH) > 1, match(REQUIRE_SEARCH_PATH[0], /\.so$/) != null);
```
```text
patterns=true, first is a .so pattern=true
```

`-L dir` on the command line prepends `dir/*.so` and `dir/*.uc` — a `-L` argument containing no `*` is
added twice, once for each suffix, and one containing `*` is used verbatim. A program can extend the path
itself, which is occasionally useful for a script that ships plugins:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-widget.uc", "return { build: function (n) { return n * 2 } };\n");
push(REQUIRE_SEARCH_PATH, "/tmp/ucode-ch17-*.uc");

let widget = require("widget");

printf("built=%J\n", widget.build(21));
```
```text
built=42
```

Note the difference between that example and everything above it: it uses `require()`, because the file
did not exist when the program was compiled.

## Dynamic import

`import` is also an expression. Called with a computed or late name, it loads a module while the program
runs:

```ucode
let name = "math";
let m = import(name);

printf("type=%J, PI present=%J, modules=%J
", type(m), m.PI > 3, keys(modules));
```
```text
type="object", PI present=true, modules=[ "math" ]
```

Dynamic `import()` is the runtime loader for **script** modules: the file is compiled in module mode, its
body runs, and the returned namespace object holds exactly its exports. The name is resolved through the
search path (an absolute path is not accepted), a missing module raises a catchable `Runtime error`, and
the module is registered in `modules`:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-state.uc",
          "let n = 0;\n\nexport function bump() { return ++n }\n\nprint('[state loaded]\n');\n");

push(REQUIRE_SEARCH_PATH, "/tmp/ucode-ch17-*.uc");

let a = import("state");
let b = import("state");

printf("a=%d a=%d b=%d, same object=%J\n", a.bump(), a.bump(), b.bump(), a == b);
```
```text
[state loaded]
a=1 a=2 b=3, same object=false
```

The body ran once, the state is shared — `b.bump()` continued where `a.bump()` left off — and the
functions inside the two namespace objects are identical; only the namespace objects themselves differ, so
comparing them with `==` is meaningless.

Loading the same file by both a static `import` statement and a dynamic `import()` produces **two
independent instances**: the static import graph and the runtime loader keep separate module tables, the
body runs once for each, and they do not share state. Mixed loading of one file is therefore something to
avoid rather than reason about. `import()` and `require()` do share through `modules`, which is described
with `require()` below.

## require()

`require(name)` loads a module at run time and returns a value. What it returns depends on what was
found, and this is the single most confusing thing about the function:

- A **native module** (`fs`, `math`, `socket`, …) returns the module's scope object, and the module also
  appears in the `modules` registry.
- A **script module** (`.uc`) executes the file in its own scope and returns the value of its top-level
  `return` statement — `null` if the file has none. Its top-level names, exported or not, are not
  returned; the file is registered in `modules` under the name it was requested by.

That last bullet is worth restating, because it differs from `import`: `require()` registers whatever it
loads, script file or native, whereas `import` registers native modules only when the form creates
bindings, and never registers a script file.

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-plain.uc", "let hidden = 1;\nfunction f() { return 2; }\n");
push(REQUIRE_SEARCH_PATH, "/tmp/ucode-ch17-*.uc");

printf("no return -> %J\n", require("plain"));
printf("modules after require: %J\n", keys(modules));

require("math");

printf("modules after a native require: %J\n", keys(modules));
```
```text
no return -> null
modules after require: [ "fs", "plain" ]
modules after a native require: [ "fs", "plain", "math" ]
```

(`fs` is there because the example imported it at the top; the script file `plain` was registered by
`require()`, exactly as the native `math` was.)

A script meant to be used with `require()` therefore ends with a `return` of the object it wants to hand
out — the pattern that predates `import` and still works, and is the only way to get a value out of a
file loaded at run time:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-retn.uc", "return { a: 1, b: function () { return 2 } };\n");
push(REQUIRE_SEARCH_PATH, "/tmp/ucode-ch17-*.uc");

let m = require("retn");

printf("a=%J b()=%J\n", m.a, m.b());
```
```text
a=1 b()=2
```

`require()` resolves names through the search path only — it does not accept the absolute paths that
`import` accepts, and it does not look next to the running script. Failure is a catchable `Runtime error`
(chapter 14), which makes `require()` the option of choice when a module is genuinely optional:

```ucode
let nl = null;

try {
    nl = require("definitely-not-a-module");
} catch (e) {
    printf("optional module absent: %s\n", e.message);
}

printf("nl=%J\n", nl);
```
```text
optional module absent: No module named 'definitely-not-a-module' could be found
nl=null
```

Native modules loaded by `require()` can also be loaded by `import`, and vice versa; the `import * as fs
from "fs"` and `const fs = require("fs")` styles are interchangeable for them. The choice is stylistic —
`import` is checked at compile time and cannot be conditional, `require()` can be wrapped in `try` and can
take a computed name.

The two runtime loaders compile script files in different modes, and a file can only be loaded by the one
its contents agree with: `export` is a syntax error under `require()`, and a top-level `return` is a
syntax error under `import`. A module written with `export`s is therefore `require()`-able by nothing:

```console
$ ucode -L . -e 'require("greeter")'
Runtime error: Unable to compile source file '/tmp/mods/greeter.uc':

  | Syntax error: Exports may only appear at top level of a module
  | In line 1, byte 1:
```

Both loaders write into the same `modules` registry, and `import()` reads from it before it loads
anything: the value registered under a name is what a later `import()` of that name returns. A script
loaded by `require()` registers the value of its top-level `return`, so a program that mixes the two forms
on one file gets that value back from `import()`, not a namespace of exports:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-retn.uc", "return { a: 1, b: function () { return 2 } };\n");
push(REQUIRE_SEARCH_PATH, "/tmp/ucode-ch17-*.uc");

let r = require("retn");
let m = import("retn");

printf("require -> %J\n", r);
printf("import  -> %J\n", m);
printf("same value=%J, same function=%J\n", r == m, r.b == m.b);
```
```text
require -> { "a": 1, "b": "function() { ... }" }
import  -> { "a": 1, "b": "function() { ... }" }
same value=false, same function=true
```

The two results are separate wrappers around one loaded value: the objects are not equal, but the function
inside them is the same function, so state changes made through either are visible through both.

## include()

`include(path)` runs another source file. It is the weakest of the three mechanisms and is used for
running a file, not for organising a program:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-tick.uc", "print('[tick]\n');\nlet counter = 1;\n");

include("/tmp/ucode-ch17-tick.uc");
include("/tmp/ucode-ch17-tick.uc");
print("done\n");
```
```text
[tick]
[tick]
done
```

Each call re-reads and re-executes the file — unlike `import`, it is not cached — and its
return value is discarded. Its own `let` declarations stay inside the included file, so `counter` above is
not visible afterwards.

`include()` takes an optional second argument, a scope object. With one, the included file sees the
object's properties as globals, with the caller's own global scope behind them; giving the object an empty
prototype with `proto()` leaves it with nothing but the listed properties, which is how untrusted files are
included:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-inside.uc",
          "print(given, \"; hidden=\", host_path == null, \"\\n\");\n");

host_path = "/usr/lib/ucode";

include("/tmp/ucode-ch17-inside.uc", proto({ given: "only this", print: print }, {}));
```
```text
only this; hidden=true
```

Without the second argument, the included file runs in the caller's scope and sees `host_path`; with the
`proto()` scope it sees only what is listed — even `print` has to be handed over explicitly, since an
empty prototype cuts off the core functions too.

Unlike `require()`, `include()` does not consult the search path for names: a bare relative name is taken
relative to the including file, so an include that works when run from the module's directory may fail from
elsewhere. Absolute paths always work, and a missing file raises a catchable `Runtime error` with the
message `Include file not found`.

A file is compiled in the mode its loader is in: `require()` always uses raw mode, `include()` uses the
mode of the file calling it, and `render()` always uses template mode (chapter 16). That is why a template
can `include()` another template and `require()` a module, and why `include()`ing raw ucode from a
template produces that code as literal text.

A load that fails leaves its name registered, which changes what a second attempt reports:

```ucode
import { writefile } from "fs";

writefile("/tmp/ucode-ch17-bad.uc", "export function f() { return 1 }\n");
push(REQUIRE_SEARCH_PATH, "/tmp/ucode-ch17-*.uc");

try {
    require("bad");
} catch (e) {
    printf("first attempt: %s\n", match(e.message, /^[^\n]*/)[0]);
}

let v = import("bad");

printf("after the failure: %J, %J\n", keys(modules), type(v));
```
```text
first attempt: Unable to compile source file '/tmp/ucode-ch17-bad.uc':
after the failure: [ "fs", "bad" ], "object"
```

The name `bad` is in the registry after all, holding the module namespace object from the aborted load,
so a retry of a failed `require()` can report success while returning something that is not the module,
and `import()` hands back the same leftover. Code that loads modules conditionally should test for the module once and keep the
result, rather than retrying under a different loader.

## Precompiled modules

A `.uc` file may hold compiled bytecode instead of text: the type is read from the magic at the front of the
file, after any shebang line, and the same entry point handles both. A module deployed that way keeps the
name it would have as text, because the search path only ever reaches the two suffixes its templates end in,
`.so` and `.uc` — a name such as `util.uc.o` cannot be reached by any template, whatever the template is:

```console
$ ucode -L '*.uc.o' app.uc
Runtime error: No module named 'm' could be found
```

What changes is *when* the module is taken in. Resolution still happens while the importer is compiled, so the
module has to be present and findable at that moment; but a precompiled module is not linked into the
program being compiled — the import is turned into a load at run time, so the module has to be findable
then too:

```console
$ ucode -cmodule -L 'mods/*.uc' -o app.tmp app.uc && mv app.tmp app.uc
$ ucode -L 'mods/*.uc' app.uc
printed: mark-value
$ ucode app.uc
Runtime error: No module named 'util' could be found
```

That is the opposite of the text case, where precompiling an importer compiles the module in with it and
leaves a file that stands by itself. So an application that has been precompiled is self-contained to
exactly the extent that its modules are text; `-cdynlink=name` and precompiled modules are the two ways to
keep something out of it. `-L` entries go in front of the built-in search path, whose last entries are
`./*.so` and `./*.uc`, so a deployment path overrides a module in the working directory rather than the
other way round. Dotted names keep mapping to directories, and a precompiled module can import a
precompiled module; and as ever the route is `import` rather than `require()`, which on a precompiled
module simply yields the null value. Chapter 47 has the format, the tools and the deployment notes.

## Organising a program

The rules above produce a small number of decisions, and the codebases in part V have converged on the
same answers.

**One module per concern, imported by name.** A file that parses nftables fragments, a file that owns UCI
access, a file of string helpers: each exports its interface, each is imported with `import { ... } from`,
and nothing reaches the global namespace except the entry point's own declarations. Compile-time checking
of both the file name and the exported names is the benefit worth having.

**Absolute paths for shared, installed code.** `/usr/share/…/common.uc` style imports make a program's
installed layout explicit and independent of the working directory. Relative names are fine for a tree
that is always run from its own directory.

**`require()` only where the name or the presence is not known at compile time.** Optional drivers,
plugins, and code that must degrade when a module was not built (chapter 2) are the legitimate uses.
Everything else gains from being an `import`, since an unresolvable `import` is a compile-time message
naming the module instead of a `Runtime error` in production.

**`include()` for running a file, not for sharing code.** It has no exports, no caching, no scope
visibility, and its path resolution is the least predictable of the three. A script that needs to hand
something to a caller should `return` it and be loaded with `require()`.

**Compile against modules that are only present on the target.** A program that imports `uci` cannot be
compiled on a host where `uci.so` is not in the search path — resolution happens at compile time. `ucc`
and `ucode -c` take `dynlink=name` (attached, as in `-cdynlink=uci`) to declare that imports of that name
refer to a shared extension to be loaded at run time, which lets the file be compiled anywhere and run
where the module exists (chapter 41).

**Keep the module body cheap and side-effect-light.** A module body runs before its first importer's
first statement, once per program — so work in it is program-initialisation work, and a `uloop` handler
or an open socket registered there is registered for every program that imports the module, including
those that only wanted one helper function from it.

## Summary

| | `import` statement | `import()` expression | `require()` | `include()` |
|---|---|---|---|---|
| Resolved | at compile time | at run time, search path | at run time, search path | at run time, relative to the file |
| Absolute path accepted | yes | no | no | yes |
| Returns | names bound locally / `* as ns` | namespace of exports | native: scope object; script: its `return` value, else `null` | `null` |
| Script compile mode | module (`export` yes, top-level `return` no) | module | script (top-level `return` yes, `export` no) | script |
| Executes | once, before the importer | once per name | once per name | once per call |
| Registers in `modules` | binding forms: native only | yes, native and script | yes, native and script | no |
| Failure | compile error, not catchable | catchable `Runtime error` | catchable `Runtime error` | catchable `Runtime error` |
| Circular | rejected at compile time | detected | — | — |
| Uses `modules` as a cache | no | yes | yes | — |
| Typical use | organising a program | late/computed script modules | optional native modules, legacy code | running another file |
