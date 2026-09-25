# Introduction

ucode is a small scripting language with ECMAScript syntax, written in C, that runs on Linux systems —
particularly on routers. It is an interpreter you can put in 30 KB, a library you can link into a
daemon, and a template engine, and it speaks JSON natively. It is not a browser's JavaScript, and it is
not an attempt to become one.

## What ucode is

A ucode program is a sequence of statements in a syntax a JavaScript reader can follow without a
translation layer: `let`, `const`, `function`, arrow functions, objects with identifier keys, template
literals, `for`/`while`/`switch`, truthiness and coercion rules that mostly match. Under that syntax is
a different, smaller thing: byte strings rather than character strings, no classes, no `throw`
statement, no coroutines, and no asynchronous anything. Errors are exceptions and are catchable,
but there is nothing to await, and a program cannot raise one itself except with `die()`. Values
are JSON-shaped — null, boolean, integer, double, string, array, object — plus three kinds that JSON has
no word for: regular expressions, functions, and resources (file handles, sockets, connections).

The language comes with a standard library in loadable modules rather than a monolithic runtime: file
system, I/O, math, time, JSON, regular expressions, struct packing, digests, zlib, sockets, serial
ports, a POSIX-regex engine, DNS resolution, netlink routing and wireless, the OpenWrt `ubus` message
bus and `uci` configuration API, an event loop, and a C FFI. Which modules exist is a build-time choice
(chapter 2); which you use is a `require()` away (chapter 17).

Three things characterise it in use:

- **It is synchronous.** There is one flow of control, and concurrency, when needed, comes from the
  event loop module (`uloop`, chapter 36) rather than from the language.
- **It is data-first.** `sprintf("%J", value)` renders any value as JSON and `json(text)` parses it back,
  so a script that talks to `ubus`, `rpcd`, `uhttpd` or a config file is not writing a serialiser.
- **It is a system tool.** Modules reach the operating system: routes, interfaces, wifi, DNS, serial
  consoles, processes, signals, and the raw netlink and ioctl level below them.

## Why it exists

The development of ucode was motivated by the need to rewrite OpenWrt's firewall framework around
nftables: `firewall4` needed to turn a declarative UCI configuration into nftables rules, which is a job
for a language with real data structures and templates, not for shell scripts parsing text. ucode began
as a template processor for exactly that and grew into the general system scripting language the modules
above describe. Its design goals, in the order the source states them, are easy integration with C
applications, efficient handling of JSON data and complex data structures, support for the `ubus` message
bus, and a broad set of built-in functions in the spirit of Perl 5 — plus a small executable size.

That history explains most of the shapes that look unusual coming from JavaScript. Templates are a
first-class mode of the interpreter itself — a separate Jinja-style template processing with its own
command (`utpl`) and its own markup, distinct from the backtick template literals of the language
itself (chapter 16). The builtins are Perl's vocabulary — `substr`, `index`, `rindex`, `splice`, `shift`,
`unshift`, `split`, `join`, `trim`, `hex`, `ord`, `chr` — as functions, because on a device with 8 MB of
flash, methods on values cost dictionary lookups the language can avoid by simply not having them.
Synchronous flow, byte strings, and a value model that maps one-to-one onto JSON are the same
trade: less machinery, predictable cost.

## How it differs from its neighbours

**From JavaScript.** Same surface syntax, deliberately smaller semantics. Values are not
objects: `"abc".length` and `arr.push(x)` are errors, not silent
`undefined`s (chapter 9, chapter 22). There are no classes, no `throw`
statement, no `async`/`await`/promises, no generators, no
destructuring, no default parameters, and no `typeof` operator —
`type(v)` is a function that returns a string.
`try`/`catch` does exist and catches real exception objects; there
is no `finally` clause (chapter 14). `==` on arrays and objects
compares identity, as in JavaScript, so a copy of a structure is not equal to its
original, and the integer type is 64-bit signed with `/` on two integers
truncating toward zero (chapter 6). Chapter 19 lists the differences in one place; they are worth
reading before writing anything longer than a line.

**From Lua.** ucode replaces Lua in the same niche that Lua occupied in OpenWrt, and the
differences run the other way: the syntax is C-like rather than Algol-like,
`keys()`/`values()` replace `pairs()`, `length()`
replaces `#`, `+` concatenates strings, `!=` is
inequality, and metamethods live in a value's *prototype* rather than in a side table
passed to `setmetatable` (chapter 12). There are no coroutines. `printf` is
available under its C name rather than as `string.format`.

**From shell.** Everything that makes shell painful for configuration logic — text as the only data type,
word splitting, quoting, subshells as function calls — is absent. `system()` runs a command and returns
its *exit status*, not its output; to capture output you `fs.popen()` and read from the handle. The
argument-array forms of `system()` and `fs.popen()` bypass `/bin/sh` entirely, which is what you want
whenever any part of the command comes from outside the script. In return you inherit a language where a
typo in a name is a runtime error rather than a silently empty string, and where a missing quoting
decision fails loudly.

## The implementation

One repository builds four things:

```
libucode.so        the interpreter: lexer, compiler, VM, value layer, core library
ucode              the command line interpreter
udbg               the debugger client
lib/ucode/*.so     the optional modules (fs, socket, ubus, ...)
```

The core is about 25,000 lines of C — `lib.c` (the builtin functions) 6,300, `compiler.c` 4,300, `vm.c`
3,800, `types.c` 3,100, `lexer.c` 1,400, the rest split between source handling, bytecode images and the
command line. The modules add roughly 44,000 more, the largest being the netlink, socket, struct and
event-loop bindings. A size-optimised build of `libucode.so` is around 170 KB of text and the `ucode`
binary 16 KB — the interpreter is a shared library precisely so that several host programs can carry one
copy of it.

The only hard external dependency is **json-c**, used for parsing and serialising JSON.
Everything else is optional and is probed for a library at configure time:
`zlib`, `libmd` (digests), `libffi`, `libubox`,
`libubus` + `libblobmsg-json`, `libuci`, `libnl-tiny`. Regular
expressions are compiled by the host C library through `regcomp()`, so their exact
feature set is the host's POSIX ERE, not ucode's (chapter 13).

Execution runs lex → single-pass compile → bytecode → VM, with the bytecode image optionally written to a
file by the compiler (`ucc`, chapter 3) so a device can load programs without compiling them. Values are
reference-counted, with a periodic mark-and-sweep pass over unreclaimed objects to catch cycles; the pass
runs on an allocation interval and can be triggered from a script with `gc()`. There are no threads in
the language; concurrency is the event loop's business, and the C API's.

Embedding is a central design goal rather than an afterthought: `rpcd` and
`uhttpd` both embed ucode, and the `examples/` directory of the source
tree holds small C programs that execute a file, execute a string, add a native
function, and install an exception handler. Part IV of this book describes that API.

## Where things come from

ucode is written by Jo-Philipp Wich and released under the ISC license, a two-clause permissive licence;
the whole tree, including the modules, carries it. Development happens in the `ucode-lang/ucode` repository,
with releases tagged by date (`v0.0.20250529` and so on) and packaged into Debian (`ucode`,
`ucode-modules`, `libucode`, `libucode-dev`) and into OpenWrt (`ucode`, `libucode`, and one
`ucode-mod-*` package per module). The generated reference documentation lives at
[ucode.mein.io](https://ucode.mein.io/), derived from the same source comments this book cites.

The notable users define what the language is for: **firewall4**, the OpenWrt firewall
and the origin of the language; **LuCI**, the OpenWrt web interface, whose
`luci-lib-ucode` bindings and templates run on ucode; **rpcd** and **uhttpd**, which
embed the interpreter; and the `hostapd`/`wpa_supplicant` ubus glue and
`wifi-scripts` that implement modern OpenWrt wireless configuration. Part V of this
book examines what each of them does with it.

## A taste

The following script reads a UCI configuration and prints the interfaces that are up,
which is the shape of most real ucode programs:

```ucode
let rv = { ok: true, ifaces: [
	{ name: "lo", up: true, mtu: 65536 },
	{ name: "lan", up: true, mtu: 1500 },
	{ name: "wan", up: false, mtu: 1500 }
] };

let up = filter(rv.ifaces, (i) => i.up);

printf("%d up: %s\n", length(up), join(", ", map(up, (i) => `${i.name}/${i.mtu}`)));
printf("%J\n", map(up, (i) => i.name));
```
```text
2 up: lo/65536, lan/1500
[ "lo", "lan" ]
```

No imports were needed: arrays, objects, `filter`, `map`,
`join`, `sprintf`, and template literals are all part of the core
(chapter 20). Reading that structure from a real configuration file, from a
`ubus` call, or from a JSON string takes three different one-liners, and each
of them has its own chapter.

## Conventions used in this book

Code examples appear in `ucode` blocks, showing the script as a ucode program, with the
interpreter's output for the same example in the `text` block that follows it. Where an
example is meant to be run at a shell prompt, a `console` block shows a shell session, with
`$` denoting the prompt. Where a behaviour is version-specific — a POSIX regex feature, a
libc `printf` quirk — the chapter says so explicitly rather than relying on the examples.

## Summary

| Question | Answer |
|---|---|
| What syntax? | ECMAScript-like, with a smaller semantics than JavaScript |
| What is a string? | bytes, not characters; UTF-8 by convention |
| What is data? | the seven JSON types plus regexp, function, resource |
| Concurrency? | synchronous; `uloop` event loop when needed |
| Standard library? | core builtins (Perl-flavoured) plus loadable modules |
| Dependencies? | json-c; everything else optional |
| Regexp engine? | the host libc's POSIX ERE |
| Who uses it? | firewall4, LuCI, rpcd, uhttpd, OpenWrt wireless scripts |
| Licence? | ISC |
