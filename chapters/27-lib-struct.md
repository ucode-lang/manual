# struct and binary data

Network programming, parsing driver ioctl responses, reading a binary TLV frame — all of
these need a way to move between ucode values and packed bytes. The `struct` module does
that, and it does it in two layers: one-shot `pack()` and `unpack()` functions for the
common case, and a stateful buffer object for sequential parsing. The module is named for
the C `struct`, and its format strings follow the same conventions. There is no
`sizeof` equivalent: sizes come from packing a value and measuring the result.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the struct module](https://ucode-lang.org/module-struct.html)*.

```ucode
import * as st from "struct";
```

## The module surface

Four functions are exported: `pack`, `unpack`, `new` and `buffer`. There is no `size`,
so the byte length of a format is obtained by packing a value and measuring the result:

```ucode
import * as st from "struct";

printf("%s\n", type(st.size));
```
```text
(null)
```

Ask for a format's byte length by packing a dummy value and measuring the result:

```ucode
import * as st from "struct";

printf("%d %J\n", length(st.pack("I", 0)), st.unpack("I", st.pack("I", 305419896)));
```
```text
4 [ 305419896 ]
```

`unpack()` takes an optional third argument, an offset into the input string, so a header
can be skipped without copying the buffer.

The format characters have the widths you would expect from C on a 32-bit-or-later
platform, and there are signed and unsigned variants of each integer:

| Format | Meaning | Bytes |
| --- | --- | --- |
| `c` | signed char | 1 |
| `b` / `B` | signed / unsigned byte | 1 |
| `h` / `H` | signed / unsigned short | 2 |
| `i` / `I` | signed / unsigned int | 4 |
| `q` / `Q` | signed / unsigned long long | 8 |
| `f` | float | 4 |
| `d` | double | 8 |
| `Ns` | N raw bytes | N |
| `x` | padding byte | 1 each |

```ucode
import * as st from "struct";

printf("c=%d b=%d h=%d i=%d q=%d f=%d d=%d\n",
       length(st.pack("c", 1)), length(st.pack("b", 1)), length(st.pack("h", 1)),
       length(st.pack("i", 1)), length(st.pack("q", 1)), length(st.pack("f", 1)),
       length(st.pack("d", 1)));
```
```text
c=1 b=1 h=2 i=4 q=8 f=4 d=8
```

`unpack()` always returns an array, one element per format item — even for a single value.
That is worth remembering when writing `let x = unpack("I", buf);`, which yields an array,
not the integer.

## Byte order must be stated

By default, values are packed in the native order of the machine, which on the usual
development host is little-endian. Three prefixes override it: `<` for little-endian, `>`
for big-endian and `!` for network order, which is big-endian:

```ucode
import * as st from "struct";

printf("%J %J\n", st.unpack("!H", st.pack("!H", 258)), st.unpack(">H", st.pack(">H", 258)));
```
```text
[ 258 ] [ 258 ]
```

A mismatch between packing and unpacking is not an error — it is a silently wrong number:

```ucode
import * as st from "struct";

printf("%J\n", st.unpack("I", st.pack(">I", 258)));
```
```text
[ 33619968 ]
```

`33619968` is `258` with its bytes reversed, read as a native-order integer. Any protocol
field therefore needs its order spelled out on both sides; stating the order on one side
only produces correct values on a host of that order, and reversed ones on a host of the
opposite order.

## Compiling a format once

`struct.new(format)` returns a compiled format object, which exposes the same `pack` and
`unpack` operations:

```ucode
import * as st from "struct";

let f = st.new("!HHI");
let packet = f.pack(1, 2, 3);

printf("%s %J %d\n", type(f), f.unpack(packet), length(packet));
```
```text
resource [ 1, 2, 3 ] 8
```

Compiled formats are `resource` values. Use them the same way you would use a compiled
regular expression: when a script parses many records with the same layout, building the
format once and reusing it avoids re-parsing the format string on every pass. In a loop
over a few thousand frames the difference is measurable; in a one-off conversion it is
noise, and the one-shot form reads better.

## Reading a buffer sequentially

The buffer object is where `struct` becomes practical for parsing. `struct.buffer(data)`
wraps a string; `get()` reads one value and advances the cursor; the read stops when the
data runs out:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!IIB", 1, 2, 3));

printf("%J %J %J %J\n", buf.get("!I"), buf.get("!I"), buf.get("B"), buf.get("B"));
```
```text
1 2 3 null
```

The fourth read returns `null` rather than raising. That single behaviour makes sequential
parsing safe on truncated input — which is the normal condition for data arriving from a
socket — and it is the reliable way to detect the end of a buffer. Checking `pos()`
against `length()` works too, but requires arithmetic that has to agree with the width of
every field read so far; letting `get()` report exhaustion does not.

`get()` also accepts a plain number, which reads that many raw bytes as a string instead of
decoding a value:

```ucode
import * as st from "struct";

let buf = st.buffer("hello world");

printf("%d [%s] %d\n", length(buf.get(5)), buf.get(1), buf.length());
```
```text
5 [ ] 11
```

The combination of a format-read, a byte-count header read and then `get(count)` is the
shape of every type-length-value parser; the example at the end of this chapter uses it.

`read(format)` is the multi-value sibling, and unlike `get()` it is strictly
format-based — a number is rejected:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!III", 10, 20, 30));

printf("%J pos=%d\n", buf.read("!III"), buf.pos());
```
```text
[ 10, 20, 30 ] pos=12
```

It returns an array of all the decoded values and leaves the cursor after them. Passing a
count — `read(4)` — raises `Type error: Format value not a string`; if raw bytes are what
is wanted, `get(n)` is the call.

## Slicing, pulling and filling

`slice([from[, to]])` extracts bytes as a string without moving the cursor; with no
arguments it returns the whole buffer:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!HH", 1, 2));

printf("%d %d\n", length(buf.slice()), length(buf.slice(2, 4)));
```
```text
4 2
```

`pull()` hands over the buffer's entire contents as a string and empties the buffer. It
ignores the cursor — a `get()` before it makes no difference to what comes back:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!HH", 1, 2));
buf.get("!H");

printf("%d %d\n", length(buf.pull()), buf.length());
```
```text
4 0
```

The implementation reuses the buffer's own storage for the returned string instead of
copying it, then clears `data`, `capacity`, `length` and `position`. That makes `pull()`
the efficient way to finish: accumulate a message with `put()`, hand the bytes straight to
`socket.send()` or `fs.write()`, and let the buffer go. Because the buffer is left empty
rather than invalid, it can be reused for the next message immediately.

`set(byte[, from[, to]])` fills a byte range, in the manner of `memset`, and takes a byte value; a
string argument contributes its **first character**:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!II", 1, 2));

buf.set("A", 2, 4);
printf("%s\n", buf.slice(2, 4));
```
```text
AA
```

Writing `buf.set("H", 4, 9)` does not store the number `9` as a 16-bit value at offset 4 —
it fills bytes 4 through 8 with `H`, the first character of the format string, exactly as
`buf.set(0x48, 4, 9)` would. Use `put()` to write values and `set()` only to fill bytes.

## Chaining and cursors

The methods that modify the buffer return the buffer itself, so calls chain:

```ucode
import * as st from "struct";

let buf = st.buffer();

buf.put("!H", 1).put("!H", 2).set(0, 0, 1);
buf.start();

printf("%J %d %s\n", buf.get("!H"), buf.pos(), buf.get("!H") == 2);
```
```text
1 2 true
```

`set(0, 0, 1)` rewrote byte 0 as zero, which is a no-op here because the big-endian
encoding of `1` already begins with a zero byte — a useful illustration of why `set()`
takes a byte value and not a format: it has no idea what the bytes mean.

The cursor itself is reported by `pos()`. Two methods move it, and both return the buffer
so they chain: `start()` rewinds to offset 0, `end()` seeks to the end of the data. Their
implementations are four lines each — `buffer->position = 0` and
`buffer->position = buffer->length` — and that is the whole of what they do:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!III", 1, 2, 3));

printf("%J %d %d\n", buf.get("!I"), buf.pos(), buf.end().pos());
printf("%J %d\n", buf.start().get("!I"), buf.pos());
```
```text
1 4 12
1 4
```

Neither function reads an argument, so `buf.start(4)` rewinds rather than seeking to byte
4. Ignoring arguments a function does not read is the convention throughout the standard
library rather than a peculiarity of these two: the interpreter passes an argument count
and each function looks at the positions it wants (see the discussion of arity in the functions chapter). `pos(4)` is the call that
seeks. After `end()` the cursor is past the last byte, so subsequent `get()` calls return
`null` until `start()` rewinds.

The cursor is a single number, and `pos()` is both its accessor and its seek. Called with
no argument it reports the current offset; called with one it moves the cursor there and
returns the buffer, so it chains:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!III", 1, 2, 3));

buf.pos(4);
printf("%J %d\n", buf.get("!I"), buf.pos());
```
```text
2 8
```

A negative offset counts back from the end of the data, which makes reading a trailing
field easy without knowing the total length:

```ucode
import * as st from "struct";

let buf = st.buffer(st.pack("!III", 1, 2, 3));

buf.pos(-4);
printf("%J\n", buf.get("!I"));
```
```text
3
```

Seeking beyond the end is not an error. The buffer **grows** to cover the new position, and
the skipped bytes become zeroes — which is how a message with a reserved region is built:

```ucode
import * as st from "struct";

let buf = st.buffer();

buf.pos(3);
buf.put("B", 65);

printf("%s %d\n", buf.slice(3), buf.length());
```
```text
A 4
```

The three bytes skipped over are present in the output as zeroes, so `length()` is 4 rather
than 1. If the seek was meant to be a bounds check rather than an allocation, compare
against `length()` first — `pos()` will not complain.

With `pos()` for absolute movement, `start()` and `end()` are conveniences for the two ends
of the data, and the pair covers most parsing needs: rewind, read fields in order, and let
`get()` report exhaustion with `null`.

## A complete parser

Putting it together — a small type/length/value parser over a buffer built with `put()`.
Nothing here depends on cursor arithmetic; each field is read in order and the loop ends on
exhaustion or truncation:

```ucode
import * as st from "struct";

function parse_tlv(data) {
	let buf = st.buffer(data);
	let out = [];

	while (true) {
		let type = buf.get("B");
		if (type == null) {
			break;
		}

		let len = buf.get("!H");
		if (len == null) {
			printf("truncated header for type %d\n", type);
			break;
		}

		push(out, { type: type, value: buf.get(len) });
	}

	return out;
}

let data = st.buffer();
data.put("B", 1).put("!H", 4).put("4s", "abcd");
data.put("B", 7).put("!H", 2).put("2s", "hi");
data.put("B", 9).put("!H", 3).put("3s", "abc");
data.put("B", 11);

let tlvs = parse_tlv(data.slice());
printf("%d entries, pos=%d\n", length(tlvs), data.pos());
printf("%s %s %s\n", tlvs[0].type, tlvs[1].value, tlvs[2].value);
```
```text
truncated header for type 11
3 entries, pos=19
1 hi abc
```

The trailing type byte had no length field after it, and the parse noticed and stopped
rather than running off the end, while the three complete records were kept. That is the
behaviour to aim for when parsing anything that came off a wire: ucode raises no exception
here, it returns `null`, and noticing it is the programmer's job.

Note the use of `push(out, ...)` to accumulate results. The `arr[arr.length] = value`
pattern familiar from other languages does not work here, because the length of an array is
obtained by calling `length(arr)`, not by reading a property — `arr.length` is `null`, so
the assignment goes nowhere useful. `arr[length(arr)] = value` does work, but `push()` is
shorter, clearer, and the idiom to use.
