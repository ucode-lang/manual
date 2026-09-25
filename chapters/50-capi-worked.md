# A worked embedding

Source files referenced in this chapter: `examples/execute-string.c`,
`examples/native-function.c`, `examples/exception-handler.c`, `include/ucode/lib.h`,
`include/ucode/types.h`.

Chapters 40 to 49 examined the embedding interface in detail: compiling sources, values and their
representations, VM state, the exception and break machinery, native functions, resource types, and finally
what the six shipped example hosts each exercise separately. This chapter assembles those pieces into small,
self-contained hosts. Three hosts take a mode argument to demonstrate contrasting policies, and a fourth
gives a compact resource illustration checked by the automated example runner. Each host addresses decisions
an integrator faces before writing production code:

| Question | Listing | What it demonstrates |
|---|---|---|
| How should a host respond to the different ways a single execution can end? | Program 1 | naming every status code, forwarding requested exit codes, recovering cleanly after an interruption |
| Should interpreter state survive between successive invocations? | Program 2 | persistent versus freshly built versus surgically wiped scopes around the very same script |
| Whose memory backs objects visible to scripts? | Program 3 | structures residing purely in C exposed via typed resources carrying methods, host-raised faults folded into one log line, symmetric construction/destruction counts across normal, failing and cancelled paths |

Build any listed program using the standard pattern against the local tree build directory:

```console
$ cc -std=gnu11 -Wall -I include /tmp/name-of-file.c -o name \
      -L build -lucode -Wl,-rpath,"$PWD"/build
```

Three of the listings take command-line arguments, since an argument is what selects the behaviour being
shown; each is noted with the arguments that bring it to life, and the outputs below are what those runs
print. The fourth takes none and runs as it stands.

Before reading the individual implementations, consider the recurring shape in all four samples, which matches
the order introduced in chapter 40:

```text
configure the parser
compile the source into a program
create the VM and install the standard library
install host functions, types, or an exception handler
execute the program and inspect its status and value
release the program and the VM
```

The configuration matters through compilation and VM setup. The later steps are the same whether the host keeps
one VM and runs many programs on it or creates a fresh VM for each request.

## Source text modes revisited under practical pressure

Every shipped example leaves `raw_mode` unset, so the parser treats its input as template text: statements run
only inside `{% ... %}`, while text outside the braces is emitted. For a host that only runs scripts written
in ucode, `raw_mode = true` is simpler and makes the embedded source look like an ordinary script file. The
choice matters most when the source arrives from another program, such as a JSON field containing a
user-authored snippet. A host that means raw scripts but leaves the flag unset normally does not get a parse
error; it gets the script emitted as text. The three hosts here set `.raw_mode = true` explicitly rather than
accidentally inheriting template behaviour.

## Classification vocabulary used repeatedly ahead

Each sample turns status and exception constants into words before printing them. A transcript that names the
codes is easier to compare than one carrying bare integers, so the listings use the following classification
consistently:

| Constant | Meaning | Usual host response |
|---|---|---|
| `STATUS_OK` | the run returned a value | use the returned value |
| `STATUS_EXIT` | the program called `exit()` | propagate the requested exit code |
| `STATUS_BREAK` | a break request stopped the run | drain residual stack values, then continue |
| `ERROR_COMPILE` | compilation failed | report the compiler diagnostics |
| `ERROR_RUNTIME` | the run raised an exception | inspect the exception record |

The mapping is an explicit `switch` in the first listing. There are only five statuses, so testing each one
is straightforward and avoids confusing a break with an error.

## Program 1: classifying terminations, including recoverable ones

Calling `uc_vm_execute` can return one of five statuses: `STATUS_OK`, `STATUS_EXIT`, `STATUS_BREAK`,
`ERROR_COMPILE`, and `ERROR_RUNTIME`. `STATUS_OK` carries the value the program returned; `STATUS_EXIT`
carries the argument given to `exit()`; `STATUS_BREAK` means a break request stopped the run, possibly with
values left on the operand stack; `ERROR_COMPILE` means the source never became a program; and
`ERROR_RUNTIME` means an exception stopped it. The first listing names each status explicitly and uses a
small helper to turn it into text.

The interruption is triggered by a native function rather than by a signal, so the example is deterministic
and portable. The script starts some work and then calls `stophere()`, whose C implementation calls
`uc_vm_break_request()`. The VM notices the request between instructions and returns `STATUS_BREAK`. The
partially evaluated expression leaves its values on the operand stack, so the host drains them before reusing
the VM. After draining, the listing runs a new program on the same VM to show that recovery works cleanly.
The same pattern is useful for event-loop timeouts and administrative cancellation.

The listing takes the name of the source to compile as its argument, one of `compute`, `crash`, `exit` or
`interrupt`, and defaults to `compute`; the runs below are one per name.

```c
//! skip: the argument selects which of the four sources to compile
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>

/* A run reports which of the five ways it ended by returning one status code. */
static const char *
statusname(uc_vm_status_t status)
{
	switch (status) {
	case STATUS_OK:
		return "STATUS_OK";

	case STATUS_EXIT:
		return "STATUS_EXIT";

	case STATUS_BREAK:
		return "STATUS_BREAK";

	case ERROR_COMPILE:
		return "ERROR_COMPILE";

	case ERROR_RUNTIME:
		return "ERROR_RUNTIME";
	}

	return "unknown";
}

/* Four programs exercising the four interesting outcomes of a run. */
static const char *sources[] = {
	"return length(\"hello\");",
	"let f = 1;\nf();",
	"exit(7);",
	"let work = \"a\" + \"b\";\nstophere();\nreturn work + \"!\";",
};

static const char *labels[] = { "compute", "crash", "exit", "interrupt" };

#define NSOURCES (sizeof(sources) / sizeof(sources[0]))


static uc_value_t *
stophere(uc_vm_t *vm, size_t nargs)
{
	(void)nargs;

	uc_vm_break_request(vm);

	return NULL;
}

/* Turn one source text into a program, or return NULL with the parse error in *error. */
static uc_program_t *
compile(uc_parse_config_t *config, const char *name, const char *code, char **error)
{
	uc_source_t *source = uc_source_new_buffer(name, strdup(code), strlen(code));
	uc_program_t *program;

	if (source == NULL) {
		*error = NULL;

		return NULL;
	}

	program = uc_compile(config, source, error);

	uc_source_put(source);

	return program;
}

static void
drain(uc_vm_t *vm)
{
	while (vm->stack.count > 0)
		ucv_put(uc_vm_stack_pop(vm));
}

int main(int argc, char **argv)
{
	/* Interleaves correctly with script-reported failures on standard error. */
	setvbuf(stdout, NULL, _IOLBF, 0);

	/* raw_mode: this host evaluates scripts rather than template documents. */
	uc_parse_config_t config = { .raw_mode = true };
	uc_program_t *program;
	uc_value_t *retval = NULL;
	uc_vm_status_t status;
	char *error = NULL;
	int rc = 1;
	const char *which = argc > 1 ? argv[1] : "compute";
	size_t i;

	for (i = 0; i < NSOURCES; i++)
		if (strcmp(which, labels[i]) == 0)
			break;

	if (i == NSOURCES) {
		fprintf(stderr, "Usage: %s [%s|%s|%s|%s]\n", argv[0], labels[0], labels[1], labels[2], labels[3]);

		return 2;
	}

	program = compile(&config, labels[i], sources[i], &error);

	if (program == NULL) {
		printf("%-10s compiled=no\n", which);
		free(error);

		return 1;
	}

	uc_vm_t vm = { 0 };

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	uc_function_register(uc_vm_scope_get(&vm), "stophere", stophere);

	status = uc_vm_execute(&vm, program, &retval);

	printf("%-10s status=%s", which, statusname(status));

	if (status == STATUS_OK || status == STATUS_EXIT)
		printf(" value=%s", retval ? ucv_to_string(&vm, retval) : "(none)");

	if (status == STATUS_BREAK) {
		size_t residue = vm.stack.count;

		printf(" residue=%zu", residue);

		drain(&vm);
	}

	printf("\n");

	if (status == STATUS_BREAK) {
		/* The break stopped the first program mid-expression; a fresh run on the
		   same VM completes normally once the residue is gone. */
		uc_program_t *again = compile(&config, "after-break", "return 6 * 7;", &error);
		uc_value_t *second = NULL;
		uc_vm_status_t second_status;

		second_status = uc_vm_execute(&vm, again, &second);

		printf("recovered  status=%s value=%s\n", statusname(second_status),
		       second ? ucv_to_string(&vm, second) : "(none)");

		ucv_put(second);
		uc_program_put(again);
	}

	/* exit() reports its argument back to the process, like the interpreter does. */
	if (status == STATUS_OK)
		rc = 0;
	else if (status == STATUS_EXIT)
		rc = retval ? (int)ucv_int64_get(retval) : 1;

	ucv_put(retval);
	uc_program_put(program);
	uc_vm_free(&vm);

	return rc;
}
```

Program binaries are named arbitrarily below (`prog`, `state`, `service`); pick whatever filenames suit the build.
The transcripts interleave script-reported failures on standard error with host output, so every invocation pipes
both streams together.

```console
$ ./prog compute
compute    status=STATUS_OK value=5
$ echo $?
0
$ ./prog crash
Type error: left-hand side is not a function
In crash, line 2, byte 3:

 `f();`
    ^-- Near here


crash      status=ERROR_RUNTIME
$ echo $?
1
$ ./prog exit
exit       status=STATUS_EXIT value=7
$ echo $?
7
$ ./prog interrupt
interrupt  status=STATUS_BREAK residue=3
recovered  status=STATUS_OK value=42
$ echo $?
1
```

The example chooses three process policies. Success exits `0`; `exit()` forwards the number requested by the
script; a break exits `1` without encoding the reason in the status. Recording the residue count before
draining makes the interruption visible in the transcript. Leaving residue behind is tolerable when the VM is
freed immediately, but draining keeps the diagnostics consistent and helps when a VM may be reused.

The default exception handler prints a rich report with the offending line and position. Program 3 later
replaces it with a one-line formatter, illustrating the choice between detailed developer diagnostics and
compact entries for a log pipeline.

## Program 2: choosing lifetime granularity for interpreter state

An application that runs one program repeatedly has to decide how long interpreter state lives. A batch job may
want a counter carried from one round to the next; a service handling independent requests may need the
opposite. This example supplies three modes and compiles the program once, so the state policy rather than the
source or parse mode is what changes:

* `reuse` keeps one VM for the whole sequence, so data written in one round is visible in the next. It
  matches the shipped `state-reuse` example.
* `fresh` initialises and releases a VM for each round. It mirrors the isolation strategy of `state-reset`.
* `wipe` reuses the VM but deletes keys that the host knows belong to the script, giving much of the visible
  effect of a fresh VM without paying to rebuild the whole VM.

The wipe loop deletes scope keys only; it does not clear the registry. That distinction matters because the
registry is intended for longer-lived host state (chapter 42). Treating the scope and registry as one
namespace can either leak application values across runs or discard cached host state that was meant to
survive. The loop also calls `ucv_gc()` once per round. Reference counting already reclaims ordinary values
when their last owner drops them, but periodic stepping bounds the memory held by reference cycles.

The listing takes one of `reuse`, `fresh` or `wipe` as its argument and defaults to `reuse`; the runs below
are one per mode, with a name from outside the set to show what the usage line looks like.

```c
//! skip: the argument selects which of the three isolation strategies to run
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


/* One program, five rounds; the rounds' data either accumulates or does not. */
static const char *script = "global.seen = (global.seen == null) ? 1 : global.seen + 1;\n"
                            "return global.seen;\n";

/* Keys this host considers its own, i.e. fair game for a wipe between runs. */
static const char *owned[] = { "seen" };

#define NOWNED (sizeof(owned) / sizeof(owned[0]))


static void
cleanup(uc_value_t *scope)
{
	size_t i;

	for (i = 0; i < NOWNED; i++)
		ucv_object_delete(scope, owned[i]);
}

int main(int argc, char **argv)
{
	uc_parse_config_t config = { .raw_mode = true };
	const char *mode = argc > 1 ? argv[1] : "reuse";
	uc_source_t *source;
	uc_program_t *program;
	int round;

	setvbuf(stdout, NULL, _IOLBF, 0);

	if (strcmp(mode, "reuse") != 0 && strcmp(mode, "fresh") != 0 && strcmp(mode, "wipe") != 0) {
		fprintf(stderr, "Usage: %s [reuse|fresh|wipe]\n", argv[0]);

		return 2;
	}

	source = uc_source_new_buffer("counter.uc", strdup(script), strlen(script));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	if (program == NULL) {
		fprintf(stderr, "the shipped script must compile\n");

		return 1;
	}

	if (strcmp(mode, "fresh") == 0) {
		for (round = 1; round <= 5; round++) {
			uc_vm_t vm = { 0 };
			uc_value_t *val = NULL;

			/* A VM exists only for the duration of one event. */
			uc_vm_init(&vm, &config);
			uc_stdlib_load(uc_vm_scope_get(&vm));

			uc_vm_execute(&vm, program, &val);

			printf("fresh round %d value=%s\n", round, val ? ucv_to_string(&vm, val) : "(none)");

			ucv_put(val);
			uc_vm_free(&vm);
		}
	} else {
		uc_vm_t vm = { 0 };

		/* One VM for the whole batch. */
		uc_vm_init(&vm, &config);
		uc_stdlib_load(uc_vm_scope_get(&vm));

		for (round = 1; round <= 5; round++) {
			uc_value_t *val = NULL;

			if (strcmp(mode, "wipe") == 0)
				cleanup(uc_vm_scope_get(&vm));

			uc_vm_execute(&vm, program, &val);

			printf("%s round %d value=%s\n", mode, round, val ? ucv_to_string(&vm, val) : "(none)");

			ucv_put(val);

			/* Reference counting reclaims immediately; this pass picks up cycles. */
			ucv_gc(&vm);
		}

		uc_vm_free(&vm);
	}

	uc_program_put(program);

	return 0;
}
```

The transcripts make the behavioural difference easy to read: `reuse` accumulates across rounds, while both
reset modes return the same value every time:

```console
$ ./state reuse
reuse round 1 value=1
reuse round 2 value=2
reuse round 3 value=3
reuse round 4 value=4
reuse round 5 value=5
$ echo $?
0
$ ./state fresh
fresh round 1 value=1
fresh round 2 value=1
fresh round 3 value=1
fresh round 4 value=1
fresh round 5 value=1
$ echo $?
0
$ ./state wipe
wipe round 1 value=1
wipe round 2 value=1
wipe round 3 value=1
wipe round 4 value=1
wipe round 5 value=1
$ echo $?
0
$ ./state nonsense
Usage: ./state [reuse|fresh|wipe]
$ echo $?
2
```

The choice is driven by isolation requirements rather than assumed performance differences. Chapter 49 measures
whole-VM construction and finds it inexpensive enough for a fresh VM per event on typical hosts. Choose the
strategy that expresses the required lifetime. `wipe` puts the maintenance burden on the host: every script-owned
name must be on the delete list, and missing one can produce state that appears at the start of the next run.

## Program 3: handing C-owned objects to scripts safely

Resource types are the clearest way to expose C-owned data to scripts without exposing pointers. The example
keeps a `counter_t` in C memory, gives the type a constructor and methods, and counts constructions and
destructions so the transcript can check cleanup. Before declaring the type, the host looks for an existing
one. Declaring the same name again would leave the new prototype unused and can make the script see the older
type instead.

```c
	countertype = ucv_resource_type_lookup(&vm, "Counter");

	if (countertype == NULL)
		countertype = uc_type_declare(&vm, "Counter", counter_methods, counter_free);
```

`uc_type_declare()` builds the type's function table and installs its prototype members. Methods retrieve
their receiver with `uc_fn_this("Counter")`, which checks that the value really is a resource of the named
type before giving the host the C data slot:

```c
static uc_value_t *
counter_bump(uc_vm_t *vm, size_t nargs)
{
	void **slot = uc_fn_this("Counter");
	counter_t *self;
	uc_value_t *amount;

	if (nargs < 1) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "bump() needs a number");

		return NULL;
	}

	amount = uc_fn_arg(0);
	self = (counter_t *)(*slot);
	self->qty += ucv_to_double(amount);

	return ucv_double_new(self->qty);
}
```

One compile-time pitfall deserves its own warning because the diagnostic does not mention strings. Numeric
argument conversions can usually be nested, but `ucv_string_get()` is a macro that takes the address of its
argument. Writing `ucv_string_get(uc_fn_arg(1))` therefore takes the address of a temporary and produces
`error: lvalue required as unary '&' operand`. Assign `uc_fn_arg(1)` to a named local first, then pass that
local to the accessor:

```c
char *_ucv_string_get(uc_value_t **);
#define ucv_string_get(uv) _ucv_string_get((uc_value_t **)&uv)
```

Consequently, writing
`strncpy(dst, ucv_string_get(uc_fn_arg(1)), n)` produces the lvalue diagnostic rather than a message about
strings, because the expression supplied to `&` is a temporary. The listing avoids the trap by storing fetched
arguments in locals. It crosses the C/script boundary both ways: methods mutate the C structure and return
summary strings built from it, and the destructor count confirms that the resource is released once the last
script handle disappears.

The checked example adjusts the C quantity, renders a summary from it, and reports the construction and
destruction counts. Both counts are equal before the VM is released, showing that the resource was reclaimed
deterministically by reference counting rather than waiting for a collection pass:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


/* A number carried in C memory that scripts may read and move. */
typedef struct {
	double qty;
	char label[16];
} counter_t;

static uc_resource_type_t *countertype;
static unsigned int born = 0, died = 0;

static void
counter_free(void *mem)
{
	free(mem);

	died++;
}

static uc_value_t *
counter_bump(uc_vm_t *vm, size_t nargs)
{
	void **slot = uc_fn_this("Counter");
	counter_t *self;
	uc_value_t *amount;

	if (nargs < 1) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "bump() needs a number");

		return NULL;
	}

	amount = uc_fn_arg(0);
	self = (counter_t *)(*slot);
	self->qty += ucv_to_double(amount);

	return ucv_double_new(self->qty);
}

static uc_value_t *
counter_text(uc_vm_t *vm, size_t nargs)
{
	void **slot = uc_fn_this("Counter");
	counter_t *self = (counter_t *)(*slot);
	char text[48];

	(void) nargs;

	snprintf(text, sizeof(text), "%s=%.1f", self->label, self->qty);

	return ucv_string_new(text);
}

static uc_function_list_t counter_methods[] = {
	{ "bump", counter_bump },
	{ "text", counter_text },
};

static uc_value_t *
new_counter(uc_vm_t *vm, size_t nargs)
{
	counter_t *self;
	uc_value_t *arg;

	if (nargs < 2)
		return NULL;

	arg = uc_fn_arg(0);

	self = calloc(sizeof(*self), 1);
	self->qty = ucv_to_double(arg);

	arg = uc_fn_arg(1);
	strncpy(self->label, ucv_string_get(arg), sizeof(self->label) - 1);

	born++;

	return ucv_resource_new(countertype, self);
}

int main(void)
{
	uc_parse_config_t config = { .raw_mode = true };
	static const char *script =
		"let c = newcounter(10, \"ticks\");\n"
		"c.bump(2.5);\n"
		"c.bump(2.5);\n"
		"return c.text();\n";
	uc_source_t *source;
	uc_program_t *program;
	uc_value_t *retval = NULL;
	uc_vm_status_t status;
	uc_vm_t vm = { 0 };

	setvbuf(stdout, NULL, _IOLBF, 0);

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	countertype = ucv_resource_type_lookup(&vm, "Counter");

	if (countertype == NULL)
		countertype = uc_type_declare(&vm, "Counter", counter_methods, counter_free);

	uc_function_register(uc_vm_scope_get(&vm), "newcounter", new_counter);

	source = uc_source_new_buffer("counter.uc", strdup(script), strlen(script));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	status = uc_vm_execute(&vm, program, &retval);

	printf("status=%d returned=%s\n", (int) status, retval ? ucv_to_string(&vm, retval) : "(none)");
	printf("born=%u died=%u\n", born, died);

	ucv_put(retval);
	uc_program_put(program);
	uc_vm_free(&vm);

	printf("after release: born=%u died=%u\n", born, died);

	return status == STATUS_OK ? 0 : 1;
}
```

The returned summary reflects the native adjustment. The equal `born` and `died` counts show that the script
reference did not keep the C object alive past the script's last handle.

```response
status=0 returned=ticks=15.0
born=1 died=1
after release: born=1 died=1
```

The complete listing combines several techniques at once: a factory for resource objects, a compact exception
formatter, validation in native methods, cooperative cancellation, and cleanup by reference counting:

```c
typedef struct {
	int64_t id;
	double qty;
	char label[24];
} ledger_t;

static uc_resource_type_t *ledgers;
static unsigned int born = 0, died = 0;

static void
ledger_free(void *mem)
{
	free(mem);

	died++;
}

static void
log_exception(uc_vm_t *vm, uc_exception_t *ex)
{
	(void) vm;

	printf("[exception] %s: %s\n", exception_type_strings[ex->type],
	       ex->message ? ex->message : "(no message)");
}

static uc_value_t *
ledger_withdraw(uc_vm_t *vm, size_t nargs)
{
	void **slot = uc_fn_this("Ledger");
	ledger_t *self;
	uc_value_t *amount;

	if (nargs < 1) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "withdraw() needs a number of units");

		return NULL;
	}

	amount = uc_fn_arg(0);
	self = (ledger_t *)(*slot);

	if (ucv_to_double(amount) > self->qty) {
		uc_vm_raise_exception(vm, EXCEPTION_USER, "withdraw(%g) exceeds the %g units on '%s'",
		                      ucv_to_double(amount), self->qty, self->label);

		return NULL;
	}

	self->qty -= ucv_to_double(amount);

	return ucv_double_new(self->qty);
}

/* Any mode's leftovers get popped here so the VM goes back to an empty stack. */
static size_t
drain(uc_vm_t *vm)
{
	size_t n = 0;

	while (vm->stack.count > 0) {
		ucv_put(uc_vm_stack_pop(vm));

		n++;
	}

	return n;
}
```

The installation block selects a lookup-guarded type binding, substitutes a lightweight reporter for the verbose default
presenter, arranges factories, and grants the ability to cancel by composing scenario controls. This orchestrates
selection between three prepared script bodies that exercise contrasting routes:

```c
	ledgers = ucv_resource_type_lookup(&vm, "Ledger");

	if (ledgers == NULL)
		ledgers = uc_type_declare(&vm, "Ledger", ledger_methods, ledger_free);

	uc_function_register(uc_vm_scope_get(&vm), "openledger", open_ledger);
	uc_function_register(uc_vm_scope_get(&vm), "stopwork", stop_work);
	uc_vm_exception_handler_set(&vm, log_exception);
```

The full implementation, preserving everything omitted above. Its argument is one of `stock`, `fault` or
`halt` and defaults to `stock`; the runs below are one per mode.

```c
//! skip: the argument selects which of the three failures to provoke
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


/*
 * A host that hands scripts objects whose contents live in C memory.  The
 * `Ledger` type below is registered like a shipped module would register one,
 * carries two methods reachable as script methods, and reports what it raises.
 */

typedef struct {
	int64_t id;
	double qty;
	char label[24];
} ledger_t;


static uc_resource_type_t *ledgers;
static unsigned int born = 0, died = 0;


/* The teardown path every instance takes, however the run ended. */
static void
ledger_free(void *mem)
{
	free(mem);

	died++;
}

static void
log_exception(uc_vm_t *vm, uc_exception_t *ex)
{
	(void) vm;

	printf("[exception] %s: %s\n", exception_type_strings[ex->type],
	       ex->message ? ex->message : "(no message)");
}

static uc_value_t *
ledger_adjust(uc_vm_t *vm, size_t nargs)
{
	void **slot = uc_fn_this("Ledger");
	ledger_t *self;
	uc_value_t *delta;

	if (nargs < 1) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "adjust() needs a number of units");

		return NULL;
	}

	delta = uc_fn_arg(0);

	self = (ledger_t *)(*slot);
	self->qty += ucv_to_double(delta);

	return ucv_double_new(self->qty);
}

static uc_value_t *
ledger_withdraw(uc_vm_t *vm, size_t nargs)
{
	void **slot = uc_fn_this("Ledger");
	ledger_t *self;
	uc_value_t *amount;

	if (nargs < 1) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "withdraw() needs a number of units");

		return NULL;
	}

	amount = uc_fn_arg(0);
	self = (ledger_t *)(*slot);

	if (ucv_to_double(amount) > self->qty) {
		uc_vm_raise_exception(vm, EXCEPTION_USER, "withdraw(%g) exceeds the %g units on '%s'",
		                      ucv_to_double(amount), self->qty, self->label);

		return NULL;
	}

	self->qty -= ucv_to_double(amount);

	return ucv_double_new(self->qty);
}

static uc_value_t *
ledger_describe(uc_vm_t *vm, size_t nargs)
{
	void **slot = uc_fn_this("Ledger");
	ledger_t *self = (ledger_t *)(*slot);
	char text[80];

	(void) nargs;

	snprintf(text, sizeof(text), "#%lld %-6s %5.1f", (long long) self->id,
	         self->label, self->qty);

	return ucv_string_new(text);
}

/* Methods reach instances through the prototype the type registration builds. */
static uc_function_list_t ledger_methods[] = {
	{ "adjust", ledger_adjust },
	{ "withdraw", ledger_withdraw },
	{ "describe", ledger_describe },
};

static uc_value_t *
open_ledger(uc_vm_t *vm, size_t nargs)
{
	ledger_t *self;
	uc_value_t *arg;

	if (nargs < 2) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "openledger() needs an id and a label");

		return NULL;
	}

	arg = uc_fn_arg(0);

	self = calloc(sizeof(*self), 1);
	self->id = ucv_int64_get(arg);

	arg = uc_fn_arg(1);
	strncpy(self->label, ucv_string_get(arg), sizeof(self->label) - 1);

	born++;

	return ucv_resource_new(ledgers, self);
}

static uc_value_t *
stop_work(uc_vm_t *vm, size_t nargs)
{
	(void) nargs;

	uc_vm_break_request(vm);

	return NULL;
}

/* Any mode's leftovers get popped here so the VM goes back to an empty stack. */
static size_t
drain(uc_vm_t *vm)
{
	size_t n = 0;

	while (vm->stack.count > 0) {
		ucv_put(uc_vm_stack_pop(vm));

		n++;
	}

	return n;
}

int main(int argc, char **argv)
{
	uc_parse_config_t config = { .raw_mode = true };
	const char *mode = argc > 1 ? argv[1] : "stock";
	static const char *code_stock =
		"let racks = [];\n"
		"push(racks, openledger(7, \"bolts\"));\n"
		"push(racks, openledger(9, \"wire\"));\n"
		"for (let r in racks) r.adjust(2.5);\n"
		"return join(\", \", map(racks, r => r.describe()));\n";

	static const char *code_fault =
		"let racks = [];\n"
		"push(racks, openledger(7, \"bolts\"));\n"
		"push(racks, openledger(9, \"wire\"));\n"
		"for (let r in racks) r.adjust(2.5);\n"
		"racks[0].withdraw(900);\n"
		"return join(\", \", map(racks, r => r.describe()));\n";

	static const char *code_halt =
		"let racks = [];\n"
		"push(racks, openledger(7, \"bolts\"));\n"
		"push(racks, openledger(9, \"wire\"));\n"
		"for (let r in racks) r.adjust(2.5);\n"
		"stopwork();\n"
		"return \"not reached\";\n";

	const char *code = strcmp(mode, "fault") == 0 ? code_fault :
	                   strcmp(mode, "halt") == 0 ? code_halt : code_stock;
	uc_source_t *source;
	uc_program_t *program;
	uc_vm_status_t status;
	uc_value_t *retval = NULL;
	size_t residue;
	char *error = NULL;
	int rc = 1;

	setvbuf(stdout, NULL, _IOLBF, 0);

	if (strcmp(mode, "stock") != 0 && strcmp(mode, "fault") != 0 && strcmp(mode, "halt") != 0) {
		fprintf(stderr, "Usage: %s [stock|fault|halt]\n", argv[0]);

		return 2;
	}

	source = uc_source_new_buffer("service.uc", strdup(code), strlen(code));
	program = uc_compile(&config, source, &error);
	uc_source_put(source);

	if (program == NULL) {
		printf("result compiled=no error=%s\n", error ? error : "?");

		free(error);

		return 1;
	}

	uc_vm_t vm = { 0 };

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	/* Registering the same name twice drops the second prototype, so hosts
	   that may be initialised more than once look first. */
	ledgers = ucv_resource_type_lookup(&vm, "Ledger");

	if (ledgers == NULL)
		ledgers = uc_type_declare(&vm, "Ledger", ledger_methods, ledger_free);

	uc_function_register(uc_vm_scope_get(&vm), "openledger", open_ledger);
	uc_function_register(uc_vm_scope_get(&vm), "stopwork", stop_work);
	uc_vm_exception_handler_set(&vm, log_exception);

	status = uc_vm_execute(&vm, program, &retval);

	residue = drain(&vm);

	printf("result status=%d returned=%s cleaned=%zu\n", (int) status,
	       retval ? ucv_to_string(&vm, retval) : "(none)", residue);

	printf("instances born=%u died=%u\n", born, died);

	if (status == STATUS_OK)
		rc = 0;

	ucv_put(retval);
	uc_program_put(program);
	uc_vm_free(&vm);

	printf("released   born=%u died=%u\n", born, died);

	return rc;
}
```

The three transcripts cover normal work, a validation failure, and a cancelled run. In all three, the number of
instances born equals the number destroyed. The fault path emits one compact exception line and returns
`ERROR_RUNTIME`; the cancelled path reports the number of values drained from the stack and returns
`STATUS_BREAK`.

```console
$ ./service stock
result status=0 returned=#7 bolts    2.5, #9 wire     2.5 cleaned=0
instances born=2 died=2
released   born=2 died=2
$ echo $?
0
$ ./service fault
[exception] Error: withdraw(900) exceeds the 2.5 units on 'bolts'
result status=4 returned=(none) cleaned=0
instances born=2 died=2
released   born=2 died=2
$ echo $?
1
$ ./service halt
result status=2 returned=(none) cleaned=3
instances born=2 died=2
released   born=2 died=2
$ echo $?
1
```

The fault path ties together mechanisms introduced earlier. `uc_vm_raise_exception()` records an exception type
and message, and the installed handler prints one compact line using `exception_type_strings[type]`. A native
method returns `NULL` after raising, allowing the run to report the pending exception. The host then drains any
values left on the operand stack and records how many it removed. Equal construction and destruction counts
show that resources owned by the script were released on every path without requiring the script to cooperate.

The examples run one VM in one thread. Threaded hosts still use the same per-VM lifecycle, but the sharing
policy is a host decision rather than part of the VM's contract; see chapter 42 for the state each VM keeps.

## Composing the choices

For a new embedding, the decisions are:

* Choose the source mode deliberately. Test template mode and raw-script mode if the host accepts source from
  other programs.
* Branch on all five run statuses. Drain the stack after a break before reusing the VM.
* Choose one VM lifetime policy: persistent VMs, fresh VMs, or a documented key list for scoped resetting.
* Expose privileged C objects through resource types rather than raw pointers, and look an existing type up
  before declaring its name again.
* Install a compact exception handler for production logs while keeping detailed reports available for
  development builds.
* Measure VM creation and recompilation on the target before making lifetime choices on performance grounds.

Natural next steps are to package features as modules (chapters 47 and 48), connect the VM to an event loop
(uloop, chapter 36), integrate sockets or ubus, and consider precompiled deployment when startup cost justifies
it. None changes the embedding structure: configure the parser, compile once, create a VM, expose selected
capabilities, run, classify the status, and release the VM.
