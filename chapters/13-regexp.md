# Regular expressions

Regular expressions in ucode are POSIX extended regular expressions, compiled and matched
by the C library the interpreter is built against. That single fact governs everything
else in this chapter: ucode contributes the syntax for writing a pattern and the shape of
the results, but the matching engine itself belongs to glibc, musl or whichever libc the
build targets. The practical consequence is that the feature set is POSIX, not Perl — and
that it can vary between the machine you develop on and the router your script ships to.

The full reference for the core builtins is generated from the source and published at ucode-lang.org: *[the core functions reference](https://ucode-lang.org/module-core.html)*.

## Compiling a pattern

A pattern is compiled into a regexp value, either by calling `regexp()` or by writing a
literal:

```ucode
printf("%J %J\n", match("port 8080", regexp("[0-9]+")), match("abc", /ab/));
```
```text
[ "8080" ] [ "ab" ]
```

`match()` needs a compiled pattern. Passing a plain string as the second argument does not
raise; it returns `null`, which is indistinguishable from "no match", and is the way this
mistake usually reveals itself:

```ucode
printf("%J\n", match("port 8080", "[0-9]+"));
```
```text
null
```

A literal is convenient but ambiguous with division — the parser has to guess from context,
and `x / 2 / 3` is arithmetic, not a pattern. A pattern containing a slash is easier to
read in `regexp()` form, where the string escaping is also explicit:

```ucode
printf("%J %J\n", match("foo/bar", regexp("foo/(.+)")), match("2/3", /\/(.+)\//));
```
```text
[ "foo/bar", "bar" ] null
```

### Literals are compiled; `regexp()` is not

The two forms are not interchangeable in cost. A literal is a compile-time constant: the
compiler emits the compiled pattern into the script's constant pool (`compiler.c:76`,
`uc_compiler_emit_regexp()` at `compiler.c:676`), so it is built once when the script is
loaded and each evaluation merely references it. `regexp()` is an ordinary function call —
it runs `regcomp()` every time control passes over it (`types.c:1485`).

The difference is invisible for a single match but expensive in a loop. Matching a fixed string 300,000
times on the development host took 0.51 s with a literal and 0.62 s with `regexp()` in the
loop — about a fifth of the runtime spent recompiling a pattern that never changed, on top
of the function-call overhead itself. On the slower flash-and-RAM parts these scripts
usually run on, that proportion is worse.

So the guidance is not a stylistic preference. Use a literal when the pattern is static.
When the pattern is built at runtime — assembled from a configuration value, say — compile
it once outside the loop and reuse the value:

```ucode
let pattern = regexp(sprintf("^%s$", "eth[0-9]"));
let n = 0;

for (let i = 0; i < 3; i++) {
	if (match("eth1", pattern)) {
		n++;
	}
}

printf("%d matched\n", n);
```
```text
3 matched
```

Recompiling inside the loop would call `regcomp()` again on every iteration for a pattern that
cannot have changed. The same reasoning applies to any function whose arguments are
loop-invariant; `regexp()` is simply the case where the wasted work is a compile rather
than an arithmetic operation.

## POSIX, not Perl

The most frequently missing Perl constructs are the character class shorthands, with one
twist: the lexer rewrites them in regexp **literals**, but only **outside character
classes**, so `\d` in a literal compiles to the digit class and matches digits, while in
a string-constructed pattern — or inside a bracket expression — `\d` is just `d`:

```ucode
printf("%J %J %J\n", match("a1b2", /\d+/), match("a1b2", /[\d]/), match("a1b2", regexp("\\d+")));
```
```text
[ "1" ] null null
```

The same applies to `\D`, `\w`, `\W`, `\s` and `\S`: in a literal outside a character
class each is spelled out as the matching POSIX class, and anywhere else each is the
ordinary letter. Other escapes are not part of the rewrite — in a literal `\b` is a
bare `b`, not a word boundary. The safe habit for any pattern that will be built from a
string is to write `[0-9]`, `[a-z]`, `[:space:]` and friends explicitly. Lookaround is
absent as well, and unlike a non-matching pattern, it is rejected outright at compile
time:

```ucode
try {
	regexp("(?=b)c");
}
catch (e) {
	printf("%s: %s\n", e.type, e.message);
}
```
```text
Syntax error: Invalid preceding regular expression
```

Alternation follows POSIX's leftmost-longest rule rather than Perl's leftmost-first, which
changes the answer for patterns where the order of alternatives was thought to matter:

```ucode
printf("%J\n", match("ab", regexp("(a|ab)")));
```
```text
[ "ab", "ab" ]
```

Perl would report `a`, because it takes the first alternative that lets the overall match
succeed. POSIX takes the longest match, so the second alternative wins even though it is
listed later. This is worth checking whenever a pattern was ported from another language;
the fix, when a preference is genuinely wanted, is to make the alternatives mutually
exclusive rather than to order them.

## Flags

Three flags are recognised, and only three: `i` for case-insensitive matching, `s` for
dot-matches-newline, and `g` for global matching. Anything else raises:

```ucode
try {
	regexp("a", "m");
}
catch (e) {
	printf("%s: %s\n", e.type, e.message);
}
```
```text
Type error: Unrecognized flag character 'm'
```

There is no `m` flag because anchors are already newline-aware: `^` matches after a newline
and `$` before one, with no flag needed — the engine is compiled with `REG_NEWLINE`, except
when `s` is in effect, in which case `.` is allowed to cross a line boundary:

```ucode
printf("%J %J\n", match("one\ntwo", regexp("^two")), match("line1\nline2", regexp("line2$")));
printf("%J %J\n", match("a\nb", regexp("a.b")), match("a\nb", regexp("a.b", "s")));
```
```text
[ "two" ] [ "line2" ]
null [ "a\nb" ]
```

`i` behaves as expected:

```ucode
printf("%J\n", match("HELLO", regexp("hello", "i")));
```
```text
[ "HELLO" ]
```

## Results

`match()` returns an array holding the whole match followed by each capturing group, or
`null` when the pattern does not match. A group that participated in nothing comes back as
`null` in its position:

```ucode
printf("%J\n", match("abc123", regexp("([a-z]+)([0-9]+)")));
printf("%J\n", match("b", regexp("(a)|(b)")));
```
```text
[ "abc123", "abc", "123" ]
[ "b", null, "b" ]
```

Because there are no named groups, elements are addressed by position, and index `0` is the
whole match. An empty match is still a match — `match("", regexp(".*"))` returns a
one-element array holding the empty string — so testing the result for `null` is the only
reliable way to ask "did it match?".

With `g`, the result is one array per match, nested in an outer array:

```ucode
printf("%J\n", match("a1b2c3", regexp("[0-9]", "g")));
printf("%J\n", match("ABC abc", regexp("[a-z]+", "g")));
```
```text
[ [ "1" ], [ "2" ], [ "3" ] ]
[ [ "abc" ] ]
```

The second example shows `g` without `i` skipping the uppercase run entirely. Note what is
*not* in the result: no offsets, no match lengths. To know where a match began, the usual
approach is to `match()` and then `index()` against the original string, or to structure
the pattern so that the interesting part arrives as a group.

## Replacing

`replace()` accepts a compiled pattern in place of a literal search string, and captures
are referenced in the replacement as `$1`, `$2` and so on:

```ucode
printf("[%s]\n", replace("2024-01-15", regexp("([0-9]+)-([0-9]+)-([0-9]+)"), "$3/$2/$1"));
```
```text
[15/01/2024]
```

Besides the numbered groups, the replacement text recognises a few special
sequences: `$&` is the whole match, `` $` `` is the text before it, `$'` is the text
after it, and `$$` is a literal dollar sign. What does **not** expand is `$0` — despite
appearing natural, it is left as a literal in the output. To include the matched text,
capture it as a group and write `$1`:

```ucode
printf("[%s]\n", replace("2024-01-15", regexp("([0-9]+)"), "<$0>"));
```
```text
[<$0>-01-15]
```

A pattern without `g` replaces only the first occurrence — the opposite of the default for
a literal search string, which replaces all of them, so the count semantics invert
depending on which form of the second argument was passed:

```ucode
printf("[%s] [%s]\n", replace("a1b2", regexp("[0-9]"), "X"), replace("a1b2", "[1]", "X"));
printf("[%s] [%s]\n", replace("a1b2c3", regexp("[0-9]", "g"), "X"),
       replace("aaaa", regexp("a", "g"), "b", 2));
```
```text
[aXb2] [a1b2]
[aXbXcX] [bbaa]
```

The optional fourth argument caps the number of replacements, and only has a visible effect
alongside `g`.

The second call on the first line found nothing, and that is the underlying rule rather
than a further exception: a string second argument is matched literally, never as a
pattern, so `"[1]"` means the three characters `[`, `1`, `]` and not a bracket expression.
Metacharacters come into existence only when a compiled regexp is passed — which is also
why a bracket expression in a literal search string silently matches nothing instead of
raising.

## Portability

Since the engine is the host C library's, the features beyond core POSIX ERE are a matter
of which libc was linked in, and should not be relied on across builds. Backreferences are
the clearest example — a build linked against the GNU C library answers `\1`:

```ucode
printf("%J\n", match("abab", regexp("(a)(b)\\1")));
```
```text
[ "aba", "a", "b" ]
```

but backreferences are not part of POSIX ERE, and a musl-based build — the norm on
OpenWrt, which is where most ucode scripts end up running — can reject the pattern or match
it differently. The same caution applies to any construct that seems to work and has no
POSIX pedigree.

The safe discipline for anything that must run on a device is to stick to what POSIX
guarantees: bracket expressions with character classes, `*`, `+`, `?`, `{n,m}`, groups,
alternation and anchors. Everything else should be tested on the target, not on the build
host — and where a pattern must be portable, prefer splitting the work across several
simple matches over one clever expression.
