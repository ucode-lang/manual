# Writing a native module

A module is a shared object the interpreter loads and asks, by one agreed function, to install itself. That
is all the word means here: there is no manifest, no version record, no registration database, and the whole
contract is a function name, an object to put things in, and the virtual machine to put types and state on.
Chapter 17 covered the script side — `import`, `require()`, the search path — and chapter 40 the embedding
API a module is written against; this chapter is the module itself, from the entry point to the file on the
device.

The shipped set is written this way too. `lib/math.c` ends with exactly the function your module will end
with, and the debugger the interpreter loads for `-D` is reached by the same code path as a third-party
module, so nothing described here is a side door.

## The entry point

```c
void uc_module_init(uc_vm_t *vm, uc_value_t *scope);
```

Include `<ucode/module.h>` and define `uc_module_init`. The header declares it weak, so a module that does not
define one is legal, and it also defines the symbol the loader actually looks for:

```c
void uc_module_init(uc_vm_t *vm, uc_value_t *scope) __attribute__((weak));

void uc_module_entry(uc_vm_t *vm, uc_value_t *scope);
void uc_module_entry(uc_vm_t *vm, uc_value_t *scope)
{
	if (uc_module_init)
		uc_module_init(vm, scope);
}
```

`uc_module_entry` is what the loader resolves by name, and it is defined in the header rather than declared,
which has one consequence worth knowing before a module is split into two files: including that header in
two translation units of one module gives a duplicate definition at link time.

```console
$ cc -fPIC -shared -I include tu1.c tu2.c -o tu.so
ld.bfd: /tmp/ccV1Gc84.o: in function `uc_module_entry':
tu2.c:(.text+0x0): multiple definition of `uc_module_entry'; /tmp/ccFIx2Q7.o:tu1.c:(.text+0x0): first defined here
collect2: error: ld returned 1 exit status
```

Keep the one file that includes `<ucode/module.h>` as the file that defines the entry point, and give the
others `<ucode/ucode.h>`. A module with nothing to install is accepted and yields an empty object:

```console
$ ucode -L './*.so' -e 'let x = require("noinit"); print("type: ", type(x), " keys: ", length(x), "\n");'
type: object keys: 0
```

## What `scope` is

It is a fresh object, created by the loader immediately before the call:

```c
	scope = ucv_object_new(vm);

	init(vm, scope);

	*res = scope;
```

Everything the module adds to it becomes a member of the module: the value `require()` returns, the names
`import` binds out of, and what `import * as ns` hands over. It is not a scope in the sense chapters 5 and
40 use the word — there is no lexical chain above it, it is a plain object — so installing a member is
`ucv_object_add` and nothing else. The natural shape of a module's body is therefore one table call per
thing it offers, and this is the whole of what most modules do:

```c
void
uc_module_init(uc_vm_t *vm, uc_value_t *scope)
{
	uc_function_list_register(scope, ch48_fns);

	ucv_object_add(scope, "version", ucv_int64_new(1));

	uc_type_declare(vm, "ch48.counter", counter_fns, counter_free);

	uc_vm_registry_set(vm, "ch48.state", ucv_int64_new(0));
}
```

The virtual machine is the second argument and is where the things that do not belong in an object go:
resource types and the registry for state. It is the same VM the script is running on, so a module can
reach the global scope with `uc_vm_scope_get(vm)` and install there instead. That is possible and it is a
choice to make deliberately, because it puts a name in every script's environment rather than in the one
place the script asked for:

```console
$ ucode -L './*.so' -e 'let m = require("b"); print("prefixed: ", m.two(), "\n"); print("bare global: ", installed(), "\n");'
prefixed: two
bare global: reached without a prefix
```

## A module in full

This is the module the transcripts in this chapter were produced with. It offers two plain functions,
one function returning a formatted string, and a resource type with a constructor and a method:

```c
#include <stdlib.h>
#include <string.h>

#include <ucode/module.h>


/* -- functions ---------------------------------------------------------- */

static uc_value_t *
ch48_greet(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *who = uc_fn_arg(0);
	uc_stringbuf_t *buf = ucv_stringbuf_new();

	ucv_stringbuf_printf(buf, "hello, %s", who ? ucv_to_string(vm, who) : "nobody");

	return ucv_stringbuf_finish(buf);
}

static uc_value_t *
ch48_answer(uc_vm_t *vm, size_t nargs)
{
	(void)vm;
	(void)nargs;

	return ucv_int64_new(42);
}

/* -- a resource type ---------------------------------------------------- */

typedef struct {
	int count;
} counter_t;

static void
counter_free(void *data)
{
	free(data);
}

static uc_value_t *
counter_next(uc_vm_t *vm, size_t nargs)
{
	counter_t *counter = uc_fn_thisval("ch48.counter");

	(void)nargs;

	counter->count++;

	return ucv_int64_new(counter->count);
}

static uc_value_t *
ch48_counter(uc_vm_t *vm, size_t nargs)
{
	counter_t *counter;

	(void)nargs;

	counter = calloc(1, sizeof(counter_t));

	return ucv_resource_new(ucv_resource_type_lookup(vm, "ch48.counter"), counter);
}

/* -- the tables --------------------------------------------------------- */

static const uc_function_list_t counter_fns[] = {
	{ "next",	counter_next },
};

static const uc_function_list_t ch48_fns[] = {
	{ "greet",	ch48_greet },
	{ "answer",	ch48_answer },
	{ "counter",	ch48_counter },
};

/* -- the entry point ---------------------------------------------------- */

void
uc_module_init(uc_vm_t *vm, uc_value_t *scope)
{
	uc_function_list_register(scope, ch48_fns);

	ucv_object_add(scope, "version", ucv_int64_new(1));

	uc_type_declare(vm, "ch48.counter", counter_fns, counter_free);

	uc_vm_registry_set(vm, "ch48.state", ucv_int64_new(0));
}
```

Three things in it are worth more than a glance, because each is a place where a first module goes wrong.

**The tables are length-delimited, not null-terminated.** `uc_function_list_register` and `uc_type_declare`
get their count from `ARRAY_SIZE`, so a trailing `{ NULL, NULL }` row is not a terminator but an entry: it
installs a member whose name is null. That is what every shipped module does — no list in `lib/` carries
a sentinel — and the first time a module writer adds one out of habit, the load faults rather than
complaining.

**The type is on the VM, not in the object.** `uc_type_declare` registers a resource type with the VM's type
table, so a script cannot reach it as a member and cannot make one of its own. The module supplies a
function that does, and that function looks the type up by name — `ucv_resource_type_lookup` — rather than
keeping the pointer `uc_type_declare` returns. That is what `lib/socket.c` does, and for a module it is
the sturdier choice for two reasons. The registry is per VM, so a pointer kept in a file-scope
variable belongs to whichever VM loaded the module first and cannot be right for the others (the example at
the end of this chapter measures the sharing). And registration is keyed on the name with the first one
winning, so a module reloaded into a VM that still has its type gets that one back and a
pointer it kept from an earlier load is not distinguishable from the live one by looking at it.
Chapter 45 has the measurement.

**`uc_fn_thisval` takes the type name and no virtual machine.** The receiver macros fill in `vm` themselves,
as chapter 44 set out; writing `uc_fn_thisval(vm, "ch48.counter")` is a type error the compiler catches.

## Building it

```console
$ cc -std=gnu11 -Wall -fPIC -shared -I /usr/include ch48.c -o ch48.so
$ ls -l ch48.so
-rwxrwxr-x 1 jow jow 16696 Sep 18 22:47 ch48.so
```

There is no `-lucode` in that command, and adding one is a mistake. A module's references into the
library are left undefined and bound at load time from the program that is loading it:

```console
$ nm -D ch48.so | grep " U u"
                 U ucv_cfunction_new
                 U ucv_int64_new
                 U uc_vm_registry_set
                 U uc_vm_stack_peek
                 U ucv_object_add
                 U ucv_object_new
                 U ucv_resource_data
                 U ucv_resource_type_add
                 U ucv_stringbuf_finish
                 U ucv_stringbuf_new
                 U ucv_to_string
$ ldd build/math.so
        linux-vdso.so.1
        libm.so.6
        libc.so.6
        /lib64/ld-linux-x86-64.so.2
```

The second command inspects the shipped `math.so`, and it names no `libucode` either. Two consequences follow
that are easy to get backwards. A module cannot be opened on its own by a program that is not already the
library — it needs a host with those symbols in it, which is what the interpreter is and what an embedder
becomes (chapter 40). And the set of names a module may use is exactly the set the library exports: the
default build gives every translation unit `visibility("hidden")`, so the entries in the internal headers are
not there, and on this platform the build is the thing that says so:

```console
$ cc -fPIC -shared -I include hidden.c -o hidden.so
ld.bfd: /tmp/ccX1eWIg.o: in function `hidden_grow':
hidden.c:(.text+0x3e): undefined reference to `uc_chunk_init'
ld.bfd: hidden.so: hidden symbol `uc_chunk_init' isn't defined
collect2: error: ld returned 1 exit status
```

On Apple, the build of a module carries an extra link option, `LINKER:-undefined,dynamic_lookup`, which
defers exactly this question to load time instead of answering it at link time.

A module's other dependencies are ordinary library dependencies. The `ucv_stringbuf_printf` call in the
example above is a macro that reaches the json-c library directly, and `sprintbuf` is left undefined in the
module and found through the host's own dependency on that library, which is why `ldd` of the interpreter's
`libucode` shows it:

```console
$ nm -D ch48.so | grep " U s"
                 U sprintbuf
$ ldd build/libucode.so | grep json
        libjson-c.so.5 => /usr/lib/x86_64-linux-gnu/libjson-c.so.5
```

The installed location is `${prefix}/${libdir}/ucode/`, to which the module list in `CMakeLists.txt` installs
the modules and which the built-in search path lists:

```cmake
install(TARGETS ${LIBRARIES} LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}/ucode)
```

```console
$ ucode -e 'for (let p in REQUIRE_SEARCH_PATH) print(p, "\n");'
/usr/local/lib/ucode/*.so
/usr/local/share/ucode/*.uc
./*.so
./*.uc
```

Chapter 47's point about precompiled modules applies here in its plain form: a template has to end in `.so`
for a native module to be found through it, and a dotted module name maps into directories — the
file `pkgdir/a/b.so` is the module named `a.b` given a template of `pkgdir/*.so`:

```console
$ ucode -L 'pkgdir/*.so' -e 'import * as m from "a.b"; print("dotted module reached: ", m.two(), "\n");'
dotted module reached: two
```

## Reaching it from a script

With the file in place, the three script routes behave as chapter 17 describes, and what they hand over is
the object the module filled:

```console
$ ucode -L './*.so' t1.uc
keys: answer counter greet version
answer: 42
greet: hello, world
a missing key has type:
$ ucode -L './*.so' i1.uc
greet: hello, named, answer: 42
$ ucode -L './*.so' i2.uc
as a namespace: object with greet: hello, ns
$ ucode -L './*.so' t3.uc
type of a counter: resource
next: 1 then: 2
```

The third transcript is the resource from the example module: a constructor member returning a resource,
a method that keeps its own count, and `type()` answering `resource` as chapter 20 lists it. A missing
member reads as the null value rather than raising, so the members of a module are checked the way any
object's are. Naming an export that is not there is a compile-time error with the name in it, and so is
naming a module no template can reach:

```console
$ ucode -L './*.so' -e 'import { nope } from "ch48";'
Reference error: Module does not export nope
$ ucode -L './*.so' -e 'import { greet } from "nosuchmodule";'
Syntax error: Unable to resolve path for module 'nosuchmodule'
```

`-l` is the preload form, documented as `-l [name=]library`, and it is not a separate mechanism: the
option handler calls the same `require` the script would, and binds the result into the global scope.

```console
$ ucode -L './*.so' -l ch48 -e 'print(type(ch48), " answer: ", ch48.answer(), "\n");'
object answer: 42
$ ucode -L './*.so' -l alias=ch48 -e 'print(type(alias), " greet: ", alias.greet("alias"), "\n");'
object greet: hello, alias
```

That is how the interpreter gets its own debugger in front of the script for `-D`, and it is worth
knowing that the preload happens through the script's own facilities, because it means a preload failure is
a script exception with a script's message rather than something the loader reports.

## What the loader checks, and what it cannot

The sequence in `uc_require_so` is a stat, a `dlopen`, one named lookup, an object, and the call, so a module
can fail to load at the first three of those and then at whatever its own initialisation does:

| | Message |
|---|---------|
| The template reached no file | `No module named 'name' could be found` |
| The file is not a loadable object | `Unable to dlopen file '<path>': <dlerror>` |
| The object lacks the entry point | `Module '<path>' provides no 'uc_module_entry' function` |
| The init itself fails | whatever the module raises or faults |

```console
$ ucode -L './*.so' -e 'let x = require("notanobject");'
Runtime error: Unable to dlopen file './notanobject.so': ./notanobject.so: invalid ELF header
$ ucode -L './*.so' -e 'let x = require("noentry");'
Runtime error: Module './noentry.so' provides no 'uc_module_entry' function
```

There is no version field in a module, and nothing compares one. Chapter 47's bytecode carries a version
byte and refuses a mismatch; a module carries the signature of `uc_module_init` and that is the entire
agreement. What that costs is easy to state and easy to skip over while it is still cheap: a module built
against headers that disagree with the library it lands in links without complaint, because the linker is
matching names and not types, and it fails at whatever point the disagreement is first executed. A
module is therefore part of the build of the thing that loads it, and a device that carries modules is a
device whose modules are rebuilt whenever its interpreter is.

Two details of `dlopen` are chosen rather than defaulted and are worth their two lines. `RTLD_LOCAL` keeps a
module's own symbols out of the program's global namespace, so one module cannot accidentally satisfy
another's references. `RTLD_LAZY` binds a module's undefined references as they are first used, so a
missing reference surfaces at the call rather than at the load — on this platform the module build settles
the question first, as above, and on a build that defers it the failure moves later.

## Where a module's state lives

This is the part of a module that behaves differently from the way the same code would behave in an ordinary
program, and the checked example at the end of the chapter is about nothing else.

A module is loaded into a process and never unloaded: the handle from the `dlopen` is not kept, so there
is no close and no finalisation entry point. Its object, the one its members were installed into,
belongs to the VM, and it is remembered in that VM's `modules` table by the loader's own caller — so a
second `require()` in the same VM gives the same object, a `delete modules["ch48"]` gives a fresh load
with the init run again on the next one, and the two are not the same thing:

```console
$ ucode -L './*.so' t2.uc
the same object again: true
after dropping the cache entry: false
```

Below that, though, the module is one copy of one file in one process. Its own C variables are not per
VM, and neither is the state of a library it calls. A host with two virtual machines in it — which chapter
42's state notes make a normal thing to want — therefore has two of everything the module installed and one
of everything the module kept:

| What | How many |
|------|----------|
| The module's object, and its members | one per VM |
| The VM registry entries it sets | one per VM |
| Its resource types | one per VM |
| Its own C variables, and any library's | one per process |

That has one consequence that bites before any of the others: a module cannot use a C variable to
remember whether it has been initialised, because the second VM's load finds the flag set by the first and
skips work that VM needs. `uc_module_init` runs once per load and does not know how many loads a
process will see, so per-VM state belongs on the VM — in the registry, as `lib/math.c` does — and anything left
in a module's data segment is shared by every script in the process
whether it was meant to be or not.

## Reaching it from a host

An embedder that wants a module rather than a script's `require()` does what the loader does, in the same
order, and the three steps are the whole of it: an object, the entry point, and then calls. The
checked example below compiles the module into the same file, standing in for a `dlopen` of the entry point:

```c
//! skip

#include <stdio.h>
#include <dlfcn.h>
#include <ucode/ucode.h>

static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *scope, *rv = NULL;
	void (*entry)(uc_vm_t *, uc_value_t *);
	void *handle;
	uc_exception_type_t exc;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	handle = dlopen("/tmp/ucode-ch48.so", RTLD_LAZY | RTLD_LOCAL);
	printf("dlopen of the module: %s\n", handle ? "worked" : "failed");

	entry = (void (*)(uc_vm_t *, uc_value_t *))dlsym(handle, "uc_module_entry");
	printf("the entry point: %s\n", entry ? "found" : "not found");

	scope = ucv_object_new(&vm);
	entry(&vm, scope);

	/* a plain call: the callee, then the arguments, and the callee was borrowed
	   out of the object so the push needs a reference of its own */
	uc_vm_stack_push(&vm, ucv_get(ucv_object_get(scope, "greet", NULL)));
	uc_vm_stack_push(&vm, ucv_string_new("from the host"));

	exc = uc_vm_call(&vm, false, 1);
	rv = uc_vm_stack_pop(&vm);

	printf("calling greet through the object: ");

	if (exc == EXCEPTION_NONE)
		printf("%s", ucv_to_string(&vm, rv));
	else
		printf("no value");

	printf("\n");

	ucv_put(rv);
	ucv_put(scope);
	uc_vm_free(&vm);

	return 0;
}
```
```text
dlopen of the module: worked
the entry point: found
calling greet through the object: hello, from the host
```

The `.so` the block opens is built by the commands above rather than by the block itself, so it is worth
running after them. Note the
`ucv_get` on the line that pushes the callee: `uc_vm_stack_push` takes a reference with the value it is given,
and `ucv_object_get` returns a borrowed one, so pushing it as it stands leaves the
object's member one reference lighter than it should be. Nothing says so at the time. The
member keeps working for a while, then the script's next call through it reports that the left-hand side is
not a function, and the run after that is the one that corrupts the heap.

## The whole thing, checked

One file, with the module and the host in it, and the state story told from both sides:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>
#include <ucode/module.h>


/* A module-level variable, living in the shared object's data segment. */
static int call_count;

static uc_value_t *
counter_tick(uc_vm_t *vm, size_t nargs)
{
	(void)vm;
	(void)nargs;

	call_count++;

	return ucv_int64_new(call_count);
}

/* A per-VM marker, kept in the VM's registry. */
static uc_value_t *
state_read(uc_vm_t *vm, size_t nargs)
{
	(void)nargs;

	return uc_vm_registry_get(vm, "demo.seen");
}

static uc_value_t *
state_write(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *val = uc_fn_arg(0);

	uc_vm_registry_set(vm, "demo.seen", ucv_get(val));

	return NULL;
}

static const uc_function_list_t demo_fns[] = {
	{ "tick",		counter_tick },
	{ "seen",		state_read },
	{ "remember",	state_write },
};

void uc_module_init(uc_vm_t *vm, uc_value_t *scope);

void
uc_module_init(uc_vm_t *vm, uc_value_t *scope)
{
	uc_function_list_register(scope, demo_fns);
}

static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
call0(uc_vm_t *vm, uc_value_t *scope, const char *name)
{
	uc_value_t *rv = NULL;

	uc_vm_stack_push(vm, ucv_get(ucv_object_get(scope, name, NULL)));

	if (uc_vm_call(vm, false, 0) == EXCEPTION_NONE)
		rv = uc_vm_stack_pop(vm);

	return rv;
}

static uc_value_t *
call1(uc_vm_t *vm, uc_value_t *scope, const char *name, uc_value_t *arg)
{
	uc_value_t *rv = NULL;

	uc_vm_stack_push(vm, ucv_get(ucv_object_get(scope, name, NULL)));
	uc_vm_stack_push(vm, ucv_get(arg));

	if (uc_vm_call(vm, false, 1) == EXCEPTION_NONE)
		rv = uc_vm_stack_pop(vm);

	return rv;
}

int main(void)
{
	uc_value_t *scope1, *scope2, *rv;

	setvbuf(stdout, NULL, _IOLBF, 0);

	/* the first VM and its module object */
	uc_vm_t first = { 0 };

	uc_vm_init(&first, &config);
	uc_stdlib_load(uc_vm_scope_get(&first));
	scope1 = ucv_object_new(&first);
	uc_module_entry(&first, scope1);

	rv = call0(&first, scope1, "tick");
	printf("first VM, first tick: %s\n", ucv_to_string(&first, rv));
	ucv_put(rv);

	/* a second VM in the same process, with its own module object */
	uc_vm_t second = { 0 };

	uc_vm_init(&second, &config);
	uc_stdlib_load(uc_vm_scope_get(&second));
	scope2 = ucv_object_new(&second);
	uc_module_entry(&second, scope2);

	rv = call0(&second, scope2, "tick");
	printf("second VM, its first tick: %s\n", ucv_to_string(&second, rv));
	ucv_put(rv);

	rv = call0(&first, scope1, "tick");
	printf("first VM, again: %s\n", ucv_to_string(&first, rv));
	ucv_put(rv);

	/* the registry half is per VM */
	call1(&first, scope1, "remember", ucv_string_new("in the first"));
	call1(&second, scope2, "remember", ucv_string_new("in the second"));

	rv = call0(&first, scope1, "seen");
	printf("what the first VM's registry holds: %s\n", ucv_to_string(&first, rv));
	ucv_put(rv);

	rv = call0(&second, scope2, "seen");
	printf("what the second VM's registry holds: %s\n", ucv_to_string(&second, rv));
	ucv_put(rv);

	ucv_put(scope1);
	ucv_put(scope2);
	uc_vm_free(&first);
	uc_vm_free(&second);

	return 0;
}
```
```text
first VM, first tick: 1
second VM, its first tick: 2
first VM, again: 3
what the first VM's registry holds: in the first
what the second VM's registry holds: in the second
```

`tick` counts on one integer that both VMs share, while each VM's registry entry is the one
that its own VM reads back. Put a `print` of a second `tick` call in the first VM and the count
goes to four with nobody else having asked for it; that is the shape of the bug this table
is here to prevent.

## Summary

* A module is a shared object plus `void uc_module_init(uc_vm_t *vm, uc_value_t *scope)`; the loader looks
  for `uc_module_entry`, which is defined in `<ucode/module.h>` and so must appear in one translation
  unit of the module.
* The scope argument is a fresh object. Its members are what the script sees; the VM is where
  types and registry entries go.
* Build a module with `-fPIC -shared` and no `-lucode`: undefined references into the library
  bind at load, and the set of names available is the set the library exports. The build
  rejects a reference to a hidden internal entry on this platform.
* Tables passed to `uc_function_list_register` and `uc_type_declare` are length-delimited; a null row is an
  entry with a null name, not a terminator.
* Nothing version-checks a module. The signature of the entry point is the ABI,
  and modules belong to the build of the interpreter they are shipped with.
* The object is per VM and cached in `modules`; the module's own C data is per process.
  Per-VM state goes on the VM.
* A host reaches a module with `dlopen`, one named symbol, an object, and the call protocol of chapter 44, and
  `uc_vm_stack_push` needs a reference on every push.
