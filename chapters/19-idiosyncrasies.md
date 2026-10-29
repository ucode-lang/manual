# Idiosyncrasies

ucode looks like JavaScript, was deliberately influenced by Lua, is written in C for a
place where you count bytes and kilobytes, and refuses to be either language. Most of
its differences from those languages follow from one decision — keep the surface small
enough to fit in a router — and the rest from choices particular to ucode. They are set
out here rather than left to be discovered.

This chapter is a checklist. Each entry states the behaviour, names what a newcomer
would have expected, and points at the chapter that treats the subject properly.

## Numbers do integer things

**Integer division truncates.** `7 / 2` is `3`, and `-7 / 2` is `-3`, because dividing
two integers yields an integer. In JavaScript and Lua 5.3+ you would get `3.5`; to
divide "properly" in ucode, write a double literal on one side: `7.0 / 2`. (Operators,
Values and types.)

**The power operator associates to the left.** `2 ** 3 ** 2` is `64`, not `512`.
JavaScript makes this a syntax error precisely to avoid the ambiguity; ucode picked an
order.

**Unary minus binds tighter than `**`.** `-2 ** 2` is `4`. In JavaScript it is a
syntax error.

**Division by zero is a value, not an error.** `5 / 0` is `Infinity`, `-5.0 / 0` is
`-Infinity` and `0.0 / 0` is `NaN` — the IEEE-754 results, which the integer path
reproduces itself. In C this would be a signal and in Python an exception.
`5 % 0` is `NaN`, because `%` goes through `fmod()`. (Operators.)

**Overflow wraps silently.** `2 ** 64` is `0`. There is no widening to double, no
error, no warning.

**Integers come in signed and unsigned flavours.** `type()` says `int` for both, but
`~6` prints `18446744073709551609` and `~6 == -7` is false. An expression whose
operands are all positive may be computed in unsigned arithmetic and can therefore
hold values above `2**63 - 1`; mixing in a negative operand switches back to signed,
and an out-of-range unsigned operand saturates to `INT64_MAX` in the process. This is
the single most unusual thing about ucode's numbers.

**`int()` is decimal-only.** `int("0x1f")` is `0`, not `31`; `int("42abc")` is `42`;
`int("zz")` is `NaN`. Use `hex()` for a hexadecimal numeral; `hexdec()` decodes hex digits into a byte string.

**Integer literals are forgiving, but not JS-forgiving.** `0xff`, `0b1011` and `017`
(octal, fifteen) all work; a literal with a leading zero that cannot be octal falls back
to decimal,
so `08` is eight. `0o17` and `1_000_000` are syntax errors.

**Doubles print shortly.** `3.0` prints `3`, and `0.1 + 0.2` prints `0.3` — the
formatter is not round-trip exact, so do not use printed output to compare floating-
point values bit by bit.

## The syntax you expect is not there

**Semicolons are mandatory.** There is no automatic semicolon insertion:

```ucode
//! expect: syntax
let a = 1
let b = 2
print(a + b, "\n");
```

**`var` does not exist.** Use `let`, `const`, or a bare assignment to create a global.

**`throw` exists, and `try` catches it.** `try`/`catch` catches both interpreter faults and
`throw`; there is no `finally` clause (chapter 14). `throw` is a statement and `die()` is its
function form, so either raises an exception the way any runtime fault does:

```ucode
try {
    throw "no good";
} catch (e) {
    print("caught\n");
}
```
```text
caught
```

There is no `new`, `class`, `extends` or `super`; no `do { … } while (…)`; no labelled
statements; no default parameter values; no getters or setters in object literals; no
`for … of`. Destructuring declarations and assignments do exist (chapter 5). Numeric keys in
object literals are rejected too — `{ 1: "x" }` is a syntax error, while `{ "1": "x" }` is
fine.

Everything still absent from that list has a workaround that takes two lines, which is the
argument for leaving it out.

## Values are not objects

Nothing has methods. Not strings, not arrays, not numbers:

```ucode
let a = [1, 2];

print(a.length, "\n");
```
```text

```

`a.length` is `null` because `length` is a *builtin function* in ucode, not a property,
and a field read never synthesises one. Write `length(a)`. Likewise `push(a, 3)`, not
`a.push(3)`.

```ucode
//! expect: runtime
let a = [1, 2];
print(a.concat([3]), "\n");
```

Calling a non-function raises a `Type error` naming the expression and the value it received, for
example `a.concat` is not a function, got null instead. That is the error you will see most
often in your first week with ucode: it fires for every method call you write out of habit.

Indexing a string raises rather than returning a character:

```ucode
//! expect: runtime
print("hello"[0], "\n");
```

Use `substr("hello", 0, 1)`.

Assigning a named property to an array is silently ignored — no error, no stored
value, because an array's storage holds indexed values only:

```ucode
let a = [1];
a.foo = 1;

printf("keys=[%s] foo=[%s]\n", keys(a), a.foo);
```
```text
keys=[(null)] foo=[(null)]
```

An array has no named keys to list, which is why `keys()` answers `null` rather than an
empty list — a detail worth remembering, since `keys(o)` on a value you *thought* was an
object is a common way to discover it was not.

## `null`, and the missing

**There is no `undefined`.** `null === undefined` is `true`; the token `undefined` is
just an undeclared name, which reads as `null`.

**Reading an undeclared name yields `null`** in default (sloppy) mode. Under `-S` it is
a reference error. **Assigning to an undeclared name creates a global** in sloppy mode
and errors under `-S`.

**A missing object key is `null`**, and so is an out-of-range array index. Negative
array indices count from the end, so `a[-1]` is the last element — and `a[-1] = x`
assigns to the last element rather than creating a key named `-1`.

**`printf()` renders `null` as `(null)` while `print()` renders it as nothing.** The
same missing value therefore looks different depending on which output function you
used:

```ucode
printf("[%s]\n", null);
print("[", null, "]\n");
```
```text
[(null)]
[]
```

**`type(null)` returns `null`**, not the string `"null"`, and there is a tenth type
name beyond the language's nine: handles to files, sockets and ubus connections report
`resource`.

**`delete` works on object keys only.** `delete a[1]` raises a reference error; to
remove an array element use `splice()`.

## Truth

`0` and `""` are false; `[]` and `{}` are true. The first agrees with JavaScript and
differs from Lua, in which every number and string is true; the second agrees with both
Lua and JavaScript, and differs from the shell, where an empty string tests false.

## Functions and closures

**A loop variable is not fresh per iteration.** `for (let i = 0; i < 3; i++)` shares
one `i`, so closures built inside the loop all see its final value:

```ucode
let fs = [];

for (let i = 0; i < 3; i++)
    push(fs, function () { return i; });

print(fs[0](), " ", fs[1](), " ", fs[2](), "\n");
```
```text
3 3 3
```

JavaScript would print `0 1 2`. If you need per-iteration capture, pass the value as an
argument to an immediately-invoked function.

**Tail calls are optimised.** A self-recursive call in tail position does not grow the
stack, so an accumulator-style factorial runs to `100000`. Move the same call out of
tail position and you get `Too much recursion` after a few thousand frames.

**`this` is only bound by method calls.** In a plain function it is `null`. Arrow
functions capture `this` lexically, which means an arrow written in an object literal
sees `null` — it takes `this` from the surrounding script, not from the object:

```ucode
let o = {
    tag: "T",
    arrow: () => "[" + this + "]",
    fn: function () { return "[" + this.tag + "]"; }
};

print(o.arrow(), " ", o.fn(), "\n");
```
```text
[null] [T]
```

There is no `Function.prototype.call`, but there is a `call()` builtin with the same
purpose and a wider remit: `call(fn, this, scope, ...args)` lets you replace both the
receiver and the global scope the function sees.

## Objects and prototypes

**Object key order is insertion order**, and `keys()` and `values()` follow it. This is
a guarantee, not an accident, and it is what makes ucode comfortable for generating
configuration files where line order matters.

**Keys are strings, and a key containing a NUL byte is truncated at that byte** — the
dictionary is keyed by C strings, so `"a\0b"` and `"a\0c"` are the same key. And a key
that is not a string at all is coerced, or dropped: storing under `null` silently
stores nothing.

**`in` follows the prototype chain; `keys()` does not.** An inherited method makes
`"method" in o` true while staying out of `keys(o)`.

**Metamethods are looked up starting at the prototype, never on the object itself.** An
own `__get__` property is plain data. This is deliberate and is explained in Prototypes
and metamethods; the practical rule is "to customise an object, give it a prototype".

**Dereferencing through a missing value raises.** `o.a.b` when `o.a` is `null` is a
reference error, not `null`. Use `o.a?.b`.

## Strings and patterns

Strings are byte strings. `length("héllo")` is `6`, and `substr()` can cut a UTF-8
sequence in half. There is no character type.

**`match()` with a plain string pattern returns `null`.** A pattern must be a regexp
value:

```ucode
print("[", match("abcabd", "b"), "] [", match("abcabd", regexp("b")), "]\n");
```
```text
[] [[ "b" ]]
```

The result of a successful match is an array whose first element is the whole match and
whose remaining elements are the capture groups; with the `g` flag you get an array of
those arrays. `replace()` replaces every occurrence, not just the first, and `split()`
with a limit keeps the *remainder* of the string in its last element rather than
discarding it: `split("a,b,,c", ",", 3)` gives `["a", "b", ",c"]`.

`wildcard(subject, pattern)` is a glob matcher; neither JavaScript nor
Lua has one — the reason it exists is visible in every firewall4-style config generator.

## JSON

`json` is a *function*, not a module, and there is no `json.parse` or
`json.stringify`:

```ucode
let o = json("{\"a\": 1}");
print(o.a, " ", sprintf("%J", o), "\n");
```
```text
1 { "a": 1 }
```

Parsing is `json(text)` — or `json(handle)` to parse a stream incrementally — and
serialising is `sprintf("%J", value)`. Malformed input raises a syntax error, which is
catchable.

## Modules

`import fs from "fs"` does not work: the standard modules have no default export. The
form that does is

```ucode
import * as fs from "fs";

print(type(fs), " ", type(fs.open), "\n");
```
```text
object function
```

`require()` loads ucode scripts, not built-in C modules; `require("json")` fails because
`json` is a core function. The globals `modules`, `REQUIRE_SEARCH_PATH` and `global` are
provided by the interpreter (`vm.c:148-160`).

## Errors

Runtime errors are exceptions, and they carry a type: type errors, reference errors,
runtime errors, syntax errors, and the user-raised kind from `die()`. All are catchable
with `try`/`catch`, including errors raised inside builtins. The interpreter's exit
status distinguishes a syntax error (255) from a runtime error (254) from a script's own
`exit(n)` — which is why a wrapper script must check the status rather than assume zero.

## Where you came from

If you write **Lua**: forget `pairs`, `ipairs`, `setmetatable`, `#t`, `..`, `~=` and
`self`. `keys()` and `values()` replace `pairs`, `length()` replaces `#`, `+`
concatenates strings, `!=` is inequality, and metamethods go in the *prototype*, not in
a metatable argument. There is no coroutine, and `string.format` becomes `sprintf`.

If you write **JavaScript**: forget methods on values, `for…of`, default parameters, `class`,
`Array.isArray`, template tag functions (template *literals* do exist, chapter 9), automatic
semicolon insertion, and `>>>`. Destructuring and `typeof` exist, but `typeof null` is `null`
rather than `"object"`, and a destructuring default applies to `null` rather than `undefined`.
`throw` exists and `try`/`catch` catches it; throwing a caught exception object preserves its
category and stacktrace, while passing only its message to `die()` does not. Integer division
truncates — `7 / 2` is `3` — and a double operand lifts only the operation it is an operand of,
not the value, so `4 / 3 * 1.0` is `1.0`; `==` on arrays and objects compares identity, as in
JavaScript, not contents (chapter 6).

If you write **shell**: `system()` returns the command's exit status as an integer, not
its output. To capture output, use `fs.popen()` and read from the handle. Both
`system()` and `fs.popen()` take an argument array as an alternative to a shell command
string, which is the safer form whenever part of the command comes from outside the script. `$?`-style truthiness does not exist, and `0` means false in ucode where it
means success in shell — the single most dangerous one-line difference in this book.

**Destructuring exists.** `let [a, b] = pair;` and `let {x, y} = obj;` are accepted, as are
assignment patterns and rest elements. Unlike JavaScript, a default applies to a `null` value
rather than an `undefined` one, and an object pattern at the start of a statement needs
parentheses. The older idiom of indexing the result still works:

```ucode
const parts = split("eth0.1:1500", ":");
const [name, mtu] = parts;

printf("name=%s mtu=%s\n", name, mtu);
```
```text
name=eth0.1 mtu=1500
```

Functions that return two values still hand back an array; destructuring names the positions,
and indexing names them by hand. Chapter 5 gives the full pattern syntax.
