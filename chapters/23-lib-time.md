# Time

Seven functions cover time in ucode: `time()`, `clock()`, `sleep()`, `localtime()`,
`gmtime()`, `timegm()` and `timelocal()`. There is no date type, no duration type and no
formatting function — the representation of a moment is an integer count of seconds, and
the representation of a broken-down moment is a plain object. The convenience of working
with time in ucode is therefore exactly the convenience of working with objects and
`sprintf()`.

The full reference for the core builtins is generated from the source and published at ucode-lang.org: *[the core functions reference](https://ucode-lang.org/module-core.html)*.

## Reading the clock

`time()` returns seconds since the epoch:

```ucode
print(type(time()), " ", time() > 1700000000, "\n");
```
```text
int true
```

`clock()` returns a two-element array of seconds and nanoseconds, which is more precise
than `time()` and is the function to reach for when measuring how long something took. Its
argument selects the clock: falsy (or omitted) gives the realtime clock, which jumps when
the system clock is adjusted, and truthy gives the monotonic clock, which does not:

```ucode
let start = clock(true);
let sum = 0;

for (let i = 0; i < 100000; i++) {
	sum += i;
}

let stop = clock(true);

printf("sum=%d tuple=%s went-backwards=%s\n", sum, type(stop), stop[0] < start[0]);
```
```text
sum=4999950000 tuple=array went-backwards=false
```

The two elements are seconds and nanoseconds; nanoseconds make the difference between two
readings precise without any floating point, which is what makes the tuple worth its
awkwardness.

The seconds-since-boot figure is only as meaningful as the platform's monotonic clock —
on a device that has not resynced since power-up, `clock()` without an argument reads
1970. The difference between two monotonic readings is always valid, which is the point.

## sleep() counts milliseconds

This is the single most common source of bugs in small ucode scripts. The argument to
`sleep()` is a count of **milliseconds**, converted with `ucv_to_integer()`, so a
fractional value meant as seconds is truncated to a fraction of a millisecond and rounds
down to no delay at all:

```ucode
printf("%s %s\n", sleep(0.01), sleep(1));
```
```text
false true
```

The return value reports whether the call did anything: `false` when the argument was
invalid or not greater than zero, `true` after an actual delay. Note that `sleep(1)`
returns `true` — and sleeps for one millisecond, not one second. Two seconds is
`sleep(2000)`.

The implementation is a `select()` with no file descriptors, so a signal can cut the delay
short and the return value will still be `true`. Anything waiting on an interval in a
long-running script should re-read the clock rather than trust that the full delay
elapsed.

## Broken-down time

`localtime(secs)` and `gmtime(secs)` return an object with nine fields:

```ucode
printf("%J\n", localtime(0));
```
```text
{ "sec": 0, "min": 0, "hour": 1, "mday": 1, "mon": 1, "year": 1970, "wday": 4, "yday": 1, "isdst": 0 }
```

The field names are deliberately familiar, and four of their values are deliberately not
what `struct tm` would give, because the C conventions are a constant source of
off-by-one errors:

| Field | Meaning | Deviation from `struct tm` |
| --- | --- | --- |
| `sec`, `min` | 0–59, 0–59 | — |
| `hour` | 0–23 | — |
| `mday` | day of month | 1-based, as in C |
| `mon` | month | **1–12**, not 0–11 |
| `year` | year | **four digits**, not years since 1900 |
| `wday` | day of week | **1 = Monday … 7 = Sunday**, not 0 = Sunday |
| `yday` | day of year | **1–366**, not 0–365 |
| `isdst` | daylight saving in effect | integer `0` or `1`, not a boolean |

The day-of-week numbering is verifiable at either end of a week — 1970-01-04 was a Sunday
and 1970-01-05 a Monday:

```ucode
printf("Sun=%d Mon=%d Thu=%d\n", localtime(3 * 86400).wday,
       localtime(4 * 86400).wday, localtime(0).wday);
```
```text
Sun=7 Mon=1 Thu=4
```

`localtime()` obeys the system timezone setting, so the same epoch value can render an
hour apart across a daylight-saving boundary.

## Going back to seconds

`timegm()` interprets a broken-down object as UTC; `timelocal()` interprets it as local
time. Matching pairs round-trip exactly:

```ucode
let t = 1000000000;
printf("%d %d\n", timegm(gmtime(t)), timelocal(localtime(t)));
```
```text
1000000000 1000000000
```

Mixing them shifts the result by the UTC offset — and the shift is not always the offset
you expect, because the `isdst` field travels with the object and `timelocal()` believes
it:

```ucode
let t = 1000000000;
printf("%d %d\n", timelocal(gmtime(t)), timegm(localtime(t)));
```
```text
999996400 1000007200
```

The first value is three hours and twenty minutes off from the second, not a clean hour:
`gmtime()` produced an object with `isdst: 0`, `timelocal()` took that literally and used
the standard-time offset, while the instant itself fell inside daylight saving. The rule
worth
memorising is the simple one — build the object with `gmtime()`, hand it to `timegm()`;
build it with `localtime()`, hand it to `timelocal()`. When constructing an object by hand,
set `isdst` explicitly, since `timelocal()` will otherwise assume standard time.

## Formatting, or the lack of it

There is no `strftime()` — the name is simply not defined — so a timestamp is assembled
from the broken-down fields with `sprintf()`:

```ucode
function iso8601(ts) {
	let t = gmtime(ts);

	return sprintf("%04d-%02d-%02dT%02d:%02d:%02dZ",
	               t.year, t.mon, t.mday, t.hour, t.min, t.sec);
}

printf("%s\n", iso8601(1000000000));
```
```text
2001-09-09T01:46:40Z
```

The padding is worth writing out by hand rather than abbreviating, since a mon or hour of
`9` would otherwise produce `2001-9-9`, which sorts before `2001-10-01` in a log file.
Because the pieces are just integers in a plain object, the same object can be serialised
straight to JSON for a log record — one of the few places where the absence of a date type
is an advantage rather than an inconvenience.
