# Strings

## Literal strings

A string literal is written between double or single quotes; the two forms are equivalent and both
allow the other quote unescaped inside. A literal may not span a raw newline — write `\n` instead:

```ucode
let a = "hello", b = 'it\'s', c = "she said \"hi\"";

printf("%J %J %J\n", a, b, c);
```
```text
"hello" "it's" "she said \"hi\""
```

The escapes are the familiar C ones:

```ucode
printf("%J %J %J\n", "tab:\tx", "newline:\nx", "backslash: \\");
```
```text
"tab:\tx" "newline:\nx" "backslash: \\"
```

`\xHH` represents one byte by two hexadecimal digits, `\NNN` represents one byte by up to three octal digits,
and `\uHHHH` takes a Unicode code point and encodes it as UTF-8:

```ucode
printf("%J %J %J %J\n", "\x41", "\101", "\u0041", "\u00e9");
```
```text
"A" "A" "A" "é"
```

Any other character after a backslash is taken literally, so `\d` is `d`. To write a literal
backslash — a Windows-style path, a regex fragment — double it. There is no raw-string form; a
regular expression is usually written as a `regexp()` argument (chapter 13), where the pattern is
still a string and still needs doubled backslashes.

A string is a byte sequence and may contain zero bytes; length counts bytes:

```ucode
printf("%J %J\n", length("a\0b"), length("\u00e9"));
```
```text
3 2
```

## Template literals

A string written between backticks is a *template literal*. It may span raw newlines, it understands
the same escapes as a quoted literal, and `${` … `}` splices the value of an expression into it:

```ucode
let username = "jow";

printf("%s\n", `hello ${"world"}`);
printf("%s\n", `2 + 2 = ${2 + 2}`);
printf("%s\n", `user: ${username ? `user ${username}` : "anonymous"}`);
printf("%s\n", `first
second`);
```
```text
hello world
2 + 2 = 4
user: user jow
first
second
```

Interpolation is an expression, not a statement: `${}`, `${ if (x) {} }` and `${ let y = 1 }` are
syntax errors, while conditionals, function calls, property access and further template literals are
fine — the braces open a fresh lexical context, so a placeholder can contain quotes and backticks of
its own, escaped as `` \` `` and `` \${ `` when they should be literal text:

```ucode
let o = { a: 1 }, list = [1, 2];

printf("%s %s %s\n", `${o}`, `${list}`, `${"}"}`);
printf("%s\n", `cost: \${1}, escaped backtick: \` and interpolated ${o.a + 1}`);
```
```text
{ "a": 1 } [ 1, 2 ] }
cost: ${1}, escaped backtick: ` and interpolated 2
```

A template literal compiles to a sequence of `+` concatenations, so the interpolated values follow the
coercion rules of the addition operator (chapter 6): strings pass through, objects and arrays render as
JSON, `null` becomes `null`, and a `regexp` or `resource` yields `""`.

Adjacent literals are never joined by juxtaposition, in either syntax — `"a" "b"` is a syntax error and
so is `` `a` `b` `` (with its own message, "Adjacent template literals are not implicitly
concatenated"). Write `+`, or put both parts in one literal.

Template literals are a feature of the language and are unrelated to the template *files* processed by
`uhttpd`, `utpl` and `ucode -T`, which use `{{ … }}` and `{% … %}` markup instead (chapter 16). Inside
such a file, backtick literals can still be used within `{{ }}` expressions.

## Byte strings

Strings hold bytes, not characters. `length()` counts bytes, `substr()` and `index()` count bytes,
and `ord()` and `chr()` deal with single byte values:

```ucode
printf("%J %J %J\n", length("äb"), ord("äb", 0), substr("äb", 2));
printf("%J %J %J\n", ord("A"), ord("A", 0), chr(65, 66));
```
```text
3 195 "b"
65 65 "AB"
```

The `ä` takes two bytes, so `substr("äb", 1, 1)` hands back a lone continuation byte instead of a
character — nothing complains, but the result is not valid UTF-8 on its own. Case mapping works on
ASCII letters only and passes everything else through unchanged:

```ucode
printf("%J %J\n", uc("ätherNet"), lc("ÄThERnet"));
```
```text
"äTHERNET" "Äthernet"
```

`uchr()` is the counterpart of `ord()` at the code-point level: it takes numbers and produces UTF-8.
Values outside `0`..`0x10FFFF` become the replacement character:

```ucode
printf("%J %J %J\n", uchr(0xe9), uchr(0x41, 0x2d, 0x1f600), length(uchr(0xe9)));
```
```text
"é" "A-😀" 2
```

## Values are not objects

A string is a value, not an object: it has no properties and no methods, and it cannot be indexed
with brackets. Every string operation is a function of the language or of a module:

```ucode
printf("%J\n", (function () { try { return "abc".upper(); } catch (e) { return "error: " + e; } })());
printf("%J\n", (function () { try { return "abc"[1]; } catch (e) { return "error: " + e; } })());
printf("%J %J\n", substr("abc", 1, 1), index("abc", "b"));
```
```text
"error: left-hand side expression is not an array or object"
"error: left-hand side expression is not an array or object"
"b" 1
```

Where a language with string indexing would write `s[i]`, ucode asks for a slice or for the byte
value — `substr(s, i, 1)` is the piece at position `i` and `ord(s, i)` is its numeric value, and both
accept a negative position counted from the end:

```ucode
printf("%J %J %J\n", substr("abc", 1, 1), ord("abc", 1), substr("abc", -1));
```
```text
"b" 98 "c"
```

For the same reason, strings are not containers: `map()`, `filter()`, `sort()`, `keys()` and
`values()` answer `null` on them, a `for` loop over a string produces nothing, and neither `in` nor
`exists()` holds:

```ucode
printf("%J %J %J %J\n", map("abc", (c) => c), keys("abc"), "a" in "abc", exists("abc", "a"));
printf("%J\n", (function () { let out = []; for (let c in "abc") push(out, c); return out; })());
```
```text
null null false false
[ ]
```

To iterate the characters or bytes of a string, take a slice per position:

```ucode
let s = "abc", chars = [], bytes = [];

for (let i = 0; i < length(s); i++) {
	push(chars, substr(s, i, 1));
	push(bytes, ord(s, i));
}

printf("%J %J\n", chars, bytes);
```
```text
[ "a", "b", "c" ] [ 97, 98, 99 ]
```

## Concatenation and conversion

`+` concatenates whenever either operand is a string; no operand is ever converted to a number by
`+`. The other arithmetic operators go the other way and convert strings numerically, yielding `NaN`
for a string that does not start with a number:

```ucode
printf("%J %J %J\n", "a" + "b", "count: " + 5, "abc" + 0);
printf("%J %J %J %J\n", "5" - 2, "5" * 2, "5" / 2, "5" % 2);
```
```text
"ab" "count: 5" "abc0"
3 10 2 1
```

Non-string values become strings through concatenation, through `sprintf()` (chapter 21) or through
the `%J` conversion, which renders a value the way the language itself prints it:

```ucode
printf("%s | %s | %s\n", null, [1, 2], { a: 1 });
printf("%J | %J | %J\n", null, [1, 2], { a: 1 });
```
```text
(null) | [ 1, 2 ] | { "a": 1 }
null | [ 1, 2 ] | { "a": 1 }
```

Note the difference for `null`: `%s` on a null pointer prints `(null)`, while `%J` prints `null`.
`%J` is what to use for building or inspecting JSON-ish text (chapter 15).

## Comparison

Strings compare byte by byte, which orders the uppercase letters before the lowercase ones and makes
any prefix sort before the longer string. Equality is by content — two separately built strings with
the same bytes are equal — and no string equals `null`:

```ucode
printf("%J %J %J\n", "a" < "b", "Z" < "a", "10" < "9");
printf("%J %J %J\n", "ab" == "a" + "b", "" == null, "abc" < "abcd");
```
```text
true true true
true false true
```

Case-insensitive comparison is done by mapping both sides first:

```ucode
let a = "WLAN0", b = "wlan0";

printf("%J %J\n", a == b, lc(a) == lc(b));
```
```text
false true
```

## Substrings and searching

`substr(str, off[, len])` extracts a piece. A negative `off` counts from the end, an omitted `len`
runs to the end, a negative `len` drops that many bytes from the end, and an `off` beyond the string
yields the empty string:

```ucode
printf("%J %J %J %J\n", substr("hello", 1), substr("hello", 1, 3), substr("hello", -2), substr("hello", -4, -1));
printf("%J %J\n", substr("hello", 99), substr("hello", 0, 99));
```
```text
"ello" "ell" "lo" "ell"
"" "hello"
```

`index()` and `rindex()` return the byte offset of the first and last occurrence, or `-1`. Both take
an optional offset argument that limits the search (chapter 21):

```ucode
printf("%J %J %J\n", index("hello world", "o"), rindex("hello world", "o"), index("hello world", "z"));
printf("%J %J\n", index("hello world", "o", 5), rindex("hello world", "o", 5));
```
```text
4 7 -1
7 4
```

`split()` cuts a string into an array, on a literal string or on a regular expression, and an
optional limit caps the number of pieces, so the remainder lands in the last element whole:

```ucode
printf("%J %J\n", split("a,b,,c", ","), split(",a,", ","));
printf("%J %J\n", split("a:1:b:2", ":") , split("a:1:b:2", ":", 2));
printf("%J\n", split("a1b22c", regexp("[0-9]+")));
```
```text
[ "a", "b", "", "c" ] [ "", "a", "" ]
[ "a", "1", "b", "2" ] [ "a", "1:b:2" ]
[ "a", "b", "c" ]
```

## Matching and replacing

`match(subject, re)` returns the match and its capture groups as an array, or `null`. The pattern
argument has to be a regular expression value — a plain string is matched literally, and metacharacters
in it are then part of the pattern:

```ucode
printf("%J\n", match("10.0.0.1/24", regexp("^([0-9.]+)/([0-9]+)$")));
printf("%J %J\n", match("iface:   lan", regexp(":[[:space:]]*([[:alnum:]]+)")), match("abc", regexp("q")));
printf("%J %J\n", match("iface: lan", /l.n/), match("iface: lan", "l.n"));
```
```text
[ "10.0.0.1/24", "10.0.0.1", "24" ]
[ ":   lan", "lan" ] null
[ "lan" ] null
```

The last line shows that a pattern has to be a regular expression — written as `regexp(...)` or as a
`/.../` literal (chapter 13). A plain string is not compiled on the way in and never matches; the
answer is `null`, which is indistinguishable from a regular expression that found nothing.
`replace()` and `split()` are the two functions that also accept a plain string as their pattern.

A global regular expression makes `match()` return one array per match instead:

```ucode
printf("%J\n", match("a1 b22 c333", regexp("[0-9]+", "g")));
```
```text
[ [ "1" ], [ "22" ], [ "333" ] ]
```

`replace(subject, pattern, replacement[, limit])` takes either a plain string or a regular expression,
and the two behave differently: a string replaces **every** occurrence, a regular expression replaces
the **first** match unless it carries the `g` flag. `limit` caps the number of replacements either
way. With a regular expression, `$1` up to `$9` in the replacement refer to its capture groups; `$0`
is not special. A function may be given as the replacement, and it is called once per match:

```ucode
printf("%J %J\n", replace("a-b-c", "-", "+"), replace("a-b-c", "-", "+", 1));
printf("%J %J\n", replace("a1 b22", regexp("[0-9]+"), "N"), replace("a1 b22", regexp("[0-9]+", "g"), "N"));
printf("%J\n", replace("2024-01-02", /([0-9]+)-([0-9]+)-([0-9]+)/, "$3/$2/$1"));
printf("%J\n", replace("a1 b22 c3", /([0-9]+)/g, (m, n) => "<" + n + ">"));
printf("%J\n", replace("a1 b22 c3", /[0-9]+/g, "N", 2));
```
```text
"a+b+c" "a+b-c"
"aN b22" "aN bN"
"02/01/2024"
"a<1> b<22> c<3>"
"aN bN c3"
```

A subject that is not a string is converted first, and a subject or pattern without a match comes
back unchanged:

```ucode
printf("%J %J\n", replace(1212, "1", "x"), replace("abc", regexp("q"), "X"));
```
```text
"x2x2" "abc"
```

`wildcard(subject, pattern[, ignorecase])` matches shell-style globs — `*`, `?` and `[...]` — and is
the convenient test when a full regular expression would be overkill:

```ucode
printf("%J %J %J %J\n", wildcard("eth0.100", "eth*"), wildcard("eth0", "eth?"), wildcard("wlan0", "WLAN?"), wildcard("wlan0", "WLAN?", true));
```
```text
true true false true
```

## Trimming

`trim()`, `ltrim()` and `rtrim()` strip whitespace from both ends, the left end and the right end
respectively. A second argument gives a set of characters to strip instead of whitespace — a set, not
a substring:

```ucode
printf("%J %J %J\n", trim("  x  "), ltrim("  x  "), rtrim("  x  "));
printf("%J %J\n", trim("--x--", "-"), trim("abccba", "abc"));
```
```text
"x" "x  " "  x"
"x" ""
```

## Bytes and hexadecimal

`chr()` turns numbers into bytes (values above 255 are truncated to 255, negative ones become zero
bytes) and `ord()` reads a byte back:

```ucode
printf("%J %J\n", chr(65, 66, 67), ord("abc", 1));
printf("%J %J\n", ord(chr(256)), ord(chr(-1)));
```
```text
"ABC" 98
255 0
```

Three functions deal with hexadecimal, and they do different things. `hex()` converts a string of hex
digits to a number — it is the counterpart of `int(x, 16)`, not a way to render a number as hex.
`hexenc()` encodes a byte string as hex digits and `hexdec()` decodes them back, tolerating (and by
default skipping) spaces and newlines:

```ucode
printf("%J %J %J\n", hex("ff"), hex("0xff"), hex("zz"));
printf("%J %J\n", hexenc("Hi"), hexdec("4869"));
printf("%J\n", hexdec("48 69\n"));
```
```text
255 255 "NaN"
"4869" "Hi"
"Hi"
```

An optional `0x` prefix is accepted by `hex()`, and a value that is not a number is reported as
`NaN` rather than as an error.

To render a number as hex, use `sprintf()` with `%x` or `%X` (chapter 21):

```ucode
printf("%J %J %J\n", sprintf("%x", 255), sprintf("%08X", 255), int("ff", 16));
```
```text
"ff" "000000FF" 255
```

One caution about `int()`: it parses in base 10 unless told otherwise, and it stops at the first
character that is not a digit in that base, so a `0x` prefix does not switch it to hexadecimal:

```ucode
printf("%J %J %J\n", int("0x10"), int("0x10", 16), int("12abc"));
```
```text
0 16 12
```

## Strings in practice

Reading a `CIDR` address with one regular expression and no indexing:

```ucode
let m = match("192.168.1.10/24", regexp("^([0-9.]+)/([0-9]+)$"));

if (m) {
	printf("addr=%s prefix=%s net=%s\n", m[1], m[2],
		join(".", slice(split(m[1], "."), 0, 3)) + ".0");
}
```
```text
addr=192.168.1.10 prefix=24 net=192.168.1.0
```

Turning the output of a command into structured lines:

```ucode
let text = "lan  up  10.0.0.1\nwan  down  0.0.0.0\n";

let rows = filter(
	map(split(trim(text), "\n"),
		(line) => filter(split(line, regexp("[[:space:]]+")), (f) => f != "")),
	(row) => length(row) > 0);

printf("%J\n", rows);
```
```text
[ [ "lan", "up", "10.0.0.1" ], [ "wan", "down", "0.0.0.0" ] ]
```

To quote a value for a shell command, wrap it in single quotes, with each embedded single quote turned
into an escaped one:

```ucode
function shell_quote(s) {
	return "'" + replace(s, "'", "'\\''") + "'";
}

printf("%s\n", shell_quote("it's here"));
```
```text
'it'\''s here'
```

## Base 64

`b64enc()` and `b64dec()` convert between byte strings and their base64 representation. Both work on
bytes, so binary data and multi-byte text round-trip unchanged:

```ucode
printf("%J %J\n", b64enc("Hi"), b64dec("SGk="));
printf("%J %J\n", b64enc(chr(0, 255, 128)), hexenc(b64dec("AP+A")));
printf("%J\n", b64enc("héllo"));
```
```text
"SGk=" "Hi"
"AP+A" "00ff80"
"aMOpbGxv"
```

The decoder ignores whitespace anywhere in its input and answers `null` for any character outside the
base64 alphabet — a corrupt value and a missing pad are reported the same way, without a message.
Unlike `hexdec()`, `b64dec()` takes no argument naming extra characters to skip; only whitespace is
tolerated:

```ucode
printf("%J %J %J\n", b64dec("SG k="), b64dec("S G k ="), b64dec("SGk="));
printf("%J %J\n", b64dec("SGk"), b64dec("!!!"));
```
```text
"Hi" "Hi" "Hi"
null null
```

The input must otherwise be well formed: it has to be a whole number of four-character quanta once
whitespace is removed, the padding has to be canonical (the unused bits of the last quantum must be
zero, which is why `SG==` is refused while `YQ==` decodes), and nothing but whitespace may follow the
pad:

```ucode
printf("%J %J\n", b64dec("SGk="), b64dec("YQ=="));
printf("%J %J %J\n", b64dec("SGk"), b64dec("SGk=SGk="), b64dec("SG=="));
```
```text
"Hi" "a"
null null null
```

## Reference: string functions

| Function | Result |
|---|---|
| `length(s)` | byte length; `null` for numbers |
| `substr(s, off[, len])` | substring, negative `off`/`len` count from the end; `substr(s, i, 1)` is `s[i]` elsewhere |
| `index(s, needle[, off])` | first byte offset, `-1` if absent |
| `rindex(s, needle[, off])` | last byte offset at or before `off`, `-1` if absent |
| `split(s, sep[, limit])` | array of pieces; `sep` may be a `regexp` |
| `join(sep, arr)` | string of `arr` elements separated by `sep` |
| `replace(s, pat, repl[, limit])` | string pattern: all occurrences; regexp: first match unless it has `g`; `limit` caps either; `$1`..`$9` or a function as `repl` |
| `match(s, re)` | match plus groups, `null` if none; array of arrays with the `g` flag; a plain string pattern never matches |
| `wildcard(s, pat[, icase])` | `true`/`false` glob match |
| `trim(s[, set])` / `ltrim` / `rtrim` | strip whitespace, or the given character set |
| `uc(s)` / `lc(s)` | ASCII case mapping |
| `chr(n...)` / `ord(s[, i])` | bytes from numbers; byte at position `i` — with `substr(s, i, 1)`, the stand-in for indexing |
| `b64enc(s)` / `b64dec(b)` | base64 of a byte string, back from base64 (whitespace ignored, `null` if undecodable) |
| `uchr(cp...)` | UTF-8 from code points |
| `hex(s)` | number from a hex string, `NaN` if not hex |
| `hexenc(s)` / `hexdec(h[, skip])` | byte string to hex, hex string to bytes |
| `sprintf(fmt, ...)` / `printf` / `print` | formatting and output (chapter 21) |
| `` `text ${expr} text` `` | template literal: concatenation with interpolation, raw newlines allowed |

None of these modify the subject: every one returns a new string, since a string value never changes.
