# Exceptions and signals in an embedder

A host needs three things from the failure machinery: to be told that a run failed and in what way, to be
able to find out what went wrong, and to be able to stop a run that has gone wrong. Those are three separate
mechanisms in ucode, and mixing them up is the usual source of confusion, so this chapter keeps them apart:
the *status* a run comes back with, the *exception record* the VM holds, and the *break request*, plus the
signal plumbing a program uses to react to the system around it.

```c
uc_vm_status_t uc_vm_execute(uc_vm_t *vm, uc_program_t *program, uc_value_t **retval);
uc_vm_status_t uc_vm_resume(uc_vm_t *vm);

uc_exception_type_t uc_vm_call(uc_vm_t *vm, bool mcall, size_t nargs);
uc_value_t *uc_vm_exception_object(uc_vm_t *vm);
uc_exception_handler_t *uc_vm_exception_handler_get(uc_vm_t *vm);
void uc_vm_exception_handler_set(uc_vm_t *vm, uc_exception_handler_t *handler);
void uc_vm_raise_exception(uc_vm_t *vm, uc_exception_type_t type, const char *fmt, ...);

void uc_vm_break_request(uc_vm_t *vm);
bool uc_vm_break_requested(uc_vm_t *vm);
int  uc_vm_break_notifyfd(uc_vm_t *vm);

uc_exception_type_t uc_vm_signal_dispatch(uc_vm_t *vm);
void uc_vm_signal_raise(uc_vm_t *vm, int signo);
int  uc_vm_signal_notifyfd(uc_vm_t *vm);
void uc_vm_signal_handlers_ensure(uc_vm_t *vm);

extern const char *exception_type_strings[];
extern const char *uc_system_signal_names[];
```

## The status a run comes back with

`uc_vm_execute` hands back one of five codes, and it also writes the run's value through `retval` — but not
in every case, which is the half of the contract that is usually missed.

| Status | Value in | What `*retval` receives |
|--------|----------|-------------------------|
| `STATUS_OK` | the run finished | the value the program returned |
| `STATUS_EXIT` | `exit` was reached | the exit code, as an integer |
| `STATUS_BREAK` | a break request stopped it | nothing at all: the null value |
| `ERROR_COMPILE` | a syntax error is pending | nothing |
| `ERROR_RUNTIME` | any other exception is pending | nothing |

The exception type decides the status rather than the other way round: `EXCEPTION_NONE` is `STATUS_OK`,
`EXCEPTION_EXIT` is `STATUS_EXIT`, `EXCEPTION_SYNTAX` is `ERROR_COMPILE`, and every other type is
`ERROR_RUNTIME`. The two error statuses therefore differ only in which kind of failure was recorded.

A program that ends without returning anything leaves the null value, so `STATUS_OK` with a null in
`*retval` covers both "returned null" and "fell off the end"; the two are not distinguishable, which is worth
knowing before a host builds a protocol on the return value (chapter 40's published-by-assignment pattern
sidesteps it).

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
boom(uc_vm_t *vm, size_t nargs)
{
	(void) nargs;

	uc_vm_raise_exception(vm, EXCEPTION_USER, "the radio is not calibrated");

	return NULL;
}

static void
describe(uc_vm_t *vm, const char *label, uc_vm_status_t status, uc_value_t *rv)
{
	printf("%-14s status=%d return=%s", label, (int)status,
	       rv ? ucv_to_string(vm, rv) : "the null value");

	/* the getter has to be asked only when something is pending: with nothing
	   raised it builds its object from a null message and faults */
	if (vm->exception.type != EXCEPTION_NONE) {
		uc_value_t *exo = uc_vm_exception_object(vm);

		printf(", %zu keys: type=%s message=%s stacktrace=%s",
		       ucv_object_length(exo),
		       ucv_to_string(vm, ucv_object_get(exo, "type", NULL)),
		       ucv_to_string(vm, ucv_object_get(exo, "message", NULL)),
		       ucv_typename(ucv_object_get(exo, "stacktrace", NULL)));

		ucv_put(exo);
	}

	printf("\n");

	ucv_put(rv);
}

static void
run(const char *label, const char *code, bool withnative)
{
	uc_vm_t vm = { 0 };
	uc_program_t *program;
	uc_source_t *src;
	uc_value_t *rv = NULL;
	uc_vm_status_t status;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	if (withnative)
		uc_function_register(uc_vm_scope_get(&vm), "boom", boom);

	src = uc_source_new_buffer("probe.uc", strdup(code), strlen(code));
	program = uc_compile(&config, src, NULL);
	uc_source_put(src);

	if (program == NULL) {
		printf("%s: compile failed\n", label);
		uc_vm_free(&vm);

		return;
	}

	status = uc_vm_execute(&vm, program, &rv);
	describe(&vm, label, status, rv);

	uc_program_put(program);
	uc_vm_free(&vm);
}

int main(void)
{
	setvbuf(stdout, NULL, _IOLBF, 0);

	run("type error", "let x = 1;\nx();\n", false);
	run("undeclared", "return missing;\n", false);
	run("user raise", "boom();\n", true);
	run("explicit exit", "let a = 1;\nexit(3);\n", false);
	run("clean run", "return 7;\n", false);

	return 0;
}
```
```text
Type error: `x` is not a function, got 1 instead
In probe.uc, line 2, byte 3:

 `x();`
  ~~^~


type error     status=4 return=the null value, 3 keys: type=Type error message=`x` is not a function, got 1 instead stacktrace=array
undeclared     status=0 return=the null value
the radio is not calibrated
In probe.uc, line 1, byte 6:

 `boom();`
  ~~~~~^~


user raise     status=4 return=the null value, 3 keys: type=Error message=the radio is not calibrated stacktrace=array
explicit exit  status=1 return=, 3 keys: type= message= stacktrace=array
clean run      status=0 return=7
```

The blank fields in the exit row are the pending-record rule: `ucv_to_string()` refuses to format
any value while an exception record is pending. The exit code is still the integer in `*retval`, and
the record's type is `EXCEPTION_EXIT` with the message `Terminated`, readable directly from
`vm->exception`.

Note that reading the record is worth doing before reading `*retval`, and that a run whose program
*reads* an undeclared name does not fail at all: `return missing;` is `STATUS_OK` with the null value,
because reading a global that is not there is defined to give null. A host that wants such a name to be an
error compiles with `strict_declarations` (chapter 43), which turns the assignment case into a run-time
`Reference error`.

## The exception record

The record is three fields of the VM, set when something is raised and left in place after the run returns:

```c
struct {
	uc_exception_type_t type;
	const char *message;
	uc_value_t *stacktrace;
} exception;
```

`type` is the enumeration, `message` is a plain C string owned by the VM, and `stacktrace` is a script value
— an array — that describes the frames. `exception_type_strings[type]` gives the same wording the reports
use, and `uc_system_signal_names` is the matching table for signal numbers.

There is no function that clears this record: `uc_vm_clear_exception()` exists but is static inside
`vm.c`, and it is what both entry points, `uc_vm_execute()` and `uc_vm_call()`, run on entry (see
*What a run leaves behind*), so a host that wants the record of a failed run reads it before the next
run starts. A host that wants to mark a read record as consumed without running anything writes the
type field itself:

```c
vm.exception.type = EXCEPTION_NONE;
```

The assignment does not release the `message` or the `stacktrace`; the next entry point's clear does,
as does the next raise or `uc_vm_free`.

### The object for a script

`uc_vm_exception_object` assembles the same three fields into an object with the keys `type`, `message` and
`stacktrace`, which is the shape the script's own `catch` hands over, so a host can hand a failure to a
script function without formatting anything:

```c
uc_value_t *reporter = uc_vm_invoke(&vm, "onerror", 1, uc_vm_exception_object(&vm));
```

The object carries a prototype that supplies a `tostring`, so printing it gives the same multi-line report
the default handler prints. That prototype is created on first use and then kept in the VM's registry under
the name `vm.exception.proto`, which is one of the few places the registry's contents are visible from the
outside (chapter 42).

There are two things to know about it. It returns a value the caller owns, so release it. It also cannot
tell you whether anything is wrong: when `type` is `EXCEPTION_NONE`, it still builds the object, feeds
the absent message to a string constructor, and faults in `strlen`. Ask the record first:

```c
if (vm.exception.type != EXCEPTION_NONE) {
	uc_value_t *exo = uc_vm_exception_object(&vm);
	/* ... use it ... */
	ucv_put(exo);
}
```

## The exception handler

The handler is what prints the report. It is a function of the shape
`void (*)(uc_vm_t *vm, uc_exception_t *exc)` stored in the VM, and a VM comes with one already installed
— `uc_vm_output_exception`, the function that writes the `Type error: …` block with the quoted source line
to standard error. A host replaces it, keeps the one it displaced, and puts it back:

```c
static uc_exception_handler_t *previous;

previous = uc_vm_exception_handler_get(&vm);
uc_vm_exception_handler_set(&vm, myhandler);
```

The VM calls it at the point a run reports a failure, which is inside `uc_vm_execute`, `uc_vm_resume` and
`uc_vm_invoke` on the error path — not inside `uc_vm_call`, so a host driving the stack protocol of
chapter 42 reports failures itself — and never for `STATUS_OK`, `STATUS_EXIT` or `STATUS_BREAK`. The
handler receives the record by pointer, so `exc->message` is the VM's string: use it before returning, do
not keep it.

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };
static uc_exception_handler_t *saved;

static void
quiet(uc_vm_t *vm, uc_exception_t *exc)
{
	(void) vm;

	printf("  [reported: type=%d message=%s]\n", (int)exc->type,
	       exc->message ? exc->message : "(none)");
}

static uc_program_t *
compile(uc_vm_t *vm, const char *code)
{
	uc_source_t *src = uc_source_new_buffer("host.uc", strdup(code), strlen(code));
	uc_program_t *program = uc_compile(&config, src, NULL);

	uc_source_put(src);

	return program;
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_program_t *healthy, *failing, *again;
	uc_value_t *rv = NULL;
	uc_vm_status_t st;

	setvbuf(stdout, NULL, _IOLBF, 0);

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	saved = uc_vm_exception_handler_get(&vm);
	uc_vm_exception_handler_set(&vm, quiet);
	printf("the default handler is kept aside: %s\n", saved ? "yes" : "no");

	healthy = compile(&vm, "let a = 1;\nlet b = a + 1;\nreturn b;\n");
	failing = compile(&vm, "let x = 1;\nx();\n");
	again = compile(&vm, "let a = 2;\nlet b = a + 1;\nreturn b;\n");

	printf("a healthy program\n");
	st = uc_vm_execute(&vm, healthy, &rv);
	printf("  status=%d value=%s\n", (int)st, rv ? ucv_to_string(&vm, rv) : "null");
	ucv_put(rv); rv = NULL;

	printf("a failing one\n");
	st = uc_vm_execute(&vm, failing, &rv);
	printf("  status=%d residue type=%d message=%s\n", (int)st,
	       (int)vm.exception.type, vm.exception.message ? vm.exception.message : "-");
	ucv_put(rv); rv = NULL;

	printf("then a healthy one again\n");
	st = uc_vm_execute(&vm, again, &rv);
	printf("  status=%d value=%s residue=%d\n", (int)st,
	       rv ? ucv_to_string(&vm, rv) : "null", (int)vm.exception.type);
	ucv_put(rv); rv = NULL;

	printf("clearing the record only\n");
	vm.exception.type = EXCEPTION_NONE;
	st = uc_vm_execute(&vm, again, &rv);
	printf("  status=%d value=%s\n", (int)st, rv ? ucv_to_string(&vm, rv) : "null");
	ucv_put(rv); rv = NULL;

	printf("and the default handler still reports properly\n");
	uc_vm_exception_handler_set(&vm, saved);
	st = uc_vm_execute(&vm, failing, &rv);
	printf("  status=%d\n", (int)st);
	ucv_put(rv);

	uc_program_put(healthy);
	uc_program_put(failing);
	uc_program_put(again);
	uc_vm_free(&vm);

	return 0;
}
```
```text
the default handler is kept aside: yes
a healthy program
  status=0 value=2
a failing one
  [reported: type=3 message=`x` is not a function, got 1 instead]
  status=4 residue type=3 message=`x` is not a function, got 1 instead
then a healthy one again
  status=0 value=3 residue=0
clearing the record only
  status=0 value=3
and the default handler still reports properly
Type error: `x` is not a function, got 1 instead
In host.uc, line 2, byte 3:

 `x();`
  ~~^~


  status=4
```

A handler that suppresses the report does not suppress the status: the run still comes back
`ERROR_RUNTIME`, which is what makes the pair `quiet` + status a way to collect failures without printing
them. And the middle of that transcript is the reason this section and the next belong together.

## What a run leaves behind

A run resets its own working state as it returns, with one exception, and it does not touch the record:

| After a run with | Operand stack | Call frames | Exception record | Break flag |
|------------------|---------------|-------------|------------------|------------|
| `STATUS_OK` | empty | empty | clear | unchanged |
| `STATUS_EXIT` | empty | empty | `EXCEPTION_EXIT`, message and trace retained | unchanged |
| `ERROR_RUNTIME` | empty | empty | retained: type, message and trace | unchanged |
| `STATUS_BREAK` | **left as the break found it** | **one frame retained** | untouched | cleared by the check |

That table has two operational consequences, both of which the examples above demonstrate.

The record is retained for a host to inspect, but it is not *sticky* across runs: both entry points into
the interpreter, `uc_vm_execute` and `uc_vm_call`, clear it on entry. A run that fails therefore leaves its
record in place for the host to read, and the next program that runs on that VM starts clean. The handler
example above shows the pair: the failing run comes back `status=4` with the record set, and the healthy run
that follows — with nothing done to the VM in between — comes back `status=0` with the record clear. A host
that wants the record reads it before the next entry point clears it; no separate call is needed to keep the
VM reusable.

The break residue is subtler and worth a look, because nothing reports it. A run stopped by a break leaves
the operand stack and the frame it was working in, on the theory that a resume will continue that run. A
resume does finish the run, and the finished run's value is left on the operand stack — `uc_vm_resume`
answers with a status only. If nobody pops it, the next program's returned value is that leftover:

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <poll.h>
#include <unistd.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
stopnow(uc_vm_t *vm, size_t nargs)
{
	(void) nargs;

	uc_vm_break_request(vm);

	return NULL;
}

static uc_program_t *
compile(uc_vm_t *vm, const char *code)
{
	uc_source_t *src = uc_source_new_buffer("resid.uc", strdup(code), strlen(code));
	uc_program_t *program = uc_compile(&config, src, NULL);

	uc_source_put(src);

	return program;
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_program_t *stopping, *healthy;
	uc_value_t *rv = NULL;
	struct pollfd pfd;
	uc_vm_status_t st;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	uc_function_register(uc_vm_scope_get(&vm), "stopnow", stopnow);

	healthy = compile(&vm, "let a = 1;\nlet b = a + 1;\nreturn b;\n");
	stopping = compile(&vm, "let a = 1;\nstopnow();\nlet b = a + 1;\nreturn b;\n");

	printf("a run broken in the middle\n");
	st = uc_vm_execute(&vm, stopping, &rv);
	printf("  status=%d value=%s stack depth=%zu frames=%zu\n", (int)st,
	       rv ? ucv_to_string(&vm, rv) : "null", vm.stack.count, vm.callframes.count);
	ucv_put(rv); rv = NULL;

	printf("resuming it to the end\n");
	st = uc_vm_resume(&vm);
	printf("  status=%d depth now=%zu\n", (int)st, vm.stack.count);

	printf("what a following program returns\n");
	st = uc_vm_execute(&vm, healthy, &rv);
	printf("  status=%d value=%s depth now=%zu\n", (int)st,
	       rv ? ucv_to_string(&vm, rv) : "null", vm.stack.count);
	ucv_put(rv); rv = NULL;

	printf("draining the notification descriptor\n");
	pfd.fd = uc_vm_break_notifyfd(&vm);
	pfd.events = POLLIN;
	pfd.revents = 0;
	printf("  before: %d readable\n", poll(&pfd, 1, 0) == 1 && (pfd.revents & POLLIN) != 0);
	{
		char c;

		while (read(pfd.fd, &c, 1) == 1) {}
	}
	pfd.revents = 0;
	printf("  after: %d readable\n", poll(&pfd, 1, 0) == 1 && (pfd.revents & POLLIN) != 0);

	ucv_put(rv);
	uc_program_put(stopping);
	uc_program_put(healthy);
	uc_vm_free(&vm);

	return 0;
}
```
```text
a run broken in the middle
  status=2 value=null stack depth=3 frames=1
resuming it to the end
  status=0 depth now=1
what a following program returns
  status=0 value=1 depth now=0
draining the notification descriptor
  before: 1 readable
  after: 0 readable
```

The healthy program returns `1`, which is a leftover rather than its own answer of `2`. A host that
breaks runs therefore has to finish the job by hand: after a resume, pop the value the run ended with, and
after a break that will not be resumed, drain the stack and the frames back to empty. `vm.stack.count` is
the depth, and popping to zero is the whole of it:

```c
while (vm.stack.count > 0)
	ucv_put(uc_vm_stack_pop(&vm));
```

## Interrupting a run

A VM carries a request flag and a pipe whose readable end a host can watch:

```c
void uc_vm_break_request(uc_vm_t *vm);
bool uc_vm_break_requested(uc_vm_t *vm);
int  uc_vm_break_notifyfd(uc_vm_t *vm);
```

The flag is tested in the instruction loop, after the signal check described below, so the granularity is
one instruction and a run that is inside a long native is not stopped until that native returns. The test
clears the flag as it trips, so a request is spent by the first run that reaches the check — including a
request made while nothing at all was running, which stops the next program at its first check. A
requested run answers `STATUS_BREAK` and leaves `*retval` set to `NULL`.

The pipe is created by `uc_vm_init` and closed by `uc_vm_free`, so `uc_vm_break_notifyfd` is usable at any
point, and `uc_vm_break_request` writes a byte into it as well as setting the flag. That byte is what
wakes a blocked event loop, and the VM never reads it back, so a host that watches the descriptor drains it
itself.

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static size_t ticks = 0;
static bool armed = true;

/* a native the loop calls, which asks the VM to stop after a few turns */
static uc_value_t *
tick(uc_vm_t *vm, size_t nargs)
{
	(void) nargs;

	ticks++;

	if (armed && ticks == 3) {
		armed = false;

		uc_vm_break_request(vm);
	}

	return ucv_int64_new((int64_t)ticks);
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_program_t *program;
	uc_source_t *src;
	uc_value_t *rv = NULL;
	uc_vm_status_t st;
	const char *code =
		"let n = 0;\n"
		"while (n < 6) {\n"
		"    n = tick();\n"
		"}\n"
		"return n;\n";

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	uc_function_register(uc_vm_scope_get(&vm), "tick", tick);

	printf("break requested before the run: %d\n", (int)uc_vm_break_requested(&vm));
	printf("the descriptor an event loop watches: %s\n",
	       uc_vm_break_notifyfd(&vm) >= 0 ? "a readable fd" : "not available");

	src = uc_source_new_buffer("break.uc", strdup(code), strlen(code));
	program = uc_compile(&config, src, NULL);
	uc_source_put(src);

	st = uc_vm_execute(&vm, program, &rv);
	printf("run status=%d return=%s requested now=%d\n", (int)st,
	       rv ? ucv_to_string(&vm, rv) : "null", (int)uc_vm_break_requested(&vm));
	ucv_put(rv); rv = NULL;

	/* a request that has been served needs no value pushed: the loop carries on
	   from the instruction it stopped in front of */
	st = uc_vm_resume(&vm);
	printf("resume status=%d top of stack=%s\n", (int)st,
	       vm.stack.count ? ucv_to_string(&vm, uc_vm_stack_peek(&vm, 0)) : "empty");

	/* the counter belongs to the run, so the next run behaves the same */
	ticks = 0;
	armed = true;
	st = uc_vm_execute(&vm, program, &rv);
	printf("a fresh run stops again: status=%d\n", (int)st);
	ucv_put(rv); rv = NULL;
	st = uc_vm_resume(&vm);
	printf("and finishes when it is left alone: status=%d value=%s\n", (int)st,
	       vm.stack.count ? ucv_to_string(&vm, uc_vm_stack_peek(&vm, 0)) : "empty");

	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
break requested before the run: 0
the descriptor an event loop watches: a readable fd
run status=2 return=null requested now=0
resume status=0 top of stack=6
a fresh run stops again: status=2
and finishes when it is left alone: status=0 value=6
```

The value a resumed run ends with is on the operand stack rather than in a return slot, which is how a
debugger hands a value back into a broken run and how a host reads one: `uc_vm_stack_peek(&vm, 0)`. A
break is not a failure, so it leaves no exception behind, which is why the two runs above are repeatable
once the counter is reset.

For a watchdog the recipe is: watch `uc_vm_break_notifyfd` alongside whatever else the loop polls, and
`uc_vm_break_request` from wherever the timeout is noticed; a request from another thread is a store to a
flag plus one write to a pipe. Nothing else in the VM is safe to touch from a second thread while a run is in
progress (chapter 42).

## Signals

A script installs a signal handler with the `signal` built-in (chapter 20): `signal("USR1")` reports what is
in place, `signal("USR1", "ignore")` and `signal("USR1", "default")` set the system disposition, and
`signal("USR1", f)` registers `f` and directs the process signal disposition to the VM. Signal names work
with or without the `SIG` prefix and in either case, and `uc_system_signal_names` is the same table from C.

What the last form does is *not* to run `f` in the signal context. The disposition the VM installs calls
`uc_vm_signal_raise`, which sets a bit for the number and writes one byte to a self-pipe. The handler is
invoked later, by `uc_vm_signal_dispatch`, from the instruction loop — which is the mechanism the loop uses
between instructions, so a handler runs where a script could have been interrupted anyway and with the VM
in a consistent state. The dispatch is also what the native code that a script called returns through: a
signal that arrives while the VM is inside a long native call waits until that native returns.

The pieces a host uses:

```c
void uc_vm_signal_raise(uc_vm_t *vm, int signo);      /* the same path a real signal takes */
uc_exception_type_t uc_vm_signal_dispatch(uc_vm_t *vm);
int  uc_vm_signal_notifyfd(uc_vm_t *vm);              /* the read end of the self-pipe */
void uc_vm_signal_handlers_ensure(uc_vm_t *vm);
```

The self-pipe, the handler table and the disposition template are not built by `uc_vm_init`. The config flag
`setup_signal_handlers` asks for them; `uc_vm_signal_handlers_ensure` asks for them directly and is a no-op
once they exist. Until they do, `uc_vm_signal_notifyfd` answers `-1`, and this is the thing to check,
because a script calling `signal("USR1", f)` before any of that has happened installs an unwritten
disposition — which is to say, disposes of the process on the next such signal. `uc_vm_signal_raise` accepts
numbers below `UC_SYSTEM_SIGNAL_COUNT` and ignores anything outside that.

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
record(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *n = uc_fn_arg(0);

	printf("  [script handler ran, argument=%s]\n", n ? ucv_to_string(vm, n) : "none");

	return ucv_boolean_new(true);
}

static uc_value_t *
boom(uc_vm_t *vm, size_t nargs)
{
	(void) nargs;

	uc_vm_raise_exception(vm, EXCEPTION_USER, "the handler did not like this");

	return NULL;
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_program_t *program;
	uc_source_t *src;
	uc_value_t *handler;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	printf("the pipe is not set up by default: notifyfd=%d\n", uc_vm_signal_notifyfd(&vm));
	uc_vm_signal_handlers_ensure(&vm);
	printf("after asking for it: %s\n",
	       uc_vm_signal_notifyfd(&vm) >= 0 ? "there is a descriptor to watch" : "still none");

	uc_function_register(uc_vm_scope_get(&vm), "record", record);
	uc_function_register(uc_vm_scope_get(&vm), "boom", boom);

	handler = ucv_cfunction_new("record", record);
	ucv_object_add(uc_vm_scope_get(&vm), "h", handler);

	{
		const char *code = "signal('USR1', h);\nprint('installed\\n');\n";

		src = uc_source_new_buffer("sig.uc", strdup(code), strlen(code));
		program = uc_compile(&config, src, NULL);
		uc_source_put(src);
		uc_vm_execute(&vm, program, NULL);
		uc_program_put(program);
	}

	printf("nothing raised yet: dispatch=%d\n", (int)uc_vm_signal_dispatch(&vm));

	printf("raising USR1 from the host\n");
	uc_vm_signal_raise(&vm, SIGUSR1);
	printf("  raise alone runs nothing\n");

	{
		int d = (int)uc_vm_signal_dispatch(&vm);

		printf("  dispatch delivered it, returning %d\n", d);
	}

	printf("raising again, then running a program that reaches the check\n");
	uc_vm_signal_raise(&vm, SIGUSR1);

	{
		const char *code = "let i = 0;\nwhile (i < 3) { i = i + 1; }\nprint('looped\\n');\n";

		src = uc_source_new_buffer("run.uc", strdup(code), strlen(code));
		program = uc_compile(&config, src, NULL);
		uc_source_put(src);
		uc_vm_execute(&vm, program, NULL);
		uc_program_put(program);
	}

	printf("a handler that fails: dispatch reports it\n");
	{
		const char *code = "signal('USR2', function(n) { boom(); });\n";

		src = uc_source_new_buffer("fail.uc", strdup(code), strlen(code));
		program = uc_compile(&config, src, NULL);
		uc_source_put(src);
		uc_vm_execute(&vm, program, NULL);
		uc_program_put(program);
	}

	uc_vm_signal_raise(&vm, SIGUSR2);
	printf("  dispatch=%d\n", (int)uc_vm_signal_dispatch(&vm));

	uc_vm_free(&vm);

	return 0;
}
```
```text
the pipe is not set up by default: notifyfd=-1
after asking for it: there is a descriptor to watch
installed
nothing raised yet: dispatch=0
raising USR1 from the host
  raise alone runs nothing
  [script handler ran, argument=10]
  dispatch delivered it, returning 0
raising again, then running a program that reaches the check
  [script handler ran, argument=10]
looped
a handler that fails: dispatch reports it
  dispatch=5
```

Read that against the three claims it rests on. `uc_vm_signal_raise` records and returns; it runs nothing.
`uc_vm_signal_dispatch` is what runs the handlers, and it hands each one the signal number as its single
argument. And a run does the same dispatching on its own between instructions, which is why the handler
ran with no host code asking for it in the middle case. A handler that fails is reported by dispatch as the
exception type it raised; through the run path, that becomes a normal failure of the interrupted
program, so a signal handler is script code subject to the same rules as any other and should be short.

The dispatch loop drains the self-pipe and walks a bitmap of pending numbers, so a signal that arrives
between the drain and the walk is not lost, and repeated signals of one number collapse to one call — which
is the right behaviour for a handler that means "state has changed, look again" and the wrong one for a
handler that means "count this".

Two limits belong with the mechanism. The thread context remembers a single VM as its signal handler, so
`uc_vm_signal_handlers_ensure` on a second VM in the same thread does nothing and that VM's
`uc_vm_signal_notifyfd` stays `-1`: one VM per thread owns the system dispositions, and a second VM that
installs a script handler installs the unwritten disposition of its own record. And a script handler runs
inside the VM, so it must not block, must not wait on the host, and must not be expected to run while the VM
is idle — for that, watch the descriptor and let the loop decide.

## Breakpoints, and the one that is worth a host's attention

```c
typedef struct uc_breakpoint {
	uint8_t *ip;
	void (*cb)(uc_vm_t *, struct uc_breakpoint *);
} uc_breakpoint_t;
```

A breakpoint is an instruction pointer and a callback, kept in `vm->breakpoints`. Addressed breakpoints are
the debugger's material — the addresses are positions in a function's chunk, and the debugger interface is
described in chapter 60 — but one entry is defined for hosts, by way of a sentinel value in the `ip` field:

```c
extern uint8_t *const UC_BREAKPOINT_UNCAUGHT_EXCEPTION;
```

A breakpoint carrying that pointer is invoked at the one moment it can be useful: when an exception has been
raised and nothing between the current frame and the run's own boundary would catch it, *before* the frames
are unwound. The callback therefore sees the frames, the operand stack and the record as the failure left
them, which is the state no log line reproduces.

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static size_t visits = 0;

/* runs while the frame that failed is still in place */
static void
atfailure(uc_vm_t *vm, uc_breakpoint_t *bp)
{
	(void) bp;

	visits++;

	/* the point of the hook is that none of this has been unwound yet */
	printf("  [%zu frames, %zu values on the stack, pending: %s]\n",
	       vm->callframes.count, vm->stack.count,
	       vm->exception.message ? vm->exception.message : "(no message)");
}

int main(void)
{
	/* the hook writes to standard output, which is block buffered when piped:
	   line-buffer it so a merged transcript keeps the two channels in order */
	setvbuf(stdout, NULL, _IOLBF, 0);

	uc_vm_t vm = { 0 };
	uc_breakpoint_t *bp;
	uc_program_t *program;
	uc_source_t *src;
	uc_value_t *rv = NULL;
	uc_vm_status_t st;
	const char *code =
		"function deep(n) {\n"
		"    if (n == 0) {\n"
		"        let x = 1;\n"
		"        x();\n"
		"    }\n"
		"    else {\n"
		"        return deep(n - 1);\n"
		"    }\n"
		"}\n"
		"deep(2);\n";

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	/* the VM releases the entries it holds, so this one is its to free */
	bp = malloc(sizeof(*bp));
	bp->ip = UC_BREAKPOINT_UNCAUGHT_EXCEPTION;
	bp->cb = atfailure;
	uc_vector_push(&vm.breakpoints, bp);

	src = uc_source_new_buffer("hook.uc", strdup(code), strlen(code));
	program = uc_compile(&config, src, NULL);
	uc_source_put(src);

	st = uc_vm_execute(&vm, program, &rv);
	printf("status=%d visits=%zu\n", (int)st, visits);
	ucv_put(rv);

	printf("a second failure reaches it again\n");
	st = uc_vm_execute(&vm, program, &rv);
	printf("status=%d visits=%zu\n", (int)st, visits);
	ucv_put(rv);

	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
  [1 frames, 4 values on the stack, pending: `x` is not a function, got 1 instead]
Type error: `x` is not a function, got 1 instead
In hook.uc, line 4, byte 11:
  (3 tail call frames omitted)

 `        x();`
          ~~^~


status=4 visits=1
a second failure reaches it again
  [1 frames, 4 values on the stack, pending: `x` is not a function, got 1 instead]
Type error: `x` is not a function, got 1 instead
In hook.uc, line 4, byte 11:
  (3 tail call frames omitted)

 `        x();`
          ~~^~


status=4 visits=2
```

The callback runs once per failure, before the handler, which is the ordering that makes it worth
installing: it collects state while the handler is left to report. Three details of ownership and effect:
push the structure with `uc_vector_push(&vm.breakpoints, ...)` and allocate it with `malloc`, because the VM
frees the entries when the VM is freed; the callback may run script code, and if that code ends the program
with `exit`, the run comes back as `STATUS_EXIT` with the frames reset; and the frames it inspects are the
public `uc_callframe_t` entries, whose `closure` field is opaque to a host outside this tree, so the useful
things to take from the moment are the counts, the record, the operand stack, and whatever the script's own
`stacktrace` in the record carries.

## What to install

| Need | Use |
|------|-----|
| Report a failure the way the interpreter does | nothing: the installed `uc_vm_output_exception` already does |
| Send failures to a log, a socket, `syslog` | `uc_vm_exception_handler_set`, keeping the displaced handler |
| The frames and the values as the failure found them | the `UC_BREAKPOINT_UNCAUGHT_EXCEPTION` hook |
| Hand the failure to a script function | `uc_vm_exception_object`, guarded on the type |
| Stop a run that has gone on too long | `uc_vm_break_request`, with `uc_vm_break_notifyfd` in the poll set |
| React to a signal with script code | `handlers_ensure` or the config flag, then `signal()` in the script |
| React to a signal with host code | `uc_vm_signal_notifyfd`, and let the loop call `uc_vm_signal_dispatch` |
| Run two programs in sequence on one VM | drain the stack after any break; the record clears itself on entry |

The two rows at the bottom are not documented in any header, and they are the two that cost the most
time to find by other means. The record half of the last row takes care of itself now that both entry
points clear it on entry; the break residue is what still needs the host's hand.
