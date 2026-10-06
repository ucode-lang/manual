# Arrays and objects as containers

Chapter 10 and chapter 11 introduced arrays and objects as values; this chapter is about the
functions that move data through them. None of these functions are methods — a string, an array and
an object have no methods at all — they are ordinary builtins that take a container as their first
argument:

```ucode
let hosts = ["router", "switch", "ap"];

printf("%d %s\n", length(hosts), join(",", hosts));
printf("%s\n", join(", ", map(hosts, (h) => uc(h))));
```
```text
3 router,switch,ap
ROUTER, SWITCH, AP
```

The toolkit is small enough to hold in the head: `map`, `filter`, `sort`, `reverse`, `slice`,
`splice`, `push`, `pop`, `shift`, `unshift`, `uniq`, `join`, `keys`, `values`, `exists`, `index`,
`rindex`, `length`, `min`, `max`, `split`, `delete`. There is no `reduce` and no `concat`; a loop
or a spread covers both, and the recipes at the end of the chapter show the idioms.

The full reference for the core builtins is generated from the source and published at ucode-lang.org: *[the core functions reference](https://ucode-lang.org/module-core.html)*.

Two things about this family are worth learning before using it. The first is that a container
function given the wrong kind of value — `map()` on an object, `join()` on an object, `push()` on an
object — returns `null` rather than raising. The second is that some of them modify the container
they are given and some do not, which the table below states for each.

| Function | Signature | Modifies | Returns |
|---|---|---|---|
| `length` | `length(container)` | — | number of elements or characters |
| `map` | `map(array, cb(value, index, array))` | — | new array of results |
| `filter` | `filter(array, cb(value, index, array))` | — | new array of kept elements |
| `sort` | `sort(container[, cb(a, b)])` | yes | the same container |
| `reverse` | `reverse(array)` | — | new array, reversed |
| `slice` | `slice(container, start[, end])` | — | new array or string |
| `splice` | `splice(array, start[, count[, ...values]])` | yes | the same array |
| `push` | `push(array, ...values)` | yes | last value pushed |
| `pop` | `pop(array)` | yes | removed element, `null` if empty |
| `shift` | `shift(array)` | yes | removed element, `null` if empty |
| `unshift` | `unshift(array, ...values)` | yes | last value inserted |
| `uniq` | `uniq(array)` | — | new array, duplicates removed |
| `join` | `join(separator, array)` | — | string |
| `keys` | `keys(object)` | — | new array of key names |
| `values` | `values(object)` | — | new array of values |
| `exists` | `exists(object, key)` | — | boolean |
| `index` / `rindex` | `index(container, needle[, offset])` | — | position or `null` |
| `min` / `max` | `min(a, b, ...)` | — | the smallest/largest argument |

## Mapping and filtering

`map()` builds a new array by applying a function to every element. The function is called with the
value, its index, and the whole array, and may declare as many of those as it needs:

```ucode
import * as math from "math";

let n = [4, 9, 16];

printf("%J\n", map(n, (v) => math.sqrt(v)));
printf("%J\n", map(n, (v, i) => i));
printf("%J\n", map(n, function (v, i, arr) { return v == arr[i]; }));
```
```text
[ 2.0, 3.0, 4.0 ]
[ 0, 1, 2 ]
[ true, true, true ]
```

`filter()` keeps the elements for which the function returns something truish, and renumbers the
result:

```ucode
let ports = [22, 80, 443, 8080];

printf("%J\n", filter(ports, (p) => p < 1024));
printf("%J\n", filter(ports, (p, i) => i % 2 == 1));
```
```text
[ 22, 80, 443 ]
[ 80, 8080 ]
```

"Truish" is the same test `if` uses, so the elements that disappear under a bare identity filter
are `null`, `false`, `0`, `0.0` and `""` — note that the string `"0"` and the empty array survive:

```ucode
printf("%J\n", filter([0, "0", "", [], null, false, 1], (x) => x));
```
```text
[ "0", [ ], 1 ]
```

Neither function works on an object; use `keys()` with a loop or `map()` over `keys()` instead:

```ucode
let conf = { lan: "eth0", wan: "eth1" };

printf("%J %J\n", map(conf, (v) => v), keys(conf));
printf("%J\n", map(keys(conf), (k) => [k, conf[k]]));
```
```text
null [ "lan", "wan" ]
[ [ "lan", "eth0" ], [ "wan", "eth1" ] ]
```

## Sorting

`sort()` sorts in place and returns the array it was given, so the argument and the result are the
same object. Numbers sort numerically, strings bytewise, and arrays element by element:

```ucode
let a = [10, 9, 2];
let b = sort(a);

printf("%J %s\n", a, a == b);
printf("%J\n", sort(["b", "A", "a", "B"]));
printf("%J\n", sort([[2, "z"], [1, "a"]]));
```
```text
[ 2, 9, 10 ] true
[ "A", "B", "a", "b" ]
[ [ 1, "a" ], [ 2, "z" ] ]
```

A comparator may be supplied. It is called with two elements and should return a negative number,
zero or a positive number; anything truish other than zero is taken as "swap", so the difference —
the natural choice in a language whose booleans are numbers — works, and returning `null` leaves
the pair in place:

```ucode
printf("%J\n", sort([1, 3, 2], (x, y) => y - x));
printf("%J\n", sort([1, 3, 2], (x, y) => y > x));
printf("%J\n", sort([2, 1], () => null));
```
```text
[ 3, 2, 1 ]
[ 3, 2, 1 ]
[ 2, 1 ]
```

Sorting objects is supported and sorts their **keys**, values moving with them, which is the way to
get an ordered walk out of an object whose insertion order was wrong:

```ucode
let conf = { wan: "eth1", lan: "eth0" };

sort(conf);
printf("%J %J\n", conf, keys(conf));
```
```text
{ "lan": "eth0", "wan": "eth1" } [ "lan", "wan" ]
```

Sorting values of different types against each other is not meaningful — there is no defined order
between a number and a string — so the result of sorting a mixed array depends on the internals of
the sort. Keep arrays homogeneous, or supply a comparator that projects to a comparable value:

```ucode
let entries = [{ name: "wan", metric: 20 }, { name: "lan", metric: 5 }];

sort(entries, (x, y) => x.metric - y.metric);
printf("%J\n", map(entries, (e) => e.name));
```
```text
[ "lan", "wan" ]
```

Because `sort()` modifies its argument, sorting something you do not own means copying it first.
`slice()` is the copy:

```ucode
let original = [3, 1, 2];
let top = slice(original);

sort(top, (x, y) => y - x);
printf("%J %J\n", original, top);
```
```text
[ 3, 1, 2 ] [ 3, 2, 1 ]
```

## Adding and removing elements

`push()` appends, and answers with the last value it inserted — not with the new length, which is
`length(q)` afterwards. `pop()` and `shift()` remove from the end and from the front respectively,
and answer with the element they removed, or `null` when the array is empty:

```ucode
let q = ["a", "b"];

printf("push -> %J, array %J\n", push(q, "c", "d"), q);
printf("pop -> %J, array %J\n", pop(q), q);
printf("shift -> %J, array %J\n", shift(q), q);
printf("pop on empty -> %J\n", pop(pop(q)));
```
```text
push -> "d", array [ "a", "b", "c", "d" ]
pop -> "d", array [ "a", "b", "c" ]
shift -> "a", array [ "b", "c" ]
pop on empty -> null
```

`unshift()` prepends, and answers the same way `push()` does — with the last value inserted:

```ucode
let q = [1];

printf("unshift -> %J, array %J\n", unshift(q, 5, 6), q);
```
```text
unshift -> 6, array [ 5, 6, 1 ]
```

`splice()` is the general insertion and removal: it starts at an index, removes `count` elements,
and inserts any further arguments there. It returns the array it modified — **not** the elements it
removed, which is the opposite of the convention in JavaScript:

```ucode
let l = [1, 2, 3, 4, 5];
let r = splice(l, 1, 2, "x");

printf("%J %s\n", l, r == l);
printf("%J\n", splice([1, 2], 1, 0, 9, 8));
printf("%J\n", splice([1, 2, 3], 1));
```
```text
[ 1, "x", 4, 5 ] true
[ 1, 9, 8, 2 ]
[ 1 ]
```

With no `count`, everything from the start index to the end goes. A start index past the end does
nothing.

## Copies and sharing

Arrays and objects are references. Assigning one to another name does not copy it, and copying a
container copies the container, not what it holds:

```ucode
let x = [1, [2]];
let y = slice(x);

y[0] = 9;
y[1][0] = 9;
printf("%J %J\n", x, y);
```
```text
[ 1, [ 9 ] ] [ 9, [ 9 ] ]
```

The same holds for objects built with a spread, which is how objects get merged:

```ucode
let defaults = { timeout: 5, retry: { n: 1 } };
let conf = { ...defaults, timeout: 10 };

conf.retry.n = 7;
printf("%J %J\n", conf, defaults);
```
```text
{ "timeout": 10, "retry": { "n": 7 } } { "timeout": 5, "retry": { "n": 7 } }
```

`reverse()` is one of the functions that leaves its argument alone:

```ucode
let a = [1, 2, 3];

printf("%J %J\n", reverse(a), a);
```
```text
[ 3, 2, 1 ] [ 1, 2, 3 ]
```

## Keys, values and membership

`keys()` and `values()` work on objects only; on an array they return `null`, because an array's
indices are not entries. An array has no room for named properties either: writing one is silently
discarded, reading it back answers `null`, and `delete` refuses the array outright. A prototype
carrying `__set__`, `__get__` and `__delete__` is what gives an array named properties — chapter 12:

```ucode
let a = [10, 20];

printf("%J %J %J\n", keys(a), values(a), length(a));
a.note = "extra";
printf("%J %J\n", a.note, length(a));
printf("%J\n", (function () { try { return delete a.note; } catch (e) { return "error: " + e; } })());
```
```text
null null 2
null 2
"error: left-hand side expression is not an object"
```

For objects, `keys()` answers in insertion order, which is the order `for ... in` walks, and both
are unaffected by anything but an explicit `sort()` of the object:

```ucode
let m = { zulu: 1, alpha: 2 };

printf("%J\n", keys(m));
printf("%J\n", values(m));
printf("%J\n", sort({ ...m }));
```
```text
[ "zulu", "alpha" ]
[ 1, 2 ]
{ "alpha": 2, "zulu": 1 }
```

Membership has two spellings, `exists(object, key)` and the `in` operator, and both are object
operations: an array reports `false` even for an index it holds, so ask about array membership
through `index()` or by comparing to `length()`:

```ucode
let m = { lan: "eth0" };
let a = [10, 20];

printf("%J %J\n", exists(m, "lan"), "lan" in m);
printf("%J %J %J\n", exists(a, 0), 0 in a, 0 < length(a));
printf("%J %J\n", index(a, 20) != null, "lan" in a);
```
```text
true true
false false true
true false
```

`exists()`, unlike a direct read, does not consult the prototype chain — the distinction is
chapter 12's.

## One element, or none

`index()` and `rindex()` search arrays and strings and answer with a position, or with `-1`
when the needle is absent (chapter 21). Both take
an optional offset: for `index()` it is where to start looking, for `rindex()` it is the highest
position that will be considered, and a negative offset counts from the end:

```ucode
let a = ["lan", "wan", "lan"];

printf("%J %J\n", index(a, "lan"), rindex(a, "lan"));
printf("%J %J\n", index(a, "lan", 1), rindex(a, "lan", 1));
printf("%J %J\n", index(a, "wlan"), index("hello world", "o", 5));
```
```text
0 2
2 0
-1 7
```

`uniq()` removes consecutive duplicates by value and type, so `1` and `"1"` are both kept:

```ucode
printf("%J\n", uniq([1, "1", 1, 2, null, null]));
```
```text
[ 1, "1", 2, null ]
```

`min()` and `max()` take any number of arguments of any type and return one of them unchanged; they
are not the numeric fast paths, which are `math.fmin()` and `math.fmax()` (chapter 24):

```ucode
printf("%J %J %J\n", min(3, 1, 2), max("a", "b"), min());
```
```text
1 "b" null
```

## Recipes

The functions above compose into most of what a container needs.

The recipes lean on `for ... in`, whose loop variables mean different things for the two container
kinds: over an array one variable receives the **values** and a second receives them alongside
their index, while over an object one variable receives the **keys**. Chunking a list — the shape of
every "process in batches" loop, and the one place an index is wanted:

```ucode
let list = [1, 2, 3, 4, 5];

for (let i, v in list) {
	printf("%d:%d ", i, v);
}

printf("\n");
```
```text
0:1 1:2 2:3 3:4 4:5
```

```ucode
function chunk(list, size) {
	let out = [];

	for (let i = 0; i < length(list); i += size) {
		push(out, slice(list, i, i + size));
	}

	return out;
}

printf("%J\n", chunk([1, 2, 3, 4, 5], 2));
```
```text
[ [ 1, 2 ], [ 3, 4 ], [ 5 ] ]
```

Flattening one level, with no `concat` to reach for:

```ucode
let nested = [[1, 2], [3], [], [4, 5]];
let flat = [];

for (let inner in nested) {
	for (let v in inner) {
		push(flat, v);
	}
}

printf("%J\n", flat);
```
```text
[ 1, 2, 3, 4, 5 ]
```

Grouping, the operation a `GROUP BY` performs, built from a plain object accumulator:

```ucode
let leases = [
	{ ifname: "lan", mac: "aa:bb" },
	{ ifname: "wan", mac: "cc:dd" },
	{ ifname: "lan", mac: "ee:ff" }
];

let by_ifname = {};

for (let lease in leases) {
	let key = lease.ifname;

	if (!exists(by_ifname, key)) {
		by_ifname[key] = [];
	}

	push(by_ifname[key], lease.mac);
}

printf("%J\n", by_ifname);
```
```text
{ "lan": [ "aa:bb", "ee:ff" ], "wan": [ "cc:dd" ] }
```

Counting the same way, and taking the most frequent element:

```ucode
let words = ["eth0", "eth1", "eth0", "eth0", "eth1"];
let counts = {};

for (let w in words) {
	counts[w] = (counts[w] || 0) + 1;
}

let order = sort(keys(counts), (x, y) => counts[y] - counts[x]);

printf("%J %J\n", counts, order[0]);
```
```text
{ "eth0": 3, "eth1": 2 } "eth0"
```

Converting between an object and an array of pairs, which is how an object gets through a function
that only speaks arrays:

```ucode
let m = { a: 1, b: 2 };
let pairs = map(keys(m), (k) => [k, m[k]]);
let back = {};

for (let pair in pairs) {
	back[pair[0]] = pair[1];
}

printf("%J %J\n", pairs, back);
```
```text
[ [ "a", 1 ], [ "b", 2 ] ] { "a": 1, "b": 2 }
```

Merging objects left to right is a spread; merging deeply takes a function, because the spread is
shallow at every level:

```ucode
function merge(base, extra) {
	let out = { ...base };

	for (let k in extra) {
		if (type(out[k]) == "object" && type(extra[k]) == "object") {
			out[k] = merge(out[k], extra[k]);
		}
		else {
			out[k] = extra[k];
		}
	}

	return out;
}

let defaults = { a: 1, nested: { x: 1, y: 2 } };

printf("%J\n", merge(defaults, { b: 2, nested: { y: 9 } }));
printf("%J (unchanged)\n", defaults);
```
```text
{ "a": 1, "nested": { "x": 1, "y": 9 }, "b": 2 }
{ "a": 1, "nested": { "x": 1, "y": 2 } } (unchanged)
```

A max-by-key, which is what `sort()` plus indexing gives you in one line, and a total, which is
what a loop gives you in the absence of `reduce`:

```ucode
let st = [ { name: "eth0", bytes: 120 }, { name: "eth1", bytes: 900 } ];
let best = sort(slice(st), (x, y) => y.bytes - x.bytes)[0];
let total = 0;

for (let s in st) {
	total += s.bytes;
}

printf("%s %d\n", best.name, total);
```
```text
eth1 1020
```

Sparse arrays — those with a hole where no value was ever stored — are read as `null` at the gap,
so `map()` and `filter()` see `null` there and `length()` counts the hole:

```ucode
let a = [1];
a[3] = 4;

printf("%d %J %J\n", length(a), map(a, (v) => v == null ? "-" : v), slice(a));
```
```text
4 [ 1, "-", "-", 4 ] [ 1, null, null, 4 ]
```
