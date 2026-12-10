# Strings and formatting

String handling in ucode is a handful of short-named functions in the core namespace plus
the two formatting functions `printf()` and `sprintf()`. Everything operates on bytes, not
characters — there is no encoding layer anywhere in this part of the system, and that fact accounts for most
of the behaviour described below.

The full reference for the core builtins is generated from the source and published at ucode-lang.org: *[the core functions reference](https://ucode-lang.org/module-core.html)*.

## Formatting

`sprintf(format, ...)` returns a string; `printf(...)` writes it to standard output and
returns the number of characters written:

```ucode
print(sprintf("%s/%d", "a", 7), " ", type(sprintf("%s", "z")), "\n");

print(printf("x=%d\n", 1), "\n");
```
```text
a/7 string
x=1
4
```

The conversion set is the C one, plus ucode's `%J`:

```ucode
printf("1 [%d] [%u] [%x] [%X] [%o]\n", 255, 255, 255, 255, 255);
printf("2 [%f] [%.2f] [%e] [%g]\n", 3.14159, 3.14159, 3.14159, 3.14159);
printf("3 [%s] [%10s] [%.3s] [%c] [%%] [%J]\n", "abcdef", "abcdef", "abcdef", 65, { a: 1 });
```
```text
1 [255] [255] [ff] [FF] [377]
2 [3.141590] [3.14] [3.141590e+00] [3.14159]
3 [abcdef] [    abcdef] [abc] [A] [%] [{ "a": 1 }]
```

Supported conversions are `d u x X o f e g s c J %`. There are no C length modifiers: `%zu`, `%ld`,
`%hd` and the like are not recognised and come out as literal text, so a count from `length()` or a
size from `fs.stat()` is formatted with `%d`. The usual flags work — field width,
`-` to left-align, `+` for a signed value, `0` to zero-pad, and precision, which means
decimal places for floats and a maximum length for strings:

```ucode
printf("[%5d] [%-5d] [%+d] [%05d]\n", 42, 42, 42, 42);
```
```text
[   42] [42   ] [+42] [00042]
```

`%c` takes an integer and emits the byte; `%J` serialises any value as JSON, which is
covered in chapter 15. `%s` on a composite value gives the display rendering, so objects
arrive in literal form:

```ucode
printf("[%s] [%s]\n", { a: 1 }, null);
```
```text
[{ "a": 1 }] [(null)]
```

`print()` and `warn()` take a list of values rather than a format string, and they omit `null` and
`undefined` arguments entirely — neither `null` nor `(null)` appears — which is the one place the
rendering rules of chapter 4 do not apply:

```ucode
print("[", null, undefined, "]", "\n");
print("[ ", null, undefined, " ]\n");
```
```text
[]
[  ]
```

### Missing and invalid arguments

Formatting never raises. A conversion with no corresponding argument gets a default —
zero for numeric conversions, and the `(null)` placeholder for `%s`:

```ucode
printf("[%d][%s]\n", 1);
```
```text
[1][(null)]
```

An unrecognised conversion specifier is emitted verbatim and consumes no argument, so a
typo produces visibly wrong output rather than an error:

```ucode
printf("%z|%d\n", 1);
```
```text
%z|1
```

`%u` reinterprets the bits as unsigned, exactly as C does — and because ucode integers
are 64-bit throughout, a negative value becomes a 64-bit unsigned quantity rather than a
32-bit one:

```ucode
printf("%d %u\n", -5, -5);
```
```text
-5 18446744073709551611
```

That is `2^64 - 5`, not the `4294967291` a C programmer half-expecting a 32-bit `unsigned`
might guess. Expressions can produce an unsigned integer flavour on their own — `2 ** 63`
is one, as chapter 4 shows — so `%u` is how you render values that would be negative when
read as signed, which is common when handling bitmasks read from `struct` or `ioctl`.

## The string functions

Fifteen functions live in the core namespace: `length`, `trim`, `ltrim`, `rtrim`, `uc`,
`lc`, `index`, `rindex`, `substr`, `split`, `join`, `match`, `replace`, `regexp` and
`wildcard`. The names are short and the first argument is almost always the string, with
two important exceptions noted below.

```ucode
printf("[%s] [%s] [%s]\n", trim("  x  "), ltrim("  x  "), rtrim("  x  "));
printf("[%s] [%s]\n", uc("aB-c"), lc("aB-c"));
```
```text
[x] [x  ] [  x]
[AB-C] [ab-c]
```

`uc` and `lc` are the uppercase and lowercase operations; `trim` without a second argument
strips whitespace from both ends.

### Length and indexing are in bytes

`length()` counts bytes, so a multi-byte character contributes more than one:

```ucode
print(length("héllo"), "\n");
```
```text
6
```

`index()` and `rindex()` return a zero-based byte offset, or **-1** when the needle is
absent — not `null`, which matters because `if (index(s, t))` is true for every found
position *and* is truthy for `-1`. Always compare against `-1`:

```ucode
printf("%d %d %d\n", index("hello world", "o"), rindex("hello world", "o"),
       index("hello world", "z"));
```
```text
4 7 -1
```

Both functions work on arrays as well as strings, returning the element index, and both
return `-1` when the value is absent.

Each takes an optional third argument — a byte offset for strings, an element index for
arrays — so a string can be scanned progressively without copying the remainder on every
pass. A negative offset counts from the end, like `substr()`, and an out-of-range offset
is clamped. For `rindex()` the offset is an upper bound: only indices at or below it are
considered.

```ucode
printf("%d %d %d\n", index("hello world", "o"), index("hello world", "o", 5),
       index("hello world", "l", -3));
printf("%d %d\n", rindex("hello world", "o", 5), index([1, 2, 3, 2, 1], 2, 2));
```
```text
4 7 9
4 3
```

That makes the usual scanning loop read naturally, with the position advancing past each
hit:

```ucode
let s = "one two three", pos = 0, n = 0;

while ((pos = index(s, " ", pos)) >= 0) {
	n++;
	pos++;
}

printf("scan found %d separators\n", n);
```
```text
scan found 2 separators
```

### Substrings and splitting

`substr(string, start [, length])` takes a byte offset and an optional byte count. A
negative start counts from the end, and a missing length runs to the end:

```ucode
printf("[%s] [%s] [%s]\n", substr("hello", 1, 3), substr("hello", 2), substr("hello", -2));
```
```text
[ell] [llo] [lo]
```

`split(string, separator [, limit])` returns an array of the pieces; the limit caps the
number of pieces and leaves the remainder of the string intact in the last one:

```ucode
printf("%J %J\n", split("a,b,c", ","), split("a,b,c", ",", 2));
```
```text
[ "a", "b", "c" ] [ "a", "b,c" ]
```

The separator may be a compiled pattern rather than a string. A pattern that can match
nothing does not stall the split: an empty match at the current position is skipped and
its character becomes part of the next piece, while a non-empty match ends the piece:

```ucode
printf("%J %J\n", split("foo,bar,baz", regexp("[ao]")), split("abc", regexp("b*")));
```
```text
[ "f", "", ",b", "r,b", "z" ] [ "a", "c" ]
```

### join() takes the separator first

`join(separator, array)` — separator first, array second, which is the reverse of the
JavaScript method and of every other function in this chapter. Getting it wrong is silent:

```ucode
printf("[%s] [%s]\n", join("-", [1, 2, 3]), join([1, 2, 3], "-"));
```
```text
[1-2-3] [(null)]
```

The second call returns `null` rather than raising, which is how this mistake usually
presents itself: an empty field in some output far away from the cause.

### Matching and replacing

`match(string, regexp)` needs a real regular expression object as its second argument.
Passing a plain pattern string does not raise — it returns `null`, which is
indistinguishable from "no match":

```ucode
printf("%J %J\n", match("port 8080", "[0-9]+"), match("port 8080", regexp("[0-9]+")));
```
```text
null [ "8080" ]
```

A successful match returns an array of the captured groups, and regular expressions are
POSIX extended, not Perl-style — character classes and repetition work, and the `\d`,
`\w` and `\s` shorthands are rewritten into POSIX classes, but lookaround and the rest
of Perl's pattern language are absent. Chapter 13 covers them properly.

`replace(string, from, to [, count])` replaces every occurrence by default, unlike
JavaScript's `String.prototype.replace` with a string pattern, which replaces only the
first:

```ucode
printf("[%s] [%s] [%s]\n", replace("a-b-c", "-", "+"), replace("aaa", "a", "b", 2),
       replace("hello world", "o", "0", -1));
```
```text
[a+b+c] [bba] [hello world]
```

Note the third case: a count of `-1` replaces *nothing* rather than everything, because the
count is used as an unsigned limit and a negative value is not special-cased. To replace
all occurrences, omit the argument.

`wildcard(string, pattern)` matches a shell-style glob against a whole string — again
subject first, pattern second, the opposite of what the name suggests:

```ucode
printf("%s %s\n", wildcard("index.uc", "*.uc"), wildcard("index.js", "*.uc"));
```
```text
true false
```

## Working with bytes in practice

Because every one of these functions counts bytes, `substr` and `length` can cut a
multi-byte character in half, producing invalid UTF-8 that a terminal will render as a
replacement glyph. For ASCII configuration data this never matters. For user-facing text
— device hostnames, DHCP client names, LuCI page output — the safe patterns are to split
on separators rather than fixed offsets, and to trim with `substr(line, 0, 80)` only where
a broken trailing character is acceptable. The same applies to `index()`: it locates byte
offsets, so an offset meant for display should never be reported as a character column.

The functions themselves are cheap and allocation-light, which is why they are globals
rather than string methods: a template rendering a few hundred DHCP leases in `trim()` and
`split()` does no more than copy bytes, and no object is created per string in the process.
