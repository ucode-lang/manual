# digest, zlib, base64 and hex

Three separate pieces of machinery live under this heading because they are used together:
the `digest` module for hashing, the `zlib` module for compression, and the base64 and
hexadecimal conversion functions that sit in the core rather than in any module. All three
work on strings holding arbitrary bytes; none of them has an encoding layer, and none of
them inspects the bytes it is given.

The full references are generated from the module sources and published at ucode-lang.org: *[the digest module](https://ucode-lang.org/module-digest.html)* and *[the zlib module](https://ucode-lang.org/module-zlib.html)*.

## Hashing with digest

The `digest` module provides eight hash algorithms, each in two forms: one that hashes a
string and one that hashes a file. The SHA family also has keyed variants, the HMAC
functions, which take a second argument holding the secret key.

| Algorithm | Function | File variant | Output length |
| --- | --- | --- | --- |
| MD5 | `md5(s)` | `md5_file(path)` | 32 hex chars |
| SHA-1 | `sha1(s)` | `sha1_file(path)` | 40 hex chars |
| SHA-256 | `sha256(s)` | `sha256_file(path)` | 64 hex chars |
| SHA-384 | `sha384(s)` | `sha384_file(path)` | 96 hex chars |
| SHA-512 | `sha512(s)` | `sha512_file(path)` | 128 hex chars |
| MD4 | `md4(s)` | `md4_file(path)` | 32 hex chars |
| MD2 | `md2(s)` | `md2_file(path)` | 32 hex chars |
| FNV-1a 64 | `fnv1a64(s)` | `fnv1a64_file(path)` | 16 hex chars |
| HMAC-SHA-1 | `sha1_hmac(s, key)` | `sha1_hmac_file(path, key)` | 40 hex chars |
| HMAC-SHA-256 | `sha256_hmac(s, key)` | `sha256_hmac_file(path, key)` | 64 hex chars |
| HMAC-SHA-384 | `sha384_hmac(s, key)` | `sha384_hmac_file(path, key)` | 96 hex chars |
| HMAC-SHA-512 | `sha512_hmac(s, key)` | `sha512_hmac_file(path, key)` | 128 hex chars |

Every function takes exactly one argument and returns the digest as a lowercase
hexadecimal string:

```ucode
import * as dg from "digest";

printf("%s\n%s\n%s\n", dg.md5("hello"), dg.sha256("hello"), dg.fnv1a64("hello"));
```
```text
5d41402abc4b2a76b9719d911017c592
2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824
a430d84680aabd0b
```

These are the standard test vectors for the empty-free string `hello`, and the empty string
likewise produces its published value:

```ucode
import * as dg from "digest";

printf("%s\n", dg.md5(""));
```
```text
d41d8cd98f00b204e9800998ecf8427e
```

Not every build provides every algorithm. `DIGEST_SUPPORT` controls whether the module is
built at all; `DIGEST_SUPPORT_EXTENDED` adds MD2, MD4, SHA-384, SHA-512 and their HMAC
variants, and is commonly left off builds intended for flash-constrained devices. The base
set — MD5, SHA-1, SHA-256, FNV-1a and the HMAC forms of SHA-1 and SHA-256 — is always
present. A function that was not compiled in is simply absent, so looking it up yields
`null` and calling it raises:

```ucode
import * as dg from "digest";

printf("%s\n", type(dg.sha512));
```
```text
function
```

`sha512` is there when the build enables the extended digests, the `DIGEST_SUPPORT_EXTENDED`
option of chapter 2. On a build without them the same lookup prints `(null)`, which makes a pre-flight
check worthwhile in scripts that are deployed across device profiles:

```ucode
import * as dg from "digest";

if (type(dg.sha256) == "function") {
	printf("sha256 available\n");
} else if (type(dg.sha1) == "function") {
	printf("falling back to sha1\n");
} else {
	printf("no usable hash\n");
}
```
```text
sha256 available
```

### Arguments and failures

The argument must be a string. Numbers and other values are not converted, and no error is
raised for them:

```ucode
import * as dg from "digest";

printf("%s %s %s\n", dg.md5(123), dg.md5(null), dg.md5([1]));
```
```text
(null) (null) (null)
```

Because `null` is the failure result, a hash of the empty string — which is a valid,
distinct value — must be distinguished from a failed call by context rather than by
testing the result for truthiness. `null` is false and a hex string is true, so
`if (!dg.md5(x))` conflates "the argument was not a string" with "the hash could not be
computed", and never with "the input was empty", which succeeds.

The file variants hash the file's contents and return `null` on any failure, including a
missing file, an unreadable file or a directory:

```ucode
import * as dg from "digest";
import * as fs from "fs";

let f = fs.open("/tmp/ucode-digest-demo", "w");
f.write("hello");
f.close();

printf("%s\n", dg.md5_file("/tmp/ucode-digest-demo"));
printf("%s\n", dg.md5_file("/nonexistent-xyz"));
```
```text
5d41402abc4b2a76b9719d911017c592
(null)
```

The file digest of `hello` is the same value `md5("hello")` returns, which is the check to
make when a script mixes the two forms. There is no errno and no error message: the module
reports failure only by returning `null`.

### What digest does not provide

There is no incremental interface: the module is one-shot, and every call hashes one
complete input. What it does provide for authentication is HMAC, the standard keyed hash,
for the SHA family. The message is the first argument and the secret key the second,
both must be strings, and anything else returns `null`:

```ucode
import * as dg from "digest";

printf("%s\n%s\n%s\n%s\n",
       dg.sha1_hmac("The quick brown fox jumps over the lazy dog", "key"),
       dg.sha256_hmac("The quick brown fox jumps over the lazy dog", "key"),
       dg.sha384_hmac("The quick brown fox jumps over the lazy dog", "key"),
       dg.sha512_hmac("The quick brown fox jumps over the lazy dog", "key"));
printf("%s\n", dg.sha1_hmac(123, "key"));
```
```text
de7c9b85b8b78aa6bc8a7a36f70a90701c9db4d9
f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8
d7f4727e2c0b39ae0f1e40cc96f60242d5b7801841cea6fc592c5d3e1ae50700582a96cf35e1e554995fe4e03381c237
b42af09057bac1e2d41708e48a902e09b5ff7f12ab428a4fe86653c73dd248fb82f948a549f7b791a5b41915ee4d1ec3935357e4e2317250d0372afa2ebeeb3a
(null)
```

The `_file` forms authenticate the contents of a file with the same key, and return
`null` on any failure. The key is not hashed first and is not stored; the digest alone is
returned, so a script that compares a received MAC with one it computes must compare the
full hexadecimal strings.

The available surface is deliberately narrow: eight hash functions, their file forms and
the HMAC variants.

The return value is text, not bytes. A digest that must be embedded in a binary protocol
needs converting first, which is what the hexadecimal functions below are for.

## Compressing with zlib

The `zlib` module wraps the zlib library: two one-shot functions, two stream constructors,
and the compression-level and flush constants from `zlib.h`.

```ucode
import * as z from "zlib";

let s = "the quick brown fox jumps over the lazy dog, the quick brown fox.";
let c = z.deflate(s);

printf("raw=%d compressed=%d roundtrip=%s\n", length(s), length(c), z.inflate(c) == s);
```
```text
raw=65 compressed=55 roundtrip=true
```

The second argument to `deflate()` selects the container, not the compression level. With
`true` the output carries a gzip header and trailer; the default produces a zlib stream:

```ucode
import * as z from "zlib";

printf("zlib=%d gzip=%d\n", ord(z.deflate("hello"), 0), ord(z.deflate("hello", true), 0));
```
```text
zlib=120 gzip=31
```

The leading byte is `0x78` for a zlib stream and `0x1f` — the first byte of the gzip
magic number — for a gzip stream. `inflate()` accepts either without being told which:

```ucode
import * as z from "zlib";

printf("%s\n", z.inflate(z.deflate("auto-detected", true)));
```
```text
auto-detected
```

The gzip flag must be a boolean. It is read as a boolean and an integer is rejected, so the
common mistake of writing `deflate(data, 1)` is reported rather than silently treated as
true:

```ucode
//! expect: runtime
import * as z from "zlib";

z.deflate("data", 1);
```

Small strings can come out larger than they went in, because the header and trailer cost
bytes that short inputs cannot earn back. A script that compresses many short values
should compare the sizes before shipping the compressed form.

### Setting the level

The one-shot `deflate()` has no level argument. Level is settable on a stream, whose
constructor takes the gzip flag first and the level second:

```ucode
import * as z from "zlib";

let s = "compress me slowly, compress me slowly, compress me slowly.";
let fast = z.deflater(false, z.Z_BEST_SPEED);

printf("accepted=%s\n", fast.write(s));
```
```text
accepted=true
```

`write()` reports acceptance, not output. Reading a compressing stream immediately after
writing yields only the two bytes zlib has released so far — the header — and a second read
returns `null`:

The exported constants are `Z_NO_COMPRESSION` (0), `Z_BEST_SPEED` (1),
`Z_BEST_COMPRESSION` (9) and `Z_DEFAULT_COMPRESSION` (-1), plus the flush levels
`Z_NO_FLUSH`, `Z_PARTIAL_FLUSH`, `Z_SYNC_FLUSH`, `Z_FULL_FLUSH` and `Z_FINISH`. They are the
values from `zlib.h`, exported for convenience; the flush constants have no effect through
this module's interface, since the stream methods do not take a flush argument.

### Stream handles

`deflater()` and `inflater()` return `resource` values with three methods: `write`, `read`
and `error`.

```ucode
import * as z from "zlib";

let inf = z.inflater();
inf.write(z.deflate("streamed content"));

printf("[%s]\n", inf.read());
```
```text
[streamed content]
```

`write()` returns `true` when the data was accepted. `read()` returns the bytes available
so far, or `null` when there is nothing left to read. The third method, `error()`, returns a
message string describing the state of the last operation; the strings come from the
system's error table rather than from zlib's own text, so observed values include
`"No data available"` for an empty output buffer and `"Operation not permitted"` after a
successful read. They are useful for debugging and should not be tested against:

```ucode
import * as z from "zlib";

let inf = z.inflater();
inf.write("this is not deflate data");

printf("[%s] %s\n", inf.read(), inf.error());
```
```text
[] unknown error
```

A decompressing stream consumes a complete compressed member and yields its contents; a
stream handed garbage yields an empty string and a status message rather than raising.

A compressing stream accumulates input on `write()` and releases compressed output on
`read()`. zlib holds back both the bulk of the data and the final block until the stream is
flushed, and this module exposes no `flush()` and takes no flush flag, so the bytes a
compressing stream releases are not a complete, decodable member:

```ucode
//! expect: runtime
import * as z from "zlib";

let def = z.deflater();
def.write("hello hello hello");

printf("%s\n", z.inflate(def.read()));
```

A complete compressed member comes from the one-shot `deflate()`. The stream interface
suited to scripts is the decompressing one, which consumes members produced elsewhere; for
producing output, the one-shot function is the reliable path.

## base64 and hex

Four conversion functions are part of the core language rather than of any module, so they
need no `import`: `b64enc`, `b64dec`, `hexenc` and `hex`.

```ucode
printf("%s %s\n", b64enc("hi"), b64dec("aGk="));
```
```text
aGk= hi
```

`b64dec()` returns `null` when its argument is not valid base64:

```ucode
printf("%s\n", b64dec("###not base64###"));
```
```text
(null)
```

`hexenc()` converts bytes to a hexadecimal string. `hex()` does not do the reverse: it
converts a string of hex digits into a **number**, as if parsing a C hexadecimal literal,
and the `0x` prefix is accepted:

```ucode
printf("%s %s %s\n", hex("ff"), hex("0xff"), hex("12"));
```
```text
255 255 18
```

Unparsable and non-string arguments produce `NaN`, and a value too long for a 64-bit
integer is clamped rather than wrapped or rejected:

```ucode
printf("%s %s %s\n", hex("zz"), hex(300), hex("0123456789abcdef0123456789abcdef"));
```
```text
NaN NaN 9223372036854775807
```

That clamping matters when converting a digest: `hex()` cannot decode a 32-character MD5
hex string into bytes, because the result does not fit in an integer. There is no built-in
hex-to-bytes function, so the conversion is done a pair of characters at a time — which
also shows the two idioms that ucode requires here: `substr()` for slicing strings, since a
string does not support indexing, and `chr()` for turning a number into a one-byte string:

```ucode
let h = "414243";
let s = "";

for (let i = 0; i < length(h); i += 2) {
	s += chr(hex(substr(h, i, 2)));
}

printf("[%s]\n", s);
```
```text
[ABC]
```

## Combinations

The functions compose in the order the data needs, which is usually read from the inside
out:

```ucode
import * as dg from "digest";

printf("%s\n", b64enc(dg.md5("hello")));
```
```text
NWQ0MTQwMmFiYzRiMmE3NmI5NzE5ZDkxMTAxN2M1OTI=
```

Note what that produced: base64 of the *hexadecimal text* of the digest, because `md5()`
returns text. It is 44 characters where the raw digest is 16. To base64 the digest's bytes,
convert first — and since `digest` returns hex, the conversion is the pair-at-a-time loop
from the previous section:

```ucode
import * as dg from "digest";

function hexdec(h) {
	let s = "";

	for (let i = 0; i < length(h); i += 2) {
		s += chr(hex(substr(h, i, 2)));
	}

	return s;
}

let raw = hexdec(dg.md5("hello"));

printf("%d %s\n", length(raw), b64enc(raw));
```
```text
16 XUFAKrxLKna5cZ2REBfFkg==
```

Sixteen bytes, as a 128-bit digest should be, and 24 characters of base64 rather than 44.
This is the one place in the chapter where a helper function earns its keep, and the
pattern recurs in any script that has to put a hash into a binary packet or a URL.
