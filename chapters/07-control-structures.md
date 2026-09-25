# Control structures

ucode's control structures are the C family ones — `if`, `while`, `for`, `switch` — with a couple of
differences worth knowing up front: `for ... in` iterates containers, `switch` compares strictly and
falls through like C's, and every block-taking statement has a second spelling with a colon and a
terminator keyword, designed for templates:

```ucode
let ports = [22, 80, 443];

for (let p in ports) {
	if (p < 1024) {
		printf("%d is privileged\n", p);
	}
}

if (length(ports) == 0):
	print("nothing to do\n");
endif
```
```text
22 is privileged
80 is privileged
443 is privileged
```

## Truth and control flow

Every control structure tests its condition the same way, and the values that test false are
`null`, `false`, the number `0` (`0.0` included) and the empty string `""`. Everything else —
including empty containers, the string `"0"`, and objects — tests true:

```ucode
for (let v in [0, 0.0, "", null, false, [], {}, "0", 1]) {
	printf("%J -> %s\n", v, v ? "true" : "false");
}
```
```text
0 -> false
0.0 -> false
"" -> false
null -> false
false -> false
[ ] -> true
{ } -> true
"0" -> true
1 -> true
```

Because a condition is an ordinary expression, an assignment can stand in it. ucode has no
"assignment inside a condition" warning, and no declarations are allowed there — `if (let x = 5)` is
a syntax error:

```ucode
let line = "hello";

if (line = "yes") {
	printf("assigned, and truish: %s\n", line);
}
```
```text
assigned, and truish: yes
```

## Conditional execution

The `if` statement takes a condition in parentheses, a block, and optional `else if` and `else`
branches. When a branch is a single statement the braces may be left out — but then only that one
statement belongs to the branch:

```ucode
function grade(n) {
	if (n >= 90)
		return "A";
	else if (n >= 80)
		return "B";
	else
		return "C";
}

printf("%s %s %s\n", grade(95), grade(85), grade(10));
```
```text
A B C
```

A conditional expression is available as `?:`, and unlike `if` it accepts expressions only; it is
covered in chapter 6.

## Loops

`while` tests before each iteration; `for` has the C form, with an initializer, a condition and a
post statement:

```ucode
let i = 0;

while (i < 3) {
	printf("%d ", i);
	i++;
}

for (let j = 0, n = 3; j < n; j += 1) {
	printf("[%d]", j);
}

printf("\n");
```
```text
0 1 2 [0][1][2]
```

The initializer of a `for` loop declares its variables in the loop's own scope, so `j` above is not
visible after the loop, and the same name can be reused by a second loop. Any of the three `for`
clauses may be empty; `for (;;)` loops until something `break`s out of it:

```ucode
let n = 0;

for (;;) {
	n++;

	if (n > 2) {
		break;
	}
}

printf("n=%d\n", n);
```
```text
n=3
```

There is no `do ... while` — a loop whose body must run at least once is written as
`while (true) { ... }` with a `break`, or as a `for` loop.

## Iterating containers

`for ... in` walks a container. Its meaning depends on the kind of container, and on how many loop
variables are declared:

| Written | Iterates over |
|---|---|
| `for (let v in array)` | the values, in index order |
| `for (let i, v in array)` | the index in `i`, the value in `v` |
| `for (let k in object)` | the key names, in insertion order |
| `for (let k, v in object)` | the key in `k`, the value in `v` |
| `for (let v in string)` | nothing at all |
| `for (let v in null)` | nothing at all |

```ucode
for (let v in [10, 20]) {
	printf("%J ", v);
}

for (let i, v in [10, 20]) {
	printf("%d:%J ", i, v);
}

for (let k, v in { lan: "eth0", wan: "eth1" }) {
	printf("%s=%J ", k, v);
}

printf("\n");
```
```text
10 20 0:10 1:20 lan="eth0" wan="eth1"
```

Strings are not iterable; index over them, or `split()` them first:

```ucode
let s = "abc";

for (let i = 0; i < length(s); i++) {
	printf("%s ", substr(s, i, 1));
}

printf("\n");

for (let part in split("a:b:c", ":")) {
	printf("%s ", part);
}

printf("\n");
```
```text
a b c
a b c
```

Walking an array keeps up with modifications made during the walk, because iteration works by index
against the live array. Adding elements while iterating therefore extends the walk, and removing
the element just visited makes the next iteration skip one:

```ucode
let a = [1, 2, 3];
let seen = [];

for (let v in a) {
	push(seen, v);

	if (length(a) < 6) {
		push(a, v * 10);
	}
}

printf("seen=%J final=%J\n", seen, a);
```
```text
seen=[ 1, 2, 3, 10, 20, 30 ] final=[ 1, 2, 3, 10, 20, 30 ]
```

Object walks take a snapshot of the key set as they go: a key deleted during the walk is simply not
visited later, and adding keys during a walk is not something to rely on. When a loop both searches
and edits, collect first and apply afterwards:

```ucode
let m = { a: 1, b: 2 };

for (let k in m) {
	printf("visiting %s\n", k);

	if (k == "a") {
		delete m.b;
	}
}

printf("%J\n", m);
```
```text
visiting a
{ "a": 1 }
```

`break` leaves the innermost loop, `continue` starts its next iteration. Both are checked
statically: `break` must sit lexically inside a loop or a `switch`, and `continue` inside a loop, so
neither can be used to escape from a callback — a `return` from the callback, or a flag variable, is
the way to stop a walk that a function performs for you:

```ucode
let found = null;

for (let v in [1, 2, 3, 4]) {
	if (v == 2) {
		found = v;
		break;
	}
}

printf("found=%J\n", found);
```
```text
found=2
```

Loops have no labels, so leaving two loops at once needs a helper function (whose `return` exits all
of them) or a condition on the outer loop:

```ucode
function first_pair(list, test) {
	for (let a in list) {
		for (let b in list) {
			if (test(a, b)) {
				return [a, b];
			}
		}
	}

	return null;
}

printf("%J %J\n", first_pair([1, 2, 3], (a, b) => a * b > 4), first_pair([1, 2], (a, b) => false));
```
```text
[ 2, 3 ] null
```

## Switch

`switch` compares the subject against each `case` label with **strict** equality — the `===`
comparison of chapter 6 — so a string label never matches a number subject. Execution enters at the
matching label and runs on through the following labels until a `break`, which is C's fallthrough:

```ucode
function describe(v) {
	let out = [];

	switch (v) {
		case 1:
			push(out, "one");
		case 2:
			push(out, "two");
			break;
		case "3":
			push(out, "three");
			break;
		default:
			push(out, "other");
	}

	return out;
}

printf("%J %J %J %J\n", describe(1), describe(2), describe("3"), describe(3));
```
```text
[ "one", "two" ] [ "two" ] [ "three" ] [ "other" ]
```

`default` may appear anywhere among the labels and is itself subject to fallthrough, and several
`case` labels may share one body by writing them consecutively:

```ucode
function classify(v) {
	switch (v) {
		case 2: case 3: case 5: case 7:
			return "small prime";
		default:
			return "not a small prime";
	}
}

printf("%s %s\n", classify(5), classify(8));
```
```text
small prime not a small prime
```

Inside a loop, `break` in a `switch` leaves the `switch` only, while `continue` skips to the next
loop iteration — the loop is not affected by the `switch` ending:

```ucode
let log = [];

for (let v in [1, 2, 3, 4]) {
	switch (v) {
		case 2:
			continue;
		case 3:
			break;
	}

	push(log, v);
}

printf("%J\n", log);
```
```text
[ 1, 3, 4 ]
```

## The alternative block syntax

Every block-taking statement except `switch` has an alternative spelling: a colon where the opening
brace would be, and a terminator keyword where the closing brace would be. The terminators are
`endif`, `endwhile`, `endfor` and `endfunction`, and `if` chains gain a single-word `elif`:

```ucode
let x = 5;

if (x == 0):
	print("zero\n");
elif (x == 5):
	print("five\n");
else
	print("another value\n");
endif

let i = 0;

while (i < 2):
	printf("%d ", i);
	i++;
endwhile

for (let v in ["a", "b"]):
	printf("%s ", v);
endfor

function double(v):
	return v * 2;
endfunction

printf("\n%d\n", double(21));
```
```text
five
0 1 a b
42
```

The statements inside such a block are ordinary statements and need their semicolons; it is only the
braces that the colon and terminator replace. Note that `else` takes no colon, that `switch` has no
alternative form, and that `elif` belongs to this syntax and cannot be used where braces are used —
`if (c) { … } elif (c2) { … }` is a syntax error, and the braced chain is spelled `else if`.

The reason for the second syntax is templating. A template file interleaves markup with ucode
delimited by `{% … %}`, in which braces already carry meaning, so the block statements are written
with colons and terminators instead:

```text
{% if (length(ifaces) > 0): %}
iface count: {{ length(ifaces) }}
{% else %}
no interfaces
{% endif %}
```

The template renderer itself is chapter 16; the block syntax is ordinary ucode and can be used in
plain scripts, as above — most code uses braces, and mixing the two styles within one statement is
not possible.
