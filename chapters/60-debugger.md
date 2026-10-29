# The debugger

Source files referenced in this chapter: `lib/debug.c`, `lib/debug_remote.c`,
`lib/debug_proto.c`, `lib/debug_proto.h`, `udbg.c`, `debug_highlight.c`,
`debug_lineedit.c`, `main.c`, `docs/debugger.md`.

The `debug` module's own functions are documented in the generated reference at ucode-lang.org: *[the debug module](https://ucode-lang.org/module-debug.html)*.

The debugger is a source-level one: breakpoints by file, line and instruction offset, stepping, a stack
with source context, expression evaluation in the suspended frame, and a disassembly of what is running. It
is split into two programs. The debug core lives in the interpreter, in the `debug` module built from
`lib/debug.c`, `lib/debug_remote.c` and `lib/debug_proto.c`; it decides when execution stops and answers
questions about the suspended state. The client is the `udbg` binary built from `udbg.c`,
`debug_highlight.c` and `debug_lineedit.c`; it reads your keystrokes, renders source with colour and
formatting, and keeps the command history. Between them is a line-oriented text protocol: one uppercase
verb, an optional space and a JSON object, terminated by a newline.

The split is the reason the debugger has the shape it does. The core emits no escape sequences and formats
no columns; it exchanges structured data only. Everything presentational is in the client, which means a
different client — an editor plugin, an IDE adapter, a test harness — drives the same core over the same
lines, without reimplementing breakpoint resolution or frame walking. `udbg` is one client, not the only one
the design contemplates.

Sessions are entered three ways, and once entered they are identical: a connected descriptor is handed to
the same command loop, which announces the stop, then reads and dispatches commands until it is told to
resume or to quit. What differs is only how the descriptor arrives.

## Starting a session

The ordinary way is `-x`, which debugs the program locally:

```console
$ build/ucode -L build -x greet /tmp/dbg1.uc
```

`greet` here is an optional breakpoint location, given attached to the flag; it is resolved with the same
rules as the `break` command accepts, and when it is given the program stops there rather than at its first
instruction. Without a location, `-x` stops at the first instruction of the program. The other spelling,
`-X`, arms the debugging infrastructure but does not open a session by itself: it installs the `SIGUSR1`
handler and waits for someone to ask for a session, and with an attached location it installs a breakpoint
at that location, so that hitting it stops the program and waits for a client to connect. Both flags accept
their location argument attached, as in `-xgreet` and `-Xworker`; a separated word is parsed as the file
name argument.

Under the hood `-x` does not run a client in-process. It creates a socket pair, forks, and executes `udbg
--fd 3` in the child with one end of the pair installed on descriptor 3, so that the child owns the real
terminal — its own standard input and output remain the terminal that invoked `ucode`, and descriptor 3 is
used for nothing but the protocol. The parent keeps the other end and runs the program. This is why a
`-x` session responds to window resizing, history and line editing exactly as `udbg` run on its own does,
and why the debug core never has to know which of the three transports it is talking over.

`udbg` itself can be run directly, in three forms. With a process id it sends `SIGUSR1` to that process and
connects to the attach socket derived from the id, which is the way an already-running program is taken
over. With a path it connects to that Unix socket, which is the peer of a program that called
`debug.listen(path)`. With `--fd N` it uses descriptor N as an established connection, which is the form the
`-x` flag's child process uses.

## The first stop

A session opens with a report of where execution is, followed by a window of source. This is a session on
the program of the same name, started without a location:

```console
$ printf 'print who\nc\n' > cmds
$ build/ucode -L build -xgreet /tmp/dbg1.uc < cmds
Connected to ucode debugger

Paused (breakpoint) in greet(), /tmp/dbg1.uc:2:2
  breakpoint #1
[/tmp/dbg1.uc] main » greet
   1 function greet(who) {
   2     let msg = "hello " + who;
   3     return msg;
   4 }
dbg > "world"
dbg > hello world
*** program finished ***

Connection closed
```

The quoted file `dbg1.uc` is the seven-line program that the earlier sections use; its rendering of tabs is
explained below. The report line names the stop reason, the function and the position; the indented
`breakpoint #1` line names the breakpoint responsible, and it is present only when one is. The bracketed
line is the frame path, `main » greet` reading as `greet` called from `main`. The source lines carry line
numbers, and a stop within a function of another file shows that file. Colour surrounds all of it: the
current statement's span is shaded, the exact instruction position is underlined, and a tab is drawn as
`<->` in place of the character, expanded to four columns. The transcript above has the escape sequences
removed, which is what makes the tabs visible as `<->` and the shading absent.

Commands are read on the session connection; `c` above is `continue`. Each command's output follows the
`dbg >` prompt, and a session ends when the program ends or on `quit`. Feeding commands from a file, as the
transcript does, works unchanged: nothing in the client requires a terminal, which is what makes scripted
sessions of this kind possible at all. Chapter 61's debugger test suite drives itself the same way.

## Where to stop

A location is given as one of:

| Form | Meaning |
|---|---|
| `path` | the first instruction of the named file |
| `path:line` | the statement at that line of that file |
| `path:line:offset` | the statement at that byte offset within the line |
| `line` or `line:offset` | as above, in the file of the frame that is currently stopped |
| `name`, `object.method` | the first instruction of the named function |
| `(expression)` | an expression evaluated in the stopped frame, which must yield a function |

The path form and the expression form are told apart on the first character: anything containing a slash or
a colon, or beginning with a digit, is a location; anything else is looked up as a name first and evaluated
as an expression if no function of that name exists. A parenthesised expression is therefore the way to name
something the shape rules would read as a path, and it is also the way to address a value rather than a
name, as in `(handlers.dispatch)`. An expression needs a stopped frame to be evaluated in; with no session
open, only names resolve. That is why the `-x` and `-X` location arguments, which are resolved before the
program starts, are limited to names and paths.

A location resolves to an instruction offset, and the resolution is the reason the debugger stops where it
does rather than where you pointed. The statement boundaries the compiler recorded in the chunk — chapter
51's span records — are walked to find the statement containing the requested source position, and the
breakpoint goes on the statement's first instruction. A breakpoint put on the line of a `for` header stops at
the condition test of the loop rather than at its body, because that is the statement that line's position
falls in; a breakpoint on a line that only continues an expression from the previous line resolves to the
enclosing statement. Listing the breakpoints shows the resolved position, so when a stop lands somewhere
adjacent to what was asked for, the listing says where the breakpoint went:

```console
dbg > break 3
Breakpoint #4 added
dbg > list
#1    /tmp/dbg1.uc:3:14 - main()
(step) /tmp/dbg1.uc:1:1 - main()
(uncaught) <next instruction>
```

The listing carries your breakpoints with a number and the debugger's own with a name in parens, the name
being the kind of the entry — `once`, `step`, `catch` and `uncaught` — and only a user entry carries the
number at all. `step` is the internal breakpoint used by the single-step commands, and `uncaught` is the one
that catches an exception that no handler takes; both of them are the mechanism of the two automatic stop
reasons, and neither can be deleted by number. An entry with no function behind it prints as `<next
instruction>` rather than as a position, which is what an `uncaught` stop on the way out looks like. The
number in the acknowledgement of an added breakpoint counts the internal entries as well, while `list` and
`delete` number user breakpoints among themselves from one, so `delete 1` refers to the entry listed as `#1`,
which is the one just added.

A breakpoint that would have to sit inside a function nested in another one resolves to the innermost
statement of the enclosing chunk whose recorded span covers the position, which for a line inside a function
body is the declaration of that function. The reliable form inside a function is therefore the function name:

```console
dbg > break greet
Breakpoint #4 added
dbg > c
Paused (breakpoint) in greet(), /tmp/dbg1.uc:2:2
  breakpoint #1
[/tmp/dbg1.uc] main » greet
   1 function greet(who) {
   2     let msg = "hello " + who;
   3     return msg;
   4 }
dbg >
```

`delete` removes the breakpoint the session stopped on when given no argument, and the numbered one when
given one. A deleted breakpoint is out of the VM's list at once, and the command reports `OK`.

## Moving

Four commands move execution. `step` — `s` — advances a single instruction, so it goes into a call; `next` —
`n` — runs to the next statement of the current frame at the same nesting or shallower, so it walks over a
call; `return` runs until the current frame returns; `continue` — `c` — runs until the program ends or some
breakpoint is taken. `step` and `next` are the same routine with one flag switched, and all four leave the
session open: the next thing printed is the next report, which is a `Paused` line for a step or breakpoint
stop, and for an exception the `uncaught` report shown below. Three of them have the short alias shown, and
`return` is the one movement command with none. A command that has nothing to move to answers `ERROR` and
stays paused, so a `step` at the last instruction of the outermost frame reports the failure and returns the
prompt rather than resuming the program unattended.

The other two commands end the program. `throw` raises an exception at the current position, taking an
optional type and a message as its payload: `throw "boom"` raises an uncaught user exception, which is the
usual way to check what a handler will see. `quit` — `q` — terminates the program as `exit()` does, and the
protocol verb has no confirmation of its own; what asks first is the client, which on a terminal prints
`Terminate program? (y/n) > ` and needs a `y` before it sends the verb, unless the command is given as
`quit -f`. A piped session has no terminal to prompt on, which is why the scripted transcripts of this chapter
simply end on `c` rather than on `quit`.

A step into a call that has no source is reported as a native frame; a step that leaves a frame whose file
differs from the file you were in is reported with the frame path, which is how a step into library code is
made legible.

## Asking about the frame

```console
dbg > backtrace
#2  [/tmp/dbg1.uc] greet()
     1 function greet(who) {
     2     let msg = "hello " + who;
     3     return msg;
#1  [/tmp/dbg1.uc] main()
     5
     6 let name = "world";
     7 print(greet(name), "\n");
     8
dbg > print who
"world"
dbg > eval who = "there"
OK
dbg > print who
"there"
dbg > c
hello there
```

`backtrace` — `bt` — lists frames innermost first, each with its file and function and a few lines of source
around its position, with the numbers aligned so a frame that is deeper is visibly indented past its own
number. `print` evaluates an expression in the stopped frame and shows the rendered value; this is the same
rendering `print()` and `printf()` produce, sent as a pre-rendered string, which is what lets a closure, a
resource or a regular expression appear in the reply at all. Names resolve in the stopped frame, so a
`print` of a name that the current position has not brought into scope answers `null` rather than failing:
above, `who` answers the argument's value because the stop is inside `greet`.

`eval` assigns as well as reads: it accepts an assignment expression, applies it to the stopped frame's
storage and answers `OK`. The second `print` and the eventual program output both show the new value, which
is the point: a debugger session can take a running program somewhere its input cannot reach. Assigning a
local changes the slot from that point onward only if the name is still live, and that assigning
to a global from a stopped frame is indistinguishable from the program having done it.

`variables` lists what the frame holds. It answers one line per entry with its name on the left and its
value on the right, where a slot that the current position has no value in reports `<out of range>` rather
than a value:

```console
dbg > variables
(callee)         : <out of range>
greet            : <out of range>
```

Two further commands cover source. `sources` — `src` — lists the source buffers the program carries,
numbered; `source` fetches and prints the raw text the core holds for a given file path, without
highlighting, which is how a mismatch between the running program's text and the file on disk is spotted — a
precompiled program keeps its source names and line tables without keeping the text, so the text shown is
whatever the path now holds. `lines` — `ln` — prints the region around a location given as a file and line,
as an offset, as `+n` or `-n` relative to the current position, or as an expression naming a function, with
optional counts of surrounding lines.

## Disassembling from the debugger

`disassemble` prints the instructions of a function, of a statement containing an offset, or of an
expression, in a layout that pairs each instruction with its raw bytes:

```console
dbg > disassemble
Function: greet
000000: 01 00 00 00 00     LOAD {0x0 : "hello "}
000005: 0a 00 00 00 01     LLOC {0x1 : local who}
000010: 2d                  ADD
```

The location forms are a name, `name+n` for the first *n* bytes of a function, `#offset` for the statement
containing an instruction, `#from-to` for an instruction range, and a parenthesised expression. A listing
that ends mid-instruction is a range request, not a truncated one. The names after each operand — `local
who`, the printed constant — come from the debug information of the chunk, so they are absent for a program
compiled without it, and the bytes themselves read with chapter 51's rules: an operand of one, two or four
bytes, most significant first. A `STCALL` instruction additionally carries the name of the standard
library function it invokes in the `stdlib_name` field of the response, which the client renders as
`STCALL {0x1b0003 : splice, 3 args}`.

The value of this command is a question of the form "is the machine executing what I think this line means".
The `ADD` above with no operand of its own, the constant folded into a `LOAD`, and the single `LLOC` are
what `let msg = "hello " + who;` compiles to, and reading them against the source has no substitute when a
computation is not the one written.

## Inspecting from script

The debug core is a module, so a program can be inspected by itself. The names below are the module's, and
they answer about the frame that calls them, which makes a debug module call the thing to put inside a
suspected function rather than something to run against one.

```ucode
import * as debug from "debug";

function inner(x) {
	let label = "frame-local";
	let pos = debug.sourcepos();
	let info = debug.getinfo(label);

	printf("line %d, byte %d\n", pos.line, pos.byte);
	printf("%s %s, refcount %d, length %d\n",
	       info.type, info.value, info.refcount, info.length);

	for (let frame in debug.traceback()) {
		printf("frame %s at line %d\n", frame.callee, frame.line);
	}

	return x;
}

inner("value");
```

```text
line 5, byte 28
string frame-local, refcount 3, length 11
frame function inner(x) { ... } at line 13
```

The three calls are the three kinds of question a program asks about itself.

- `sourcepos()` answers the position of the calling instruction as an object of file, line and byte, or
  `null` when the position has no source behind it.
- `getinfo(value)` answers a description of a value: type and value as the printer renders them, plus the
  reference count, an address, and the type's own measures — a length for a string, entries for a container.
  The reference count is a diagnostic of the counting rules of chapter 18 and nothing else, and the address
  is not a handle; both differ between runs of the same program, so the transcript above prints the fields
  that do not.
- `traceback(level)` answers an array of frames, innermost first, each with the callee, its `this`, whether
  it is a method call, whether it was compiled in strict mode, and its file, line and byte, plus the
  highlighted `context` text that an exception report prints. It is the same walk that builds the report of
  chapter 14, offered as data.

`getlocal(level, variable)` reads and `setlocal(level, variable, value)` writes a local of the frame chosen
by level, level one being the caller of the call. The variable is given by name or by slot index, and the
answer is an object giving the index, the name, the value and the extent of source over which the name is
live; the extent comes from the same records the debugger matches names with:

```ucode
import * as debug from "debug";

function inner(x) {
	let label = "frame-local";

	printf("by name: %J\n", debug.getlocal(1, "label"));
	printf("by index: %J\n", debug.getlocal(1, 1));
}

inner("value");
```

```text
by name: { "index": 2, "name": "label", "value": "frame-local", "linefrom": 3, "bytefrom": 10, "lineto": 9, "byteto": 11 }
by index: { "index": 1, "name": "x", "value": "value", "linefrom": 3, "bytefrom": 10, "lineto": 9, "byteto": 11 }
```

Both forms answer the same shape of thing, addressed two ways: by the name, which resolves to the entry of
that name, and by the index, which resolves to whatever occupies that slot at this point. `getupval(target,
variable)` and `setupval(target, variable, value)` do the same for a captured name, with the closure given
as a value rather than a level; they are how the closure state of chapter 51 is read and changed from
outside the closure:

```ucode
import * as debug from "debug";

function counter() {
	let n = 5;

	let inner = function () {
		return n;
	};

	printf("captured: %J\n", debug.getupval(inner, 0));
	debug.setupval(inner, 0, 42);
	printf("now returns: %d\n", inner());
}

counter();
```

```text
captured: { "index": 0, "name": "n", "closed": false, "value": 5 }
now returns: 42
```

The `closed` field says whether the upvalue still aliases a live slot of an enclosing frame, which here it
does because `counter` has not returned; the write shows through the closure because the slot the upvalue
aliases is the one `inner` reads.

Three calls reach a session. `debugger()` opens a local session now, exactly as `-x` does — it spawns the
client, takes over `SIGINT` and installs the system breakpoints — or, with a function as its argument, puts
its stop at that function's first instruction so that the session opens when the function is first entered.
`listen()` with no argument arms `SIGUSR1` and returns; with a truish argument it arms it and then waits on
the spot for a client, under the same thirty-second bound the signal path uses; with a string it binds that path as a
socket and blocks on the accept there, for as long as it takes, unlinking the path once a client has arrived
— which is the form to use when a service should offer a debugger on a known path. `attach()` is the
module's own form of `-X`: it arms attach mode and installs the `SIGUSR1` handler that stops the program and
brings up the session on the pid-derived socket, and a function argument puts the same stop on that
function's first instruction that `debugger()` would. `breakpoint(spec)` installs a breakpoint from script
with the location grammar of the command, taking the entry function as an optional second argument for the
case where no frame is stopped yet, and answering the identifier or `false`. `break()` is not that: it takes
no argument, and it stops the program where it is called, opening a session on the spot, which makes it the
statement form of a breakpoint that is already placed. `notifyExit(status, code, exception)` is for a host
that runs the interpreter and wants to hear about the program's end over the session, and it is what
produces an exit event to a client that is attached when the program finishes.

The last call is `memdump(file)`, which writes a heap picture to a file: every slot of every frame, every
argument and receiver, each named value with what its reference count then is. A file handle, a pipe handle
or a socket may be given in place of a name. The same report is written on a signal, and the arrangement is
worth knowing because it is how a wedged script is read out without having armed a session beforehand: the
signal is `SIGUSR2` and the file is `ucode-memdump-<pid>.txt` in `/tmp`, and the three knobs are the
environment variables `UCODE_DEBUG_MEMDUMP_SIGNAL`, `UCODE_DEBUG_MEMDUMP_PATH` and
`UCODE_DEBUG_MEMDUMP_ENABLED`, the last of which disables the handler entirely on any value other than `1`,
`yes` or `true`. Installing that handler installs an event-loop watcher for the signal, which is why loading
the debug module makes the loop of chapter 36 handle signals — an effect to know about, since a program that
installs its own disposition for `SIGUSR2` will have the debug module's installation replaced by it.

## Being taken over from outside

The path that needs no foresight is `SIGUSR1`. A program started with `-X`, or one that called `listen()`,
installs a handler; sending the signal stops it at the next instruction, opens the attach socket at
`/tmp/ucode-debug-`*pid*`.sock` and waits for a client for up to thirty seconds, then runs a session on the
connection. `udbg` given a process id performs both halves, signalling and connecting:

```console
$ build/ucode -L build -X /tmp/dbg7.uc &
[1] 388196
$ printf 'print i\nc\n' > cmds
$ build/udbg 388196 < cmds
Debugger socket already present, connecting...
Connected to ucode debugger

Paused (step) in main(), /tmp/dbg7.uc:1:1
[/tmp/dbg7.uc] main
   1 let i = 0;
   2
   3 while (i < 40) {
dbg > 0
dbg > *** program exited (code -256) ***

Connection closed
```

The status of `-256` is the process having been killed by the signal that ends a session on a client that
hangs up; the point of the transcript is the sequence, and it is the same sequence a developer uses against a
daemon that cannot be restarted. The thirty seconds bound matters on a device: a `SIGUSR1` whose client
never arrives resumes the program when it expires. `listen(path)` with a path is the alternative when the
pid-derived name is inconvenient, and it is also the form for a process whose process id is not reachable
from where the client runs, since the path may be any socket path the two agree on.

While a session is open the program is suspended, not running with a debugger beside it; the exception
handler the debug core installs forwards to whatever handler was installed before it, so an exception
reaches both the report the host would have printed and the attached client, which sees an event for it.

## The protocol

Every exchange is a line. A verb may stand alone or be followed by a space and a JSON object; the payload
is always an object when it is anything, which is what allows fields to be added to a verb without breaking
a client that was written before they existed. The commands and their replies are:

| Command | Payload | Reply |
|---|---|---|
| `BREAK` | `{"spec":...}` | `BREAKPOINT_ADDED {"id"}` or `ERROR` |
| `DELETE` | `{"id":N}`, omitted for the current one | `OK` or `ERROR` |
| `LIST_BREAKPOINTS` | — | `BREAKPOINTS {"items":[…]}` |
| `NEXT`, `STEP`, `CONTINUE`, `RETURN` | — | nothing of their own |
| `BACKTRACE` | `{"full":bool}` | `BACKTRACE {"frames":[…]}` |
| `VARIABLES` | — | `VARIABLES {"vars":[…]}` |
| `PRINT` | `{"expr":"…"}` | `VALUE {"repr"}` or `ERROR` |
| `EVAL` | `{"expr":"…"}` | `OK` or `ERROR` |
| `LINES` | `{"spec"?,"before"?,"after"?}` | `SOURCE_RANGE {"file","from","to","cursor"?}` |
| `SOURCE` | `{"file"}` | `SOURCE {"file","text"|null,"error"?}` |
| `SOURCES` | — | `SOURCES {"items":[{"index","file"}]}` |
| `THROW` | `{"type"?,"message"}` | no reply of its own |
| `DISASSEMBLE` | `{"spec"?}` | `DISASSEMBLY {"function","instructions":[…]}` |
| `HELP` | `{"command"?}` | `HELP {"commands":[{"verb","help"}]}` |
| `QUIT` | — | none |

The core sends three verbs of its own. `PAUSED` opens every stop and carries the reason — `entry`,
`breakpoint`, `step`, `exception`, `uncaught` or `interrupt` — with the position, the function, the identifier
of the breakpoint when one is responsible, and the exception type and message when the stop is an exception.
`EVENT` reports something that happened irrespective of where execution was: an exception being handled, a
signal arriving, the program exiting. `ERROR` is the single failure shape for every command. The four
movement commands have no acknowledgement of their own deliberately: the next thing a client sees is
whatever really happened next, so there is no moment of "the step finished" for the core to report before
the next stop or exit exists to report.

A frame in `BACKTRACE` is `{"kind","index","file"?","line"?,"col"?,"insn"?,"function"?,"module"?}` with
`kind` distinguishing a script frame from a native one, and carries a `variables` array when `full` was asked
for. A variable is `{"name","kind","value_repr"}`, `kind` being `this`, `local`, `internal` or `upvalue`, and
the value is carried as an already-rendered string because a ucode value may be a closure, a resource or a
pattern, which have no JSON form. `LINES` carries no text either: it names a range of a file, and the text is
fetched with `SOURCE`, which keeps the source of a big file out of every reply that mentions a line of it.
The `file` field is the path as the core resolved it, relative to the working directory where it can be, and
a client passes it back unchanged rather than reasoning about it.

## Driving a session from a tool

Nothing in this design assumes a person at a terminal, and three properties make a tool session ordinary.
The client reads its commands from its standard input when it has no terminal, so a scripted session needs
no pty. The replies are structured, so a tool can parse them instead of reading the rendering — which is
what it must do, since the rendering is the client's business and not the protocol's. And the transport for
a session you start yourself is a socket, so a tool may hold either end.

For automation the practical shape is to keep a program's stop under control and drive it from one process:
start it with `-X` and a location that stops it at a point you chose, connect `udbg` to its process id, and
feed the commands on its standard input. That is what the transcript of the previous section does, and the
test suite runs the debugger the same way over a table of scripts, commands and expected transcripts;
chapter 61 has it.

Two things are worth knowing before automating a session. A command that moves execution does not report
completion, so a driver reads until the next `PAUSED` or `EVENT` rather than expecting a reply per command.
And a session that is abandoned leaves the program waiting to resume, so a driver ends with `CONTINUE` when
the program should run on, and with `QUIT` when it should not; after `QUIT` the exit status the parent
reports is the exit-status translation of chapter 14 rather than the program's own.

## Summary

* The debug core is the `debug` module inside the interpreter and the client is `udbg`; between them is a
  line protocol of uppercase verbs with optional JSON object payloads, and the core renders nothing.
* A session opens with `-x` — locally, with `udbg` executed as a child over a socket pair — with `-X` and a
  `SIGUSR1` later, or from script with `debugger()`, `listen()` and `breakpoint()`. All three reach the same
  command loop.
* Locations are paths with line and byte offset, or function names, or expressions in parens; they resolve
  to a statement boundary from the compiled chunk's span records, which is why a stop can land on the
  adjacent statement, and inside a nested function a location is more reliably given as a function name.
* `step` takes one instruction and enters calls, `next` walks a statement at a time over them, `return` runs
  to the return, `continue` runs to the next stop or the end; `throw` raises and `quit` terminates.
* `backtrace`, `variables` and `print` ask about the stopped frame, `eval` writes into it, and `disassemble`
  shows what the machine is executing, with names that come from the debug information.
* The module's own calls — `sourcepos`, `getinfo`, `traceback`, `getlocal`, `setlocal`, `getupval`,
  `setupval` — are the same inspection, from inside the program; `memdump` writes the heap picture, on call
  or on a signal.
* Taking a running process over is `udbg <pid>`: the signal stops it, `/tmp/ucode-debug-`*pid*`.sock` is
  waited on for thirty seconds, and `listen(path)` is the alternative when that name does not suit.
* Automated sessions are ordinary: commands come from standard input, replies are structured, movement
  commands have no acknowledgement, and a driver closes with `CONTINUE` or `QUIT`.
