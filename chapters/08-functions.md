# Functions

Functions are ordinary values in ucode. They can be stored in variables and containers, passed to
and returned from other functions, and created at run time. There is a single callable kind —
there are no classes, no constructors and no bound method objects — and three ways to write one:
a declaration, a function expression and an arrow function:

```ucode
function add(a, b) { return a + b; }

let sub = function (a, b) { return a - b; };
let mul = (a, b) => a * b;

printf("%J %J %J\n", add(1, 2), sub(5, 3), mul(3, 4));
printf("%s %s\n", type(add), type(mul));
```
```text
3 2 12
function function
```

A function value knows nothing about its own source: printing one yields a placeholder built from
its name, and functions carry no properties — an attempt to store one is a type error:

```ucode
function named() { return 1; }

printf("%s\n", sprintf("%s", named));
printf("%J\n", (function () { try { named.tag = 1; return named.tag; } catch (e) { return "error: " + e; } })());
```
```text
function named() { ... }
"error: attempt to set property on closure value"
```

Two function values are equal only if they are the same function; two separately written functions
with identical bodies are not:

```ucode
function f() { return 1; }

printf("%J %J\n", f == f, f == function () { return 1; });
```
```text
true false
```

Since functions are not containers, `length()` and `keys()` have nothing to say about them and
return `null`. An anonymous function can be called immediately after writing it, which is the usual
way to give a block of code its own scope:

```ucode
let secret = (function () {
	let hidden = 42;

	return function () { return hidden; };
})();

printf("%J\n", secret());
```
```text
42
```

## Arguments

A function receives the arguments it declared; missing ones are `null` and extra ones are
discarded. There is no `arguments` object — an undefined name simply reads as `null`:

```ucode
function two(a, b) { return [a, b]; }

printf("%J %J\n", two(1), two(1, 2, 3));
printf("%J\n", arguments);
```
```text
[ 1, null ] [ 1, 2 ]
null
```

There are no default parameter values; a parameter with a default is given one in the body, where
`??` distinguishes a missing argument from a `0` or `""` one:

```ucode
function repeat(s, n) {
	n = n ?? 2;

	return join("", map([0, 1], (i) => i < n ? s : ""));
}

printf("%s %s\n", repeat("ab"), repeat("ab", 1));
```
```text
abab ab
```

A final rest parameter collects whatever is left, and spread syntax passes a container's elements as
separate arguments. A rest parameter has to be the last one:

```ucode
function collect(first, ...rest) { return [first, rest]; }

printf("%J\n", collect(1, 2, 3));
printf("%J\n", collect(...[9, 8, 7]));
```
```text
[ 1, [ 2, 3 ] ]
[ 9, [ 8, 7 ] ]
```

Spread works on any iterable value and raises on anything else:

```ucode
printf("%J\n", (function () { try { let f = (a) => a; return f(...5); } catch (e) { return "error: " + e; } })());
```
```text
"error: (5) is not iterable"
```

## Declarations are not hoisted

A function is not visible before its declaration. The name exists from the declaration statement
onwards, in the enclosing block's scope, and calling it earlier is a type error:

```ucode
printf("%J\n", (function () {
	try {
		return later();
	}
	catch (e) {
		return "error: " + e;
	}
})());

function later() { return "defined"; }
```
```text
"error: `later` is not a function, got null instead"
```

Functions declared inside a block are local to it, and a function declared inside a function is
local to that function:

```ucode
function outer() {
	function inner() { return "inner"; }

	return inner();
}

printf("%J %J\n", outer(), (function () { try { return inner(); } catch (e) { return "error: " + e; } })());
```
```text
"inner" "error: `inner` is not a function, got null instead"
```

A name that a later declaration will fill in can be announced ahead of time with a **forward
declaration** — `function` followed by a name and a semicolon. It behaves much like `let name;`,
with the constraint that the binding is then a constant: only a function definition may give it a
value.

```ucode
function is_even;
function is_odd;

function is_even(n) {
	if (n == 0) {
		return true;
	}

	return is_odd(n - 1);
}

function is_odd(n) {
	if (n == 0) {
		return false;
	}

	return is_even(n - 1);
}

printf("%J %J %J\n", is_even(0), is_even(10), is_odd(11));
```
```text
true true true
```

The constraints exist so that a forward-declared name cannot be quietly re-bound: after a forward
declaration, assigning to it, incrementing it, declaring it again with `let` or `const`, declaring
it forward twice, defining it twice, or forward-declaring a name that is already defined are all
syntax errors. A function declared the ordinary way has a writable binding and may be redefined:

```ucode
function redef() { return 1; }

redef = function () { return 2; };
printf("%J\n", redef());
```
```text
2
```

Until a forward declaration is filled, its name reads as `null`, so calling it fails the same way
calling any non-function does — with a type error, not with a message about the missing definition.

## Closures

A function keeps the scope it was written in alive, and reads and writes of the enclosing variables
are shared with whoever else sees that scope:

```ucode
function counter() {
	let n = 0;

	return function () { return ++n; };
}

let c = counter();

printf("%d %d %d\n", c(), c(), c());
```
```text
1 2 3
```

One detail distinguishes ucode from JavaScript: a loop variable declared in a `for` header is a
**single** binding, not a fresh one per iteration, so closures made inside a loop all see the value
the loop ended with. Declaring a variable inside the loop body gives each iteration its own:

```ucode
let shared = [], per_iteration = [];

for (let i = 0; i < 3; i++) {
	let copy = i;

	push(shared, () => i);
	push(per_iteration, () => copy);
}

printf("%J %J\n", map(shared, (f) => f()), map(per_iteration, (f) => f()));
```
```text
[ 3, 3, 3 ] [ 0, 1, 2 ]
```

A lexical binding cannot be named inside its own initializer, not even from a closure that would
only run after initialization — the compiler rejects such a program, so this is a compile-time
error, not something a `try` can catch:

```ucode
//! expect: syntax
let self_ref = {
	get: () => self_ref
};

print(self_ref.get());
```

The reported message is `Can't access lexical declaration 'self_ref' before initialization`. The
workaround is to declare the name first and assign afterwards, which puts the definition outside
the initializer:

```ucode
let self_ref = null;

self_ref = {
	get: () => self_ref
};

printf("%J\n", self_ref.get() == self_ref);
```
```text
true
```

## Methods and `this`

A function stored in an object and called with dot syntax is a method, and inside it `this` refers
to the receiving object. In a plain function call — and at the top level of a script — `this` is
`null`. A method that is pulled out of its object loses its receiver and fails when it uses `this`:

```ucode
let host = { name: "router", get() { return this.name; } };
let detached = host.get;

printf("%s\n", host.get());
printf("%J\n", (function () { try { return detached(); } catch (e) { return "error: " + e; } })());
printf("%J\n", this);
```
```text
router
"error: left-hand side expression is null"
null
```

Arrow functions have no `this` of their own; they use the one from the scope they were written in.
That makes them the right choice for callbacks created inside a method, and the wrong choice for
the method itself:

```ucode
let host = { name: "router", names: ["eth0", "eth1"] };

host.describe = function () {
	let me = this;

	return map(this.names, function (n) { return me.name + "." + n; });
};

printf("%J\n", host.describe());
```
```text
[ "router.eth0", "router.eth1" ]
```

`map()` calls the callback without a receiver, so an inner `function` would see `this` as `null`;
capturing `this` in a variable, or writing the callback as an arrow function, are both standard.

## Calling a function value directly

`call()` invokes a function value with an explicit `this`, an explicit global scope, and the
arguments to pass on. Both optional parameters come before the arguments, so a plain invocation
with arguments needs the two `null` placeholders:

```ucode
printf("%J\n", call(function (a, b, c) { return [a, b, c]; }, null, null, 1, 2, 3));
printf("%J\n", call(function () { return this.x; }, { x: 7 }));
```
```text
[ 1, 2, 3 ]
7
```

The third parameter gives the function a different global environment. A plain object is added on
top of the surrounding scope — the function sees the usual globals, with the scope object's own keys
shadowing them — which is a convenient way to inject a value:

```ucode
global.greeting = "hello";

printf("%J %J\n", call(function () { return greeting; }), call(function () { return greeting; }, null, { greeting: "hi" }));
```
```text
"hello" "hi"
```

To get an environment that is truly closed, give the scope object an explicit prototype with
`proto()` (chapter 12) — an explicit prototype replaces the implicit inheritance from the current
scope, so names that are not in the object read as `null`, builtins included. A scope that is
neither an object nor `null` makes `call()` return `null` without invoking anything:

```ucode
global.greeting = "hello";

printf("%J %J\n", call(function () { return greeting; }, null, proto({}, {})), call(function () { return printf; }, null, proto({}, {})));
printf("%J %J\n", call(function () { return x; }, null, proto({ x: 1 }, {})), call(function () { return 1; }, null, 5));
```
```text
null null
1 null
```

## Recursion

A function can call itself by name, whether it was declared, written as a named expression, or forward
declared. The name of a function expression is visible only inside that function:

```ucode
let fact = function self(n) { return n <= 1 ? 1 : n * self(n - 1); };

printf("%J %J\n", fact(5), (function self2(n) { return n <= 1 ? 1 : n * self2(n - 1); })(5));
printf("%J\n", (function () { try { return self(5); } catch (e) { return "error: " + e; } })());
```
```text
120 120
"error: `self` is not a function, got null instead"
```

Whether recursion is bounded at all depends on the shape of the recursive expression:

```ucode
function down(n) { return n <= 0 ? 0 : down(n - 1); }
function count(n, acc) { return n <= 0 ? acc : count(n - 1, acc + 1); }

printf("%J %J\n", down(3000000), count(1000000, 0));
```
```text
0 1000000
```

Both of these return the result of the recursive call unchanged, which makes the call a **tail call**, and
the virtual machine performs a tail call by reusing the current stack frame instead of pushing a new one.
Such functions recurse as deeply as their logic requires and use no extra stack; the frames of completed
calls are gone, so nothing accumulates.

A call whose result is used by an enclosing expression is not a tail call, and those frames do accumulate,
up to a fixed limit of 1000 nested calls:

```ucode
function sum(n) { return n <= 0 ? 0 : n + sum(n - 1); }

try {
    printf("%J\n", sum(10000));
} catch (e) {
    printf("%s: %s\n", e.type, e.message);
}
```
```text
Runtime error: Too much recursion
```

The limit is reported as an ordinary `Runtime error`, so a recursive descent over untrusted depth can be
run under `try`, and the usual remedy is to move the accumulated work into the arguments so that the call
returns directly:

```ucode
function sum(n, acc) { return n <= 0 ? acc : sum(n - 1, acc + n); }

printf("%J\n", sum(10000, 0));
```
```text
50005000
```

Two consequences are worth keeping in mind. A tail-recursive function with no reachable base case runs
indefinitely rather than failing, since nothing grows. And a tail call is recognised only where the call is
the whole returned value: `return f(x);` and `return cond ? f(x) : g(x);` are tail positions, while
`return f(x) + 1;`, `return [f(x)];`, and a call made for its side effect before the `return` are not.

## Functions as data

Because functions are values, the container toolkit of chapter 22 accepts them, and small functions
assemble into larger ones:

```ucode
let ops = {
	double: (n) => n * 2,
	inc: (n) => n + 1
};

let pipeline = [ops.double, ops.inc, ops.double];
let n = 3;

for (let f in pipeline) {
	n = f(n);
}

printf("%d\n", n);
```
```text
14
```

Used as an object key, a function is converted to its string form, like any other non-string key:

```ucode
let f = (x) => x;
let m = {};

m[f] = "value";
printf("%J\n", keys(m));
```
```text
[ "(x) => { ... }" ]
```
