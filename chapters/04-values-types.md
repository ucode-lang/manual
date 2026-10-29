# Values and types

ucode has nine kinds of value. Four of them — `null`, booleans, numbers and strings —
are scalars you meet in any language. Three more — arrays, objects and functions — are
the structures you build things out of. A regular expression is a value of its own,
and the interpreter carries a handful of internal *resources* (open files, sockets,
ubus connections) that behave like objects but are not part of the language's own
inventory.

## `type()`

The builtin `type()` names the kind of a value:

```ucode
let values = [null, true, 1, 1.5, "text", [1], { a: 1 }, type, regexp("a")];

for (let i = 0; i < length(values); i++)
    printf("[%s] ", type(values[i]));

print("\n");
```
```text
[(null)] [bool] [int] [double] [string] [array] [object] [function] [regexp]
```

The first entry is printed as `(null)` because that is how `printf()` renders a
missing string argument; `print()` renders it as nothing at all.

Note the last line's `null`: `type(null)` returns `null` rather than the string
`"null"`, which is why it prints as nothing at all. `undefined` is not a separate
value in ucode — an unset variable, a missing object key and an out-of-range array
index all yield the same `null`:

```ucode
print(undefined === null, " ", nosuchvariable === null, "\n");
```
```text
true true
```

Reading a name that was never declared gives `null` in the default *sloppy* mode;
under `-S` (strict mode) it raises a reference error instead. Writing to an
undeclared name creates a global variable, in both modes unless `-S` says otherwise.

## Truth

Every value is either true or false when the interpreter needs a decision. The
falsy values are `null`, `false`, `0`, `-0` and the empty string:

```ucode
let vals = [null, false, true, 0, 1, "", "x", [], [0], {}, json("{}")];

for (let i = 0; i < length(vals); i++)
    printf("%s ", vals[i] ? "true" : "false");

print("\n");
```
```text
false false true false true false true true true true true
```

(There are ten values in the list; the last `true` is the object returned by `json("{}")`.)

The two results worth memorising are that `[]` and `{}` are **true**.
In Lua an empty table is true, and in JavaScript it is as well, so ucode agrees with
both here; and, unlike shell, the *existence* of a container says nothing on its own — a
list with no elements still branches into the true arm.

## Numbers

Numbers come in two flavours, and the difference only shows up in edge cases.

**Integers** are 64-bit. They are written in decimal, or in hexadecimal, octal or
binary:

```ucode
print(0xff, " ", 017, " ", 0b1011, " ", 08, "\n");
```
```text
255 15 11 8
```

A leading `0` means octal, as in C, so `017` is fifteen; a digit sequence that cannot
be octal is read as decimal, which is why `08` is eight. `0o17` is not a number at
all — it is a syntax error — and neither are digit separators: `1_000_000` does not
parse.

**Doubles** are IEEE 754 64-bit floats, recognised by a decimal point, an exponent,
or by the operation that produced them.

Division is the operator that behaves least like JavaScript. When both operands are
integers, `/` performs *integer* division, truncating towards zero:

```ucode
print(7 / 2, " ", -7 / 2, " ", 1 / 3, " ", 7.0 / 2, "\n");
```
```text
3 -3 0 3.5
```

`%` follows the sign of its left operand, and works on doubles as well:

```ucode
print(7 % 2, " ", -7 % 2, " ", 7.5 % 2, "\n");
```
```text
1 -1 1.5
```

`**` exponentiation yields an integer when it can and a double when it must:

```ucode
print(2 ** 10, " ", type(2 ** 10), " ", 2 ** -1, " ", type(2 ** -1), "\n");
```
```text
1024 int 0.5 double
```

Doubles print without trailing zeros, and switch to exponential notation for large
and small magnitudes. The conversion is round-trip friendly but not exhaustive, which
is why `0.1 + 0.2` looks better in ucode than in a browser console:

```ucode
print(3.0, " ", 0.1 + 0.2, " ", 1e20, " ", 1e-9, " ", 1e300 * 1e300, "\n");
```
```text
3 0.3 1e+20 1e-09 Infinity
```

## Signed and unsigned integers

Here is the part with no equivalent in JavaScript, where all numbers are doubles.

An integer value in ucode is either *signed* or *unsigned*, and the flavour is part of
the value. When the operands of an arithmetic operation are all positive, the
calculation is done with unsigned operands and the result is inferred to be unsigned
too, which lets a computation hold magnitudes larger than `2**63 - 1`:

```ucode
let big = 2 ** 63;

print(big, " ", type(big), " ", big + 1, "\n");
```
```text
9223372036854775808 int 9223372036854775809
```

`9223372036854775808` does not fit in a signed 64-bit integer, and ucode does not
fall back to a double for it — it stays an integer, rendered in full unsigned
magnitude. Bring a negative operand into the same expression and the arithmetic turns
signed:

```ucode
print(0 - 2 ** 63, " ", sprintf("%d", 2 ** 63), "\n");
```
```text
-9223372036854775808 -9223372036854775808
```

The same bits, two readings: `sprintf()` with `%d` converts to a signed integer,
while the natural rendering of an unsigned value prints its full magnitude. Bitwise
operators produce unsigned results, which is how you meet this behaviour first:

```ucode
print(~6, " ", ~6 == -7, "\n");
```
```text
18446744073709551609 false
```

`~6` is the two's complement of seven, `0xfffffffffffffff9`. Read as a signed value
that is `-7`; ucode reads it as an unsigned value and prints `18446744073709551609`,
and the equality with `-7` is false because the two values are compared as the numbers
they denote, not as the bit patterns that happen to implement them. Likewise:

```ucode
print(2 ** 63 < 0, " ", 2 ** 63 == -9223372036854775808, "\n");
```
```text
false false
```

Overflow wraps silently. There is no exception and no automatic widening to a double:

```ucode
print(2 ** 64, " ", (2 ** 63) * 2, "\n");
```
```text
0 0
```

Three rules keep you out of trouble. If you mix a negative operand in, you get signed
arithmetic. If you print with `%d`, you get the signed reading. And if a computation
can reach `2**63`, check the sign of the operands on both sides of every comparison,
because `x == -1` is false for the unsigned value whose bits are all ones.

## Converting to a number

`int()` converts a value to an integer, and unlike the operators it is strict about
the text it accepts:

```ucode
print(int("42"), " ", int("42abc"), " ", int("010"), " ", int("0x1f"), " ", int("zz"), "\n");
```
```text
42 42 10 0 NaN
```

The conversion is decimal only: a leading `0` does not request octal, a `0x` prefix is
not understood (yielding `0`), trailing garbage is silently dropped, and text with no
leading digits at all produces `NaN`. To parse a hexadecimal numeral, including an optional `0x`
prefix, as a number, use `hex()`; `hexdec()` does something different — it decodes a
hex-encoded digit sequence into a binary string.

Arithmetic on strings coerces as JavaScript does — `+` concatenates if either side is
a string, the other operators convert:

```ucode
print("3" + 4, " ", "3" * "4", " ", true + 1, " ", null + 1, " ", [] + 1, "\n");
```
```text
34 12 2 1 NaN
```

An array or object has no numeric value, so arithmetic on one yields `NaN` rather than
raising. Comparisons are strict about type and never coerce; `==` compares values of
different types as unequal, and `1 < 2 < 3` is `true` only because `1 < 2` yields the
boolean `true`, which then compares as `1`.

## Strings are byte strings

A string is a sequence of bytes with a length, not a sequence of characters. ucode
does not interpret the bytes as UTF-8 and does not care whether they decode: `substr()`
cuts at byte offsets and can split a multi-byte character in half. Treat string
indices and lengths as byte counts and everything works as documented.

The practical consequence is that `"héllo"` has a length of six, not five, and that
sorting, matching and slicing behave exactly the same on non-ASCII text as on ASCII —
bytewise.

## Notes

- `type()` and `typeof` are the type inspection the language offers; `typeof` is the
  operator form of `type()` and returns `null` for a `null` value. There is no
  `instanceof`.
- Handles to external things — the file returned by `fs.open()`, a socket, a ubus
  connection — are *resources*, and `type()` names them as such:

```ucode
import * as fs from "fs";

let f = fs.open("/dev/null", "r");

print(type(f), " ", type(fs), " ", type(fs.open), "\n");
```
```text
resource object function
```

  A resource is not one of the language's own types, but it carries a prototype whose
  methods (`read()`, `close()`, and so on) are reached with ordinary field access.
- Small integers do not allocate: they are encoded directly in the value representation
  (see *Inside the interpreter*), so loops over integers are cheap.
- `NaN` is not equal to anything, including itself; test with `x != x`.
