# The virtual machine state

A `uc_vm_t` is the interpreter: its operand stack, its call frames, its global scope, the host-side
registry, the exception state, the signal and break machinery, and the settings that decide how it behaves.
Chapter 40 showed how one comes into existence and goes away; this chapter is the reference for the state
it holds and for the entry points that run code in it.

The struct is defined in the installed `include/ucode/types.h`, so it may live in a host's own allocation —
`uc_vm_t vm = { 0 };` on the stack is the normal pattern — but nothing in it is yours to touch. The one
exception is noted where it matters.

## Lifecycle

```c
void uc_vm_init(uc_vm_t *vm, uc_parse_config_t *config);
void uc_vm_free(uc_vm_t *vm);
```

`uc_vm_init` expects either a zero-initialised VM or one that was previously released with `uc_vm_free`. It
allocates the global scope, sets the output stream to `stdout`, installs the default exception handler
(`uc_vm_output_exception`, which prints the report), wires the per-thread context, and prepares the signal
and break state. Passing `NULL` for `config` selects the library's own default, `uc_default_parse_config`,
which is fine for the module search path but has `raw_mode` clear — so `include()` renders its argument as
a template instead of running it. A host that has a config of its own should pass it:

```c
uc_vm_init(&vm, &config);          /* right: the config you compiled with */
uc_vm_init(&vm, NULL);             /* works, but include() becomes a template render */
```

`uc_vm_free` releases the scope, the registry, the live-value list, the registered resource types, the
installed breakpoints and the signal state, and drops the thread-context reference.

**One VM per thread.** Nothing inside the struct is locked, and the per-thread context the collector and
the resource layer use is reference counted at init and free. Give each thread its own VM; do not move
values between VMs on different threads.

## The state it holds

The fields, in the order the header lists them:

| Field | Contents | Released by |
|-------|----------|-------------|
| `stack` | the operand stack, a vector of `uc_value_t *` | `uc_vm_free`, and each run |
| `exception` | the pending exception: `type`, `message`, `stacktrace` | the run that raised it, if caught |
| `callframes` | the call frames, one per active function | each run unwinds its own |
| `open_upvals` | the chain of open upvalue references | each run |
| `config` | the `uc_parse_config_t *` passed to `uc_vm_init` | not owned |
| `globals` | the global scope, an ordinary object | `uc_vm_free`, or `uc_vm_scope_set` |
| `registry` | the host-side object, created on first use | `uc_vm_free` |
| `sources` | a table of sources by name, used for error reports | `uc_vm_free` |
| `values` | the head of the live arrays/objects/closures list | `uc_vm_free` |
| `restypes` | resource types registered in this VM (chapter 45) | `uc_vm_free` |
| `breakpoints` | installed breakpoints (chapter 60) | `uc_vm_free` |
| `arg` | a union carrying the payload of the last status, e.g. the exit code | not owned |
| `alloc_refs`, `gc_flags`, `gc_interval` | the collector's counter, switch and threshold | — |
| `strbuf` | a shared string buffer used while formatting | `uc_vm_free` |
| `exhandler` | the exception handler | — |
| `output` | the `FILE *` that script output goes to | not owned |
| `signal` | the raised-signal bitmask, the handler array, the self-pipe | `uc_vm_free` |
| `break_requested`, `break_notifyfd` | the interrupt flag and its wake-up pipe | `uc_vm_free` |

Two of these are the reason a VM can be reused: `globals` holds what a script learned between runs, and
`registry` holds what the host wants to remember. The rest is execution state, and a completed run leaves it
empty — the operand stack and the frame stack both come back at zero after a run that ended in an uncaught
exception as cleanly as after one that returned.

## Scope

```c
uc_value_t *uc_vm_scope_get(uc_vm_t *vm);
void uc_vm_scope_set(uc_vm_t *vm, uc_value_t *ctx);
```

`uc_vm_scope_get` returns the global scope, borrowed; that is the object `uc_stdlib_load()` fills and the
one you add host values to. `uc_vm_scope_set` **releases the current scope and takes ownership of the one
you pass**, so the previous globals — everything the script declared — are gone:

```c
uc_vm_stack_push(&vm, ucv_int64_new(1));      /* a value the VM must release again */
```

```c
uc_value_t *fresh = ucv_object_new(&vm);

ucv_object_add(fresh, "only", ucv_string_new("here"));
uc_vm_scope_set(&vm, fresh);                  /* the old scope is released here */
```

A fresh scope has no standard library, so the next `uc_stdlib_load(uc_vm_scope_get(&vm))` is normally part
of the swap. Swapping is how a host gives an untrusted script a minimal world: a scope carrying the three
names it may use and an empty prototype, as `include()` itself demonstrates in chapter 17.

## The registry

```c
void         uc_vm_registry_set(uc_vm_t *vm, const char *key, uc_value_t *value);
uc_value_t  *uc_vm_registry_get(uc_vm_t *vm, const char *key);
bool         uc_vm_registry_exists(uc_vm_t *vm, const char *key);
bool         uc_vm_registry_delete(uc_vm_t *vm, const char *key);
```

The registry is an object the VM holds for the host, created on first use. Three properties make it the
right place for host state: it is **not** part of the global scope, so a script cannot read or shadow its
keys; it is a root for the cycle collector, so anything stored in it is kept alive; and it survives every
run, including a swap of the global scope. `uc_vm_registry_set` takes ownership of the value; `get` returns
a borrowed reference and `NULL` for a key that is not there.

```c
#include <stdio.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *other;
	char *s;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	uc_vm_registry_set(&vm, "session", ucv_int64_new(42));
	printf("exists: %s\n", uc_vm_registry_exists(&vm, "session") ? "true" : "false");
	printf("value: %ld\n", (long)ucv_to_integer(uc_vm_registry_get(&vm, "session")));
	printf("delete: %s\n", uc_vm_registry_delete(&vm, "session") ? "true" : "false");
	printf("exists now: %s\n", uc_vm_registry_exists(&vm, "session") ? "true" : "false");

	/* registry keys are not visible as globals */
	uc_vm_registry_set(&vm, "secret", ucv_string_new("host only"));
	s = ucv_to_string(&vm, ucv_property_get(uc_vm_scope_get(&vm), "secret"));
	printf("script view of that name: %s\n", s);
	free(s);
	uc_vm_registry_delete(&vm, "secret");

	/* a new scope means a new world */
	other = ucv_object_new(&vm);
	ucv_object_add(other, "only", ucv_string_new("here"));
	uc_vm_scope_set(&vm, other);

	s = ucv_to_string(&vm, ucv_property_get(uc_vm_scope_get(&vm), "only"));
	printf("after scope_set: only=%s, printf=%s\n", s,
	       ucv_typename(ucv_property_get(uc_vm_scope_get(&vm), "printf")));
	free(s);

	uc_vm_free(&vm);

	return 0;
}
```
```text
exists: true
value: 42
delete: true
exists now: false
script view of that name: null
after scope_set: only=here, printf=null
```

Note the last line: replacing the scope also drops the standard library, because it lived in that scope.

## Running a program

```c
uc_vm_status_t uc_vm_execute(uc_vm_t *vm, uc_program_t *program, uc_value_t **retval);
uc_vm_status_t uc_vm_resume(uc_vm_t *vm);
```

`uc_vm_execute` wraps the program's entry function in a closure, pushes a frame for it, runs it to
completion and reports how it ended. The program may be executed against the same VM as often as you like;
compilation and execution are separate, and holding a `uc_program_t` is what makes a per-request host cheap
(chapter 47).

| Status | How the run ended | What `*retval` receives |
|--------|-------------------|-------------------------|
| `STATUS_OK` | the program returned | the return value |
| `STATUS_EXIT` | the program called `exit(n)` | the exit code `n` as a number |
| `STATUS_BREAK` | `uc_vm_break_request()` interrupted it | `NULL` |
| `ERROR_RUNTIME` | an uncaught exception | `NULL` |
| `ERROR_COMPILE` | a run-time compile failed (`loadstring`, `import`) | `NULL` |

The return value is a new reference the caller owns, and it is `NULL` for every status but `STATUS_OK` and
`STATUS_EXIT`. Two things to know about it: a program with no `return` statement yields whatever the last
executed instruction left on the operand stack, which is not a meaningful value (`null` after a run of
declarations, the function object after a trailing function declaration), so only an explicit `return` makes
it worth reading. And when a run ends with `STATUS_BREAK` the value is not lost but left on the stack for
`uc_vm_resume` to deliver.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static const char *
statusname(uc_vm_status_t s)
{
	switch (s) {
	case STATUS_OK: return "STATUS_OK";
	case STATUS_EXIT: return "STATUS_EXIT";
	case STATUS_BREAK: return "STATUS_BREAK";
	case ERROR_COMPILE: return "ERROR_COMPILE";
	default: return "ERROR_RUNTIME";
	}
}

static void
run(uc_vm_t *vm, const char *label, const char *text)
{
	uc_source_t *source = uc_source_new_buffer(label, strndup(text, strlen(text)), strlen(text));
	uc_program_t *program = uc_compile(&config, source, NULL);
	uc_value_t *retval = NULL;
	char *s;

	uc_source_put(source);

	printf("%-12s %-12s", label, statusname(uc_vm_execute(vm, program, &retval)));

	/* an EXIT value is an integer; ucv_to_string() declines to render it while
	 * the EXCEPTION_EXIT record is pending, so read it directly */
	if (retval && ucv_type(retval) == UC_INTEGER) {
		printf(" value=%lld\n", (long long)ucv_int64_get(retval));
	} else {
		s = ucv_to_string(vm, retval);
		printf(" value=%s\n", s);
		free(s);
	}
	ucv_put(retval);
	uc_program_put(program);
}

int main(void)
{
	uc_vm_t vm = { 0 };

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	run(&vm, "returning", "return 'text';\n");
	run(&vm, "no return", "let a = 1;\nlet b = 2;\n");
	run(&vm, "exit call", "exit(3);\n");

	uc_vm_free(&vm);

	return 0;
}
```
```text
returning    STATUS_OK    value=text
no return    STATUS_OK    value=null
exit call    STATUS_EXIT  value=3
```

A `STATUS_EXIT` value is an integer. `ucv_to_string()` returns an empty string while the
`EXCEPTION_EXIT` record is still pending, so a host reads the exit code from the value directly.

### What a run leaves behind

The exception record is the one piece of execution state that outlives a run. If a program dies on an
uncaught exception, `vm->exception` keeps its type, message and stack trace for a host to inspect, and
both entry points into the interpreter, `uc_vm_execute()` and `uc_vm_call()` (`uc_vm_invoke()` goes
through the latter), clear the record when they are entered, so a failed run does not poison the next
one: the VM is always runnable again, and a host that wants the record reads it before the next entry
point clears it.

```c
	run(&vm, "exit call", "exit(3);\n");
	run(&vm, "after exit", "return 'text';\n");
```

```text
exit call    STATUS_EXIT  value=3
after exit   STATUS_OK    value=text
```

The clear on entry also releases the record's message and stack trace, so a long-lived VM that runs many
failing programs retains at most the record of the last failure. There is no public reset for the record:
the internal `uc_vm_clear_exception()` is static and not exported, and a host that wants to mark a read
record as consumed without running anything writes the type field itself:

```c
vm.exception.type = EXCEPTION_NONE;
```

The assignment alone does not release the message and stack trace; the next entry point's clear does. A
related detail: the exit code a `STATUS_EXIT` reports is read from `vm->arg`, which is the last payload
the interpreter stored there.

## Calling a function of the script

```c
uc_exception_type_t uc_vm_call(uc_vm_t *vm, bool mcall, size_t nargs);
uc_value_t *uc_vm_invoke(uc_vm_t *vm, const char *fname, size_t nargs, ...);
```

The general protocol is stack based, and it is what every other call goes through. Push the callee, then
the arguments, oldest last, then call. On return the result is on the stack and must be popped:

```c
uc_vm_stack_push(&vm, ucv_get(fn));                  /* the VM takes a reference */
uc_vm_stack_push(&vm, ucv_int64_new(6));
uc_vm_stack_push(&vm, ucv_int64_new(7));

if (uc_vm_call(&vm, false, 2) == EXCEPTION_NONE)
	result = uc_vm_stack_pop(&vm);                   /* a reference of yours */
```

`uc_vm_call` reports the exception type, not a status, and `EXCEPTION_NONE` means it got through. Its second
argument selects a method call: with `mcall` true the value below the callee — `stack[nargs + 1]` — is used
as `this`, which is how `obj.method(...)` reaches the object. The argument count is masked to sixteen bits,
so the practical ceiling is 65535 arguments.

The stack API:

```c
void         uc_vm_stack_push(uc_vm_t *vm, uc_value_t *value);   /* the VM owns value now */
uc_value_t  *uc_vm_stack_pop(uc_vm_t *vm);                        /* the caller owns the result */
uc_value_t  *uc_vm_stack_peek(uc_vm_t *vm, size_t offset);        /* borrowed, 0 is the top */
```

`uc_vm_stack_peek` does not bounds check; `offset` must be within the current depth.

`uc_vm_invoke` is the convenience form: it looks the name up in the global scope with `ucv_property_get` —
so a prototype attached to the scope is honoured — takes the arguments as varargs of type `uc_value_t *`,
calls, and returns the result. It borrows each argument, so you keep the references you passed; it returns
`NULL` when the name is not callable and when the call raised, and it clears the exception record on entry.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_source_t *source;
	uc_program_t *program;
	uc_exception_type_t ex;
	uc_value_t *fn, *result;
	const char *code = "mul = function (a, b) { return a * b; };\n";
	char *s;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	source = uc_source_new_buffer("lib", strndup(code, strlen(code)), strlen(code));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);
	uc_vm_execute(&vm, program, NULL);

	fn = ucv_property_get(uc_vm_scope_get(&vm), "mul");

	uc_vm_stack_push(&vm, ucv_get(fn));
	uc_vm_stack_push(&vm, ucv_int64_new(6));
	uc_vm_stack_push(&vm, ucv_int64_new(7));

	ex = uc_vm_call(&vm, false, 2);
	result = uc_vm_stack_pop(&vm);
	printf("uc_vm_call: exception=%d, result=%ld\n", (int)ex, (long)ucv_to_integer(result));
	ucv_put(result);

	result = uc_vm_invoke(&vm, "mul", 2, ucv_int64_new(3), ucv_int64_new(9));
	s = ucv_to_string(&vm, result);
	printf("uc_vm_invoke: %s\n", s);

	free(s);
	ucv_put(result);
	ucv_put(fn);
	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
uc_vm_call: exception=0, result=42
uc_vm_invoke: 27
```

`uc_vm_invoke` finds functions that the script **published**, which a top-level `function name() {}`
declaration does not provide: a declaration binds in the file scope of the program that made it, and that scope
disappears with the run (chapter 5). The forms a host can reach are an assignment
(`greet = function (name) { … };`), a module import bound into the scope, or the program's return value —
a table of entry points is the pattern that keeps the script's own scope intact:

<!-- check: skip -->
```js
/* driven from C: the host keeps the returned object and calls its members */
return {
	handle: function (request) { … },
	cleanup: function () { … }
};
```

```c
uc_vm_stack_push(&vm, ucv_get(ucv_object_get(handlers, "handle", NULL)));
uc_vm_stack_push(&vm, ucv_get(request));

if (uc_vm_call(&vm, false, 1) == EXCEPTION_NONE)
	response = uc_vm_stack_pop(&vm);
```

## Interrupting and resuming

```c
bool uc_vm_break_requested(uc_vm_t *vm);
void uc_vm_break_request(uc_vm_t *vm);
int  uc_vm_break_notifyfd(uc_vm_t *vm);
```

A break request stops a running program at the next instruction boundary, which is the same point at which
pending signals are dispatched. `uc_vm_break_request` sets the flag and writes one byte to the pipe
`uc_vm_break_notifyfd` reports, so a thread other than the one running the VM can ask for it to stop and be
able to wake a `select()` that is waiting on the VM. The flag is cleared when it is honoured, so
`uc_vm_break_requested` reads false after a `STATUS_BREAK`.

The frames and the stack are left in place, which is what makes `uc_vm_resume` possible: it continues the
interrupted run from where it stopped and reports its final status. Together they give a host a way to time
slice a script — run it, stop it if it has taken too long, carry on later — without killing the interpreter:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

/* a native function the script calls to ask to be interrupted */
static uc_value_t *
uc_stop(uc_vm_t *vm, size_t nargs)
{
	uc_vm_break_request(vm);

	return NULL;
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_source_t *source;
	uc_program_t *program;
	uc_value_t *retval = NULL;
	uc_vm_status_t status;
	const char *code = "steps = 0;\n"
	                   "for (let i = 0; i < 500000; i++) {\n"
	                   "    steps = steps + 1;\n"
	                   "    if (steps == 5) stop();\n"
	                   "}\n"
	                   "return steps;\n";
	char *s;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	ucv_object_add(uc_vm_scope_get(&vm), "stop", ucv_cfunction_new("stop", uc_stop));

	source = uc_source_new_buffer("loop", strndup(code, strlen(code)), strlen(code));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	status = uc_vm_execute(&vm, program, &retval);
	printf("long loop: %s, break pending: %s\n",
	       status == STATUS_BREAK ? "STATUS_BREAK" : "other",
	       uc_vm_break_requested(&vm) ? "true" : "false");

	status = uc_vm_resume(&vm);
	s = ucv_to_string(&vm, uc_vm_stack_peek(&vm, 0));
	printf("resume: %s, value on stack: %s\n", status == STATUS_OK ? "STATUS_OK" : "other", s);

	free(s);
	uc_vm_stack_pop(&vm);
	ucv_put(retval);
	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
long loop: STATUS_BREAK, break pending: false
resume: STATUS_OK, value on stack: 500000
```

Read the second line carefully: the run stopped after five iterations and, after resume, reached all five hundred
thousand, because resume continues rather than aborts. The value `return steps` produced is on the stack
after the resume — `uc_vm_execute` had already returned and did not take it — so the host pops it itself.

## Signals

The VM carries a signal layer that keeps signal handling inside the cooperative model: the operating
system never runs script code. A script registers a handler with the `signal()` builtin (chapter 20),
which stores it in a per-VM array indexed by signal number. Signal numbers reach that array from two
places: the dispositions `uc_vm_init` installs when `config->setup_signal_handlers` is set, and
`uc_vm_signal_raise()`, which a host calls from wherever it learns about the signal — its own handler, a
`sigaction`, a control socket, a signal fd it watches:

```c
void          uc_vm_signal_raise(uc_vm_t *vm, int signo);
uc_exception_type_t uc_vm_signal_dispatch(uc_vm_t *vm);
int           uc_vm_signal_notifyfd(uc_vm_t *vm);
void          uc_vm_signal_handlers_ensure(uc_vm_t *vm);
```

`uc_vm_signal_raise` records the signal and writes it to a self-pipe; `uc_vm_signal_dispatch` drains the
pipe and runs the handler of each recorded signal, returning the first exception the handler raised. The
interpreter calls dispatch itself after each instruction, so a running program picks signals up by itself.
A host that is not executing script code at the time — a daemon waiting in `select()` — calls it from its
own loop, and `uc_vm_signal_notifyfd` is the descriptor to wait on:

```c
FD_SET(uc_vm_signal_notifyfd(&vm), &readfds);

/* ... after select() returns ... */

uc_vm_signal_dispatch(&vm);
```

The pipe exists only if the VM was set up for it, so a host that did not set `setup_signal_handlers` says so
explicitly before relying on any of the above, which is what `uc_vm_signal_handlers_ensure()` is for:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_source_t *source;
	uc_program_t *program;
	const char *code = "count = 0;\n"
	                   "signal('USR1', function (sig) { count = count + sig; });\n";
	char *s;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	uc_vm_signal_handlers_ensure(&vm);

	printf("notify fd is valid: %s\n", uc_vm_signal_notifyfd(&vm) >= 0 ? "true" : "false");

	source = uc_source_new_buffer("sig", strndup(code, strlen(code)), strlen(code));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);
	uc_vm_execute(&vm, program, NULL);

	uc_vm_signal_raise(&vm, SIGUSR1);

	printf("dispatch: %d, ", (int)uc_vm_signal_dispatch(&vm));

	s = ucv_to_string(&vm, ucv_property_get(uc_vm_scope_get(&vm), "count"));
	printf("handler saw signal %s\n", s);

	free(s);
	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
notify fd is valid: true
dispatch: 0, handler saw signal 10
```

Without the `uc_vm_signal_handlers_ensure()` call, `uc_vm_signal_dispatch` finds no pipe and returns
immediately, and the raise writes to descriptor `-1`: the script's handler simply never runs, silently. The
function is safe to call more than once.

## Collecting, tracing, output

```c
bool       uc_vm_gc_start(uc_vm_t *vm, uint16_t interval);
bool       uc_vm_gc_stop(uc_vm_t *vm);
uint32_t   uc_vm_trace_get(uc_vm_t *vm);
void       uc_vm_trace_set(uc_vm_t *vm, uint32_t level);
```

The cycle collector is off by default (chapter 18). `uc_vm_gc_start` turns it on with a given interval, the
number of allocations after which a pass runs, `UC_GC_DEFAULT_INTERVAL` being 1000. Both functions report
whether **the state changed**, not whether they succeeded, so calling `uc_vm_gc_start` twice with the same
interval returns true and then false:

```c
printf("%s %s %s\n", uc_vm_gc_start(&vm, 50) ? "on" : "same",
                     uc_vm_gc_start(&vm, 50) ? "on" : "same",
                     uc_vm_gc_stop(&vm) ? "off" : "was off");
/* on same off */
```

Collection is also driven by `vm->alloc_refs`, the running count of containers created against this VM, and
`ucv_gc()` (chapter 41) runs one pass directly. A host that creates many short-lived containers and has not
started the collector is holding cycles until it does.

`uc_vm_trace_set` at level 1 prints each stack operation, each frame and each source context to `stderr`
while code runs — the same facility as the interpreter's `-t` flag, and the quickest way to see what a call
protocol of yours is actually pushing.

Script output goes to `vm->output`, which `uc_vm_init` sets to `stdout`. `print`, `printf` and the
interpreter's own output path all write there, so pointing it elsewhere captures a script without a pipe:

```c
FILE *capture = tmpfile();

vm.output = capture;
uc_vm_invoke(&vm, "report", 0);
fflush(NULL);
rewind(capture);
/* read the script's output back from `capture` */

vm.output = stdout;
```

The stream stays the host's property: do not close it while the VM still points at it, and restore it
before releasing the VM. A host that captures output this way still sees exceptions on `stderr`, since the
exception handler writes there rather than to `output`.

## Errors

```c
uc_exception_handler_t *uc_vm_exception_handler_get(uc_vm_t *vm);
void  uc_vm_exception_handler_set(uc_vm_t *vm, uc_exception_handler_t *handler);
void  uc_vm_raise_exception(uc_vm_t *vm, uc_exception_type_t type, const char *fmt, ...);
uc_value_t *uc_vm_exception_object(uc_vm_t *vm);
```

The handler is called when an exception reaches the top of a run, before `uc_vm_execute` returns with its
status, with the VM's `uc_exception_t` attached. The default prints the message, the offending source line
and a stack trace; a host replaces it to route reports into a log instead, or to stay silent while it
inspects the failure itself:

```c
static void
log_exception(uc_vm_t *vm, uc_exception_t *ex)
{
	fprintf(stderr, "script failed: %s\n", ex->message ? ex->message : "?");
}

uc_vm_exception_handler_set(&vm, log_exception);
```

`uc_vm_raise_exception` is how a native function fails: it sets the exception state with a formatted
message, and the interpreter unwinds from it as from any other failure. Chapter 44 covers the native side
and chapter 46 the exception objects, whose fields (`type`, `message`, `stacktrace`) `uc_vm_exception_object`
assembles into an ordinary ucode value. Note that this getter assumes there is something to report: calling
it when no exception is pending walks into `strlen(NULL)` and faults, so ask the status first.

The debugger's system breakpoint, `UC_BREAKPOINT_UNCAUGHT_EXCEPTION`, can be installed as a breakpoint whose
`ip` is that sentinel; its callback then runs with the call frames still intact just before an exception that
nothing will catch starts unwinding. That is chapter 60's subject.

## A host's checklist for reuse

For the pattern the shipped `state-reuse` example shows — one VM, many programs — these are the properties
worth knowing:

- the operand stack and the frame stack come back empty after a run, including after one that failed;
- the global scope and the registry keep everything they held, by design; a scope swap clears the first and
  leaves the second;
- an uncaught exception leaves its record behind and blocks the next run until the type is cleared;
- sources keep their `FILE *` open while the program that read them is alive, so the descriptor footprint is
  the number of live sources plus whatever the script itself holds open — steady per run, growing with
  retained programs and modules;
- the exit code in `vm->arg` is the last one the interpreter stored, and `alloc_refs` only grows until the
  collector runs a pass.
