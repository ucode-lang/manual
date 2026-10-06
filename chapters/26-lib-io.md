# io

`io` is the raw POSIX layer under the filesystem: unbuffered file descriptors, `fcntl` and
`ioctl`, terminal attributes, and pseudo-terminals. `fs` (chapter 25) sits on top of the
same primitives with buffered, whole-file helpers, and the two are not interchangeable.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the io module](https://ucode-lang.org/module-io.html)*.

```ucode
import * as io from "io";

printf("%J\n", keys(io));
```
```text
[ "pipe", "from", "open", "new", "error", "O_RDONLY", "O_WRONLY", "O_RDWR", "O_CREAT", "O_EXCL", "O_TRUNC", "O_APPEND", "O_NONBLOCK", "O_NOCTTY", "O_SYNC", "O_CLOEXEC", "O_DIRECTORY", "O_NOFOLLOW", "SEEK_SET", "SEEK_CUR", "SEEK_END", "F_DUPFD", "F_DUPFD_CLOEXEC", "F_GETFD", "F_SETFD", "F_GETFL", "F_SETFL", "F_GETLK", "F_SETLK", "F_SETLKW", "F_GETOWN", "F_SETOWN", "FD_CLOEXEC", "TCSANOW", "TCSADRAIN", "TCSAFLUSH", "IOC_DIR_NONE", "IOC_DIR_READ", "IOC_DIR_WRITE", "IOC_DIR_RW" ]
```

Six functions, and the rest of the module is constants: the `O_*` open flags, the
`SEEK_*` origins, the `F_*` `fcntl` commands, the `TCSA*` `tcsetattr` action selectors and
the `IOC_DIR_*` ioctl directions. There is no `io.stdout`, `io.stdin` or `io.stderr`
member — those belong to the interpreter's own streams and to `fs`.

## Opening files: numeric flags, not mode letters

`io.open(path, flags, [mode])` takes the numeric `O_*` flags of `open(2)`, where
`fs.open()` takes `fopen` mode letters. Passing a string mode where flags are expected
does not raise, it just gives you `null`:

```ucode
import * as io from "io";

let path = "/tmp/ucode-io-demo.txt";
let f = io.open(path, io.O_WRONLY | io.O_CREAT | io.O_TRUNC, 420);

printf("type=%s wrote=%d\n", type(f), f.write("l1\nl2\n"));
f.close();
io.open(path, io.O_RDONLY).close();
```
```text
type=resource wrote=6
```

The third argument is the creation mode in octal — `420` is `0644`. Like `fs`, failures
return `null` and record the error for `io.error()`, which retrieves and clears it:

```ucode
import * as io from "io";

let f = io.open("/definitely-not-here", io.O_RDONLY);

printf("handle=%s error=%s\n", f, io.error());
```
```text
handle=(null) error=No such file or directory
```

## Reading: the length argument is not optional

The length argument separates the two forms. `read()` with no argument does not mean
"read everything" — it returns `null`:

```ucode
import * as io from "io";

let f = io.open("/tmp/ucode-io-demo.txt", io.O_RDONLY);

printf("read()=%J\n", f.read());
printf("read(3)=%J tell=%d\n", f.read(3), f.tell());
f.close();
```
```text
read()=null
read(3)="l1\n" tell=3
```

Because nothing was consumed by the failed `read()`, the offset stayed at 0 and the
following `read(3)` returned the first three bytes. Give `read()` an explicit byte count,
and end your loop on the **empty string**, which is what end-of-file looks like in this
module. `null` never means EOF — it means the length argument was missing:

```ucode
import * as io from "io";

let f = io.open("/tmp/ucode-io-demo.txt", io.O_RDONLY);

let chunk = f.read(4);
let next = f.read(4);
let past = f.read(4);
let noarg = f.read();

printf("chunk=%J next=%J past=%J no-arg=%J\n", chunk, next, past, noarg);
printf("past-is-empty=%s past-is-null=%s\n", past === "", past === null);
f.close();
```
```text
chunk="l1\nl" next="2\n" past="" no-arg=null
past-is-empty=true past-is-null=false
```

The idiom for breaking on either an error or end of file is to test the read's return
value with `length()` — `length()` answers `null` for both a `null` read and an empty
chunk, and `null` is falsy, so the same check covers both:

```ucode
import * as io from "io";

let res = io.open("/etc/hostname", io.O_RDONLY);
let total = 0;

for (let s = res.read(512); length(s); s = res.read(512)) {
    total += length(s);
}

printf("read %d bytes\n", total);
res.close();
```
```text
read 3 bytes
```

Testing for `null` instead of an empty chunk is the classic way to write a read loop that
never terminates, and it is easy to do accidentally coming from `fs`, whose buffered
reads behave differently.

## Handles

An `io` handle is a resource with eighteen methods:

```ucode
import * as io from "io";

let f = io.open("/tmp/ucode-io-demo.txt", io.O_RDONLY);

printf("%J\n", keys(proto(f)));
f.close();
```
```text
[ "unlockpt", "grantpt", "tcsetattr", "tcgetattr", "ptsname", "error", "close", "isatty", "ioctl", "fcntl", "fileno", "dup2", "dup", "tell", "seek", "write", "read" ]
```

Reading and writing are `read(length)` and `write(data)`, the latter returning the byte
count. Position is `tell()` and `seek(offset, origin)` with `io.SEEK_SET`, `SEEK_CUR` or
`SEEK_END`. Beyond that sits the descriptor layer — `fileno()`, `dup()`, `dup2()`,
`fcntl()`, `ioctl()`, `isatty()` — and the terminal and pty group: `tcgetattr()` and
`tcsetattr()` for line-discipline and echo control, and `grantpt()`, `unlockpt()` and
`ptsname()` for pseudo-terminals, which is how a ucode program drives another program the
way `script` does:

```ucode
import * as io from "io";

let f = io.open("/tmp/ucode-io-demo.txt", io.O_RDONLY);

printf("isatty=%s fileno>2=%s\n", f.isatty(), f.fileno() > 2);
f.close();
```
```text
isatty=false fileno>2=true
```

A plain file is not a terminal, so `isatty()` is `false` and the `tcgetattr()` call you
may be tempted to try first would fail — check it first.

## Pipes

`io.pipe()` returns a two-element array of handles, reader first. ucode has no
destructuring assignment, so you index it:

```ucode
import * as io from "io";

let pair = io.pipe();
let reader = pair[0];
let writer = pair[1];

writer.write("ping");
writer.close();

printf("got=%J\n", reader.read(4));
reader.close();
```
```text
got="ping"
```

`read(length)` returns as soon as *any* data is available; it never waits to fill
`length`. It blocks only when the pipe is empty — and on an empty pipe with a writer still
open, that block is the whole interpreter waiting with nothing to wake it, because a plain
script has no scheduler and no other thread:

```ucode
import * as io from "io";

let pair = io.pipe();
let reader = pair[0];
let writer = pair[1];

writer.write("abc");
writer.close();

printf("first=%J second=%J\n", reader.read(100), reader.read(100));
```
```text
first="abc" second=""
```

The 100 requested bytes never arrive: the first read hands back the three that were
available, the second gets the empty string — end-of-file, reported only because the
writer was closed. Hold that writer open and the second read never returns at all, so
either close every writer before reading to EOF, or set `io.O_NONBLOCK` on the reader.

## Converting anything into a handle

`io.from(value)` adapts another value to an `io` handle. It accepts an integer file
descriptor number, an `fs.file`, `fs.proc` or `socket` resource, or any object, array or
resource carrying a `fileno()` method (`lib/io.c`, `uc_io_from()`):

```ucode
import * as io from "io";

printf("fd1=%s string=%s\n", type(io.from(1)), io.from("not a descriptor"));
```
```text
fd1=resource string=(null)
```

`io.from(1)` is the way to get at standard output through this module — the interpreter
does not expose it as a member, but descriptor 1 is standard output, so
`io.from(1).write("now\n")` writes it unbuffered and unformatted, bypassing `print()`.
Strings are not accepted: `io.from` converts descriptors, it does not wrap text in a
memory stream, and the `null` return is the only signal you get.

`io.new(fd)` is the sibling constructor for a descriptor you already own.

## Which module to reach for

Use `fs` for ordinary file work: mode letters, buffered reads, `readfile`/`writefile`,
`stat`, directory walking, `popen`. Use `io` when you need the descriptor itself —
non-blocking I/O, `ioctl`, terminal settings, ptys, `dup2` onto a child's stdio — or when
you need a handle on something that is not a file at all, such as a socket or a pipe. The
two interoperate in one direction only in practice: `io.from()` takes an `fs` handle and
gives you a raw one, so the richer terminal and descriptor API can be applied to anything
`fs` opened.

Both modules report failure the same way — `null` plus a retrievable `errno` string — and
both clear it on retrieval. Neither is buffered, which means output ordering between
`print()` (buffered stdout) and `io.from(1).write()` (unbuffered) is not guaranteed; if
you mix them and the interleaving matters, flush `fs`/stdout between writes.
