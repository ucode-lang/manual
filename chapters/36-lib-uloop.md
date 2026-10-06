# uloop: the event loop

`uloop` is the loop that ucode's asynchronous work runs on. It is not an optional extra
sitting beside the language: the `uloop` module owns the single event loop that the
interpreter drives, and everything asynchronous is dispatched through it — timers, file
descriptor readiness, child process termination, signals, `ubus` subscriptions and calls, and
the interaction between a script and the debugger. A script that waits on a socket, subscribes
to a multicast group, or serves a `ubus` object has to run the loop, because nothing else will
dispatch its callbacks.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the uloop module](https://ucode-lang.org/module-uloop.html)*.

```ucode
import * as uloop from "uloop";
```

The module exports `init`, `run`, `end`, `running`, `cancelling`, `done`, `error`, the four
watcher constructors `timer`, `interval`, `handle`, `process`, plus `task` and `signal`, and
the descriptor-event flags `ULOOP_READ`, `ULOOP_WRITE`, `ULOOP_EDGE_TRIGGER` and
`ULOOP_BLOCKING`.

## The loop and its lifecycle

A watcher is inert until the loop runs. `run()` executes the loop until there is nothing left
to wait for, or until somebody asks it to stop. A callback is entered with the watcher that
fired as `this`, which is how a callback reaches the methods of the thing that woke it up.

```ucode
import * as uloop from "uloop";

uloop.timer(10, function () {
	printf("fired while running=%s\n", uloop.running());
	uloop.end();
});

printf("before run: running=%s\n", uloop.running());
uloop.run();
printf("after run: running=%s\n", uloop.running());
```
```text
before run: running=false
fired while running=true
after run: running=false
```

`running()` reports whether the loop is currently executing, which is why a timer callback
sees `true` and code outside the loop sees `false`. A plain script has nothing to do but call
`run()`; a `ubus` object or a socket server registers its watchers and then calls `run()` once,
and that call is the program's main body.

`run([timeout])` takes an optional timeout in milliseconds. Without an argument it waits for
events indefinitely; with one, it returns after that much time even if events remain pending.
The return value is an internal status code from the loop implementation and carries no
guaranteed meaning; the state of the loop is what `running()`, `cancelling()` and `end()` are
for.

```ucode
import * as uloop from "uloop";

uloop.timer(50, function () {
	print("later\n");
	uloop.end();
});

uloop.run(5);
print("returned before the timer fired\n");

uloop.timer(10, function () {
	print("soon\n");
});
uloop.run();
```
```text
returned before the timer fired
soon
later
```

The first `run()` gave up after five milliseconds, leaving the 50 ms timer pending; the second
call to `run()` dispatched it, together with the timer created in between, in order of
expiry. Pending watchers survive across calls, so a bounded `run(…)` is
a way to do work in slices — the pattern behind a script that services events but still has to
reach a final statement.

`end()` requests that the loop stop at the earliest safe point. It is the correct exit from
inside a callback, where returning normally would simply hand control back to the loop.

```ucode
import * as uloop from "uloop";

let count = 0;

uloop.interval(1, function () {
	count++;

	if (count == 3) {
		uloop.end();
	}
});

uloop.run();
printf("stopped after %d ticks, cancelling=%s\n", count, uloop.cancelling());
```
```text
stopped after 3 ticks, cancelling=false
```

`cancelling()` reports whether the loop is in the process of being stopped, which is `true`
only while `run()` is still unwinding after `end()`; once `run()` has returned it reads
`false` again. It is therefore useful inside teardown callbacks and not as a record of how the
loop ended. `done()` performs the loop's post-run cleanup and returns `null`; ordinary scripts
do not need to call it, but a long-lived script that restarts the loop after shutting down
should.

How the loop stops matters. A script whose loop finishes because its last watcher was
dispatched and nothing remained pending can fail to terminate at process exit, whereas a loop
stopped by `uloop.end()` exits cleanly:

```ucode
import * as uloop from "uloop";

uloop.timer(10, function () {
	print("last event\n");
	uloop.end();
});

uloop.run();
print("script reaches its final statement\n");
```
```text
last event
script reaches its final statement
```

The practical rule is for the last callback of a script's work to call `uloop.end()`, rather
than leaving the loop to drain by itself.

`init()` prepares the loop for use. The interpreter initialises it before the script runs, so
`init()` matters only after `done()` has torn the loop down. `uloop.error()` reports the error
left by a failed watcher operation, in the same message-string style as the `socket` module.

## Timers

`timer(timeout, callback)` creates a one-shot timer in milliseconds and starts it immediately. The
time left before expiry can be read back with `remaining()`, which answers a number of milliseconds lying
between zero and the timeout it was created with:

```ucode
import * as uloop from "uloop";

let limit = 50;
let t = uloop.timer(limit, function () {
	print("one shot\n");
	uloop.end();
});

let rem = t.remaining();
printf("within-bounds=%s\n", rem >= 0 && rem <= limit);
uloop.run();
```
```text
within-bounds=true
one shot
```

`remaining()` reports the milliseconds left before expiry, which is why the value printed here
is one less than the timeout: the loop had already begun its first pass. `set(ms)` re-arms a
timer — from inside its own callback, that is how a repeating timer with jitter is built — and
`cancel()` disarms it.

`interval(timeout, callback)` fires repeatedly. It carries one extra piece of state worth
knowing about: `expirations()` counts how many times the timer fired since the last check, so
a callback that was starved by a long-running operation sees the backlog rather than silently
missing ticks.

```ucode
import * as uloop from "uloop";

let iv;

iv = uloop.interval(2, function () {
	printf("tick, expirations=%d\n", iv.expirations());
	iv.cancel();
	uloop.end();
});

uloop.run();
```
```text
tick, expirations=1
```

Note the two-step declaration of `iv`. A callback cannot refer to a `let` binding that is
still being initialised — writing `let iv = uloop.interval(2, function () { iv.cancel(); })`
is refused at compile time with *"Can't access lexical declaration 'iv' before
initialization"*. Declaring the name first and assigning afterwards is one way to write a
watcher whose callback disarms it.

The simpler way is not to name the watcher at all: a callback is entered with **its own watcher
as `this`**, so it can cancel itself through that.

```ucode
import * as uloop from "uloop";

let count = 0;

uloop.interval(1, function () {
	count++;

	if (count == 3) {
		this.cancel();
		printf("stopped after %d ticks, remaining=%d\n", count, this.remaining());
		uloop.end();
	}
});

uloop.run();
uloop.done();
```
```text
stopped after 3 ticks, remaining=-1
```

`remaining()` reports `-1` once the timer is disarmed. Every watcher callback in this module
receives its watcher as `this` — timers, intervals and fd handles alike — which is also how a
callback deletes a handle it was never given a name for.

## File descriptors

`handle(fd, callback, events)` registers a descriptor with the loop. The descriptor comes from
`fileno()` on a `socket` resource, an `io` handle, or any other file descriptor.

```ucode
import * as uloop from "uloop";
import * as socket from "socket";

let pair = socket.pair();
let w;

w = uloop.handle(pair[1].fileno(), function (src, events) {
	print("descriptor ready\n");
	w.delete();
	pair[1].close();
	uloop.end();
}, uloop.ULOOP_READ);

printf("watching a real descriptor: %s\n", w.fileno() > 2);
pair[0].send("wakeup");
uloop.run();
```
```text
watching a real descriptor: true
descriptor ready
```

As with timers, the callback can reach its watcher through `this`, so `this.fileno()` and
`this.delete()` work and the script does not have to keep `w` around just to close it. The
first callback argument is not the watcher.

The event mask is built from `ULOOP_READ` and `ULOOP_WRITE`; `ULOOP_EDGE_TRIGGER` requests
edge-triggered notification and `ULOOP_BLOCKING` clears the non-blocking flag on the
descriptor. The callback receives the watcher and the event mask, and for a normal readable
notification the mask is not a reliable indicator of which condition fired — the code inside
the callback should read the descriptor and let the read result say what happened, exactly as
it would after a `poll()`.

The watcher keeps the descriptor registered until it is removed. `delete()` unregisters it;
`handle()` returns the descriptor it was given. A socket closed underneath a live watcher is a
use-after-free hazard in any event-driven program, so the ordering that keeps a script safe is
to delete the watcher before closing the descriptor.

## Child processes

`process(executable, [args], [env], callback)` starts a child and reaps it in the background —
the loop's `SIGCHLD` handling means the script never sees a zombie, and never blocks waiting
for the child.

```ucode
import * as uloop from "uloop";

let p;

p = uloop.process("/bin/sh", ["-c", "exit 7"], null, function (code) {
	printf("callback sees the same watcher: %s\n", this.pid() == p.pid());
	printf("child exited with %d\n", code);
	uloop.end();
});

printf("started pid %s\n", p.pid() > 0);
uloop.run();
```
```text
started pid true
callback sees the same watcher: true
child exited with 7
```

The pid itself is whatever the kernel hands out, so compare it rather than print it — and note
that `p` is declared before it is assigned, because the callback reads it (the same
initialisation rule as the interval above).

The callback's single argument is the child's exit code, and as everywhere in this module the
callback is entered with its watcher as `this`, so the child can be inspected or detached from
inside: `this.pid()` is the child's pid and `this.delete()` releases the watcher.

The arguments are positional and all four are expected — the callback is the **fourth**, after
`env`. Passing `uloop.process(exe, args, callback)` makes the callback the child's environment:
no completion handler is registered, the watcher stays registered, and a loop that is waiting
for it never finishes. Pass `null` for `env` when there is nothing to change.

A script that launched several children still distinguishes them by closing each callback over
its own continuation, since `this` identifies the watcher, not the purpose it was created for.

This is the asynchronous counterpart to `system()`. Where `system()` blocks for the duration,
`uloop.process()` returns immediately and reports the result through the loop, which is what a
daemon that must keep answering `ubus` calls while it runs `sysctl` or `fw4 reload` needs. The
`env` argument, when given, replaces the environment of the child; pass `null` to inherit.

`task` is the lower-level primitive behind it: `uloop.task(callback)` forks, runs the callback
in the child and delivers its result to a completion callback in the parent. Its methods are
`pid()`, `kill(signo)` and `finished()`. Because it forks the whole interpreter state, it is
used for isolating work that must not block the loop, and it needs more care than `process()`
about what the child is allowed to touch.

## Signals

`uloop.signal(signal, callback)` watches a signal through the loop rather than through an
asynchronous signal handler, so callbacks run at a safe point with the interpreter in a
consistent state. The callback receives no argument; the signal number is available from the
watcher's `signo()` method, and `delete()` stops watching.

```ucode
import * as uloop from "uloop";

let w;

w = uloop.signal("USR1", function () {
	printf("received signal %d\n", w.signo());
	w.delete();
	uloop.end();
});

uloop.signal("TERM", function () {
	print("terminated\n");
	uloop.end();
});

system("(sleep 0.05; kill -USR1 $PPID) &");
uloop.run();
```
```text
received signal 10
```

Compare this with the core `signal()` function described in the processes chapter, which
installs an interpreter-level handler that runs without a loop. `uloop.signal()` is the better
choice in a program that already runs a loop: signal delivery is serialised with all other
callbacks, and a handler that touches interpreter state cannot interrupt another callback in
mid-flight.

## Putting it together

A small service is the sum of these pieces: it watches a `ubus` object or a socket for input,
arms timers for periodic work, spawns children without blocking, and shuts down on signal.

```ucode
import * as uloop from "uloop";

let state = { polls: 0, stopping: false };

uloop.signal("TERM", function () {
	state.stopping = true;
	uloop.end();
});

let poll;

poll = uloop.interval(5, function () {
	state.polls++;

	if (state.polls >= 3) {
		poll.cancel();

		uloop.process("/bin/sh", ["-c", "exit 0"], null, function (code) {
			printf("polled %d times, cleanup rc=%d\n", state.polls, code);
			uloop.end();
		});
	}
});

uloop.run();
printf("stopping=%s\n", state.stopping);
```
```text
polled 3 times, cleanup rc=0
stopping=false
```

The shape is worth holding on to, because it recurs wherever ucode runs for a long time:
watchers created at the top level, `run()` as the last statement, and shutdown driven by a
signal watcher that either cancels the periodic watchers or simply ends the loop. Under
`uwsd` or an init script, the same structure answers `SIGTERM` and exits cleanly without a
zombie child or a pending timer keeping the process alive.
