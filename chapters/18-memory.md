# Memory

ucode manages memory in two ways at once. Every value carries a reference count, and a value whose count
reaches zero is freed immediately; on top of that, the virtual machine has a mark and sweep collector which
finds the structures that reference counting cannot reach. Neither of them runs on a schedule you can miss:
the first happens as a matter of course, and the second is only what you make it — it is off until you turn
it on.

Values are passed around by reference. Assigning a container, or passing it to a function, shares it
rather than copying it:

```ucode
let a = [1, 2];
let b = a;

push(b, 3);
printf("%J %J\n", a, a === b);
```
```text
[ 1, 2, 3 ] true
```

To get an independent structure you have to build one: `slice()` for a flat array, or a round trip through
JSON for a tree:

```ucode
let o = { a: [1, 2], b: { c: 3 } };
let copy = json(sprintf("%J", o));

printf("%J %J\n", copy == o, copy.a == o.a);
```
```text
false false
```

## Reference counting

A value is freed as soon as the last reference to it goes away — when the variable holding it is
reassigned or goes out of scope, when the entry holding it is deleted, when the container holding it is
freed. The point is that release is deterministic: you can reason about when it happens, and for values
that own something outside the VM, that matters. A file handle closes when the last reference to it is
dropped, not at some later collection:

```ucode
import { open, lsdir } from "fs";

let count = function () {
    return length(lsdir("/proc/self/fd"));
};

let before = count();
let f = open("/dev/null", "r");
let held = count();

f = null;

printf("descriptor taken=%J released=%J\n", held - before, held - count());
```
```text
descriptor taken=1 released=1
```

There is no finaliser. No metamethod is consulted when an object is freed — unlike Lua,
which calls a `__gc` metamethod on collected objects, ucode has no such mechanism — and
putting one on a prototype has no effect:

```ucode
let ran = false;
let p = proto({ __gc: function () { ran = true; } }, {});
let o = proto({}, p);

o = null;
gc();
printf("called=%J\n", ran);
```
```text
called=false
```

Code that must release something on a known schedule does it explicitly — a `close` call, or a wrapper
function that clears the reference. Embedders get the other half of the mechanism: a resource type
registered in C has a free callback which runs when the resource is destroyed, and that is where handles,
descriptors, and library contexts are released (chapter 45).

Deleting an entry releases whatever it held, which is the ordinary way to let a large member of a long-lived
object go:

```ucode
let cache = { config: { retries: 3 }, body: [1, 2, 3, 4, 5] };

delete cache.body;
printf("%J %J\n", keys(cache), cache.body);
```
```text
[ "config" ] null
```

## Cycles

What reference counting cannot collect is a cycle: two values referring to each other, referenced by
nothing else. Each still has a count of one, held by its partner, so neither is ever freed:

```ucode
let base = gc("count");

function makepair() {
    let a = {};
    let b = {};

    a.o = b;
    b.o = a;
}

for (let i = 0; i < 100; i++) {
    makepair();
}

let after = gc("count");

gc();
printf("freed_all_pairs=%J baseline_restored=%J\n",
       after - gc("count") == 200, gc("count") - base <= 1);
```
```text
freed_all_pairs=true baseline_restored=true
```

Four hundred objects, none of them reachable, all of them still allocated until `gc()` marks
everything reachable from the running program and frees the rest. A cycle collector is the reason
self-referential structures are safe to build in ucode: a parent with child links back to the parent, a
memo table that caches closures over itself, a tree of objects each holding its siblings, all become
collectable again once the program stops pointing at them, provided something runs the collector.

## The collector

The collector is a function, `gc`, with four operations:

| Call | Effect |
|------|--------|
| `gc()` or `gc("collect")` | runs a collection cycle, returns `true` |
| `gc("start"[, n])` | enables periodic collection every `n` allocations (1..65535, default 1000), returns `true` if that changed anything |
| `gc("stop")` | disables periodic collection, returns `true` if it was enabled |
| `gc("count")` | returns the number of values the collector tracks |

```ucode
printf("stop=%J start=%J start_again=%J stop=%J\n",
       gc("stop"), gc("start"), gc("start"), gc("stop"));
printf("bad_operation=%J bad_interval=%J zero_interval=%J\n",
       gc("bogus"), gc("start", 70000), gc("start", 0));
```
```text
stop=false start=true start_again=false stop=true
bad_operation=null bad_interval=null zero_interval=true
```

The first `gc("stop")` returns `false` because **periodic collection is off by default** — a program that
creates cycles and never collects leaks them, and it will do so quietly. At startup, `ucode -g interval`
turns periodic collection on with the given interval; `gc("start", 0)` means "start with the default
interval", which is 1000 allocations. With collection enabled, the same cyclic loop above no longer grows:

```console
$ ucode -e 'function mk() { let a = {}, b = {}; a.o = b; b.o = a; } let c0 = gc("count"); for (let i = 0; i < 200; i++) mk(); printf("retained=%J\n", gc("count") - c0);'
retained=400
$ ucode -g 50 -e 'function mk() { let a = {}, b = {}; a.o = b; b.o = a; } let c0 = gc("count"); for (let i = 0; i < 200; i++) mk(); printf("retained=%J\n", gc("count") - c0);'
retained=8
```

`gc("count")` counts the values the collector keeps in its list — the container-like ones: arrays, objects,
closures, resources, programs. Strings and numbers are reference-counted but not tracked, so a loop that
builds and discards strings barely moves the count, while closures do:

```ucode
let base = gc("count");
let keep = [];

for (let i = 0; i < 500; i++) {
    print(type("string" + i) == "string" ? "" : "");
}

let afterStrings = gc("count");

for (let i = 0; i < 100; i++) {
    push(keep, function () { return i; });
}

printf("strings_tracked=%J closures_tracked=%J\n",
       afterStrings - base <= 1, gc("count") - afterStrings == 100);
```
```text
strings_tracked=true closures_tracked=true
```

## Roots

A value is kept if it is reachable from a root. The roots are the VM's global scope, the module registry,
the signal handler table, the stack trace of a pending exception, the arguments and locals of every active
call, the operand stack, the prototypes of the registered resource types, and resources the VM itself keeps
alive.

Two of those are worth spelling out.

Everything loaded by name stays loaded for the life of the process — the registry is a root, so a module
required in a loop is instantiated once and never freed, however far away the loop is from anything that
uses it:

```ucode
let base = gc("count");
let m = require("math");

printf("tracked_after_require=%J\n", gc("count") - base);
```
```text
tracked_after_require=2
```

Second, a resource the VM has been told to keep is kept even when no script variable points at it. This is
why an event source armed and then forgotten still works — a timer whose handle was never stored still
fires:

```ucode
import * as uloop from "uloop";

function arm() {
    uloop.timer(10, function () {
        print("fired\n");
        uloop.end();
    });
}

arm();
uloop.run();
```
```text
fired
```

The other side of that coin is that such a resource holds its callback, and through the callback the scope
the callback was written in, until the loop releases it. Long-running programs should cancel or free event
sources that are no longer wanted rather than forgetting them.

## Closures hold their scope

A function keeps the scope in which it was written alive for as long as the function itself is alive,
which is exactly what makes a counter work and exactly what makes a closure expensive:

```ucode
let base = gc("count");

function make() {
    let rows = [{ id: 1 }, { id: 2 }, { id: 3 }];

    return function () {
        return length(rows);
    };
}

let first = make();
let whileAlive = gc("count");

first = null;
gc();

printf("scope_held_while_alive=%J scope_released_after=%J\n",
       whileAlive - base > 2, gc("count") < whileAlive);
```
```text
scope_held_while_alive=true scope_released_after=true
```

A closure over a large table keeps the whole table. Where that is a problem, keep the closure small and
explicit about what it captures, or pass the data as an argument to a plain function instead.

## Measuring

`gc("count")` is the in-script measure of how many tracked values are alive; on Linux the resident set is
readable too, which is the honest measure of what a program actually costs:

```ucode
import { readfile } from "fs";

let resident = function () {
    return int(match(readfile("/proc/self/status"), /VmRSS:\s+(\d+)/)[1]);
};

let before = resident();
let rows = [];

for (let i = 0; i < 300000; i++) {
    push(rows, { i: i });
}

printf("grew=%J tracked=%J\n", resident() > before, length(rows) > 0);
```
```text
grew=true tracked=true
```

The numbers themselves are not stable across builds and machines, so a program that watches its own memory
should compare against its own baseline rather than against a constant.

## Stack, not heap

The stack is a separate budget and it is small. A call made in a tail position reuses the current frame and
so costs nothing that has to be reclaimed, but an ordinary nested call consumes a frame, and nesting stops
at a thousand frames with a `Runtime error: Too much recursion` — chapter 8 has the shapes that are tail
positions and the accumulator style that keeps deep recursion cheap. A deep structure held in variables is
a heap question and is fine; a deep chain of pending calls is a stack question and needs restructuring.

If an allocation cannot be satisfied, the VM writes `Out of memory` to standard error and exits; there is
no recoverable path, and no memory limit is configured or enforced by ucode itself — a runaway program
grows until the system says no.

## In practice

- Release what owns descriptors explicitly. Reference counting makes release prompt, but only the last
  reference counts, and a forgotten alias in a long-lived table will keep a socket or a file open for the
  life of the program.
- Programs that build and discard cyclic structures — graphs, trees with parent links, object registries —
  should either call `gc()` after a phase of churn or run with periodic collection enabled (`-g 1000`, or
  `gc("start")` at startup). A daemon that does neither leaks its garbage.
- A daemon's memory growth is usually a lingering reference, not the collector's fault: a closure kept in a global
  table, a registered signal handler, an event source nobody cancels, a module required with a name
  assembled in a loop.
- Prefer plain data where plain data will do. Strings, numbers, arrays and objects are cheap to create and
  are freed the moment they become unreachable; the expensive patterns are the ones that keep things alive
  for a long time by accident.
