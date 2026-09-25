# Deployment models

Source files referenced in this chapter: `CMakeLists.txt`, `main.c`, `program.c`, `include/ucode/program.h`,
`openwrt/ucode/Makefile`, `debian/rules`, `include/ucode/vm.h`.

A ucode program reaches a device in five shapes: a source file that the interpreter reads when it is
wanted, an executable script started by its shebang line, a precompiled bytecode file carrying its own
shebang, a host process that holds a virtual machine inside itself, and a resident server that keeps one
machine warm across many requests. The shapes are not ranked; they differ in what has to be present at
run time, what a start-up costs, whether anything survives between two invocations, how an error reaches a
human, and who reaps the process when it is done.

The measurements in this chapter are from a debug build of the source tree, on one machine, at one moment;
they are there to show orders of magnitude, and a size-optimised build — which is what `BUILD_OPTIMIZE_SIZE`
turns on by default, and what both packaging routes turn off deliberately — measures differently.

## The standalone interpreter

The plain shape is a script and the interpreter named in the same command line:

```console
$ ./build/ucode -e 'print("hello\n")'
hello
$ ./build/ucode -p '6 * 7'
42
$ ./build/ucode script.uc one two
```

With `-e` the argument is the program; `-p` is the same with its result printed, on the value's string form
and without a trailing newline, which is why the transcript above shows the shell's prompt running on from
`42`; naming files makes them the program, with anything after them landing in `ARGV`, and with `-` standing
for the standard input. A
script run this way sees the file name it was given as `SCRIPT_NAME` and the trailing words as `ARGV`;
chapter 20 owns those two variables and the rules for populating them from a `ucode` invocation of your own.
Nothing about the deployment shows up in either of them, which is one reason the shape transfers so well:
the same file runs from a command line, from a cron entry and from another script.

The exit status is the part a caller acts on, and it has a small, fixed set of values. A program that
returns from its last statement exits `0`; `exit(n)` exits with `n` taken modulo 256; an uncaught runtime
exception or a `die()` exits `254`; a syntax error exits `255`; and a file that cannot be opened exits `1`
after a message on the standard error.

```ucode
print("status when this file ends: 0\n");
```
```text
status when this file ends: 0
```

```console
$ for probe in 'exit(3)' 'exit(259)' 'die("nope")' 'nosuchfunction()' 'let =' ; do
	./build/ucode -e "$probe" 2>/dev/null
	printf '%-22s %s\n' "$probe" "$?"
done
exit(3)                3
exit(259)              3
die("nope")            254
nosuchfunction()       254
let =                  255
```

`254` and `255` are the two values worth remembering, because they are how a supervision layer learns that a
script went wrong rather than finished, and because neither of them is the status a shell reports for a
signal — a script killed by `SIGKILL` reports through the shell's own notation instead. A file that cannot be
opened is a third case, reported by the driver rather than by the parser:

```console
$ ./build/ucode /tmp/nope.uc
Failed to open "/tmp/nope.uc": No such file or directory
$ echo $?
1
```

What must be installed for the shape to work is the interpreter and, beyond the built-in functions, the
extension modules the script imports. Module resolution is a search path, and the compiled-in default is
built from the install prefix — `<prefix>/<libdir>/ucode/*.so`, then `<prefix>/share/ucode/*.uc`, then
`./*.so` and `./*.uc` — and chapter 17 has the whole of `-L` and the path's precedence; what matters for
deployment is that the path is baked in at configure time, that a relative entry in it makes a script's
working directory part of its behaviour, and that a `.uc` file found on the path satisfies an import just
as a shared object does, which is how pure-ucode libraries are distributed without touching a build system.

## Executable scripts

A file with a shebang line and the executable bit set is started by the kernel, which reads the line, splits
it on spaces, applies at most one argument, and execs the named program with the script as the argument
after it. Both usual spellings work:

```text
#!/usr/bin/env ucode
#!/usr/local/bin/ucode
```

The first finds the interpreter wherever the invoking environment puts it, and is the form to use in a tree
whose install prefix is not settled; the second is exact and does not consult a path. Because the
interpreter derives a good deal of its behaviour from the name it was called under, a shebang script named
after one of the other two names inherits that mode: `utpl` switches the source to template mode, and `ucc`
makes a bare invocation write `./uc.out`.

```console
$ printf '#!/usr/bin/env utpl\nName: {{ name }}\n' > /tmp/greet.uc
$ chmod +x /tmp/greet.uc
$ PATH=./build:$PATH /tmp/greet.uc
Name:
```

The interpolation evaluates to nothing in hand, since nothing defined `name`, and an empty interpolation comes
out as nothing; `-D` is how a value is given to a template from the command line, which chapter 16 covers.

That convenience is also the shape's one real trap: a script that must run in template mode depends on the
name of the file it happens to be installed as. Naming it `greet.uc` and calling it through `utpl` is the
reliable spelling, and passing `-T` explicitly in a wrapper is the explicit one.

Strict mode cannot ride on a `#!/usr/bin/env ucode` line, because `env` receives the remainder of the line as
a single word:

```console
$ printf '#!/usr/bin/env ucode -S\nprint("never runs\n")\n' > /tmp/bad.uc
$ chmod +x /tmp/bad.uc && PATH=./build:$PATH /tmp/bad.uc
env: ‘ucode -S’: No such file or directory
env: use -[v]S to pass options in shebang lines
```

Naming the interpreter directly does take the one flag, which is the form to use when a tree wants its
scripts strict:

```text
#!/usr/local/bin/ucode -S
```

and the portable alternative is a one-line wrapper that execs `ucode -S` with the real script as its
argument. Strict mode is a parse-time setting rather than a runtime one, so it cannot be requested from
inside a file; chapter 5 has what it changes.

## Precompiled programs

`ucc` turns sources into a bytecode file, and the file is a program in its own right: it begins with a
shebang line naming the interpreter, it is exec-able, and running it needs no compiler in the process —
which is the shape to pick when the run time must not carry the compiler's code, or when parse time is
wanted once at build instead of once per start.

```console
$ printf 'print("precompiled\n");\n' > hello.uc
$ ./build/ucc -o hello.uc.bin hello.uc
$ ls -l hello.uc hello.uc.bin
-rw-rw-r-- 1 jow jow  23 Sep 24 13:33 hello.uc
-rwxrwxr-x 1 jow jow 221 Sep 24 13:33 hello.uc.bin
$ chmod +x hello.uc.bin && ./hello.uc.bin
precompiled
$ head -c 8 hello.uc.bin
#!/usr/b
```

The size difference is the honest one: twenty-three bytes of text become two hundred and twenty-one of
program, so a precompiled file is bigger than its source and smaller than what the same statement costs in
a process that has to parse it. The executable bit is set by `ucc` itself. The shebang at the front is what
makes direct execution work, and it names the interpreter as the build knew it; `-I` sets it, for a tree
whose interpreter lands somewhere else. Chapter 47 owns the format — the magic, the sections, the debug
information, `-s` for stripping it and `-g` for keeping source line mappings — and three things there are
deployment decisions rather than format details: a program built with debug information reports an error at
the source line it came from, since the line-to-opcode mapping rides in the file; a program built with `-s`
reports against the program's own coordinates instead, which is a poorer message and a smaller file; and a
deployed program whose sources are absent still names those sources in its messages, so shipping the
programs without the sources leaves a diagnosis that points at a file nobody has. A build that strips the
debug information and keeps the sources is worse off than one that keeps neither.

Loading is cheap and parsing is not free, which is the argument for the shape on a device that starts often.
Four hundred starts of each of three forms, on the debug build of this tree:

```text
ucode -e 1                   0.60 ms per start
ucode big.uc  (2000 stmts)   1.40 ms per start
./hello.uc.bin                0.97 ms per start
```

A start-up is sub-millisecond either way on this machine; what parsing costs grows with is the size of the
program, and a deployment that starts a large script once per event is the case where precompiling earns
its keep.

## As a library

The fourth shape has no `ucode` process at all: a host links `libucode`, holds a `uc_vm_t` in its own
memory, and compiles or loads programs through the API of part IV. What has to be installed is the shared
library — `libucode.so` with its soname, which is what an embedder links against, its `RUNPATH` set to
`@loader_path/../lib` so that it finds its own modules — and, when the host compiles at run time, the
headers, which the install rule places under `include/ucode/` and which is what the `libucode-dev` and
`ucode-dev` packages exist to carry.

Two costs decide the shape's economics, and both are small enough that the decision is usually about
state rather than speed. Starting a machine, loading the standard library into its scope and running a
program that loops five hundred times costs about a sixth of a millisecond, and re-using one machine across
many runs saves little of that — two thousand runs of the same compiled program on a debug build:

```text
fresh vm per run:  0.1609 ms
reused vm per run: 0.1527 ms
```

The saving of holding a machine is not in the milliseconds; it is that a machine that stays alive keeps its
scope, its loaded modules, its caches and its open resources, and can therefore answer the second request
without paying the whole cost of getting to know the system again. A host that creates one machine per
request and destroys it afterwards has a deployment that is simple and leak-resistant, and is paying the
start-up of a module load on every request; a host that shares one machine between threads has to
serialize it, since a machine is not re-entrant — chapter 42 and chapter 50 are about exactly that
trade and about the audit that tells an embedder which side of that trade it is on.

## Resident services

The fifth shape is a daemon that embeds the interpreter and runs for as long as the system does: uhttpd
serving requests through scripts (chapter 53), uwsd holding sockets and handlers in one process (chapter
54), rpcd answering bus calls from scripts under `/usr/share/rpcd/ucode/` (chapter 55), and netifd running
protocol handlers in scripts. The plain-ucode version of the same idea is a script that loads `uloop`,
subscribes to something on the bus, and never returns:

```text
uloop.run();
```

The consequences that matter for deployment are that a fault in a script is a fault in the service rather
than a failed command, that a long-lived process holds its memory and its file descriptors and therefore
has to be written to let them go — the discipline of chapter 42, with its checklist for a reused virtual
machine, is written for this shape — and that configuration and code arrive at different times, so a service
normally needs a way to be told that a script changed: re-reading a directory of handlers, or a bus call that
reloads them, or simply a restart. Between two runs of a standalone script nothing survives; inside a resident service a
great deal survives, and deciding which of the two you want is mostly deciding where your state is allowed
to live.

## Choosing

| Shape | What must be installed | Start-up | State between runs | Reporting an error | Who reaps it |
|---|---|---|---|---|---|
| Source and interpreter | `ucode`, plus the modules imported | Parse each time, sub-millisecond for a small file | None | Status 254 or 255, message with source line | The caller |
| Shebang script | The same, and the interpreter findable from the shebang | Same | None | Same | The caller |
| Precompiled program | `ucode`, and its sources for good messages | No parse | None | Depends on debug information | The caller |
| Linked library | `libucode`, plus headers when compiling at run time | About 0.16 ms per machine, less re-used | As much as the host keeps | Return status and the raised value | The host |
| Resident service | The same, plus whatever the host needs | Paid once | Everything, until it exits | Service-wide; a fault is a service fault | Supervision |

The repository shows the rule of thumb in its own deployments. A ruleset generator runs once per action and
is a template, started fresh, and is the first shape: firewall4's four template files and its helper module
of chapter 56 are the case, and its statelessness is a virtue. A board's configuration change is a script run
once and is the second shape. A management interface that answers many requests a second is the fifth, which
is why the LuCI back ends of chapter 57 are installed as scripts loaded by a server rather than as scripts
run per request. And anything that must not depend on a toolchain on the target, or that must not pay a
parse per invocation, is the third shape, at the price of having to be rebuilt whenever it changes.

Two further facts round out the picture. A device image chooses its module set package by package, so a
script's `import` is a package dependency and not a build-time fact — chapter 59 has how the packages split.
And a host that links the library must find it: the build sets an `RUNPATH` on the library, the OpenWrt
package installs the development headers for embedders, and there is no exported package manifest or
pkg-config file, which is why the examples in `examples/` link with a plain `-lucode` and a search path.

## Reading on

* Chapter 2 — obtaining and installing the interpreter, and what a package contains.
* Chapter 5 — strict mode, and why it is a parse-time setting.
* Chapter 16 — templates and the delimiters; chapter 20 covers `utpl`, which is template mode chosen by name.
* Chapter 17 — the module search path, `-L`, and importing a `.uc` library.
* Chapter 20 — `ARGV`, `SCRIPT_NAME` and the start-up environment.
* Chapter 42 and chapter 50 — the shared-machine trade and the audit that shows it.
* Chapter 47 — the precompiled file format, debug information and `-s`.
* Chapter 42 — the state a reused virtual machine keeps, and the checklist for a host that keeps one.
* Chapters 53 to 58 — the resident services this chapter points at.
