# Processes and signals

Running another program, and reacting to being told to stop, are the two things a script on
a router does constantly. ucode offers `system()` for one-line command execution,
`fs.popen()` for feeding or capturing a child's I/O, `signal()` for installing handlers,
and the `uloop` module's process watcher for full child lifecycle management.

The references are generated from the module sources and published at ucode-lang.org: *[the core functions](https://ucode-lang.org/module-core.html)* for `system()` and `signal()`, *[the filesystem module](https://ucode-lang.org/module-fs.html)* for `popen()`, and *[the uloop module](https://ucode-lang.org/module-uloop.html)* for the process watcher.

## Running a command

`system()` passes its argument to `/bin/sh` and returns the command's exit status.

```ucode
printf("true=%d false=%d code=%d\n", system("true"), system("false"), system("exit 3"));
```
```text
true=0 false=1 code=3
```

The value is the exit code itself, not the raw status word a C `wait()` would produce, so
`0` means success and any other number is whatever the command exited with. A command that
cannot be run at all — a shell built into no shell, a syntax error in the command line — is
reported the same way the shell reports it, usually `127`, so the return value distinguishes
"the command said no" from "the command does not exist" only by convention.

The argument is a shell command line, which brings the whole shell with it: pipes,
redirection, globbing, variables, and the shell's search of `PATH`.

```ucode
printf("rc=%d\n", system("grep -c . /etc/passwd > /dev/null"));
```
```text
rc=0
```

The child inherits the script's standard input, output and error. `system()` captures
nothing; output goes where the script's output goes. That is what makes it right for
commands whose effect is what matters and wrong for collecting results — for those, use
`fs.popen()`.

## The array form

`system()` and `fs.popen()` also accept an **array** instead of a string. An array is an
argument vector: the first element names the program, the rest are its arguments, and the
program is executed directly, without `sh` being involved at all.

```ucode
printf("rc=%d\n", system(["/bin/echo", "hello; there"]));
```
```text
hello; there
rc=0
```

The semicolon reached `echo` as text because there was no shell to read it. That is the
reason to prefer the array form: **a string argument is shell code**, so a script that builds
a command line out of a device name, a filename, a value from UCI or a payload received over
ubus is handing that data to the shell for evaluation. With an array, no element is ever
reinterpreted — each one arrives as exactly one `argv` entry, whatever it contains.

The array form is also how `process.spawn()` already works, so a script that uses the module
does not have to think about this; the two built-ins are where the choice appears.

The trade-off is the shell's own features. Because no shell runs, an array command has no
redirection, no globbing, no `~` expansion, no `;` sequencing and no pipelines; `>` is an
argument, not a redirection. The program name is still resolved through `PATH`, as a shell
would resolve it:

```ucode
let missing = system(["/nonexistent-xyz-prog"]);
let found = system(["false"]);

printf("not found: rc=%d\nfound via PATH: rc=%d\n", missing, found);
```
```text
not found: rc=255
found via PATH: rc=1
```

The calls come before the printing for a reason. Output sits in a buffer that a forked child
inherits, and a child that cannot exec its program exits normally — flushing the copy of the
buffer it inherited, which duplicates whatever the parent had printed but not yet flushed. With
nothing pending at the time of the call there is nothing to duplicate. `fork()` below describes
the same hazard from the other side.

A program that cannot be executed is reported as status `255`, since there is no shell around
to answer `127`. An empty array is a type error, `Passed command array is empty`, rather than
a silently successful no-op.

Reading a command's output works the same way in either form; the array form only changes how
the program is started:

```ucode
import * as fs from "fs";

let p = fs.popen(["/bin/echo", "one; two"], "r");

print(p.read("line"));
p.close();
```
```text
one; two
```

Use the array form whenever any part of the invocation comes from outside the script. Use the
string form when the command genuinely needs a shell — a pipeline, a redirection, a glob — and
every interpolated value is under the script's control. In that case quote what you interpolate
by hand, since the language has no quoting function:

```ucode
let name = "wlan0";
let quoted = "'" + replace(name, "'", "'\\''") + "'";

printf("quoted=[%s] rc=%d\n", quoted, system("echo " + quoted + " > /dev/null"));
```
```text
quoted=['wlan0'] rc=0
```

Wrapping in single quotes and escaping any embedded single quote is the quoting rule, and
`printf` has no `%q` conversion: it is not one of ucode's conversions, so the format string is
emitted verbatim and no argument is consumed (chapter 21 describes what happens to unknown
conversions). Quoting by hand is workable but easy to get wrong in code that grew into a
command line over several edits; the array form does not have that failure mode.

## Reading a command's output

`fs.popen()` starts a command and returns a file handle connected to it, using the same
modes as `fs.open()`: `"r"` reads the command's standard output, `"w"` writes to its
standard input.

```ucode
import * as fs from "fs";

let p = fs.popen("printf abc; printf def", "r");
let first = p.read(64);
let second = p.read(64);

printf("[%s] [%s] rc=%d\n", first, second, p.close());
```
```text
[abcdef] [] rc=0
```

The handle is an ordinary I/O handle, which means the read rules of that module apply: a
length must be given, `""` is the end-of-file marker, and `null` indicates an error rather
than exhaustion. `read()` with no length returns `null`, not the command's output — the most
common mistake with `popen`, because a pipeline that "returned nothing" is usually a missing
length rather than a command that produced nothing.

The exit status of the child comes from `close()`. It is not available any other way, so a
script that cares whether the command succeeded has to close the handle and look at the
return value:

```ucode
import * as fs from "fs";

function run_capture(cmd) {
	let p = fs.popen(cmd, "r");
	let out = "";
	let chunk;

	while (chunk = p.read(4096)) {
		out += chunk;
	}

	return { code: p.close(), out: trim(out) };
}

let r = run_capture("echo hello; echo world >&2");

printf("code=%d out=[%s]\n", r.code, r.out);
```
```text
code=0 out=[hello]
```

The `world` went to the script's own standard error, because `popen` with `"r"` connects only
stdout. The loop reads until `""`; since the `while` condition stops on any falsy value, an
error reading the pipe (which would give `null`) exits the loop too, with whatever was
collected so far.

Writing to a child is symmetrical: the handle accepts writes to the command's standard
input, and the command's output is not captured.

```ucode
import * as fs from "fs";

let p = fs.popen("wc -c", "w");
p.write("12345");
p.close();
```
```text
5
```

`wc -c` counted five bytes and printed the result to the inherited standard output, which is
why the number appears in this example's output. To read that result back, the command has
to be started with `"r"` and fed some other way.

## Signals

`signal()` queries or installs a handler for one signal. Signal names are accepted with or
without the `SIG` prefix and in any case, and signal numbers work too.

```ucode
printf("term=%s int=%s hup=%s\n", signal("TERM", "ignore"), signal("INT", "default"),
       signal("sigusr1", "ignore"));
```
```text
term=ignore int=default hup=ignore
```

The return value is the handler now in force for that signal. Called with one argument,
`signal()` reports the current handler without changing it:

```ucode
printf("before=%s ", signal("TERM"));
signal("TERM", "ignore");
printf("after=%s\n", signal("TERM"));
```
```text
before=default after=ignore
```

An unrecognised name returns `null` and installs nothing; there is no exception to catch.

```ucode
printf("bogus=%s\n", signal("NOTASIGNAL", "ignore"));
```
```text
bogus=(null)
```

A ucode function can be installed as a handler. Handlers are invoked by the interpreter
itself, not by an event loop, so a plain script with no `uloop` still receives them. The
handler runs at the next safe point after the signal arrives, not in the middle of the
statement that was executing:

```ucode
signal("USR1", function (sig) {
	printf("caught %J\n", sig);
});

system("(sleep 0.05; kill -USR1 $PPID) &");
system("sleep 0.2");
```
```text
caught 10
```

The argument is the **signal number**, not the name — `10` for `SIGUSR1` on this
platform. A handler installed through `uloop.signal()` receives no argument at all (`null`),
which is one reason to install one handler per signal rather than a shared dispatcher.

The handler is a callback, and its own errors are reported the way errors are anywhere in
the script — an exception raised inside a handler that is not caught terminates the script.
What a handler does is therefore best kept to setting a flag or calling `uloop.end()`, and
the actual work left to the main flow:

```ucode
let stopping = false;

signal("TERM", function () {
	stopping = true;
});

printf("stopping=%s\n", stopping);
```
```text
stopping=false
```

That snippet prints `false` because nothing raised `SIGTERM`; it is the shape of a daemon's
main loop condition — `while (!stopping) { ... }` — where the handler's only job is to make
the next iteration test fail.

Signals that arrive while the interpreter is between safe points are coalesced by the
operating system: two `SIGUSR1` deliveries in quick succession may run the handler once.
For an event-driven program the `uloop` module registers signals through a signal file
descriptor instead, which integrates with the loop and does not run arbitrary code in an
asynchronous context:

```ucode
import * as uloop from "uloop";

uloop.signal("USR1", function (sig) {
	printf("got %J\n", sig);
	uloop.end();
});

system("(sleep 0.05; kill -USR1 $PPID) &");
uloop.run();
```
```text
got null
```

The loop's own termination function is `uloop.end()`; there is no `uloop.stop()`. Inside a
signal callback, `uloop.end()` is the safe way to finish, since it only sets a flag the loop
checks.

## Choosing between them

The four mechanisms differ in what they do with the child's I/O and its exit status, and
that is usually the whole decision.

| Mechanism | Output goes to | Exit status | Use for |
| --- | --- | --- | --- |
| `system(cmd)` | inherited | return value | commands whose effect is the point |
| `fs.popen(cmd, "r")` | captured via handle | `close()` | collecting a command's stdout |
| `fs.popen(cmd, "w")` | inherited | `close()` | feeding a command's stdin |
| `uloop.process(...)` | callbacks | callback | daemons, long-lived children |

A script that shells out in a loop, with `system()` or `popen`, starts a shell each time and
pays for the fork, the exec and the shell's own startup. On a slow device that cost is
visible after a few hundred calls; where the loop is tight, the alternative is usually to
read the file or sysfs entry the command was going to read, or to keep the child open across
iterations with `popen`. `uloop.process` is covered with the rest of the event loop in the
`uloop` chapter, including how to reap children without blocking the loop.
