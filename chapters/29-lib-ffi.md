# ffi: calling C without writing C

The `ffi` module calls into shared libraries at runtime. It parses C declarations written
as strings, builds call frames with libffi, and converts between ucode values and C types.
It exists so that a script on a device can reach a vendor library, an unusual syscall
wrapper, or a function no ucode module exposes, without a C toolchain and without a
compiled extension.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the ffi module](https://ucode-lang.org/module-ffi.html)*.

```ucode
import * as ffi from "ffi";
```

## Declaring and calling

Two functions load libraries; both take the C declarations the script wants to use.

```ucode
//! name: import
import * as ffi from "ffi";

let c = ffi.import("libc.so.6", `
	int getpid(void);
	size_t strlen(const char *s);
	int atoi(const char *s);
`);

printf("pid>0=%s len=%d atoi=%d\n", c.getpid() > 0, c.strlen("hello world"), c.atoi("42abc"));
```
```text
pid>0=true len=11 atoi=42
```

`ffi.import(library, declarations)` resolves every declared symbol in the library at call
time and returns an object holding them. The library name is the file name the dynamic
loader expects, and the declarations are ordinary C prototypes in a string — a template
literal keeps multi-line declarations readable.

The lower-level entry point gives more control: `ffi.dlopen(name[, global[,
declarations]])` opens a library and returns a handle, with declarations optionally attached
as its third argument:

```ucode
import * as ffi from "ffi";

let lib = ffi.dlopen("libc.so.6", false, "int getpid(void);");

printf("pid>0=%s\n", lib.getpid() > 0);
```
```text
pid>0=true
```

Declarations belong to a library object. The module also exports `ffi.C` and `ffi.cdef()`
for the familiar pattern of declaring first and calling through a global namespace, but
cdef'd symbols are not reachable that way: `cdef("int getpid(void);")`
succeeds and `ffi.C.getpid()` then fails to call.

```ucode
//! expect: runtime
import * as ffi from "ffi";

ffi.cdef("int getpid(void);");

printf("%d\n", ffi.C.getpid());
```

Bind declarations to the library that provides them and use `ffi.import()` or
`ffi.dlopen()` with a `cdefs` argument.

### When a declaration or symbol is wrong

Both kinds of mistake are reported when the declarations are processed, with messages that
identify the problem:

```ucode
//! expect: syntax
import * as ffi from "ffi";

ffi.import("libc.so.6", "int getpid(void");
```

```ucode
//! expect: runtime
import * as ffi from "ffi";

ffi.import("libc.so.6", "int uc_no_such_symbol(void);");
```

Both failures are exceptions raised while `import()` runs, and both are catchable like any
other error, which means a script can wrap its declarations in `try`/`catch` and recover
rather than dying on the first bad prototype. A malformed declaration carries the C parser's
own message — `invalid C type: ')' expected near '<eof>'` — and an unresolved symbol carries
`unable to resolve symbol 'uc_no_such_symbol' in library`. A missing symbol is fatal to the
whole `import` call rather than leaving that one entry unset, so a script that wants to use
a symbol that may not exist imports it on its own and catches the failure.

Resolution is per-library, and the C library does not contain everything: `sqrt` lives in
libm.

```ucode
import * as ffi from "ffi";

let m = ffi.import("libm.so.6", "double sqrt(double x);");

printf("sqrt=%.6f\n", m.sqrt(2));
```
```text
sqrt=1.414214
```

## Type names and layout

Four functions answer questions about C types by name: `sizeof`, `alignof`, `offsetof` and
`typeof`. This `ffi.typeof` is a module function, distinct from the language's `typeof`
operator. Structures can be declared for the purpose.

```ucode
import * as ffi from "ffi";

ffi.cdef("struct point { int x; int y; };");

printf("sizeof=%d offsetof_y=%d alignof=%d\n",
       ffi.sizeof("struct point"), ffi.offsetof("struct point", "y"),
       ffi.alignof("struct point"));
```
```text
sizeof=8 offsetof_y=4 alignof=4
```

These are the values the C compiler would use on the same machine, which makes them the
right tool for building a byte layout to hand to an `ioctl()` or for decoding a header the
kernel writes. `typeof` and `ctype` return `ctype` objects; their printed form is an opaque
identifier (`ctype: 9` for `int`), so they are useful for comparisons and for passing a
resolved type back into `ffi.cast()`, not for display.

```ucode
import * as ffi from "ffi";

printf("int=%d ptr=%d char=%d array=%d\n",
       ffi.sizeof("int"), ffi.sizeof("void *"), ffi.sizeof("char"), ffi.sizeof("int[4]"));
```
```text
int=4 ptr=8 char=1 array=16
```

Sizes are those of the machine running the script. A script that hard-codes a size copied
from another platform's header will disagree with `sizeof` here, and a struct declared in a
`cdef` that does not match the C definition the other end expects produces silently wrong
data. The declarations are the contract; nothing checks them against the library.

## Passing and returning strings

A ucode string is passed directly where a `const char *` is expected, as the `strlen` and
`atoi` examples above show. A function returning `char *` yields a CData value, which is a
pointer resource rather than a ucode string, so reading it means a conversion:

```ucode
import * as ffi from "ffi";

let c = ffi.import("libc.so.6", "char *getenv(const char *name);");
let p = c.getenv("HOME");

printf("type=%s value=%s\n", type(p), ffi.string(p));
```
```text
type=resource value=/home/jow
```

`ffi.string(arg[, len])` copies bytes out of C memory into a ucode string, stopping at the
NUL terminator unless a length is given. The pointer stays owned by C: `getenv` returns a
pointer into the process environment, and the copy `ffi.string` makes is what the script
keeps. Passing the pointer on to other C functions is fine; assuming it stays valid after
the C side frees or reallocates is not, and nothing in the module will warn about it.

## Buffers the C side writes to

Functions that write into caller-supplied memory need a buffer. The module exports no
allocator, so the way to get one is to import `malloc` and `free` and manage the memory by
hand. `ffi.fill(dest, len[, value])` sets the bytes, `ffi.copy(dest, src[, len])` moves
bytes between C memory and ucode strings or other C memory, and `ffi.string()` reads back
what was written.

The full sequence — allocate, clear, call, read, release — is the pattern to copy:

```ucode
import * as ffi from "ffi";

let c = ffi.import("libc.so.6", `
	void *malloc(size_t size);
	void free(void *p);
	int gethostname(char *name, size_t len);
`);

let buf = c.malloc(64);
ffi.fill(buf, 64, 0);

let rc = c.gethostname(buf, 64);
let host = ffi.string(buf);
c.free(buf);

printf("rc=%d host_empty=%s\n", rc, host == "");
```
```text
rc=0 host_empty=false
```

Three things are worth noting. The `64` passed to `gethostname` has to match the allocation,
because nothing checks it. The string is copied into `host` before `free`, so the order of
those two statements matters and reversing them reads freed memory without complaint. And
`host_empty` reports only whether the result is empty, since the hostname itself belongs to
whatever machine runs the script.

`ffi.cast(type, value)` converts between types — an integer to a pointer, a pointer to an
integer, one pointer type to another — and raises a type error when the conversion is not
available:

```ucode
//! expect: runtime
import * as ffi from "ffi";

let c = ffi.import("libc.so.6", "char *getenv(const char *name);");

ffi.copy(1, c.getenv("HOME"));
```

That call raises `cannot convert argument #1 from 'number' to 'const void *'`. `ffi.copy`
takes a destination C pointer, a source, and an optional length; there is no conversion from
a bare integer to a pointer. Where an integer address really is the value at hand, the
explicit step is `ffi.cast("void *", addr)`.

## errno

`ffi.errno()` is a function, not a variable, and returns the C library's current `errno`
value.

```ucode
import * as ffi from "ffi";

let c = ffi.import("libc.so.6", "int access(const char *path, int mode);");

let rc = c.access("/nonexistent-xyz", 0);
printf("rc=%d errno=%d\n", rc, ffi.errno());
```
```text
rc=-1 errno=2
```

The value is the thread's `errno` at the moment `ffi.errno()` is called, which is why the
call has to follow immediately after the failing library call: any other libc call in
between — including those the interpreter itself makes — may overwrite it. It is not reset
by reading it, so a stale value looks exactly like a fresh one; check the return value of
the C function first, as the `rc == -1` test above does.

## The limits of the approach

## Callbacks

A ucode function can be passed to C where a function pointer is expected. When an argument's
declared type is a function pointer, the module builds a libffi closure around the ucode
function and passes that address, so the C code calls an ordinary C function which marshals the
arguments into ucode values and the return value back to the declared C type. No helper and no
declaration beyond the prototype itself are needed:

```ucode
import * as ffi from "ffi";

let c = ffi.import("libc.so.6", `
	void *malloc(size_t size);
	void qsort(void *base, size_t nmemb, size_t size,
	           int (*compar)(const void *, const void *));
`);

let p = ffi.cast("int *", c.malloc(6 * ffi.sizeof("int")));
let vals = [9, 7, 5, 3, 1, 8];

for (let i = 0; i < 6; i++) {
	p[i] = vals[i];
}

c.qsort(p, 6, ffi.sizeof("int"), function (x, y) {
	return ffi.cast("int *", x)[0] - ffi.cast("int *", y)[0];
});

printf("sorted=%d %d %d %d %d %d\n", p[0], p[1], p[2], p[3], p[4], p[5]);
```
```text
sorted=1 3 5 7 8 9
```

The comparator receives the declared types, not convenient ones, which is why it casts
`const void *` to `int *` before indexing. Everything else about a callback is the same as
about any other bound function: declare the signature exactly as the header has it, treat the
parameters as the C types they are named as, and return what the declaration promises.

When the C side has to build a function pointer out of a ucode function — a vtable or an
ops struct filled in from ucode — use `ffi.closure(type, func)`, the counterpart of
`wrap()`: it creates an `ffi.closure` resource, a function-pointer cdata bound to the
ucode function, that the C code can hold onto between calls. The resource keeps the
bound function alive for as long as it is reachable; dropping all of its references
releases the closure. It supports `ptr()`, `tostring()` and `cast()`, and can be stored
into a struct field of function-pointer type with `set()`:

```ucode
//! skip
import * as ffi from "ffi";

ffi.cdef(`
    struct sorter { int (*compare)(const void *, const void *); };
`);

let cmp = ffi.closure('int (*)(const void *, const void *)',
    function (a, b) {
        return a.deref('int') - b.deref('int');
    });

let s = ffi.ctype('struct sorter');
s.set('compare', cmp);

printf("bound=%s\n", cmp.tostring());
```
```text
bound=int (*)() 0x<address>
```

The closure is a resource, so the same limits the chapter's list of them applies: a
function type with variable arguments cannot be bound to a closure, and the calling
convention is fixed at the point `ffi.closure()` is called, so the type argument must be
the pointer type the C side will actually call.

What is *not* accepted is a closure being converted to a function pointer via `cast()` —
casting a plain ucode function value is refused with the same message:

```ucode
//! expect: runtime
import * as ffi from "ffi";

let cb = ffi.cast("int (*)(int)", function (x) {
	return x * 2;
});
```
```text
Type error: cannot convert from 'closure' to 'int (*)()'
```

So a callback works when it is handed over at the call site, which covers `qsort()` and the
whole family of register-a-callback entry points. When the program has to build a function
pointer itself — a vtable or an ops struct filled in from ucode, say — `ffi.closure()` is
the tool for it: the closure resource *is* the function pointer, and `set()` / `cast()`
hand it over in the shape the C struct expects.

### Resolving a symbol directly

`ffi.C.dlsym(name)` looks a symbol up in the global C library namespace without going
through a declaration list, and it accepts two forms of argument.

A bare symbol name resolves to a pointer: if the name has been declared with `ffi.cdef()`
the result is a cdata of the declared type, which `ffi.C.wrap()` can turn into a callable
function; if it has not been declared the result is a `void *` cdata, and `wrap()` refuses
it. An unresolved bare name returns `null`.

A full declaration is parsed on the spot, the symbol name extracted from it and looked up:
`ffi.C.dlsym("size_t strlen(const char *)")` needs no prior `cdef()` and yields a pointer
of the declared type:

```ucode
import * as ffi from "ffi";

let strlen = ffi.C.dlsym("size_t strlen(const char *)");

printf("%d\n", ffi.C.wrap(strlen)("hello"));
```
```text
5
```

A declaration that cannot be parsed raises, and a declaration naming a symbol the library
does not export raises as well:

```ucode
//! expect: runtime
import * as ffi from "ffi";

ffi.C.dlsym("int x(");
```
```text
Type error: failed to parse C declaration: 'int x('
```

This is the entry point for a symbol that is needed once and whose prototype is known —
`getenv()`, a vendor SDK call, a variable such as `errno` — without declaring the whole
library around it. The declaration text carries the same obligations as any other: it is
never checked against the real header, and a wrong prototype produces wrong values.

The remaining limits are the ones that come with runtime binding rather than compiled
extensions:

- Declarations are written by hand and are never validated. A prototype that disagrees with
  the real signature does not fail; it produces wrong values, and for pointer types it can
  corrupt memory. Keeping the declaration text close to the vendor header it was copied
  from, and quoting the header name in a comment, is the only defence.
- `varargs` declarations are not usable; a `printf`-style function cannot be declared and
  called. `vsnprintf`-style wrappers with a fixed signature can be.
- Memory allocated through `malloc` is not tracked. If the script exits without calling
  `free` the leak lasts as long as the process, which for a long-running daemon under
  `uwsd` is the lifetime of the service.
- Names are resolved against the library the script names, so the script now depends on
  `libc.so.6` and `libm.so.6` by name. Those file names are not portable across libc
  implementations; a musl-based device has `libc.so` instead, and the string in the script
  has to match the target.
- Each declaration is parsed when the script runs, and resolution is a `dlsym()` per symbol,
  so a script with many declarations pays for them at startup — the cost is microseconds
  each, and irrelevant unless the declaration list is long.

What the module does bring is reach. Reading a hardware register through `ioctl()`, calling a
vendor SDK entry point, or reaching a libc function no ucode module wraps, becomes a matter
of writing a prototype. The declarations are the whole of the interface between the script
and the machine, and the discipline the chapter's examples are meant to instil — allocate,
clear, check the return code, copy before freeing, read `errno` immediately — is what keeps
that interface from failing somewhere it cannot be debugged.
