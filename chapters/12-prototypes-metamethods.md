# Prototypes and metamethods

Every value in ucode except `null` has a type, and values of type object, array, and
resource can carry a *prototype*: another object consulted whenever the value itself has
nothing to offer. The prototype is the whole of ucode's object system. There are no
classes, no constructors and no inheritance keywords, because a prototype chain, plus
five special names that hook the interpreter's property accesses, turns out to be
enough.

## The prototype chain

An object holds its own keys in an ordered hash table. Property access starts there
and walks outward:

```ucode
let base = {
    greet: function () {
        return "hello, " + this.name;
    }
};

let obj = { name: "world" };

proto(obj, base);

print(obj.greet(), "\n");
```
```text
hello, world
```

The lookup of `greet` fails in `obj`, succeeds in `base`, and the resulting function
is called with `this` bound to `obj` — not to `base`. That single rule is what makes
shared methods possible: `greet` is stored once, but every object it is reached
through reads its own `name`.

The chain may be as deep as you like, and the nearest definition wins. Reading
`keys()` reports only own keys, never inherited ones.

## Reading and setting a prototype

`proto()` is both a getter and a setter:

```ucode
let base = { tag: "base" };
let obj = {};

print(proto(obj) === null, "\n");

let r = proto(obj, base);

print(r === obj, " ", proto(obj) === base, "\n");
```
```text
true
true true
```

Called with one argument, it returns the current prototype, or `null` when there is
none. Called with two, it installs the second argument as the prototype and returns
the *object*, so prototype installation can be written inline:

```ucode
let base = { tag: "base" };
let obj = proto({ present: "own" }, base);

print(obj.tag, " ", proto(obj) === base, "\n");
```
```text
base true
```

Arrays accept prototypes exactly like objects do, which is the only way to give an
array behaviour of its own:

```ucode
let a = proto([1, 2], {
    twice: function () {
        return length(this) * 2;
    }
});

print(a.twice(), "\n");
```
```text
4
```

Note that `a.length` is still not a number. A prototype supplies *named* properties;
it does not turn an array into an object with index properties (see Arrays).

Prototypes are ordinary values, and they may be replaced at any time. Nothing is
copied when a prototype is set — the object holds a reference, so mutating the
prototype later changes every object that shares it. This is a feature worth knowing
about, and worth being careful with.

## The five metamethods

A metamethod is a function stored under a reserved *dunder* name that the interpreter
itself invokes at specific moments. ucode has exactly five:

| Metamethod | Invoked when |
|---|---|
| `__get__(key)` | reading a property that a raw lookup did not find |
| `__set__(key, val)` | writing a key the object does not have yet |
| `__delete__(key)` | deleting a key the object does not have yet |
| `__call__(...)` | calling the value as a function |
| `__tostring__()` | converting the value to a string |

Arrays take part in `__get__`, `__set__` and `__delete__` as well, but only for keys that are
not indices: an array's prototype can serve named reads, writes and deletes, while integer
keys always address elements and never reach a metamethod.

```ucode
let store = {};
let a = proto([], {
	__set__: function (key, val) { store[key] = val; },
	__get__: function (key) { return store[key]; },
	__delete__: function (key) { return delete store[key]; }
});

a.label = "lan";
printf("%s %J %J\n", a.label, a, keys(store));
printf("%s %J %J\n", delete a.label, a.label, keys(store));
```
```text
lan [ ] [ "label" ]
true null [ ]
```

There are no metamethods for arithmetic or comparison. `+`, `<` and friends always
work on the values themselves and never consult a user-supplied function; if you need
sums of objects, write a function and call it.

The first thing to understand is when a metamethod is *not* consulted, because it is
a fallback rather than an accessor. An own key always wins, and a key found anywhere
in the prototype chain also wins:

```ucode
let base = {
    __get__: function (key) {
        return "virtual " + key;
    }
};

let obj = proto({ present: "own" }, base);

print(obj.present, " ", obj.missing, "\n");
```
```text
own virtual missing
```

`__get__` may return anything, and that value becomes the result of the property
read unchanged. A returned object or array is handed over as the value, it is not looked
into any further:

```ucode
let defaults = { host: "0.0.0.0", port: 80 };

let obj = proto({}, {
    __get__: function (key) {
        return defaults;
    }
});

print(type(obj.anything), " ", obj.anything == defaults, "\n");
```
```text
object true
```

Delegation is spelled differently: put the object itself in the prototype slot instead of a
function. A metamethod slot holding an object or array makes the operation re-dispatch on
that value with the same key, which is how a table of defaults is expressed:

```ucode
let defaults = { host: "0.0.0.0", port: 80 };

let obj = proto({}, { __get__: defaults });

print(obj.host, ":", obj.port, " [", obj.nope, "]\n");
```
```text
0.0.0.0:80 []
```

When `obj.host` is read, it has no own key, the `__get__` slot holds an object, and the key
is looked up *inside* `defaults`, yielding `0.0.0.0`. A key present in neither place reads
back as `null`, as `obj.nope` shows. The value found in the slot is looked up like any other
object, so it may hold its own keys, and its own metamethods:

```ucode
let virtual = proto({}, {
    __get__: function (key) {
        return "virtual " + key;
    }
});

let obj = proto({}, { __get__: virtual });

print(obj.anything, "\n");
```
```text
virtual anything
```

`__set__` behaves like Lua's `__newindex`: it fires only for keys the object does not
already have, and its return value is discarded. Storing through it takes an explicit
write:

```ucode
let audit = [];

let obj = proto({}, {
    __set__: function (key, val) {
        push(audit, key + " = " + val);
    }
});

obj.a = 1;
obj.b = 2;

print(keys(obj), " ", audit, "\n");
```
```text
[ ] [ "a = 1", "b = 2" ]
```

Because `__set__` never stored anything, `obj` still has no keys and every further
assignment keeps firing the metamethod. A validating or recording setter therefore
has to write the key itself, using `rawset()`.

An object-valued `__set__` slot redirects the store, which needs no function at all:

```ucode
let store = {};
let obj = proto({}, { __set__: store });

obj.a = 1;
obj.b = 2;

printf("%J %J %J\n", keys(obj), keys(store), store);
```
```text
[ ] [ "a", "b" ] { "a": 1, "b": 2 }
```

The writes land in `store`, `obj` gains no own keys, and reads through `obj` stay metamethod
lookups: they consult `__get__`, not `__set__`, so `obj.a` reads back as `null` unless `__get__`
delegates to the same table.

`__delete__` follows the same shape: it is consulted only for keys that are not
there, and its return value says whether the delete should report success. An object-valued
slot re-dispatches the delete, removing the key from that object:

```ucode
let backing = { a: 1, b: 2 };
let obj = proto({}, { __delete__: backing });

delete obj.a;

printf("%J %s\n", keys(backing), "a" in backing ? "present" : "gone");
```
```text
[ "b" ] gone
```

```ucode
let obj = proto({ keep: 1 }, {
    __delete__: function (key) {
        print("refusing to delete ", key, "\n");
        return false;
    }
});

print(delete obj.keep, " ", delete obj.absent, " ", keys(obj), "\n");
```
```text
refusing to delete absent
true false [ ]
```

Arrays and resources have no own key storage, so for them `__delete__` is the only route
by which a key can be removed at all. Where neither storage nor a metamethod can take the
key, the delete raises `Reference error: left-hand side expression is not an object` — the
error a plain array raises too — rather than answering `false`, which would read as though
the key simply had not been there. Array indices stay outside the whole arrangement:
elements are positional and `splice()` removes them, so `delete a[0]` is refused before any
metamethod is consulted.

`__call__` makes a value callable. It receives the call's arguments in the ordinary
way, with `this` bound to the callable value:

```ucode
let adder = proto({ base: 10 }, {
    __call__: function (...args) {
        let sum = this.base;

        for (let i = 0; i < length(args); i++)
            sum += args[i];

        return sum;
    }
});

print(adder(1, 2, 3), " ", adder(), "\n");
```
```text
16 10
```

`__tostring__` controls how a value renders when a string is needed — in `print()`,
in concatenation, and in `%s`:

```ucode
let point = proto({ x: 1, y: 2 }, {
    __tostring__: function () {
        return sprintf("(%d, %d)", this.x, this.y);
    }
});

print(point, " ", "point is " + point, "\n");
```
```text
(1, 2) point is (1, 2)
```

A plain `tostring` key is honoured as a legacy alias, which is convenient because it
lets an object expose a method named `tostring` that the interpreter will also use by
itself.

## Metamethods live in the prototype

The lookup rule is fixed: **a metamethod is looked up starting at the object's
prototype, never on the object itself.** An own
property called `__get__` is just data.

```ucode
let obj = { __get__: "not a metamethod" };

print(obj.__get__, "\n");
print(obj.other, "\n");
```
```text
not a metamethod
```

Reading `obj.other` does not call anything — `obj` has no prototype, so there is no
metamethod to find, and the read yields `null`. Only the second line's emptiness
distinguishes this from a hit; the `__get__` string sitting in the object is inert,
as the first line proves.

The reason is safety. If own keys counted, then any ordinary property write could
change how a value behaves: a loop copying fields from untrusted data, a mixin, a
function someone stores under a dunder name, and suddenly property reads on that
object go through code. Making the mechanism prototype-level only means
customisation is always an explicit act — you hand an object a prototype that
defines the behaviour, and you can see that you did.

Two consequences follow. To customise a single object, give it its own prototype,
even a throwaway one:

```ucode
let obj = proto({ x: 1 }, { __get__: function (k) { return "parent"; } });

print(obj.anything, "\n");

obj.__get__ = function (k) { return "own"; };

print(obj.anything, " ", obj.__get__, "\n");
```
```text
parent
parent function(k) { ... }
```

and a metamethod is found by walking the *entire* chain from the direct prototype
outwards, first hit winning — so a middle prototype can shadow a distant one.

Only closures and native functions count as metamethods. A non-function value under
a dunder name is skipped during the walk rather than being called.

## The raw escape hatches

A metamethod that needs the underlying storage must ask for it directly, or it will
call itself again. `rawget()`, `rawset()` and `rawdelete()` perform the same lookup
and the same write the interpreter would, but with metamethods switched off:

```ucode
let obj = proto({}, {
    __get__: function (key) {
        let val = rawget(this, key);

        return val !== null ? val : "default";
    }
});

rawset(obj, "real", 1);

print(obj.real, " ", obj.missing, " ", keys(obj), "\n");
```
```text
1 default [ "real" ]
```

`rawget()` works on any value you can name, which also makes it the way to read a
property from an object while ignoring the behaviour its prototype provides.

## Arrays, indices, and what `in` sees

Array indices are exempt from metamethods. A key that is a valid index never
dispatches, because an array's storage is dense and the interpreter is not willing to
let user code obscure it. Non-index keys on an array do dispatch:

```ucode
let arr = proto([1, 2], {
    __get__: function (key) {
        return "meta:" + key;
    }
});

print("[", arr[0], "] [", arr[5], "] [", arr.length, "]\n");
```
```text
[1] [] [meta:length]
```

The index reads return `1` and `null` as usual; `length`, not being an index, goes
through `__get__`.

The `in` operator looks only at real keys, own or inherited. It never runs a
metamethod, so a purely virtual property stays invisible to it:

```ucode
let obj = proto({}, {
    visible: 1,
    __get__: function (key) { return "virtual"; }
});

print("visible" in obj, " ", "phantom" in obj, " ", keys(obj), "\n");
```
```text
true false [ ]
```

Keep that asymmetry in mind when you write code that iterates: `for (k in obj)` and
`exists()` will not see what `obj.anything` happily synthesises.

## Pattern: a type without classes

The idiomatic ucode "class" is a plain object holding methods, used as the prototype
of the objects it creates. There is no `new` operator; a factory function does the
job, and `this` inside `new` is the prototype itself because the method is called on
it:

```ucode
let Counter = {
    new: function (start) {
        return proto({ count: start }, this);
    },

    incr: function (n) {
        this.count += (n != null ? n : 1);

        return this.count;
    },

    tostring: function () {
        return "count=" + this.count;
    }
};

let c = Counter.new(5);

print(c.incr(), " ", c.incr(10), " ", c, "\n");
```
```text
6 16 count=16
```

The last line prints `count=16` because printing `c` consults `tostring`, found in
its prototype `Counter`. Everything here is visible and mutable: `Counter` can be
extended, another prototype can be placed above it, and instances that already exist
see the changes immediately.

## Notes

- Metamethod dispatch applies to resources as well as to objects and arrays; the
  standard modules build much of their behaviour on prototypes, and a resource's
  prototype can carry a `__tostring__` like any other.
- A metamethod that raises leaves the exception to propagate normally; wrap the
  property access in `try { ... } catch (e) { ... }` if you want to catch it.
- Because `__get__` fires on *every* missing key, a careless implementation that
  builds a table on each call can turn a typo into a hidden allocation. Return
  `null` early for keys you do not know.
- Prototypes are not copied into objects, so an object's memory cost does not grow
  with the depth of its chain.
