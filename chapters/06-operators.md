# Operators

ucode's operators are largely the ones you expect from ECMAScript, with a handful of
differences that matter. Arithmetic on integers stays in the integer domain, the power
operator associates to the left, division by zero is a value rather than an error, and
bitwise operators hand back unsigned values. This chapter is the inventory, together
with the precedence table the parser actually uses.

## Arithmetic

```ucode
print(7 / 2, " ", -7 / 2, " ", 1 / 3, " ", 7.5 / 2, "\n");
print(7 % 2, " ", -7 % 2, " ", 7.5 % 2, "\n");
```
```text
3 -3 0 3.75
1 -1 1.5
```

When both operands of `/` are integers the result is an integer, truncated towards
zero — `1 / 3` is `0`, not `0.333`. When one operand of a binary operation is a double, the
operation is carried out in the double domain — but only from that operation on: the operands
of an earlier operation keep the domain they arrived in, so `4 / 3 * 1.0` is `1.0` (the
division yields the integer `1`, which the multiplication then converts), not `1.3333`. `%`
takes the sign of its left operand and works on doubles too, since it
is implemented with `fmod()`.

Dividing by zero does not raise, and follows IEEE-754: the infinity carries the sign
the division rules give it, and zero over zero is `NaN`:

```ucode
print(5 / 0, " ", -5.0 / 0, " ", 0.0 / 0, " ", 5 % 0, " ", NaN != NaN, "\n");
```
```text
Infinity -Infinity NaN NaN true
```

The double path (`vm.c:2102-2111`) is the hardware division itself, so `-5.0 / 0` is
negative infinity and `0.0 / 0` is `NaN`. The integer path (`vm.c:2198-2202`) has no
hardware answer to lean on and reproduces the same result itself: signed infinity with
the sign of the numerator, `NaN` for `0 / 0`. The last two columns show where this
leaves you: `5 % 0` goes through `fmod()` and really is `NaN`, and `NaN != NaN` is
true only because it is computed by a path that handles `NaN` properly. Overflow,
likewise, wraps silently; there is no automatic promotion to double:

```ucode
print(2 ** 64, " ", (2 ** 63) * 2, " ", (0 - 2 ** 63) / -1, "\n");
```
```text
0 0 9223372036854775808
```

The third result deserves a moment. `INT64_MIN / -1` would trap with `SIGFPE` in C, so
the interpreter special-cases it and returns `2**63` as an *unsigned* integer — the
value does not fit in the signed range, so it does not claim to. Note how the signed
`INT64_MIN` had to be manufactured with `0 - 2 ** 63`; the expression `2 ** 63 / -1`
is something else again, because the left operand there is the *unsigned* two to the
sixty-third, which saturates to `INT64_MAX` when the mixed-signedness division needs a
signed operand:

```ucode
print(2 ** 63 / -1, " ", (0 - 2 ** 63) / -1, "\n");
```
```text
-9223372036854775807 9223372036854775808
```

`**` is right-associative in JavaScript. In ucode it is a plain left-associative
binary operator, and unary minus binds tighter than it does:

```ucode
print(2 ** 3 ** 2, " ", -2 ** 2, " ", 2 ** -1, "\n");
```
```text
64 4 0.5
```

`2 ** 3 ** 2` is `(2 ** 3) ** 2`, and `-2 ** 2` is `(-2) ** 2`, which is why it comes
out positive. JavaScript rejects the second form outright; ucode accepts it and means
something slightly different from what a JS reader would guess. A negative exponent
produces a double, since the integer result would be zero.

## Bitwise

`&`, `|`, `^`, `<<`, `>>` and `~` work on the 64-bit integer representations:

```ucode
print(5 << 2, " ", 5 >> 1, " ", 5 & 3, " ", 5 | 3, " ", 5 ^ 3, " ", ~5, "\n");
```
```text
20 2 1 7 6 18446744073709551610
```

The last column is the signed/unsigned behaviour of values and types at work: `~5` is
all the bits of five inverted, which is `-6` read as signed and
`18446744073709551610` read as unsigned, and bitwise negation yields the unsigned
flavour. There is no unsigned right shift `>>>`, and no `<<<`.

Because the operands are integers, applying a bitwise operator to a double converts it
by truncation.

A shift count is taken modulo 64, so counts outside the bit width — and negative
counts — are defined rather than undefined:

```ucode
print(1 << 64, " ", 1 << 65, " ", 1 >> 64, " ", 1 << -1, "\n");
```
```text
1 2 1 -9223372036854775808
```

A count of 64 behaves as 0 and a count of 65 as 1. The left shift is carried out on the
unsigned 64-bit representation and the result is stored back, which is why `1 << -1`,
a count of 63, comes out as the signed minimum rather than as a value outside the type.
A double operand is truncated before the count is reduced.

## Equality and comparison

`==` performs coercion between numbers and strings, `===` does not:

```ucode
let a = [1, 2];

print("1" == 1, " ", "1" === 1, " ", "3" < 4, "\n");
print(a == [1, 2], " ", a === a, " ", { a: 1 } == { a: 1 }, "\n");
```
```text
true false true
false true false
```

Composite values are compared by identity, never by structure: two arrays holding the
same elements are unequal, and the only way to compare contents is to write the loop
yourself (or compare the `%J` renderings of both, which is cheaper to type but fragile).

Relational operators coerce a string operand to a number when compared against a
number, as the `"3" < 4` result shows. Comparison chaining is *not* the mathematical
relation — it is two separate comparisons, exactly as in JavaScript:

```ucode
print(1 < 2 < 3, " ", 3 > 2 > 1, "\n");
```
```text
true false
```

`1 < 2` yields `true`, which counts as `1` in `1 < 3`, so the first expression is
true. The second computes `3 > 2` → `true` → `1`, and `1 > 1` is false. Write
`x > low && x < high`.

## Logical and nullish operators

`||`, `&&` and `??` return one of their operands rather than a boolean, and all three
short-circuit:

```ucode
printf("[%s] [%s] [%s] [%s]\n", 0 || 1, true && 7, null ?? "default", "" ?? "default");
```
```text
[1] [7] [default] []
```

`||` and `&&` test for truthiness, so `0 || 1` is `1`; `??` tests only for `null`, so
an empty string or a zero passes through untouched. That difference is the main reason
to prefer `??` when reading values that may legitimately be zero.

Optional chaining reaches through values that may be missing:

```ucode
let o = { a: { b: 2 } };
let p = null;

printf("[%s] [%s] [%s]\n", o.a.b, o.x?.y, p?.a?.b);
```
```text
[2] [(null)] [(null)]
```

(The `(null)` renderings are what `printf()` makes of a missing string argument; with
`print()` they would print as nothing.)

Reading a key an object does not have already gives `null`, so `?.` matters only where
a further dereference would fail — `o.x.y` raises a reference error because it
dereferences `null`, while `o.x?.y` stops and yields `null`.

## Assignment

Plain `=` assigns, and the compound forms cover every arithmetic, bitwise and logical
operator:

```ucode
let n = 5;

n += 3;
n **= 2;
n -= 8;
n /= 4;

printf("%d ", n);

let z = null;
z ??= 9;

let s = "";
s ||= "set";

printf("[%s] [%s]\n", z, s);
```
```text
14 [9] [set]
```

Assignment is an expression, yielding the assigned value, which is why `print(r = f())`
works. The logical assignment operators are short-circuiting: `x ||= y` evaluates `y`
only when `x` is falsy, so `x ||= expensive()` can be used as a lazy default.

Increment and increment-by exist in both prefix and postfix position:

```ucode
let i = 0;

print(i++, " ", i, " ", ++i, " ", -i, "\n");
```
```text
0 1 2 -2
```

`delete` removes a key from an object and reports whether anything went away. It
applies to object keys only; deleting an array index raises an error, because an array
has no removable gaps, and a named key of an array can be handled only by a metamethod
the array's prototype carries (chapter 12):

```ucode
let o = { a: 1, b: 2 };

print("a" in o, " ", delete o.a, " ", "a" in o, "\n");
```
```text
true true false
```

`in` is true when the key exists on the object or anywhere along its prototype chain.
The comma operator evaluates both sides and yields the right one; it is rarely worth
the confusion.

## typeof

`typeof` is a prefix unary operator, and it is the operator form of the `type()`
function: for every value but `null` it yields the type name as a string, and for
`null` it yields `null`, exactly as `type(null)` does.

```ucode
print(typeof 42, " ", typeof 1.5, " ", typeof "s", " ", typeof [1], "\n");
print(typeof {}, " ", typeof true, " ", typeof print, "\n");
print("[", typeof null, "]\n");
```
```text
int double string array
object bool function
[]
```

It is compiled as an internal call to the standard library's `type()` slot, so a script
that defines its own `type` function does not change what `typeof` reports. Because it
binds like the other unary operators, `typeof 1 + 2` parses as `(typeof 1) + 2`, not as
`typeof (1 + 2)`.

## Precedence

The table below is the order coded in the parser (`include/ucode/internal/compiler.h`),
loosest first. Each row binds less tightly than the rows below it:

| Precedence | Operators |
|---|---|
| comma | `,` |
| assignment | `=` `+=` `-=` `*=` `/=` `%=` `<<=` `>>=` `&=` `^=` `\|=` `\|\|=` `&&=` `**=` `??=` |
| conditional | `?:` |
| logical or | `\|\|` `??` |
| logical and | `&&` |
| bitwise or | `\|` |
| bitwise xor | `^` |
| bitwise and | `&` |
| equality | `==` `!=` `===` `!==` |
| comparison | `<` `<=` `>` `>=` `in` |
| shift | `<<` `>>` |
| additive | `+` `-` |
| multiplicative | `*` `/` `%` |
| exponentiation | `**` |
| unary | `!` `~` `+` `-` `typeof` `++x` `--x` |
| postfix increment | `x++` `x--` |
| call and member | `.` `[` `(` |
| primary | `(…)` |

Two consequences are easy to trip over. Bitwise operators bind *less* tightly than
comparison, so `flags & FLAG == 0` parses as `flags & (FLAG == 0)` and does not test
what you meant — parenthesise. And `**` sits below unary, which is why `-2 ** 2` is
`4`:

```ucode
print(4 & 1 == 0, " ", (4 & 1) == 0, "\n");
```
```text
0 true
```

```ucode
print(1 + 2 * 3, " ", (1 + 2) * 3, " ", 2 * 3 ** 2, " ", 1 + 2 < 4 && true, "\n");
```
```text
7 9 18 true
```

The conditional operator is right-associative, so a chain of them reads like nested
`if`s:

```ucode
print(0 ? 1 : 2 ? 2 : 3, "\n");
```
```text
2
```

## Absent operators

Knowing what is *not* there saves time:

- No `instanceof`; use `type()` or `typeof`.
- No `>>>` or `<<<`.
- `throw` is a statement, not an expression; `die()` is the function form of the same
  raise, and either is caught with `try { … } catch (e) { … }`.
- No `new`, no `class`, no `super`, no `this` in a class sense. Callable objects are
  built with a `__call__` metamethod.
- No operator overloading of any kind, and no metamethod for arithmetic or comparison.
- No `await`, no generators, no `yield`, no arrow-function `=>` currying beyond the
  single-arrow form.

## Notes

- `-0.0` is falsy and `NaN != NaN`. The globals `NaN` and `Infinity` exist
  (`vm.c:156-157`), alongside `global`, `modules` and `REQUIRE_SEARCH_PATH`.
- Because `==` coerces numbers and strings but composite values compare by identity,
  the safest habit is to write `===` everywhere and let the type errors tell you where
  a conversion was actually wanted.
- `sprintf("%J", v)` renders infinity as `1e309` and `NaN` as the string `"NaN"`, so
  JSON output never contains the non-standard `Infinity` token (see types.c:3206-3222).
