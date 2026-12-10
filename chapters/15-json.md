# JSON and other notations

ucode has one JSON entry point in each direction: `json()` to parse, and `sprintf()`
with the `%J` conversion to serialise. There is no `json` module — `require("json")`
fails with `No module named 'json' could be found`, and `import json from "json"` fails
the same way, because `json` is an ordinary core function registered alongside `print()`
and `sprintf()` (`lib.c:6414`). That placement is deliberate: serialisation is common
enough that no `require` should stand in its way.

The full reference for the core builtins is generated from the source and published at ucode-lang.org: *[the core functions reference](https://ucode-lang.org/module-core.html)*.

## Parsing

`json(text)` takes exactly one argument and no options:

```ucode
let cfg = json('{ "name": "eth0", "mtu": 1500, "up": true, "addrs": ["10.0.0.1"] }');

print(cfg.mtu, " ", type(cfg.mtu), " ", cfg.addrs[0], " ", keys(cfg), "\n");
```
```text
1500 int 10.0.0.1 [ "name", "mtu", "up", "addrs" ]
```

JSON integers become ucode integers and JSON numbers with a fraction or exponent become
doubles, which is visible in `type()`:

```ucode
print(type(json("123")), " ", type(json("12.5")), " ", type(json("1e3")), "\n");
```
```text
int double double
```

`null` in the document is `null` in ucode, `true`/`false` are booleans, and objects and
arrays nest recursively. Objects keep the order in which json-c reports the keys, which
is the order they appear in the document, so parsed JSON round-trips its own key order —
and a *duplicate* key keeps the first occurrence and silently drops the rest.

The argument must be a string, or an object or resource with a callable `read()` method.
Anything else raises a type exception, and the message comes straight from the C source:

```ucode
//! expect: runtime
json(42);
```

## The parser is more forgiving than JSON

Under the hood, parsing is json-c's `json_tokener`, which accepts several things the JSON
specification forbids:

```ucode
print(json("{'a': 1}"), " ", json("[1, 2,]"), "\n");
```
```text
{ "a": 1 } [ 1, 2 ]
```

Single-quoted strings and a trailing comma in an array are both accepted. Unquoted object
keys, however, are not — those get rejected by json-c with its own wording, wrapped in
ucode's message:

```ucode
//! expect: syntax
json("{ a: 1 }");
```

So a document that parses may not be strict JSON. If you are writing JSON out for
someone else's parser, always produce it with `%J` rather than by hand, and if you need
to *validate* input rather than merely swallow it, round-trip it: `sprintf("%J",
json(text))` will fail on anything the parser rejects.

Parse failures are exceptions, so a script that reads untrusted input should catch them.
The exact messages are fixed strings in `lib.c`, plus json-c's own error descriptions:

| Situation | Exception | Message |
|---|---|---|
| Argument not a string/object/array/resource | type | `Passed value is neither a string nor an object` |
| Trailing non-whitespace after the document | syntax | `Trailing garbage after JSON data` |
| Document cut short | syntax | `Unexpected end of string in JSON data` |
| Anything else json-c rejects | syntax | `Failed to parse JSON string: `*desc* |

Trailing whitespace is fine; `"[1,2,]\n"` parses happily. A `syntax` exception means the
text was not parseable, which is why the guard is a `try`/`catch` and not an `if`:

```ucode
let text = "{ not json";
let val = null;

try {
    val = json(text);
} catch (e) {
    printf("rejected: %s\n", e);
}

printf("value=[%s]\n", val);
```
```text
rejected: Failed to parse JSON string: quoted object property name expected
value=[(null)]
```

A failed parse is an ordinary exception, so JSON handling composes with the language's error handling:

```ucode
try {
    let cfg = json("{ status: ok }");
} catch (e) {
    printf("not JSON: %s\n", e.message);
}
```
```text
not JSON: Failed to parse JSON string: quoted object property name expected
```

What the caught value is — an object with `type`, `message` and `stacktrace` — what the categories
mean, and how to raise, chain or guard against exceptions is chapter 14's subject. Two facts matter
where JSON is concerned.

Exception messages are strings: `tostring` of the caught object renders it the way the interpreter
reports an uncaught error, and the message itself is text. `die({ code: 42 })` reaches the handler as the message
`{ "code": 42 }` — ucode's own rendering of the value, which looks like JSON but is not
something a handler can index into. When a script needs to hand real structure to its
caller, serialise on the way out and parse on the way in, which makes the contract
explicit instead of incidental:

```ucode
function read_config(path) {
    die(sprintf("%J", { code: 2, path: path }));
}

try {
    read_config("/etc/config/firewall");
} catch (e) {
    let err = json(e.message);

    printf("code=%d path=%s\n", err.code, err.path);
}
```
```text
code=2 path=/etc/config/firewall
```

`die(null)` produces the default message `Died`; any other value is stringified into
`message`, including numbers and doubles.

## Parsing a stream

Because `json()` accepts any value with a `read()` method, a file handle or socket can be
fed to it directly and the parser pulls as it needs, stopping at the end of the first
complete document (`lib.c:3782-3870`). If the object has no `read()` you get a type
exception — `Input object does not implement read() method` — and if `read()` itself
raises, that exception propagates out of `json()` unchanged. One consequence worth
remembering: a stream that ends in the middle of a document is an error, not a partial
value, so the message you get from a truncated file is `Unexpected end of string in JSON
data` rather than something about the file.

## Serialising with `%J`

The `%J` conversion writes JSON for any value, using ucode's insertion-ordered keys:

```ucode
let rule = { name: "allow-dhcp", proto: "udp", ports: [67, 68], enabled: true };

printf("%J\n", rule);
```
```text
{ "name": "allow-dhcp", "proto": "udp", "ports": [ 67, 68 ], "enabled": true }
```

The compact form still puts a space after each colon and inside the brackets; that is
valid JSON, just not the tightest output. Precision controls indentation, and a pretty
print with it:

```ucode
printf("%.4J\n", { a: 1, b: [1, 2] });
```
```text
{
    "a": 1,
    "b": [
        1,
        2
    ]
}
```

`%.J` — precision given but empty — indents with a tab instead of spaces, which is what
most ucode-generated config files use. There is no `json.stringify`; anything you can
write is one `sprintf()` away, and `%J` is usable anywhere a format string is, including
`print(sprintf(...))` and template output.

### Values without a JSON spelling

Three kinds of ucode value have no direct JSON equivalent, and each gets a defined
treatment rather than an error:

```ucode
printf("%J %J %J\n", NaN, Infinity, -Infinity);
```
```text
"NaN" 1e309 -1e309
```

`NaN` becomes the *string* `"NaN"`, since JSON has no NaN literal; infinities become
`1e309`, a numeric literal that parses back as a double too large to represent and so
lands on infinity again. Functions are rendered as their own source text, which keeps a
dump of a mixed table readable:

```ucode
printf("%J\n", { handler: () => 1, n: 42 });
```
```text
{ "handler": "() => { ... }", "n": 42 }
```

Prototypes are not followed — only own keys are emitted, matching `keys()`. Arrays with
`null` holes come out as explicit `null` elements, so an array's length survives a
round trip.

## Round trips and deep copies

The idiom for a deep copy of plain data is to serialise and reparse:

```ucode
let src = { list: [1, { n: 2 }] };
let copy = json(sprintf("%J", src));

copy.list[1].n = 99;

print(src.list[1].n, " ", copy.list[1].n, "\n");
```
```text
2 99
```

It is worth knowing what such a round trip changes. Integers stay integers and doubles
stay doubles across the wire, but a string containing an embedded NUL byte does survive
parsing (length-preserving `ucv_string_new_length`, `types.c:2842`) while a *key*
containing one was truncated when it was stored, so key truncation is permanent. `NaN`
returns as the string `"NaN"`. Prototypes, resources and the identity of nested objects
are all lost, and any function in the tree comes back as an ordinary string.

For comparing two structures, `%J` gives you a cheap structural comparison, since key
order is deterministic:

```ucode
print(sprintf("%J", { a: 1, b: 2 }) == sprintf("%J", { a: 1, b: 2 }), " ",
      sprintf("%J", { a: 1, b: 2 }) == sprintf("%J", { b: 2, a: 1 }), "\n");
```
```text
true false
```

That is not a general-purpose equality — it is order-sensitive by construction — but it
is enough for the common "did this config change?" test, and it never needs a
recursion guard.

## Other notations

ucode's own literal syntax is a superset of JSON in the ways you would expect —
unquoted identifier keys, single-quoted strings, trailing commas — and `%J` is the
inverse mapping back to strict JSON. `%s` is the *display* rendering, which is close to
the literal syntax rather than to JSON: unquoted keys, `null` elements visible, strings
in double quotes. `%J` is the interchange rendering. The two differ in exactly the places
where JSON and JavaScript disagree, so the rule of thumb is `%s` for humans and `%J` for
machines — including when the machine on the other end is `json()`.

A `printf("%J", x)` on a value containing a reference cycle terminates cleanly: the
serialiser marks the structures it visits and replaces a reference it has already seen —
a loop back to an ancestor — with `null`, so the output is finite:

```ucode
let o = {};

o.foo = true;
o.abc = o;
printf("%J\n", o);
```
```text
{ "foo": true, "abc": null }
```

Tables that point back at themselves are rare in practice, but if you build one
deliberately (a parent pointer in a parsed tree, say), serialise a projection of it
rather than the tree itself.
