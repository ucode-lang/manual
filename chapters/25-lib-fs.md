# fs

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the filesystem module](https://ucode-lang.org/module-fs.html)*.

The `fs` module is the filesystem: paths, metadata, whole-file reads, handles,
directories, and the small set of process-spawning helpers. It is a compiled module, so a
program has to name it before using it, and its functions are reachable through the
module object:

```ucode
import * as fs from "fs";

print(fs.basename("/etc/hostname"), " ", fs.dirname("/etc/hostname"), "\n");
```
```text
hostname /etc
```

Like any standard library module, `fs` exports no default, so `import fs from "fs"` fails
with `Module does not export default`; `require("fs")` works and gives the same object.
Because the functions are members of the module namespace and not globals, `stat()` alone
is a `Type error` naming the expression, `stat` is not a function, got null instead —
write `fs.stat()`.

## Errors: null plus fs.error()

Almost every `fs` function reports failure the same way: it returns `null` and stores the
`errno` value in the VM-registry key `fs.last_error`, which `fs.error()` retrieves and
clears (`lib/fs.c:118-121`):

```ucode
import * as fs from "fs";

let ok = fs.access("/nope", "f");
let err = fs.error();

printf("access-is-null=%s errno=%J\n", ok === null, err);
printf("second read=%s\n", fs.error());
```
```text
access-is-null=true errno="No such file or directory"
second read=(null)
```

Two consequences. A `null` return tells you that something failed but not what, so if the
reason matters, ask `fs.error()` immediately — a later successful call has not touched
it, but a later failing one has. And `fs.error()` clears, so a second read returns
nothing, as above; keep the value if you need it twice.

```ucode
import * as fs from "fs";

let f = fs.open("/definitely-not-here", "r");

printf("handle=%s errno=%s\n", f, fs.error());
```
```text
handle=(null) errno=No such file or directory
```

The practical rule is that `errno` belongs to the call that set it: retrieve it
immediately after the call you care about, and keep the value if you need it more than
once.

`fs.access()` is the exception worth memorising. It takes an optional mode string built
from the letters `r`, `w`, `x`, `f` (mapped to `R_OK`, `W_OK`, `X_OK`, `F_OK`), defaults
to `F_OK` — existence only — requires *all* the requested modes to hold, and returns
either `true` or `null`. It never returns `false`, and any character outside `rwx f` is
an `EINVAL` failure:

```ucode
import * as fs from "fs";

printf("etc=%s missing-is-null=%s bad-mode-is-null=%s\n", fs.access("/etc", "rx"),
       fs.access("/nope") === null, fs.access("/nope", "d") === null);
```
```text
etc=true missing-is-null=true bad-mode-is-null=true
```

Note the third call: `"d"` is not a mode letter, so that is a bad argument rather than a
"does not exist" answer — which is exactly how a mistyped mode tends to look in practice.
There is no `fs.exists()`; `fs.access(path)` with no mode is the existence test.

## Whole files

`fs.readfile(path)` returns the contents as a string and `fs.writefile(path, data)`
writes and returns the number of bytes written:

```ucode
import * as fs from "fs";

let path = "/tmp/ucode-manual-demo.txt";

printf("wrote=%d read=%J\n", fs.writefile(path, "hello\n"), fs.readfile(path));

fs.unlink(path);
```
```text
wrote=6 read="hello\n"
```

This pair covers most scripting needs and avoids handle bookkeeping entirely. Both
return `null` on failure, so a failed write is distinguishable from a zero-byte write
only via `fs.error()`.

## Handles

`fs.open(path, mode)` returns a resource of type `resource` — `type()` reports
`resource`, not `object` — or `null`:

```ucode
import * as fs from "fs";

let f = fs.open("/etc/hostname", "r");

printf("type=%s tty=%s fd>2=%s\n", type(f), f.isatty(), f.fileno() > 2);
f.close();
```
```text
type=resource tty=false fd>2=true
```

Methods are called on the handle itself, in `stdio` style:

| Method | Notes |
|---|---|
| `read(length)` | reads up to `length` bytes, returns a string |
| `write(data)` | returns the byte count written |
| `seek(offset, position)` | `position` selects the origin; returns `true` |
| `tell()` | current offset |
| `flush()` / `close()` | return `true` |
| `fileno()` | the underlying descriptor |
| `isatty()` | boolean |
| `truncate(offset)` | boolean |
| `lock(op)` | advisory locking |
| `error()` | per-handle error retrieval |
| `ioctl(direction, type, num, value)` | the raw ioctl escape hatch |

A handle is closed when it is garbage-collected, and the standard descriptors are
deliberately exempt — the closer skips file numbers 2 and below, so a collection can
never take your stdout away (`lib/fs.c`, `close_file()`). `fs.fdopen(fd, mode)` wraps an
existing descriptor, and `fs.pipe()` gives you a reader/writer pair.

## Directories

`fs.opendir(path)` returns a directory handle whose `read()` yields one entry name per
call, ending with `null`. `.` and `..` are returned like any other entry, so filtering
them out is the caller's job; `tell()` and `seek(offset)` let you restart the walk:

```ucode
import * as fs from "fs";

let d = fs.opendir("/usr/bin/nothing");

printf("opendir missing=%s errno=%s\n", d, fs.error());
```
```text
opendir missing=(null) errno=No such file or directory
```

Here `fs.error()` is meaningful, because `opendir()` does record its `errno`.

For the common case there is `fs.lsdir(path)`, which returns the names as an array and
spares you the handle.

## stat

`fs.stat(path)` follows symlinks and `fs.lstat(path)` does not. The result is an object
with these keys, in this order:

```ucode
import * as fs from "fs";

printf("%J\n", keys(fs.stat("/etc")));
```
```text
[ "dev", "perm", "inode", "mode", "nlink", "uid", "gid", "size", "blksize", "blocks", "atime", "mtime", "ctime", "type" ]
```

`dev` is itself an object `{ major, minor }`, `type` is a short string naming the file
kind, and `perm` is not an octal number but twelve booleans, which makes conditions
readable at the cost of having to know the names:

```ucode
import * as fs from "fs";

printf("%J\n", keys(fs.stat("/etc").perm));
```
```text
[ "setuid", "setgid", "sticky", "user_read", "user_write", "user_exec", "group_read", "group_write", "group_exec", "other_read", "other_write", "other_exec" ]
```

So `fs.stat(p).perm.user_write` rather than the `mode & 0200` you would write in C, and
`fs.stat(p).type` rather than a `S_ISDIR` test. The times are seconds, matching the
`st_atime`/`st_mtime`/`st_ctime` of the underlying `struct stat`.

`fs.statvfs(path)` reports the filesystem, with the raw `statvfs` fields plus two
conveniences, `freesize` and `totalsize`, computed from block size and block counts:

```ucode
import * as fs from "fs";

printf("%J\n", keys(fs.statvfs("/")));
```
```text
[ "bsize", "frsize", "blocks", "bfree", "bavail", "files", "ffree", "favail", "fsid", "flag", "namemax", "freesize", "totalsize", "type" ]
```

`flag` is a number; the `ST_*` constants exported by the module are the bits to test it
against (read-only, no-dev, no-suid and the rest), and the ioctl direction constants are
exported as `IOC_*`.

## Creating, removing, changing

`fs.mkdir(path, [mode])`, `fs.rmdir(path)`, `fs.symlink(target, path)`,
`fs.unlink(path)`, `fs.rename(from, to)`, `fs.chmod(path, mode)`, `fs.chown(path, uid,
gid)` and `fs.readlink(path)` all map one-to-one onto their system calls and return
`null` on failure. `fs.mkstemp(template)` and `fs.mkdtemp(template)` take a trailing-X
template and return the created name:

```ucode
import * as fs from "fs";

let d = fs.mkdtemp("/tmp/ucode-XXXXXX");

printf("type=%s accessible=%s\n", type(d), fs.access(d, "x"));

fs.rmdir(d);
```
```text
type=string accessible=true
```

`fs.chdir(path)` and `fs.getcwd()` change and report the working directory, and
`fs.realpath(path)` resolves a path to its canonical absolute form:

```ucode
import * as fs from "fs";

printf("%s %s\n", fs.realpath("/etc"), type(fs.getcwd()));
```
```text
/etc string
```

`fs.glob(pattern)` returns an array of matches, and — worth stating, since it differs
from the pattern in this book elsewhere — an empty array is not an error:

```ucode
import * as fs from "fs";

printf("%J\n", fs.glob("/usr/bin/nothing*"));
```
```text
[ ]
```

## Processes

`fs.popen(command, [mode])` runs a command and returns a handle you can `read()` from or
`write()` to, so command output becomes a stream rather than a temporary file:

```ucode
import * as fs from "fs";

let p = fs.popen("echo ucode");

printf("%s %J", type(p), p.read(6));

p.close();
```
```text
resource "ucode\n"
```

The `fs.proc` resource has six prototype methods covering reading, writing, closing,
waiting for exit status, accessing the descriptor, and reading the error. `fs.pipe()` is the unidirectional
sibling, returning reader and writer handles for in-process use. For anything needing
more control over the child — arguments as a list rather than a shell string, environment,
exit callbacks — use the `uloop` module instead.

## Notes

- `fs` functions take paths as bytes; there is no encoding layer, so a filename with
  non-UTF-8 bytes round-trips unchanged.
- `fs.open` modes are the `fopen` letters (`r`, `w`, `a`, `r+`, `w+`, `a+`) plus the
  exported `O_*` flags where the C module provides them.
- Handles are resources: printing them with `%s` shows the resource name, `%J` renders
  them as far as it can, and neither is meaningful — use `fileno()` when you need to talk
  about the descriptor itself.
- The module is Linux-centric: `statfs`, several `ST_*` bits and `ioctl` behaviour are
  compiled conditionally (`HAVE_IOCTL`, `HAS_MAC_IOCTL`, `__linux__`), so a script that
  leans on them is portable only within Linux.
