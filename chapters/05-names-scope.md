# Names, scope and bindings

## Identifiers

An identifier is made of ASCII letters, digits and the underscore, and may not start with a digit.
There is no `$`, and non-ASCII characters are not identifier characters — a name is a run of bytes,
and the lexer refuses anything outside its alphabet:

```ucode
let _private = 1, max_lease_count = 2, ifname2 = 3;

printf("%d %d %d\n", _private, max_lease_count, ifname2);
```
```text
1 2 3
```

The following words are reserved and cannot be used as names:

```text
break   case    catch   const   continue  default  delete  else
elif    endfor  endif   endwhile  endfunction  export  false  for
function  if    import  in      let       null     return  switch
this    throw   true    try     typeof    while
```

Case matters: `if_`, `IF`, `If` and `ifname` are all ordinary names.

```ucode
let If = 1, IF_ = 2, ifname = 3;

printf("%d %d %s\n", If, IF_, ifname);
```
```text
1 2 3
```

## Bindings

A binding is introduced by `let`, `const` or `function`. `let` may be left without a value, in
which case the name holds `null`; several names may be declared in one statement:

```ucode
let a;
let b = 2, c = "three";

printf("%J %d %s\n", a, b, c);
```
```text
null 2 three
```

`const` requires an initializer, and rebinding the name is refused — by the compiler, so the program
does not run at all:

```ucode
const limit = 1500;

printf("%d\n", limit);
```
```text
1500
```

```ucode
//! expect: syntax
const limit = 1500;
limit = 9000;
```

A constant protects the binding, not the value behind it. An object or array held in a `const` stays
as mutable as any other:

```ucode
const ports = [80, 443];

push(ports, 8080);
ports[0] = 8000;
printf("%J\n", ports);
```
```text
[ 8000, 443, 8080 ]
```

A `function` declaration binds the name to the function; that binding is writable and may be
re-declared, which is what makes monkey-patching possible. `function name;` — a forward declaration —
is the opposite case: the binding becomes a constant that only a definition may fill. Chapter 8
covers both.

Declaring a name a second time in the same scope is accepted, and the later declaration wins. This
holds for `let` and `const` alike, and for a `let`/`const` over a function declaration (strict mode
rejects it):

```ucode
let mode = "fast";
let mode = "safe";

printf("%s\n", mode);
```
```text
safe
```

The exception is a name that was forward-declared with `function`: after `function foo;`, a `let
foo`, a `const foo`, a second `function foo;` or a second definition of `foo` are all syntax errors
(chapter 8).

`delete` removes object properties, not bindings — naming a variable is a syntax error:

```ucode
let temp = { a: 1 };

printf("%J %J\n", delete temp.a, temp);
```
```text
true { }
```

## Destructuring

`let` and `const` accept array and object patterns, and the same patterns can stand on the left of an
assignment. A pattern is built from assignment targets: names, members, nested patterns, holes, default
values, computed keys and rest elements.

```ucode
let [a, b] = [1, 2];
const { x, y: z, w = 5 } = { x: 10, y: 20 };
let [p, [q, r = 7], , s] = [1, [2], 3, 4];

printf("%d %d\n", a, b);
printf("%d %d %d\n", x, z, w);
printf("%d %d %d %d\n", p, q, r, s);
```
```text
1 2
10 20 5
1 2 7 4
```

A default applies when the loaded value is `null`, and may refer to an earlier binding in the same
pattern:

```ucode
let [a = 1, b = a + 1] = [];
let [c = 1, d = 2] = [null, 0];

printf("%d %d %d %d\n", a, b, c, d);
```
```text
1 2 1 0
```

A hole skips an array element; a rest element collects what is left of the container:

```ucode
let [a, ...r] = [1, 2, 3, 4];
let { b, ...o } = { b: 1, c: 2, d: 3 };

printf("%d %J %d %J\n", a, r, b, o);
```
```text
1 [ 2, 3, 4 ] 1 { "c": 2, "d": 3 }
```

An assignment pattern evaluates to the assigned value and may target variables, members or array items:

```ucode
let m, n, o = {}, arr = [1, 2, 3];

[m, n] = [3, 4];
[o.a, o["b"], arr[1]] = [10, 20, 30];
({ m, n: o.k = 99 } = { m: "M" });
let v = [m, n] = [8, 9];

printf("%d %d %J %J %J\n", m, n, o, arr, v);
```
```text
8 9 { "a": 10, "b": 20, "k": 99 } [ 1, 30, 3 ] [ 8, 9 ]
```

An object pattern at the start of a statement has to be parenthesised, because `{` would otherwise open
a block. The initializer is evaluated first, then the targets and their loaded values in source order.
A declared name is not available inside its own pattern's initializer:

```ucode
//! expect: syntax
let [a] = a;
```

## Scope

Bindings belong to the innermost enclosing block — the braces of a function body, a conditional, a
loop, or a bare block — and are invisible outside it. An inner block may shadow an outer name; the
outer binding is untouched and remains visible to code outside the shadow:

```ucode
let scope_name = "outer";

function show() {
	let scope_name = "inner";

	return scope_name;
}

{
	let scope_name = "block";
	printf("%s\n", scope_name);
}

printf("%s %s %s\n", scope_name, show(), scope_name);
```
```text
block
outer inner outer
```

Function parameters are bindings of the function's own scope, and the loop variables of a `for`
header belong to the loop — two loops in one function can reuse the same name, and neither leaks
out:

```ucode
function twice(list) {
	let out = [];

	for (let i = 0; i < length(list); i++) {
		push(out, list[i]);
	}

	for (let i = length(list) - 1; i >= 0; i--) {
		push(out, list[i]);
	}

	return out;
}

printf("%J %J\n", twice([1, 2]), (function () { try { return i; } catch (e) { return null; } })());
```
```text
[ 1, 2, 2, 1 ] null
```

A function declared inside a block or inside another function is scoped to it (chapter 8), which
means the same name can serve as a private helper at several levels:

```ucode
function outer() {
	function helper() { return "outer helper"; }

	function inner() {
		function helper() { return "inner helper"; }

		return helper();
	}

	return [helper(), inner()];
}

printf("%J\n", outer());
```
```text
[ "outer helper", "inner helper" ]
```

## Closures and upvalues

A function refers to the bindings of the scopes around it, not to copies of their values at the
moment the function was created. Reads and writes are shared with everyone else who sees that
binding, and they stay shared for as long as the function lives — which is why the same name can be
read through a closure after the code that created it finished:

```ucode
let counter = 0;

function bump() {
	counter = counter + 1;

	return counter;
}

bump();
bump();
printf("%d\n", counter);
```
```text
2
```

Holding the state inside a function, rather than at the top level, is the standard way to make a
private variable:

```ucode
function make_gate(name) {
	let passes = 0;

	return {
		through: function () { passes++; return [name, passes]; },
		count: () => passes
	};
}

let gate = make_gate("wan");

gate.through();
gate.through();
printf("%J %J\n", gate.through(), gate.count());
```
```text
[ "wan", 3 ] 3
```

The one subtlety is the `for` header variable: it is a single binding for the whole loop, so
closures created in the body share it and see the value the loop finished with. A binding declared
inside the body is created fresh by each iteration:

```ucode
let from_header = [], from_body = [];

for (let i = 0; i < 3; i++) {
	let snapshot = i;

	push(from_header, () => i);
	push(from_body, () => snapshot);
}

printf("%J %J\n", map(from_header, (f) => f()), map(from_body, (f) => f()));
```
```text
[ 3, 3, 3 ] [ 0, 1, 2 ]
```

## Before the declaration

One difference from JavaScript: ucode has no hoisting. A binding is not known before its
declaration statement, so what a read of the name before that resolves to depends on strict
mode. Outside strict mode the read falls through to the global object, finds nothing there,
and returns `null`, as if the name were undeclared:

```ucode
printf("%J ", value);

let value = 42;

printf("%J\n", value);
```
```text
null 42
```

In strict mode (`-S`), the same read is a `Reference error` naming the variable, and the program
stops:

```console
$ ucode -S -e 'printf("%.J\n", x)'
Reference error: access to undeclared variable x
In [-e argument], line 1, byte 17:

 `printf("%.J\n", x)`
  ~~~~~~~~~~~~~~~~^~
```

The same applies to reading a name inside its own declaration — the difference is that the
compiler catches this at compile time and rejects the program, in either mode, so no `try`
can catch it. A name may not be referenced inside its own initializer, not even from a function
that would run later:

```ucode
//! expect: syntax
let node = {
	toString: () => node
};

print(node);
```

The message is `Can't access lexical declaration 'node' before initialization`. Declaring the
name first and assigning afterwards moves the reference out of the initializer (chapter 8 uses
the same technique to let a published object call back into itself).

## The global object

Names that no lexical binding provides are looked up in the **global object**, reachable under its
own name `global`. It holds the builtin functions and constants, and it is where a name that has
never been declared ends up living. A lookup that finds nothing answers `null`, so reading an
undeclared name is a perfectly ordinary `null`, not an error — the error comes when the result is
used as something it is not:

```ucode
printf("%J\n", definitely_not_declared);
printf("%J\n", (function () { try { return definitely_not_declared.field; } catch (e) { return "error: " + e; } })());
```
```text
null
"error: left-hand side expression is null"
```

A caught exception carries the message on its own; the `Reference error:` prefix seen above is part of
how an *uncaught* error is reported, not part of the message (chapter 14).

Assigning to an undeclared name creates a key on the global object, from inside a function as much
as at the top level (strict mode refuses both the read and the write):

```ucode
function remember() {
	remembered = "value";
}

remember();
printf("%J %J\n", remembered, exists(global, "remembered"));
printf("%J\n", delete global.remembered);
printf("%J\n", exists(global, "remembered"));
```
```text
"value" true
true
false
```

The reverse does not hold: a top-level `let`, `const` or `function` declaration is a binding of the
script's outermost lexical scope, **not** a key of the global object. Two scripts therefore cannot
step on each other's top-level names, and `keys(global)` shows only what the interpreter installed
plus what was assigned without declaring:

```ucode
let top_level = 1;
implicit_global = 2;

printf("%J %J\n", exists(global, "top_level"), exists(global, "implicit_global"));
```
```text
false true
```

`global` itself is an ordinary object with the usual key operations available, and it refers to
itself under `global.global`. Besides the functions of chapter 19 and following, it carries a few
names of interest to the embedding and module machinery — `ARGV`, `REQUIRE_SEARCH_PATH`, `modules`,
`NaN` and `Infinity`:

```ucode
printf("%J %J %J\n", global.global == global, type(global.print), length(keys(global)) > 50);
printf("%J %J\n", type(ARGV), type(REQUIRE_SEARCH_PATH));
```
```text
true "function" true
"array" "array"
```

To ask whether a name exists rather than read it, use `exists(global, name)`. Note the difference to
the `in` operator, which also consults prototype chains that `exists()` ignores, and to `rawget()`,
which follows the prototype chain but skips `__get__` metamethods (chapter 12):

```ucode
let base = { shared: 1 };
let derived = proto({}, base);

printf("%J %J %J\n", exists(derived, "shared"), "shared" in derived, rawget(derived, "shared"));
```
```text
false true 1
```

Code that runs through `call()` gets a global environment of its own, and a module or a template has
its own scope as well; in all three cases the surrounding globals are inherited unless explicitly
replaced. Chapters 8, 16 and 17 deal with each.

## Strict mode

The rules above are the permissive ones. Two switches turn them off: the `-S` option, which compiles
every source of a run strictly, and a `"use strict";` pragma, which strictens the function it
appears in. Strictness is lexical — a nested function inherits it — and since the top level of a file
is itself a function body, a pragma in the first line strictens the whole file.

Strict mode changes four things, and nothing else:

| Permissive | Strict |
|---|---|
| reading an undeclared name answers `null` | `Reference error: access to undeclared variable X` |
| assigning to an undeclared name creates a global | the same reference error |
| `++`/`--` on an undeclared name creates a global | the same reference error |
| re-declaring a name in the same scope | `Syntax error: Variable 'x' redeclared` |

```ucode
"use strict";

let counter = 0;
counter++;

printf("%J %J\n", counter, (function () { try { return counter2; } catch (e) { return "error: " + e; } })());
```
```text
1 "error: access to undeclared variable counter2"
```

The pragma is recognised only as the first statement of a body. Anywhere else — after another
statement, or as the first thing inside a plain block — it is an ordinary string expression with no
further meaning:

```ucode
let prepared = 1;
"use strict";

printf("%J\n", still_permissive);
```
```text
null
```

The reference errors are ordinary exceptions, so a `try` block sees them like any other (chapter 14),
including from inside a callback:

```ucode
"use strict";

function lookup(name) {
	try {
		return config_for[name];
	} catch (e) {
		return "default";
	}
}

printf("%s\n", lookup("lan"));
```
```text
default
```

Compiling at run time takes the same switch as a member of the parse configuration object accepted by
`loadstring()` and `loadfile()` (chapter 20), and the C API's script configuration carries the
equivalent `strict_declarations` field (chapter 41 onward). In a template, the pragma goes in the
first `{% ... %}` block that opens the file.

What strict mode does *not* touch is everything else in this chapter: a constant's value stays
mutable, `delete` still cannot remove a binding, a binding is still visible from the top of its block
before its declaration runs, and `global` remains a rebindable name.
