# Arrays

An array in ucode is a dense, ordered list of values with an integer index and a
length. It is not an object with numeric keys; it does not inherit from anything, and
it has no methods — the operations on arrays are the builtin functions `push()`,
`slice()`, `sort()` and their relatives, which take the array as their first argument.

## Literals and indexing

```ucode
let a = [1, "two", null, [3]];

printf("[%s] [%s] [%s]\n", a[0], a[2], a[3][0]);
```
```text
[1] [(null)] [3]
```

Indexing is by integer. Reading outside the populated range yields `null` rather than
raising, which keeps defensive code short:

```ucode
let a = [1, 2];

printf("[%s] [%s]\n", a[5], a[1]);
```
```text
[(null)] [2]
```

**Negative indices count from the end.** This has no equivalent in JavaScript, where
`a[-1]` would set a property named `"-1"`; in ucode it is a real index:

```ucode
let a = [1, 2, 3];

print(a[-1], " ", a[-2], " ", a[-4], "\n");
```
```text
3 2 
```

A negative index too far off the front is simply out of range and reads `null`. The
same holds for assignment, so `a[-1] = 9` overwrites the last element instead of
lengthening the array.

## Growth and holes

Assigning past the end grows the array, filling the skipped positions with `null`:

```ucode
let a = [1];

a[4] = 2;

print(a, " ", length(a), "\n");
```
```text
[ 1, null, null, null, 2 ] 5
```

There is no distinction between a hole and an explicit `null` — the storage holds a
`null` either way, and `length()` counts it. There is no `in`-style "does this index
exist" question for arrays: `1 in a` is false even for a populated index, because
`in` is an object operator.

**Named properties do not stick to arrays.** The assignment is not an error, but
nothing is stored:

```ucode
let a = [1];

a.name = "list";

printf("[%s]\n", a.name);
```
```text
[(null)]
```

What you can do with an array is give it a *prototype*, which is how standard-module
resources and user-defined array-ish types get their behaviour (Prototypes and
metamethods).

## `length()` is a function

```ucode
print(length("héllo"), " ", length({ a: 1, b: 2 }), " ", length([1, null]), " ", length(42), "\n");
```
```text
6 2 2 
```

`length()` works on strings (bytes), objects (own keys) and arrays (elements), and
returns `null` for anything else — including `null`. There is no `.length` property and
no `#` operator.

## The array builtins

All of these take the array first. The differences from ECMAScript's `Array.prototype` methods
are worth memorising, because the names are the same but the details are not:

| Function | Result |
|---|---|
| `push(arr, v…)` | appends; returns the **last value pushed** |
| `unshift(arr, v…)` | prepends; returns the **last value added** |
| `pop(arr)` / `shift(arr)` | remove and return the last / first element, `null` if empty |
| `splice(arr, off, len, …v…)` | removes `len` elements at `off`, inserts the rest; **returns the modified input array** |
| `slice(arr, [off], [end])` | returns a **new** array of the range; empty if `off > end` |
| `sort(arr, [fn])` | sorts **in place**, returns the same array |
| `reverse(arr)` | returns a **new** reversed array |
| `uniq(arr)` | returns a **new** array of unique values |
| `map(arr, fn)` | new array of `fn(value, index)` |
| `filter(arr, fn)` | new array of elements where `fn(value, index)` is truthy |
| `join(sep, arr)` | concatenates; **separator first** |
| `min(v…)` / `max(v…)` | variadic over values, not over an array |

Three of them differ from their JavaScript equivalents. `splice()` does not return the
removed elements — it returns the array it modified:

```ucode
let a = [1, 2, 3];

print(splice(a, 1, 1), " ", a, "\n");
```
```text
[ 1, 3 ] [ 1, 3 ]
```

`join()` takes the separator before the array:

```ucode
print(join(", ", ["a", "b", "c"]), "\n");
```
```text
a, b, c
```

`min()` and `max()` compare their arguments, so to find the extremes of an array you
spread it:

```ucode
let vals = [3, 1, 2];

print(min(...vals), " ", max(...vals), "\n");
```
```text
1 3
```

## Ordering

`sort()` without a comparator uses ucode's value ordering: numbers numerically,
strings bytewise, and mixed types by type. It is *not* the "convert everything to a
string" rule that makes JavaScript's default sort put `100` before `9`:

```ucode
print(sort([10, 9, 1]), " ", sort(["10", "100", "9"]), "\n");
```
```text
[ 1, 9, 10 ] [ "10", "100", "9" ]
```

The strings sort bytewise, which happens to give the same answer JavaScript's default
would. A comparator is called with two values and must return a negative, zero or
positive number:

```ucode
let users = [{ n: 30 }, { n: 10 }, { n: 20 }];

print(sort(users, (a, b) => a.n - b.n), "\n");
```
```text
[ { "n": 10 }, { "n": 20 }, { "n": 30 } ]
```

`sort()` also accepts an **object**, in which case it sorts the object's keys in place:

```ucode
let o = { b: 1, a: 2 };

sort(o);

print(keys(o), "\n");
```
```text
[ "a", "b" ]
```

That is the idiom for getting ordered output out of a table: collect into an object,
`sort()` it, then iterate `keys()`.

`uniq()` compares values with ucode's notion of equality, which is type-sensitive, so
the number `1` and the string `"1"` both survive:

```ucode
print(uniq([1, 1, "1", null, null]), "\n");
```
```text
[ 1, "1", null ]
```

## Aliasing and copying

Arrays are values held by reference. Assignment copies the reference, and a nested
array in a copy is the *same* nested array:

```ucode
let a = [[1], 2];
let b = a;

b[1] = 9;

print(a, " ", slice(a)[0] === a[0], "\n");
```
```text
[ [ 1 ], 9 ] true
```

`slice(a)` gives a shallow copy: a new outer array sharing the inner ones. To copy
properly, copy each level, or round-trip through JSON if the data is plain and you do
not mind the cost:

```ucode
let a = [[1], 2];
let b = json(sprintf("%J", a));

b[0][0] = 99;

print(a, " ", b, "\n");
```
```text
[ [ 1 ], 2 ] [ [ 99 ], 2 ]
```

The `%J`/`json()` round trip is the standard deep-copy trick in ucode scripts. It loses
functions, and it turns the number `1` and the string `"1"` into distinguishable things
again only because JSON keeps type tags; anything exotic (a resource, a regexp) will
not survive.

## Iterating

Three ways, in order of how often you want them:

```ucode
let a = ["x", "y", "z"];

for (let i = 0; i < length(a); i++)
    print(i, ":", a[i], " ");

print("\n");

for (let v in a)
    print(v, " ");

print("\n");

for (let i, v in a)
    print(i, "=", v, " ");

print("\n");
```
```text
0:x 1:y 2:z
x y z
0=x 1=y 2=z
```

There is no `for … of` in ucode: `for … in` with a single variable gives the values,
and with two variables gives index and value. Iterating a string
with `for … in` yields nothing, and iterating `null` is a no-op rather than an error —
handy when the value came from a lookup that may have missed.

`map()` and `filter()` build new arrays and pass the index as the callback's second
argument:

```ucode
print(map(["a", "b"], (v, i) => i + ":" + v), "\n");
```
```text
[ "0:a", "1:b" ]
```

## Recipes

Removing elements while keeping the array identity (other variables referencing it see
the change):

```ucode
let a = [1, 2, 3, 4];

splice(a, 1, 2);

print(a, "\n");
```
```text
[ 1, 4 ]
```

Summing, with no `reduce()` in the language:

```ucode
let vals = [1, 2, 3, 4];
let sum = 0;

for (let v in vals)
    sum += v;

print(sum, "\n");
```
```text
10
```

Grouping rows by a key, the shape almost every config generator needs:

```ucode
let rows = [["net", "eth0"], ["net", "wlan0"], ["dns", "1.1.1.1"]];
let groups = {};

for (let k, row in rows) {
    if (!exists(groups, row[0]))
        groups[row[0]] = [];

    push(groups[row[0]], row[1]);
}

print(keys(groups), " ", groups.net, "\n");
```
```text
[ "net", "dns" ] [ "eth0", "wlan0" ]
```

`exists(table, key)` is the way to test for a key without tripping over a stored
`null`, and the insertion order of `groups` is preserved, which is what lets a
generated file come out in a stable order.

## Notes

- Passing a non-array where an array is expected generally returns `null` rather than
  raising, so a mistyped argument often shows up later as a `null` in a `print()`.
- `sort()` is stable for its purpose here but is not documented as stable; if equal
  order matters, include a tiebreaker in the comparator.
- Arrays print with `[` … `]` and `null` elements visible, which makes debugging output
  honest about holes.
- `min()`/`max()` on an empty spread (`min(...[])`) has no sensible answer; do not
  rely on it.
