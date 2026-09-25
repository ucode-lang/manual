# Mathematical functions

The `math` module is a flat namespace of about forty functions plus fifteen named
constants: the trigonometric, exponential and rounding operations of the C math library, and
a handful of sign and comparison helpers. It adds no types and it never raises. Two of its
conventions are worth noting at the outset: the argument order of `clamp()`, and the fact
that a name the module does not export reads back as `null` rather than raising.

```ucode
import * as math from "math";
```

## Constants

The module exports fifteen constants, all doubles, with the values of the corresponding
`M_*` macros of the C library:

| Constant | Value |
| --- | --- |
| `PI` | 3.141592653589793 |
| `PI_2`, `PI_4` | pi/2, pi/4 |
| `E` | 2.718281828459045 |
| `SQRT2`, `SQRT1_2` | sqrt(2), 1/sqrt(2) |
| `LN2`, `LN10` | natural logs of 2 and 10 |
| `LOG2E`, `LOG10E` | base-2 and base-10 log of e |
| `LOG2_10`, `LOG10_2` | log base 2 of 10, log base 10 of 2 |
| `INV_PI`, `INV_2PI`, `INV_SQRT2PI` | 1/pi, 1/(2 pi), 2/sqrt(pi) |

```ucode
import * as math from "math";

printf("%.6f %.6f %.6f\n", math.PI, math.E, math.SQRT2);
printf("%s\n", type(math.PI));
```
```text
3.141593 2.718282 1.414214
double
```

The names follow the C macros loosely rather than any one convention: halves are `PI_2` and
`PI_4`, reciprocals are prefixed `INV_` — `INV_PI` is 1/pi, not 1/PI — and `INV_SQRT2PI` is
2/sqrt(pi) rather than 1/sqrt(2 pi). There is no `TAU` and no `MAX_INT` — and moreover no
`min` or `max` either — those two are core functions rather than module members, as
described below:

```ucode
import * as math from "math";

printf("%s %s\n", math.PI, type(math.PI));
printf("%J %J\n", math.TAU, math.MAX_INT);
```
```text
3.1415926535898 double
null null
```

The constants arrive with the module as properties of its namespace, so a script that
wants a particular value at a precision the module's double does not give is free to
define its own:

```ucode
const PI = 3.141592653589793;

printf("%.15f\n", PI);
```
```text
3.141592653589793
```

```ucode
import * as math from "math";

printf("%.6f %.6f\n", math.deg2rad(180), math.rad2deg(1));
```
```text
3.141593 57.295780
```

For minimum and maximum, the module offers `fmin()` and `fmax()`, each taking two numeric
arguments. The variadic forms are in the core language and need no import at all:

```ucode
printf("%J %J %J\n", min(3, 1, 2), max(3, 1, 2), max(1, 9, -4, 7));
printf("%J %J\n", min(2.5, 2), max("a", "b", "aa"));
```
```text
1 3 9
2 "b"
```

`min()` and `max()` take any number of arguments of any types and return the element the
comparison picks, unchanged in type and flavor: `min(2.5, 2)` is the integer `2`, and
`max("a", "b", "aa")` is a string, ordered by byte comparison. Two details are worth
remembering. With no arguments at all they return `null`, and a `null` argument outranks
every value, so `min(null, 1)` is `null` rather than `1` — a list built by appending
conditionally can therefore poison a result that looks numeric. Passing a single array
argument returns that array, not its smallest element; the elements have to be spread into
the call, which means the loop form is usually the clearer one:

```ucode
let vals = [4, 7, 2, 9];
let best = vals[0];

for (let v in vals) {
	best = min(best, v);
}

printf("min=%J count=%d\n", best, length(vals));
```
```text
min=2 count=4
```

`fmin()` and `fmax()` are the numeric fast paths. Each takes exactly two arguments, coerces
them to double, and always returns a double — including for arguments that are not numbers,
where coercion follows the usual module rules of `null` as zero and an unparseable string as
`NaN`:

```ucode
import * as math from "math";

printf("%J %J %J\n", math.fmin(3, 1), math.fmax(3, 1), math.fmin(2.5, 2));
printf("%J %J\n", math.fmin(null, 1), math.fmin("a", 1));
```
```text
1.0 3.0 2.0
0.0 "NaN"
```

`NaN` has no JSON spelling, which is why `%J` emits it quoted — `%f` renders it as `nan` and
`sprintf("%s", ...)` as `NaN`.

So the choice between the two pairs is: core `min()`/`max()` for any number of arguments of
mixed type, returned unchanged; `math.fmin()`/`math.fmax()` for exactly two numbers when a
double result is wanted and the coercion of chapter 4 is acceptable.

## Integer and floating-point division

Arithmetic operators are in the language, not the module, but this is where their
behaviour matters most. Integer division truncates **toward zero**, so it is not floor
division for negative operands:

```ucode
printf("%s %s %s\n", 7 / 2, -7 / 2, 7.0 / 2);
```
```text
3 -3 3.5
```

Division by zero does not raise, does not produce `NaN`, and — unlike C — keeps no trace
of the sign:

```ucode
printf("%s %s %s\n", 1 / 0, -1 / 0, 0.0 / 0);
```
```text
Infinity Infinity Infinity
```

`-1 / 0` is `Infinity`, not `-Infinity`, and `-1.0 / 0` and `1 / -0.0` agree with it: the
sign of neither operand survives. `0.0 / 0` is IEEE-indeterminate and would be `NaN` in C,
but here too it becomes `+Infinity`, so `isnan()` reports `false` for it. Two consequences
are worth designing around. A computed value that has run off the end of the range cannot
be told apart from one that divided a negative by zero — check the divisor before
dividing. And code that expects `NaN` to flag an indeterminate result will not find it
there.

## Rounding

```ucode
import * as math from "math";

printf("%s %s %s %s\n", math.floor(2.7), math.ceil(2.1), math.trunc(-2.7), math.floor(-2.7));
printf("%s %s\n", math.round(2.5), math.round(3.5));
```
```text
2 3 -2 -3
3 4
```

`round()` rounds halves **away from zero** rather than to nearest even, so `2.5` becomes
`3` and `3.5` becomes `4`. `trunc()` chops toward zero while `floor()` goes to the next
lower integer — the two differ on every negative non-integer.

## Types are preserved where they can be

`abs()` keeps the flavour of its argument: an integer in, an integer out; a double in, a
double out.

```ucode
import * as math from "math";

printf("%s %s\n", math.abs(-5), type(math.abs(-5)));
printf("%s %s\n", math.abs(-5.5), type(math.abs(-5.5)));
```
```text
5 int
5.5 double
```

The one place this goes somewhere unexpected is the most negative integer, whose absolute
value does not fit in the signed range. It does not wrap around — the result comes back as
an unsigned integer:

```ucode
import * as math from "math";

printf("%s\n", math.abs(-9223372036854775807 - 1));
```
```text
9223372036854775808
```

Format such a value with `%u`, as chapter 21 discusses, and remember it cannot be compared
as a signed quantity.

## clamp() takes the maximum first

`clamp(x, max, min)` — the upper bound is the second argument and the lower bound the
third. The documented example makes the convention plain, if unidiomatic:

```ucode
import * as math from "math";

printf("%s %s %s\n", math.clamp(190, 200, 180), math.clamp(1000, 200, 180),
       math.clamp(-1000, 200, 180));
```
```text
190 200 180
```

Call it the way `clamp(x, min, max)` would suggest and the function still returns a
plausible number — it always returns the second argument whenever the value is anywhere
outside the reversed interval, so a limit written the wrong way round pins everything to
the minimum:

```ucode
import * as math from "math";

printf("%s %s\n", math.clamp(50, 0, 100), math.clamp(75, 0, 100));
```
```text
0 0
```

Both readings of `clamp(v, 0, 100)` should bracket the input between 0 and 100; instead,
every value collapses to `0`, because `0` is read as the upper bound. The arguments are
documented as `max` before `min`, the order used by scaling code that names the
full-deflection limit first. Bounds passed in the opposite order do not raise: the second
argument is taken as the maximum, so the result is that value whenever it is below the
third.

## Sign functions

```ucode
import * as math from "math";

printf("%s %s %s %s\n", math.sign(-7), math.sign(0), math.sign(3), math.copysign(3, -1));
printf("%s %s %s\n", math.signbit(-0.0), math.signbit(0.0), math.signnz(-0.0));
```
```text
-1 0 1 -3
-1 0 1
```

`signbit()` returns `-1` or `0`, not a boolean, so it composes arithmetically but should
not be tested with `if (math.signbit(x))` on the assumption that `0` means positive and
anything else means negative — which happens to work here, though only by luck of the
encoding. `signnz()` ("non-zero") reports `1` for a negative zero rather than `0`, which
is the whole reason it exists alongside `signbit()`.

## Random numbers

`rand()` returns an integer in the range `[0, 2^31)`. It is seeded automatically on first
use, so successive program runs give different sequences; `srand(seed)` pins the sequence
for reproducibility:

```ucode
import * as math from "math";

math.srand(42);
let a = [math.rand(), math.rand()];

math.srand(42);
let b = [math.rand(), math.rand()];

printf("%s\n", a[0] == b[0] && a[1] == b[1]);
```
```text
true
```

The module records whether `srand()` has been called in the VM registry under the key
`math.srand_called`, which is what lets the first `rand()` seed itself lazily and a later
explicit seeding still take effect. To get a floating-point value in `[0, 1)`, divide by
`2147483648.0` — writing `2147483647` gives a range that includes `1.0`, and dividing by
the integer `2147483647` instead keeps the expression in integer arithmetic and yields
`0`.

## No errors, only conversions

Every function coerces its arguments to a number rather than rejecting bad input. `null`
becomes `0`, and an operation with no mathematical answer yields `NaN` or an infinity:

```ucode
import * as math from "math";

printf("%s %s %s %s\n", math.sqrt(null), math.abs(null), math.sqrt(-1), math.log(0));
```
```text
0 NaN NaN -Infinity
```

Note the asymmetry between `sqrt(null)` and `abs(null)`: the same `null` becomes `0` in one
and `NaN` in the other, because the underlying conversion differs between code paths.
Neither raises, so a mistaken argument surfaces as a `NaN` several operations downstream —
`isnan()` at the point of use is the only reliable guard.

The accuracy helpers are the reason to prefer this module over hand-rolled arithmetic:
`log1p(x)` and `expm1(x)` stay precise for tiny `x` where `log(1+x)` and `exp(x)-1` lose
every significant digit, and `hypot()` and `cbrt()` avoid the intermediate overflow a naive
`sqrt(x*x + y*y)` or `x ** (1/3)` runs into.

```ucode
import * as math from "math";

printf("%.6f %.6f %.1f %.1f\n", math.expm1(1), math.log1p(1), math.log2(1024), math.hypot(3, 4));
```
```text
1.718282 0.693147 10.0 5.0
```
