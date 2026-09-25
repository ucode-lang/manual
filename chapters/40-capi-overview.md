# An embedding overview

ucode was written to be embedded. The interpreter is a shared library, `libucode`, with a C API of about
a hundred and thirty functions, and the command line interpreter is built on that same API — it is a
forty-line wrapper around a compiler call, a VM initialisation and an execute call, which means everything
you can do from the shell you can do from your own program, and everything you can do from your own
program is what `uhttpd`, `uwsd`, `fw4` and `rpcd` do.

There are two distinct jobs, and this part of the book is about the first one.

*Embedding* means owning the process, creating a VM, deciding which scripts run, what they can see and
which functions they may call. That is Part IV, chapters 40 to 50.

*Extending* means writing a `.so` that a VM loads on `import`, adding a handful of functions to somebody
else's interpreter. That is chapter 48, and it needs a fraction of this API.

## Getting the library

The build produces three things of interest:

| Artifact | Installed to |
|----------|--------------|
| `libucode.so` | `${libdir}` |
| the standard library modules (`fs.so`, `socket.so`, `uloop.so`, …) | `${libdir}/ucode` |
| the headers (`ucode.h`, `types.h`, `vm.h`, …) | `include/ucode` |

A host program needs the headers and one link flag:

```console
$ cc -O2 -I/usr/include program.c -o program -lucode
```

Inside the build tree, without installing anything:

```console
$ cc -std=gnu11 -I include program.c -o program -L build -lucode -Wl,-rpath,$PWD/build
```

The library carries a `SOVERSION` (0 by default, overridable with `-DSOVERSION=n` at configure time). The
headers and the library must come from the same source version; the API is not stable across releases in
the sense of a guarantee, though it has moved slowly.

Include one umbrella header, or pick the pieces you need:

<!-- check: skip -->
```c
#include <ucode/ucode.h>      /* platform, types, vm, compiler, source, program, module, lib */
```

<!-- check: skip -->
```c
#include <ucode/compiler.h>   /* uc_parse_config_t, uc_compile() */
#include <ucode/lib.h>        /* uc_stdlib_load(), uc_search_path_*(), uc_fn_arg() */
#include <ucode/vm.h>         /* uc_vm_t and everything about running code */
```

## The shape of the API

The names group by prefix, and the groups correspond to the phases of running a script:

| Prefix | Area | Representative calls |
|--------|------|----------------------|
| `ucv_` | values: create, read, compare, refcount | `ucv_string_new`, `ucv_object_get`, `ucv_array_push`, `ucv_get`, `ucv_put` |
| `uc_source_` | source text, from buffer or file | `uc_source_new_buffer`, `uc_source_new_file`, `uc_source_put` |
| `uc_compile`, `uc_program_` | turning source into bytecode, and bytecode in and out of files | `uc_compile`, `uc_program_write`, `uc_program_load` |
| `uc_vm_` | a running interpreter: scope, stack, calls, execution, signals | `uc_vm_init`, `uc_vm_execute`, `uc_vm_invoke`, `uc_vm_call` |
| `uc_stdlib_`, `uc_search_path_` | the standard library and module lookup | `uc_stdlib_load`, `uc_search_path_init` |
| `uc_module_` | the ABI of a loadable module | `uc_module_init` (chapter 48) |

The whole interaction is a pipeline:

```text
config → source → program → vm (scope + stdlib + natives) → execute → value or status
```

## A host program, line by line

This is a complete host. It compiles a script held in a string, gives the script a global variable and a
native function, runs it, and prints what came back:

```c
#include <stdio.h>

#include <ucode/compiler.h>
#include <ucode/lib.h>
#include <ucode/vm.h>


static const char script[] =
	"function label(name) {\n"
	"    return sprintf('%s on %s', name, iface);\n"
	"}\n"
	"\n"
	"printf('%s\\n', label('bridge'));\n"
	"printf('twice(21) = %s\\n', twice(21));\n"
	"\n"
	"return [1, 2, 3];\n";

static uc_parse_config_t config = {
	.raw_mode = true,
	.strict_declarations = false,
	.lstrip_blocks = true,
	.trim_blocks = true
};

static uc_value_t *
uc_twice(uc_vm_t *vm, size_t nargs)
{
	return ucv_double_new(2 * ucv_to_double(uc_fn_arg(0)));
}

int main(void)
{
	uc_value_t *scope, *retval = NULL;
	char *error = NULL, *s;

	uc_search_path_init(&config.module_search_path);

	uc_source_t *src = uc_source_new_buffer("example", strdup(script), strlen(script));
	uc_program_t *program = uc_compile(&config, src, &error);

	uc_source_put(src);

	if (!program) {
		fprintf(stderr, "Compile failed: %s\n", error);

		free(error);

		return 1;
	}

	uc_vm_t vm = { 0 };

	uc_vm_init(&vm, &config);

	scope = uc_vm_scope_get(&vm);

	uc_stdlib_load(scope);
	ucv_object_add(scope, "iface", ucv_string_new("br0"));
	ucv_object_add(scope, "twice", ucv_cfunction_new("twice", uc_twice));

	switch (uc_vm_execute(&vm, program, &retval)) {
	case STATUS_OK:
		s = ucv_to_string(&vm, retval);
		printf("returned: %s\n", s);
		free(s);
		break;

	default:
		printf("the script did not finish normally\n");
		break;
	}

	ucv_put(retval);
	uc_program_put(program);
	uc_vm_free(&vm);
	uc_search_path_free(&config.module_search_path);

	return 0;
}
```

```text
bridge on br0
twice(21) = 42
returned: [ 1, 2, 3 ]
```

Each part of it:

**Configuration.** `uc_parse_config_t` holds the switches that decide how source is turned into code. The
fields are `lstrip_blocks`, `trim_blocks`, `strict_declarations`, `raw_mode`, `module_search_path`,
`force_dynlink_list`, `setup_signal_handlers` and `compile_module`.

> **Set `raw_mode` explicitly.** A zero-initialised config compiles sources in *template* mode, because
> that is what `false` means here: `raw_mode == false` is the template mode of chapter 16, where text
> outside `{{ }}` and `{% %}` is output. A host that never intends to render templates and leaves the field
> unset will watch its script print itself and return `null`. The command line interpreter sets
> `.raw_mode = true` in its default config and clears it for `-T`.

`strict_declarations` rejects use of undeclared names. `module_search_path` is a vector of `char *`
templates used to resolve module names, and `uc_search_path_init()` fills it with the defaults compiled
into the library:

```text
${prefix}/${libdir}/ucode/*.so:${prefix}/share/ucode/*.uc:./*.so:./*.uc
```

Each entry must contain a `*`; an entry without one is skipped. A name is resolved by substituting it for
the star, and a `.` in the name becomes a directory separator, so `/usr/lib/ucode/*.so` resolves `fs` to
`/usr/lib/ucode/fs.so` and `net.http` to `/usr/lib/ucode/net/http.so`. A name that already contains a `/`
bypasses the search path and is taken as a path relative to the including source, extension included. The
list is a CMake cache variable (`-DLIB_SEARCH_PATH=...`) fixed at build time, and `uc_search_path_add()`
extends it at run time. Leave the vector empty and any script that imports a module fails to compile.

`force_dynlink_list` is the programmatic equivalent of `-c dynlink=name` from chapter 17: imports of the
listed names are compiled as runtime loads of `<name>.so` instead of being resolved at compile time.
`setup_signal_handlers` controls whether `uc_vm_init` installs handlers for the signals the script
registers.

**Source.** `uc_source_new_buffer(name, data, len)` wraps a block of text; the source takes ownership of
`data`, which is why the example passes `strdup(script)`. `uc_source_new_file(path)` reads a file and is
what the CLI uses; the name you give a source or file appears in every error message and stack trace, so
make it useful. Sources are reference counted — `uc_source_get`, `uc_source_put` — and a compiled program
keeps the sources it came from alive, which is how an error at run time can still quote the offending line.

**Compilation.** `uc_compile(&config, src, &error)` returns a `uc_program_t *`, or `NULL` with a
heap-allocated message in `error` that the caller must `free()`. Compilation is a separate step from
execution, and that is the whole reason `ucc` and precompiled `.uc.o` files exist: a device can compile at
build time and load bytecode with `uc_program_load()` at run time, needing no compiler at all in the hot
path (chapter 47).

**The VM.** `uc_vm_t vm = { 0 };` plus `uc_vm_init(&vm, &config)`; the struct may live on the stack. The
VM owns its global scope, a value registry, the module cache, the signal handler table, the exception
state, the operand stack and the call frames. `uc_vm_free(&vm)` releases them; a VM that runs a long-lived
service is initialised once and reused (chapter 42 shows what the registry is good for).

**Scope and standard library.** `uc_vm_scope_get(&vm)` returns the global scope as an ordinary object, and
`uc_stdlib_load(scope)` fills it with the core functions — `print`, `sprintf`, `keys`, `json`, `gc`, the
whole table of chapter 20. An embedder that wants a smaller world can skip this call and add exactly the
functions it means to expose; a script that gets an empty scope has `printf` only if the host put it
there.

**Giving the script things.** `ucv_object_add(scope, name, value)` returns a `bool` and transfers the
reference on success: after a successful call the scope owns `value`, so do not `ucv_put()` it yourself;
after a failed one (the target is not an object) the caller still owns it and must release it. The example adds data (`iface`) and behaviour
(`twice`, a native function created with `ucv_cfunction_new`). Native functions are covered in chapter 44;
note the shape here — a `uc_function_t`-shaped C function taking `(vm, nargs)` and returning a
`uc_value_t *`, reading its arguments with the `uc_fn_arg(n)` macro, which needs `vm` and `nargs` in scope
under exactly those names.

**Running.** `uc_vm_execute(&vm, program, &retval)` runs the program's top-level function and stores its
return value, transferring a reference to the caller. The return code says how the run ended:

| Status | Meaning | `retval` |
|--------|---------|----------|
| `STATUS_OK` | the script returned normally | its return value |
| `STATUS_EXIT` | the script called `exit(n)` | the exit code as a number |
| `STATUS_BREAK` | execution was interrupted by `uc_vm_break_request()` | `NULL` |
| `ERROR_RUNTIME` | an uncaught exception | `NULL` |
| `ERROR_COMPILE` | a runtime compile failure (`loadstring`, `import`) | `NULL` |

For the two error statuses the returned value is `NULL`; the failure itself is in the VM's exception
state, readable with `uc_vm_exception_object(&vm)` as an ordinary ucode value carrying `type`, `message`
and `stacktrace`. An exception handler installed with `uc_vm_exception_handler_set()` is called before
`uc_vm_execute` returns, and the default behaviour of the CLI — printing the message with source context
and a stack trace — is that handler doing its job. Chapter 46 covers all of it.

**Reading results.** `ucv_to_string(&vm, value)` renders any value the way `print` would, returning a
`malloc`ed string you free yourself. To take values apart rather than render them, use the accessors of
chapter 41: `ucv_type`, `ucv_string_get`, `ucv_int64_get`, `ucv_array_get`, `ucv_object_get` and so on.
Note that `ucv_object_get(obj, key, &present)` takes a third argument — a pointer to a `bool` which tells
you whether the key existed, since a stored `null` and a missing key look identical otherwise.

**Cleanup.** Release in the reverse order of acquisition: the returned value, the program, the VM, the
search path. The source was released right after compilation in the example above; the program kept its
own reference for as long as it needed the text, which is why that is safe.

## Calling back into a script

A host usually wants to invoke a function defined by the script, not just run the script once. There are
two supported shapes.

The convenient one is `uc_vm_invoke(&vm, "name", nargs, arg1, arg2, …)`, which looks the name up in the
global scope, pushes the arguments, calls, and returns the result. It borrows each argument — it takes its
own reference — so the caller keeps ownership of what it passed:

```c
#include <stdio.h>

#include <ucode/compiler.h>
#include <ucode/lib.h>
#include <ucode/vm.h>


static const char script[] =
	"greet = function (name, loud) {\n"
	"    let text = sprintf('Hello, %s!', name);\n"
	"\n"
	"    return loud ? uc(text) : text;\n"
	"};\n";

static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_value_t *name = ucv_string_new("world");
	uc_value_t *result;
	char *s;

	uc_source_t *src = uc_source_new_buffer("greetings", strdup(script), strlen(script));
	uc_program_t *program = uc_compile(&config, src, NULL);

	uc_source_put(src);

	uc_vm_t vm = { 0 };

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	uc_vm_execute(&vm, program, NULL);

	result = uc_vm_invoke(&vm, "greet", 2, name, ucv_boolean_new(true));

	ucv_put(name);

	s = ucv_to_string(&vm, result);
	printf("%s\n", s);

	free(s);
	ucv_put(result);
	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
HELLO, WORLD!
```

The lookup is in the **global scope**, and a top-level `function greet() {}` declaration does not create a
global — declarations live in the file scope of the program that made them, as chapter 5 explains, and
that scope is gone once the program returns. A script intended to be driven from C therefore publishes
its entry points by assignment, as above, or hands them back in a table:

```c
#include <stdio.h>

#include <ucode/compiler.h>
#include <ucode/lib.h>
#include <ucode/vm.h>


static const char script[] =
	"return {\n"
	"    add: function (a, b) {\n"
	"        return a + b;\n"
	"    }\n"
	"};\n";

static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_source_t *src = uc_source_new_buffer("ns", strdup(script), strlen(script));
	uc_program_t *program = uc_compile(&config, src, NULL);
	uc_vm_t vm = { 0 };
	uc_value_t *ns, *result;
	char *s;

	uc_source_put(src);
	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	if (uc_vm_execute(&vm, program, &ns) != STATUS_OK)
		return 1;

	uc_vm_stack_push(&vm, ucv_get(ucv_object_get(ns, "add", NULL)));
	uc_vm_stack_push(&vm, ucv_int64_new(20));
	uc_vm_stack_push(&vm, ucv_int64_new(22));

	if (uc_vm_call(&vm, false, 2) != EXCEPTION_NONE)
		return 1;

	result = uc_vm_stack_pop(&vm);
	s = ucv_to_string(&vm, result);
	printf("add(20, 22) = %s\n", s);

	free(s);
	ucv_put(result);
	ucv_put(ns);
	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
add(20, 22) = 42
```

Pushing the callee and its arguments on the VM stack and calling `uc_vm_call(&vm, false, nargs)` is the
general mechanism — it takes any value, including a method reached through an object, and it is what
`uc_vm_invoke` does underneath. `uc_vm_stack_push` takes ownership of the value pushed; `uc_vm_stack_pop`
returns a value the caller owns. The details, including the `mcall` argument and how `this` works, are in
chapter 44.

## Keeping state between runs

`uc_vm_registry_set(&vm, "key", value)`, `uc_vm_registry_get`, `uc_vm_registry_exists` and
`uc_vm_registry_delete` manage values under string keys on the VM itself. The registry is not visible to
scripts, is not cleared between executions, and is a root for the garbage collector, so it is the natural
place for the host's own state: the socket a server is listening on, the event loop, a per-connection
context, a configuration handle. Handlers installed on the VM (exception handler, signal handlers) live
alongside it for the same reason.

## A few things worth knowing before you start

- **One VM per thread.** Nothing inside `uc_vm_t` is locked, and some helper state is per-thread
  (`uc_thread_context_get()`). Give each thread its own VM and do not pass values between VMs on different
  threads.
- **Reference counting is the whole memory story for you as a host.** Values handed to you (`uc_fn_arg`,
  `uc_vm_stack_pop`, `ucv_object_get`) are borrowed unless documented otherwise; hold them past the end of
  the current call with `ucv_get()` and give them back with `ucv_put()`. Chapter 41 has the table.
- **A script can end your process.** A top-level `exit(3)` in the script surfaces as `STATUS_EXIT`; it is
  a status, not a longjmp, but a host that ignores the status of `uc_vm_execute` will keep going with a
  value that is an exit code. Scripts run in an interpreter that has `system()`, `fs`, `socket` and
  friends — sandboxing means choosing what to load into the scope, not trusting the collector.
- **Compile once, run many.** A program compiled from source may be executed repeatedly against the same
  VM; the compiler state and the run state are separate. Services that run a script per request should
  keep the `uc_program_t` and re-execute it, not re-parse it per request — this is exactly the difference
  between the `state-reuse` and `state-reset` examples.
- **Errors quote your source.** Because a program holds its sources, a runtime error can print the
  offending line — which is why `uc_source_new_buffer` takes a name and why passing something like
  `"config.uc"` instead of `"buf"` pays for itself the first time a script fails.

## The shipped examples

The `examples/` directory contains six small hosts, built with the rest of the tree and runnable from
`build/examples/`. Their header comments give the standalone build line of the form
`gcc -o execute-string -lucode execute-string.c`.

| Example | What it shows |
|---------|---------------|
| `execute-string` | compile a C string literal (a template-wrapped script) into a program, inject globals, run it, dispatch on all four status codes, read the return value |
| `execute-file` | the same, from a file named on the command line, using `uc_source_new_file` |
| `native-function` | registering C functions and calling them from the script |
| `exception-handler` | installing `uc_vm_exception_handler_set()` and printing the exception object, its type, message and stack trace |
| `state-reuse` | one VM executed repeatedly, with globals carrying over between runs |
| `state-reset` | a VM initialised and freed inside the loop, so nothing carries over |

Their observed output is worth a look before writing your own:

```console
$ build/examples/execute-string
123 + 456 is 579
Program finished successfully.
Function return value is 579
$ build/examples/native-function
add() = 10.1
multiply() = 36.5
$ build/examples/state-reuse | head -3
Iteration 1: Current value is 1
Iteration 2: Current value is 2
Iteration 3: Current value is 4
$ build/examples/state-reset | head -2
Iteration 1: Global variable is null? true
Iteration 2: Global variable is null? true
```

## Where to go next

Chapter 41 is the reference for `uc_value_t` — every type, every constructor and accessor, and the
ownership rules. Chapter 42 covers `uc_vm_t`: scope, registry, stack, status. Chapter 43 is the compiler
and source layer, chapter 44 native functions, chapter 45 resource types (how a C handle gets a sane
lifetime inside a garbage-collected world), chapter 46 exceptions and interrupts, chapter 47 bytecode and
precompilation, chapter 48 loadable modules, chapter 49 a guided reading of the examples, and chapter 50 a
worked embedding: a small daemon with an event loop, resources, and untrusted scripts.
