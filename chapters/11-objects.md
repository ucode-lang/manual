# Objects

An object in ucode is an ordered hash table from strings to values. That one sentence
covers most of what you need: insertion order is preserved, keys are strings, and there
is no hidden storage of any kind. Objects are the workhorse value — configuration,
parsed JSON, ubus replies, command tables are all objects, and their ordering property
is what makes generated files come out the same way twice.

## Literals and keys

```ucode
let o = { name: "eth0", mtu: 1500, "ifname": "eth0" };

print(o.name, " ", o["mtu"], " ", keys(o), "\n");
```
```text
eth0 1500 [ "name", "mtu", "ifname" ]
```

A key may be an identifier or a quoted string; both produce the same kind of key.
Computed keys and identifier shorthand are supported in literals:

```ucode
let k = "count";
let abc = 123;
let o = { [k]: 1, ["max" + "_val"]: 9, abc };

print(keys(o), " ", o.abc, "\n");
```
```text
[ "count", "max_val", "abc" ] 123
```

The unqualified `abc` is shorthand for `abc: abc` — a key named by an identifier whose value is
that identifier's binding, the same as in ECMAScript object literals.

A numeric literal key is not accepted (`{ 1: "x" }` is a syntax error) — write `{ "1":
"x" }`. At runtime, though, any value used as a key is coerced to a string:

```ucode
let o = {};

o[1] = "num";
o[true] = "bool";
o[null] = "nul";

print(keys(o), "\n");
```
```text
[ "1", "true" ]
```

The `null` key is silently dropped, because there is no string to store under. Two
further consequences follow from keys being C strings internally: a key containing a NUL byte is
truncated at that byte, so `"a\0b"` and `"a\0c"` collide, and objects cannot key on
composite values.

## Reading and writing

Reading a key that is not there gives `null` — no error, no distinction between
"absent" and "present but null":

```ucode
let o = { a: null };

printf("[%s] [%s] %s\n", o.a, o.missing, exists(o, "a"));
```
```text
[(null)] [(null)] true
```

`exists(table, key)` is the only way to tell the two apart, and it looks at own keys —
for the prototype-aware version, use `in`.

Assigning creates the key at the end of the order, and deleting and re-adding it moves
it to the end:

```ucode
let o = { a: 1, b: 2, c: 3 };

delete o.b;
o.b = 22;

print(keys(o), "\n");
```
```text
[ "a", "c", "b" ]
```

That matters when you render a file from a table and the diff should be small. If you
want a key's *position* kept, overwrite it rather than deleting and re-adding.

## Order, and what reads it

`keys()` and `values()` return arrays in insertion order, and `for … in` walks in that
order too:

```ucode
let o = { first: 1, second: 2, third: 3 };

for (let k, v in o)
    print(k, "=", v, " ");

print("\n");
```
```text
first=1 second=2 third=3
```

With one loop variable, `for … in` yields the *keys* for an object (values for an
array) — the asymmetry is a frequent source of confusion, so when in doubt, write both
variables and ignore the one you do not need:

```ucode
let o = { a: 1, b: 2 };
let one = [];

for (let k in o)
    push(one, k);

print(one, "\n");
```
```text
[ "a", "b" ]
```

`length(o)` counts own keys. Nothing counts inherited ones.

## Spread and merging

Object literals spread another object's own keys, and the last occurrence of a key
wins, which is the idiom for overriding defaults:

```ucode
let defaults = { host: "0.0.0.0", port: 80, tls: false };
let cfg = { ...defaults, port: 8080, name: "api" };

print(cfg, "\n");
```
```text
{ "host": "0.0.0.0", "port": 8080, "tls": false, "name": "api" }
```

Note that the override keeps `port`'s *original position*, since the key already
existed when the spread inserted it — the value changes, the order does not. Spread
copies the top level only; nested objects stay shared, exactly as with arrays.

Spreading works in function calls too, and it flattens arrays into argument lists:

```ucode
let join3 = (a, b, c) => a + "|" + b + "|" + c;
let parts = ["x", "y", "z"];

print(join3(...parts), "\n");
```
```text
x|y|z
```

## Building objects incrementally

Because key order is insertion order, the standard shape of a generator program is:
start with `{}`, insert in the order you want output, then serialise:

```ucode
let rule = {};

rule.name = "allow-dhcp";
rule.proto = "udp";
rule.dest_port = 67;

print(sprintf("%J", rule), "\n");
```
```text
{ "name": "allow-dhcp", "proto": "udp", "dest_port": 67 }
```

`sprintf()` with `%J` writes JSON, with keys in that same order. `%J` has a formatting detail
invisible to plain `print()`: it pretty-prints with a newline per key when
given a precision, and emits a compact single line otherwise.

Nested tables are usually built by reading back what you stored, which is why the
`if (!exists(...))` guard appears so often in real ucode programs:

```ucode
let tree = {};

for (let i, row in [["a", 1], ["b", 2], ["a", 3]]) {
    if (!exists(tree, row[0]))
        tree[row[0]] = [];

    push(tree[row[0]], row[1]);
}

print(keys(tree), " ", tree.a, " ", tree.b, "\n");
```
```text
[ "a", "b" ] [ 1, 3 ] [ 2 ]
```

Both loop variables are mandatory in the two-variable form — `for (let, row in rows)`
is a syntax error ("Expecting label after `local`"), so bind the index to a name even if
you never read it.

## Comparing and copying

Objects compare by identity. Two objects with the same contents are unequal, and there
is no structural comparison operator:

```ucode
print({ a: 1 } == { a: 1 }, " ", { a: 1 } === { a: 1 }, "\n");
```
```text
false false
```

For a deep copy, the `%J`/`json()` round trip is the accepted idiom; for a shallow one,
spread is what you want:

```ucode
let src = { a: { n: 1 }, b: 2 };
let shallow = { ...src };
let deep = json(sprintf("%J", src));

shallow.a.n = 99;

print(src.a.n, " ", deep.a.n, "\n");
```
```text
99 1
```

The shallow copy shares `a`, so mutating through it is visible in the original; the
deep copy is independent. Anything that JSON cannot express — functions, resources,
regular expressions, `NaN` — does not survive the round trip; `NaN` in fact comes back
as the string `"NaN"`.

## The `in` operator and the prototype chain

`in` is true when the key exists on the object or anywhere above it in the prototype
chain, while `keys()`, `values()`, `length()` and `delete` see own keys only:

```ucode
let base = { shared: 1 };
let o = proto({ own: 2 }, base);

print("own" in o, " ", "shared" in o, " ", keys(o), " ", length(o), "\n");
```
```text
true true [ "own" ] 1
```

Metamethods in the prototype are also invisible to `in`, since they synthesise values
rather than storing keys — a property that only exists through `__get__` never makes
`"that" in o` true. The whole subject of prototypes, `rawget`/`rawset` and the five
metamethods is in Prototypes and metamethods.

## Recipes

Renaming keys while keeping order:

```ucode
let src = { old_name: 1, keep: 2 };
let dst = {};

for (let k, v in src)
    dst[k == "old_name" ? "new_name" : k] = v;

print(keys(dst), "\n");
```
```text
[ "new_name", "keep" ]
```

Selecting a subset with a key list, in the list's order rather than the source's:

```ucode
let row = { id: 7, name: "eth0", mtu: 1500, up: true };
let out = {};

for (let k in ["id", "name"])
    out[k] = row[k];

print(out, "\n");
```
```text
{ "id": 7, "name": "eth0" }
```

Testing whether an object is empty, which `!o` will never do since objects are always
truthy:

```ucode
print(length({}) == 0, " ", !{} ? "truthy" : "falsy", "\n");
```
```text
true falsy
```

## Notes

- Object storage is a hash table with an insertion-ordered key list, so key lookup is
  fast and iteration order is stable, but iterating is not free: for very large tables
  built in a loop, prefer arrays.
- Key strings are copied into the object's own key storage; there is no restriction on
  bytes other than the NUL truncation described above.
- `delete` returns true when a key was removed. On an object it never fails, so it is a
  convenient way to make an optional key absent.
- Assigning a key whose name is one of the five dunder metamethod names is allowed and
  has no special meaning on that object; see Prototypes and metamethods for why.
