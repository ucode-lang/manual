# Errors and exceptions

ucode distinguishes sharply between two ways a program can go wrong. A *fault* — a type mismatch, a null
dereference, a failed `require`, a call on something that is not a function — raises an exception object
that the program can intercept with `try`/`catch`. A *failure* — a read that hit EOF, a socket call that
the kernel refused, a UCI node that does not exist — is reported by returning `null` and leaving a message
behind for the module's `error()` function. Deciding which of the two a given function belongs to is most
of what this chapter is about; the language mechanism is small.

## Catching

`try` runs a block; if it raises, `catch` runs a block with the exception bound to a name:

```ucode
let text = "{ not json at all";

try {
    let data = json(text);
    printf("parsed %J\n", data);
} catch (e) {
    printf("refused: %s\n", e.message);
}
```
```text
refused: Failed to parse JSON string: quoted object property name expected
```

The `catch` block is mandatory — `catch (e);` is a syntax error — and the binding is optional;
omitting it is the right form when the message is not wanted:

```ucode
try {
    die("bad");
} catch {
    print("recovered\n");
}
```
```text
recovered
```

There is no `finally` clause. Cleanup therefore has to be written twice, or arranged around the `try`:

```ucode
//! expect: syntax
try {
    print("work\n");
} catch (e) {
    print("failed\n");
} finally {
    print("always\n");
}
```

The usual shape in ucode is a plain `try` whose `catch` does the cleanup, with the resource acquired
before it so that acquisition failure cannot leave a half-open handle behind:

```ucode
import { open } from "fs";

let fh = open("/tmp/ucode-ch14-demo", "w+");

if (fh) {
    try {
        fh.write("payload\n");
        fh.seek(0);
        printf("read back: %s", fh.read("line"));
    } catch (e) {
        printf("io problem: %s\n", e.message);
    }

    fh.close();
}
```
```text
read back: payload
```

## The exception object

The value a `catch` receives is not a string. It is an object with exactly three properties:

```ucode
try {
    die("no such interface");
} catch (e) {
    printf("keys=%J\n", keys(e));
    printf("type=%J message=%J\n", e.type, e.message);
}
```
```text
keys=[ "type", "message", "stacktrace" ]
type="Error" message="no such interface"
```

`type` is one of a short list of category names, `message` is the bare message without the category
prefix, and `stacktrace` is an array of frames, innermost first. Each frame describes one call that was
on the way to the fault:

```ucode
function inner() {
    die("deep");
}

function outer() {
    inner();
}

try {
    outer();
} catch (e) {
    printf("frames=%d\n", length(e.stacktrace));
    printf("%J\n", keys(e.stacktrace[0]));
    printf("%J\n", map(e.stacktrace, (f) => [f.line, f.function ?? "(toplevel)"]));
}
```
```text
frames=3
[ "filename", "line", "byte", "statement", "function", "context" ]
[ [ 2, "inner" ], [ 6, "outer" ], [ 10, "(toplevel)" ] ]
```

`filename` is the source the frame belongs to — the script path, or `[-e argument]` for code given on the
command line — `line` and `byte` locate it, `statement` gives the enclosing statement's span as
`{ line, byte, endline, endbyte }`, `function` names the enclosing function or is `null` at top level,
and `context` holds the formatted source excerpt: the same text the interpreter writes to
stderr for an uncaught exception, including the caret line. A log message can therefore include the
offending line without the program reading the source file itself.

An exception renders as its message, not as its structure. `%s`, `+` and `%J` all use the message:

```ucode
try {
    die("x");
} catch (e) {
    printf("as string: %s\n", e);
    printf("concatenated: %s\n", "pre " + e + " post");
    printf("as JSON: %J\n", e);
}
```
```text
as string: x
concatenated: pre x post
as JSON: "x"
```

That last one surprises people who expect `%J` to serialise the object; when a handler wants to pass the
whole exception along — to a log, or over `ubus` — build the structure explicitly, `json({ type: e.type,
message: e.message, frames: length(e.stacktrace) })` say. There is no `tostring()` builtin to call either;
string conversion happens through `+`, `sprintf` and `printf`.

```ucode
//! expect: runtime
try {
    die("x");
} catch (e) {
    printf("%s\n", tostring(e));
}
```

## The categories

The interpreter raises four categories of its own, and `die()` and `assert()` add a fifth:

| `e.type` | Raised by | Typical message |
|---|---|---|
| `Error` | `throw` or `die()` with a non-exception value; `assert()` | the message given, or `Died` / `Assertion failed` |
| `Type error` | an operation applied to the wrong kind of value | `o.missing` is not a function, got null instead; `unable to convert object to number` |
| `Reference error` | dereferencing through `null`, or a key operation the value kind cannot carry | `left-hand side expression is null`, `left-hand side expression is not an object` |
| `Syntax error` | compilation, including `loadstring()` and `loadfile()` | `Unexpected token`, `Expecting ';'` |
| `Runtime error` | the loader and the file-level machinery | `No module named 'x' could be found`, `Unable to open source file ...` |

An exception object passed to `throw` or `die()` keeps its own category; the `Error` row is what a
non-exception value becomes.

Worth noticing is what is *not* in the list. Arithmetic and comparison never fail: `"a" * 2` and
`1 + {}` coerce and produce a number, as chapter 6 describes, and indexing past the end of an array
returns `null` rather than raising. A call to an undefined name is a `Type error` naming the expression
and the value it received, not a `Reference error` about the name, because in lax mode an undefined name
reads as `null` (chapter 5) and calling `null` is a type error:

```ucode
try {
    nosuchfunction();
} catch (e) {
    printf("%s: %s\n", e.type, e.message);
}
```
```text
Type error: `nosuchfunction` is not a function, got null instead
```

Under `-S` the same line fails earlier and more honestly, naming the missing symbol:

```console
$ ucode -S -e 'nosuchfunction();'
Reference error: access to undeclared variable nosuchfunction
```

## Raising

`throw` is the statement form and `die()` the function form. Both hand a value to the exception
machinery; `throw` is compiled as an internal call to `die()`, so a script that defines its own
`die` function does not take over the statement.

```ucode
try {
    throw "boom";
} catch (e) {
    printf("%s: %s\n", e.type, e.message);
}
```
```text
Error: boom
```

A bare `throw;` raises without a message, as `die()` with no argument does:

```ucode
try {
    throw;
} catch (e) {
    printf("%J\n", e.message);
}
```
```text
"Died"
```

`throw` accepts any expression. A value that is not an exception object becomes an `Error` whose
message is that value rendered:

```ucode
for (let v in [null, 42, { a: 1 }, [1, 2]]) {
    try {
        throw v;
    } catch (e) {
        printf("%J\n", e.message);
    }
}
```
```text
"Died"
"42"
"{ \"a\": 1 }"
"[ 1, 2 ]"
```

A caught exception object is the exception, not a string. Throwing it again preserves its category and
stacktrace:

```ucode
try {
    let x = null;
    x.field;
} catch (e) {
    printf("original: %s\n", e.type);

    try {
        throw e;
    } catch (e2) {
        printf("rethrown: %s %s\n", e2.type, e2.message);
    }
}
```
```text
original: Reference error
rethrown: Reference error left-hand side expression is null
```

Passing only the message to `die()` loses the category, because a string is not an exception object:

```ucode
try {
    let x = null;
    x.field;
} catch (e) {
    try {
        die(e.message);
    } catch (e2) {
        printf("message-only: %s %s\n", e2.type, e2.message);
    }
}
```
```text
message-only: Error left-hand side expression is null
```

`null` and no argument at all both mean "no message", and anything else goes through the value renderer,
which is the one chapter 15 describes. That rendering is a one-way trip: a handler receives text, and a
structure that has to survive the trip needs to be serialised on the way out and parsed on the way in
(chapter 15 shows the idiom).

`assert()` is `die()` with a condition and a default message, and returns true when it does not raise:

```ucode
printf("assert passed: %J\n", assert(1 + 1 == 2, "math is broken"));

try {
    assert(false);
} catch (e) {
    printf("%s: %s\n", e.type, e.message);
}
```
```text
assert passed: true
Error: Assertion failed
```

## Uncaught exceptions

A fault that no `catch` intercepts ends the program. The message goes to stderr in a fixed shape — the
category and message, then the source position, then the source line with a caret marking the position
that raised — and the exit status is 254. A `die()` prints its message without the `Error` prefix:

```console
$ ucode -e 'let x = null; x.field'
Reference error: left-hand side expression is null
In [-e argument], line 1, byte 17:

 `let x = null; x.field`
                ~~^~~~~

$ echo $?
254
$ ucode -e 'die("boom")'; echo "status=$?"
boom
In [-e argument], line 1, byte 11:

 `die("boom")`
  ~~~~~~~~~~^

status=254
```

A compilation failure — the main script containing a syntax error — is reported the same way but with
status 255, because nothing ran. That is the only case in which a `catch` in the same file cannot help:
the file is compiled before execution starts, so the handler was never reached:

```console
$ ucode -e 'let = 1;'
Syntax error: Expecting variable name
In line 1, byte 5:

 `let = 1`
      ^-- Near here

$ echo $?
255
```

`exit()` is not an exception and cannot be caught; it terminates with the status given:

```ucode
//! expect: exit=3
try {
    exit(3);
} catch (e) {
    print("this line never runs\n");
}

print("nor this one\n");
```

## Errors that are not exceptions

The system-facing modules report most failures by *returning* a value the caller is expected to test —
usually `null`, sometimes `false` — and remembering a message that the module's own `error()` function
returns once. This is a deliberate difference: a script that reads a file which may not exist is not in
an exceptional situation, and writing `try`/`catch` around every probe would obscure the normal path.

```ucode
import { open } from "fs";
import { error } from "fs";

let fh = open("/definitely/not/here", "r");

printf("result=%J\n", fh);
printf("error=%J\n", error());
```
```text
result=null
error="No such file or directory"
```

The convention, module by module, is: `fs`, `io`, `socket`, `serial`, `resolv`, `rtnl`, `nl80211`, `uci`,
`ubus` and `digest` report this way, while `json()`, `loadstring()`, `loadfile()`, `require()`,
`include()`, `regexp()` and the arithmetic and string builtins raise. `error()` is consume-once in the
modules that have it: reading it clears the stored status, so a later success leaves `null` behind, and
two reads of the same failure give the message and then nothing. The `require()` loader is the case that
catches people: a missing module is an exception, not a `null` return, so probing for a module's presence
means a `try`:

```ucode
let have_rtnl = true;

try {
    require("definitely-not-a-module");
} catch (e) {
    printf("not available: %s\n", e.message);
}
```
```text
not available: No module named 'definitely-not-a-module' could be found
```

## Compilation errors at run time

`loadstring()` and `loadfile()` compile source while the program is running, and a failure there is an
ordinary catchable exception — category `Runtime error`, with the inner `Syntax error` report embedded in
the message:

```ucode
try {
    let fn = loadstring("let x = ;");
} catch (e) {
    printf("%s\n", e.type);
    printf("%s\n", match(e.message, /^[^\n]*/)[0]);
}
```
```text
Runtime error
Unable to compile source string:
```

`loadfile()` reports a file it cannot open the same way, and `include()` reports a file it cannot find:

```ucode
try {
    loadfile("/definitely/missing.uc");
} catch (e) {
    printf("%s: %s\n", e.type, match(e.message, /^[^\n]*/)[0]);
}
```
```text
Runtime error: Unable to open source file /definitely/missing.uc: No such file or directory
```

This is what makes a precompilation strategy useful: `ucc` turns the source into a bytecode image at
build time, when a syntax error is a build failure, and the device only loads a result (chapter 3).

## Exceptions across calls and callbacks

An exception propagates out of every function and callback frame until a handler is found — including the
callbacks the container functions invoke:

```ucode
try {
    map([1, 2, 3], function (v) {
        if (v == 2) {
            die("bad element");
        }
    });
} catch (e) {
    printf("caught out of map: %s\n", e.message);
}
```
```text
caught out of map: bad element
```

The interesting boundary is the event loop. A fault inside a timer, handle, signal or process callback is
raised *while the loop is running*, where there is no caller frame left to propagate to; `uloop` therefore
routes it to a guard function installed with `uloop.guard()`, and without one the loop terminates. That is
described in chapter 36; what matters here is that a `try` around `uloop.run()` does not catch anything
from inside the callbacks it runs, because by the time the fault happens `uloop.run()` is not the frame
the fault is in.

## Structuring error handling

Three habits cover most of what ucode needs.

**Test the return value of the modules, catch the things that compile.** A script that opens files checks
`null`; a script that parses text it did not write wraps `json()` in `try`. Mixing the two — wrapping
`open()` in `try`, or testing `json()` for `null` — produces code that silently does nothing on the
failure path, since neither call fails the other way.

**Keep `try` blocks small.** The `catch` cannot tell which line raised without consulting the stack
trace, so a block that parses, validates and writes three files in one `try` has one handler for three
unrelated failures. `e.stacktrace[0].line` and `.context` exist precisely so that the small-block version
can name the failure and the big-block version cannot be bothered to.

**Turn the module style into exceptions when the normal path wants them.** A helper that must not continue
on failure can raise what the module reported, which is the one place where the two conventions meet:

```ucode
import { readfile, error as fserror } from "fs";

function must_read(path) {
    let data = readfile(path);

    if (data === null) {
        die(sprintf("cannot read %s: %s", path, fserror()));
    }

    return data;
}

try {
    must_read("/definitely/not/here");
} catch (e) {
    printf("%s: %s\n", e.type, e.message);
}
```
```text
Error: cannot read /definitely/not/here: No such file or directory
```

## Summary

| Question | Answer |
|---|---|
| Catch syntax | `try { } catch (e) { }`; binding optional; block required; no `finally` |
| Raise | `throw expr;` (or bare `throw;`), `die(value)`, or `assert(cond[, msg])` |
| Caught value | object with `type`, `message`, `stacktrace` |
| `type` values | `Error`, `Type error`, `Reference error`, `Syntax error`, `Runtime error` |
| `stacktrace[i]` | `{ filename, line, byte, statement, function, context }`, innermost first |
| Renders as | its message (`%s`, `+`, `%J` all give the message) |
| Uncaught status | 254; a compilation failure of the main script is 255 |
| `exit()` | terminates, is not catchable |
| System modules | return `null` and remember a message for `error()`, which is consume-once |
| `require`, `loadfile`, `loadstring`, `include` | raise a catchable `Runtime error` |
| Callbacks | propagate to the caller; inside `uloop`, to `uloop.guard()` |
