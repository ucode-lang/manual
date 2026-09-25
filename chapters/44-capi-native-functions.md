# Native functions

A native function is a C function a script can call. It is what every standard-library function is: `length`,
`printf`, `fs.readfile`, `uci.get` — none of them is special, all of them are a C function wrapped in a value
and stored in a scope. This chapter is about writing one, about the contract between it and the VM, and
about the handful of helpers `ucode/lib.h` provides so you write the wrapper once rather than forty times.

```c
typedef uc_value_t *(*uc_cfn_ptr_t)(uc_vm_t *vm, size_t nargs);

uc_value_t *ucv_cfunction_new(const char *name, uc_cfn_ptr_t fptr);

/* ucode/lib.h */
typedef struct {
	const char *name;
	uc_cfn_ptr_t func;
} uc_function_list_t;

void          uc_stdlib_load(uc_value_t *scope);
uc_cfn_ptr_t  uc_stdlib_function(const char *name);

bool uc_function_register(uc_value_t *object, const char *name, uc_cfn_ptr_t fn);
bool uc_function_list_register(uc_value_t *object, const uc_function_list_t *list);

uc_value_t *uc_fn_arg(n);                       /* n-th argument, or NULL when absent */
uc_value_t *_uc_fn_this_res(vm);                /* the receiver of a method call */
void       *uc_fn_this(expectedtype);           /* the receiver's data pointer */
void       *uc_fn_thisval(expectedtype);        /* the receiver resource itself */

uc_exception_type_t uc_call(size_t nargs);      /* uc_vm_call(vm, false, nargs) */
```

## The function and the value

A native is a `uc_cfunction_t`: a value of type `UC_CFUNCTION` holding one function pointer and a name.

```c
static uc_value_t *
uc_myagent_now(uc_vm_t *vm, size_t nargs)
{
	return ucv_double_new(ucv_to_double(uc_fn_arg(0)) + 1.0);
}

/* ... */
uc_function_register(uc_vm_scope_get(&vm), "advance", uc_myagent_now);
```

The wrapper is created by `ucv_cfunction_new`, which is what `uc_function_register` calls; the name is stored
in the value and is what a trace and a stack report print, so give it the name the script calls it by, or
`NULL` for a function that exists only as a value. In a script the result is an ordinary function value: it
can be stored, passed, and called. There is nothing to declare, and no type table to tell the VM about — a
native accepts any number of any values, and the argument count is the only arity information there is.

`ucv_cfunction_new` takes no VM, so a native can be created before `uc_vm_init`, unlike the containers of
chapter 41 which must not be.

## Registering

`uc_function_register` is a macro over `ucv_object_add` plus `ucv_cfunction_new`:

```c
#define uc_function_register(object, name, function) \
	ucv_object_add(object, name, ucv_cfunction_new(name, function))
```

So "registering" a native is putting it in an object, and the object you put it in is the namespace it is
reached through. Into the global scope it is a bare name; into an object you hand to the script it is
`thatobject.name`. Registering a name that the standard library also uses replaces it for the rest of the
VM's life, which is how you wrap or shadow a built-in.

For more than one function, describe them in a table:

```c
static const uc_function_list_t handlers[] = {
	{ "advance", uc_myagent_advance },
	{ "reset",   uc_myagent_reset   }
};

uc_function_list_register(scope, handlers);
```

The list is walked in order and each entry is registered the same way, so the return value is true when all
of them went in. `uc_stdlib_load(scope)` is the same mechanism applied to the standard library's own tables
into a scope (chapter 40), and `uc_stdlib_function("length")` gives you the function pointer behind a name
already in the library, so a native of your own can call the built-in implementation rather than duplicate
it. To take a name away again:

```c
ucv_object_delete(uc_vm_scope_get(&vm), "advance");
```

The VM keeps no separate table of natives. A name looked up in a scope finds a native exactly as it finds a
script function, so the script has no way to tell the two apart and no reason to.

## The call

`uc_vm_call_native` pushes a call frame for the call, calls the function, and pops the frame again:

```c
	frame = uc_vector_push(&vm->callframes, {
		.stackframe = vm->stack.count - nargs - 1,
		.cfunction = fptr,
		.ctx = ctx,
		.mcall = mcall
	});

	res = fptr->cfn(vm, nargs);
```

Three consequences follow from those few lines.

The function always gets its own frame, even when the script wrote the call where a tail call would have
been allowed; a native cannot be a bottomless tail call, so recursion through one consumes a frame the way
a script call does and hits the same limit.

The arguments sit above the callee on the operand stack, which is why `uc_fn_arg` reads them by counting
back from the top:

```c
static inline uc_value_t *
_uc_fn_arg(uc_vm_t *vm, size_t nargs, size_t n)
{
	if (n >= nargs)
		return NULL;

	return uc_vm_stack_peek(vm, nargs - n - 1);
}
```

Use the macro rather than reach into the stack yourself, because it is the one accessor that answers `NULL`
for a position that was not passed. It is written against a function whose parameters are the conventional
`vm` and `nargs`, which it takes from the enclosing scope: There is no separate count query for a native; `nargs` is the
parameter the VM handed you.

The frame carries the call context, which is what makes a native usable as a method (see *Receivers* below).

An argument is **borrowed**, as everywhere else: the value belongs to the caller's stack slot and is released
when the frame is popped. Take a reference with `ucv_get` if you keep it, and release it when you are done
with it. The same rule in the other direction: a value you received as an argument and store into a
longer-lived container needs the reference, exactly as in a script (chapter 18).

An absent argument is `NULL`, not `null`, and the conversion helpers accept it without complaint:

```c
double x = ucv_to_double(uc_fn_arg(0));      /* 0.0 when nothing was passed */
```

That is convenient up to a point and silent after it, so a function that needs its argument should look for
the pointer itself. A complete example of both patterns:

```c
//! libs: json-c

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
report(uc_vm_t *vm, size_t nargs)
{
	uc_stringbuf_t *buf = ucv_stringbuf_new();
	size_t i;

	ucv_stringbuf_printf(buf, "%zu given:", nargs);

	for (i = 0; i < nargs + 1; i++)
		ucv_stringbuf_printf(buf, " %s", uc_fn_arg(i) ? ucv_typename(uc_fn_arg(i)) : "absent");

	return ucv_stringbuf_finish(buf);
}

static uc_value_t *
plusone(uc_vm_t *vm, size_t nargs)
{
	if (uc_fn_arg(0) == NULL)
		return NULL;                         /* null, see Returning below */

	return ucv_double_new(ucv_to_double(uc_fn_arg(0)) + 1.0);
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *scope;
	uc_program_t *program;
	uc_source_t *source;
	const char *code =
		"print(report(1, 'two'), '\\n');\n"
		"print(report(), '\\n');\n"
		"print('plusone(41) = ', plusone(41), '\\n');\n"
		"print('plusone() is null: ', plusone() == null, '\\n');\n";

	uc_vm_init(&vm, &config);
	scope = uc_vm_scope_get(&vm);
	uc_stdlib_load(scope);

	uc_function_register(scope, "report", report);
	uc_function_register(scope, "plusone", plusone);

	source = uc_source_new_buffer("args.uc", strdup(code), strlen(code));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	printf("status=%d\n", (int)uc_vm_execute(&vm, program, NULL));

	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
2 given: integer string absent
0 given: absent
plusone(41) = 42
plusone() is null: true
status=0
```

Note that `report` walks to `nargs + 1` deliberately, so the last column shows what an over-run reads. It is
`NULL` — which is `null` to the script side as well — and the standard library answers the same way, which
is why built-ins so often behave as though extra arguments were ignored: they were never seen.

The type names in that transcript are what `ucv_typename` answers and they are not the words a script sees
from `type()` (chapter 20): `ucv_typename` says `integer` and `double` where the script sees `int` and
`double`, and both a script function and a native are `function` to the script and `closure` or `cfunction`
here. Use the script's words when a message is for a person reading script output.

## Returning

Return a value you own, exactly as chapter 41 has you: a fresh reference from one of the constructors, or an
existing value with `ucv_get` on it. The VM pushes what you return without looking at it, so there is no
declared return type to satisfy, no conversion, and no complaint about returning an array where the script
expected a number.

Returning `NULL` *is* how a native returns null. In the value representation of chapter 41 the null value is
the null pointer, so `ucv_typename(NULL)` answers `"null"`, the script's `x == null` holds, and there is no
constructor to call — a function of the shape `ucv_null_new()` does not exist and nothing in the tree has a
name for the null value beyond `NULL` itself. Around ninety of the standard library's own functions return
null by returning `NULL`.

For text, build the string with a string buffer, which is the pattern the standard library follows for
anything longer than a literal:

```c
	uc_stringbuf_t *buf = ucv_stringbuf_new();

	ucv_stringbuf_printf(buf, "%s/%zu", name, count);

	return ucv_stringbuf_finish(buf);        /* the buffer becomes the value */
```

`ucv_stringbuf_printf` reaches json-c's formatter, so a host that uses it links `-ljson-c` (chapter 41).
`ucv_stringbuf_finish` releases the buffer and hands back the string value it held, so the one reference you
must now release is the value's.

## Raising

A native reports a failure by raising an exception, and the script's `try`/`catch` catches it like any other:

```c
void uc_vm_raise_exception(uc_vm_t *vm, uc_exception_type_t type, const char *fmt, ...);
```

The message is a `printf` format, which is what makes the call worth its characters:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
needint(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *arg = uc_fn_arg(0);

	if (arg == NULL) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "expecting a number, got nothing");

		return NULL;                         /* nothing is pushed while an exception is pending */
	}

	if (ucv_type(arg) != UC_INTEGER && ucv_type(arg) != UC_DOUBLE) {
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "expecting a number, got %s", ucv_typename(arg));

		return NULL;
	}

	return ucv_int64_new(ucv_to_integer(arg) * 2);
}

static uc_value_t *
fail(uc_vm_t *vm, size_t nargs)
{
	(void) nargs;

	uc_vm_raise_exception(vm, EXCEPTION_USER, "the radio is not calibrated");

	return NULL;
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_program_t *program;
	uc_source_t *source;
	const char *code =
		"print('doubled: ', needint(21), '\\n');\n"
		"try { needint('x'); } catch (e) { print('caught: ', e, '\\n'); }\n"
		"try { needint(); } catch (e) { print('caught: ', e, '\\n'); }\n"
		"try { fail(); } catch (e) { print('caught: ', e, '\\n'); }\n"
		"print('still running\\n');\n";

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	uc_function_register(uc_vm_scope_get(&vm), "needint", needint);
	uc_function_register(uc_vm_scope_get(&vm), "fail", fail);

	source = uc_source_new_buffer("raise.uc", strdup(code), strlen(code));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	printf("status=%d\n", (int)uc_vm_execute(&vm, program, NULL));

	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
doubled: 42
caught: expecting a number, got string
caught: expecting a number, got nothing
caught: the radio is not calibrated
still running
status=0
```

Which type to name is a question about how the message will read rather than about machinery:
`EXCEPTION_TYPE` reports as "Type error: …", `EXCEPTION_REFERENCE` as "Reference error: …", `EXCEPTION_RUNTIME`
as "Runtime error: …", and `EXCEPTION_USER` as the message with no prefix at all — it is what the script's
own `raise` uses. `EXCEPTION_EXIT` is not for failures; it is what `exit` raises and it ends the program with
a status (chapter 42).

Two properties of the call matter. The declaration carries `format(printf, 3, 0)`, and with a zero in the
last position that attribute does not check the arguments against the format, so a mismatched `%s` is not a
compile warning: check the arguments by eye. And the raised value is *not* returned: the VM's own check is on
the pending exception, so the value a function returns while one is pending is released rather than pushed:

```c
	/* push return value */
	if (!vm->exception.type)
		uc_vm_stack_push(vm, res);
	else
		ucv_put(res);
```

Which is why every raising path above returns `NULL`, and why returning something else after a raise is
harmless but pointless. If you call back into script code and *that* raises, the same rule covers you; if you
need to know what happened, the pending type is `vm.exception.type`, as chapter 46 covers.

## Calling back into the script

Passing a function to a native and calling it is how a native gets to be a control structure. The protocol is
the one chapter 42 set out, and `uc_call(nargs)` is `uc_vm_call(vm, false, nargs)` spelled shorter:

```c
static uc_value_t *
uc_myagent_apply(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *fn = uc_fn_arg(0);
	uc_value_t *a = uc_fn_arg(1);
	uc_value_t *b = uc_fn_arg(2);
	uc_value_t *res;

	if (fn == NULL || ucv_type(fn) != UC_CLOSURE)
		return NULL;

	uc_vm_stack_push(vm, ucv_get(fn));       /* callee first, then the arguments */
	uc_vm_stack_push(vm, ucv_get(a));
	uc_vm_stack_push(vm, ucv_get(b));

	if (uc_call(2) != EXCEPTION_NONE)
		return NULL;                         /* let the pending exception be the answer */

	res = uc_vm_stack_pop(vm);               /* the result the script function returned */

	return res;
}
```

Push the callee and each argument with a reference of your own, because the call consumes one reference per
slot; then the arguments and the callee are gone and the result sits on top. Check the returned exception
type rather than assuming the call succeeded — a script function that fails leaves an exception pending, and
returning a value then would be a value no one asked for.

There is one trap in this sequence and it is worth knowing before it costs an afternoon. `uc_fn_arg(n)`
addresses the stack from its *top* — `_uc_fn_arg` is `uc_vm_stack_peek(vm, nargs - n - 1)` — so the arguments
are where they are only as long as the stack is the way the call left it. The first push for an outbound call
moves the top and with it everything `uc_fn_arg` answers. Read the arguments you need into locals before you
push anything, as above:

```c
uc_value_t *fn = uc_fn_arg(0);            /* read first */
uc_value_t *a  = uc_fn_arg(1);

uc_vm_stack_push(vm, ucv_get(fn));        /* pushing first would move both of these */
uc_vm_stack_push(vm, ucv_get(a));
```

The standard library adds one step to the same sequence. Its callback-calling natives push a call context
slot before the callee and pass `mcall` true, so the script function sees a `this` — the context of the code
that called the native — rather than none:

```c
	uc_vm_stack_push(vm, ucv_get(ctx));              /* what `this` will be, or NULL */
	uc_vm_stack_push(vm, ucv_get(func));
	/* ... the arguments ... */

	if (uc_vm_call(vm, true, nargs) == EXCEPTION_NONE)
		rv = uc_vm_stack_pop(vm);
```

The helper the library uses for this, `uc_vm_ctx_push()`, is static to `lib.c` and takes the context from the
frame two down; the three lines above are all a host needs of it. Whether to pass a context is a design
question about the function you are calling: pass one when the value you were handed is a method of
something, and leave it out when it is a plain callback.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
apply(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *fn = uc_fn_arg(0);
	uc_value_t *res;

	uc_vm_stack_push(vm, ucv_get(fn));
	uc_vm_stack_push(vm, ucv_int64_new(20));
	uc_vm_stack_push(vm, ucv_int64_new(22));

	if (uc_call(2) != EXCEPTION_NONE)
		return NULL;

	res = uc_vm_stack_pop(vm);

	return res;
}

static uc_value_t *
sum(uc_vm_t *vm, size_t nargs)
{
	double total = 0.0;
	size_t i;

	for (i = 0; i < nargs; i++)
		total += ucv_to_double(uc_fn_arg(i));

	return ucv_double_new(total);
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *scope;
	uc_program_t *program;
	uc_source_t *source;
	const char *code =
		"print('callback: ', apply(function(a, b) { return a + b; }, 0, 0), '\\n');\n"
		"print('a native as the callback: ', apply(sum, 3, 4), '\\n');\n"
		"try { apply('not a function', 0, 0); } catch (e) { print('caught: ', e, '\\n'); }\n"
		"print('stack after: ', stackdepth(), '\\n');\n";

	uc_vm_init(&vm, &config);
	scope = uc_vm_scope_get(&vm);
	uc_stdlib_load(scope);

	uc_function_register(scope, "apply", apply);
	uc_function_register(scope, "sum", sum);

	source = uc_source_new_buffer("callback.uc", strdup(code), strlen(code));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	printf("status=%d\n", (int)uc_vm_execute(&vm, program, NULL));

	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```

There is a balance to keep here that the VM does not police: every push you make and do not hand to a call
has to be popped, or the operand stack grows once per call. `apply` above is balanced — three pushes in, one
pop out, the call taking the other three. When the callee raises, its own frame pop unwinds to the frame
`uc_vm_call_native` installed, which is why the native's code can simply return and leave the exception
pending; the frame pop in `uc_vm_call_native` guards against the case where the managed code it called
already reset the frame stack.

## Receivers and `this`

A native can be called as a method, and then the object it was called on is the call context. The accessors
are in `ucode/lib.h`:

```c
uc_value_t *uc_fn_this_res(uc_vm_t *vm);                    /* the context as a value */
void       *uc_fn_this(uc_vm_t *vm, const char *expectedtype);     /* its data pointer */
void       *uc_fn_thisval(uc_vm_t *vm, const char *expectedtype);  /* the resource itself */
```

The first is the raw one and works for any receiver:

```c
static uc_value_t *
uc_myagent_name(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *self = _uc_fn_this_res(vm);

	if (self == NULL)
		uc_vm_raise_exception(vm, EXCEPTION_TYPE, "name() must be called as a method");

	return ucv_get(ucv_property_get(self, ucv_string_new("name")));
}
```

`uc_fn_this` and `uc_fn_thisval` add the resource-type check of chapter 45 and are what a resource's methods
use. A plain call has no receiver at all, so the context is not "the global scope" — it is nothing, and a
method-shaped native has to be ready to say so:

```c
//! libs: json-c

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
describe(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *self = _uc_fn_this_res(vm);

	if (self == NULL)
		return ucv_string_new("no receiver");

	{
		uc_stringbuf_t *buf = ucv_stringbuf_new();

		ucv_stringbuf_printf(buf, "a %s holding %zu member(s)", ucv_typename(self),
		                      ucv_object_length(self));

		return ucv_stringbuf_finish(buf);
	}
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *scope;
	uc_program_t *program;
	uc_source_t *source;
	const char *code =
		"print('as a method: ', device.describe(), '\\n');\n"
		"let f = device.describe;\n"
		"print('through a name: ', f(), '\\n');\n"
		"print('the plain name: ', describe(), '\\n');\n";

	uc_vm_init(&vm, &config);
	scope = uc_vm_scope_get(&vm);
	uc_stdlib_load(scope);

	{
		uc_value_t *o = ucv_object_new(&vm);

		uc_function_register(o, "describe", describe);
		uc_function_register(scope, "describe", describe);
		ucv_object_add(scope, "device", o);
	}

	source = uc_source_new_buffer("this.uc", strdup(code), strlen(code));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	printf("status=%d\n", (int)uc_vm_execute(&vm, program, NULL));

	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```
```text
as a method: a object holding 1 member(s)
through a name: no receiver
the plain name: no receiver
status=0
```

`o.describe` sees the object, which is why the member count is two: `name` from the script and `describe`
from the host. The same function lifted out of the object and called on its own has no receiver. The
difference is visible to the native and to nothing else, which is how the standard library's resource
methods work without checking a type name for every call.

## Reusing what the library already has

`uc_stdlib_function` is a lookup into the loaded standard library, giving the function pointer under a name.
Calling it is the stack protocol, which is what makes a wrapper of your own about a built-in a few lines:

```c
#include <stdio.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_cfn_ptr_t length = uc_stdlib_function("length");
	uc_value_t *arr, *res;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	arr = ucv_array_new(&vm);
	ucv_array_push(arr, ucv_int64_new(1));
	ucv_array_push(arr, ucv_int64_new(2));
	ucv_array_push(arr, ucv_int64_new(3));

	uc_vm_stack_push(&vm, ucv_cfunction_new("length", length));
	uc_vm_stack_push(&vm, arr);

	printf("call status=%d\n", (int)uc_vm_call(&vm, false, 1));

	res = uc_vm_stack_pop(&vm);

	printf("length of the array: %lld\n", (long long)ucv_to_integer(res));

	ucv_put(res);
	uc_vm_free(&vm);

	return 0;
}
```
```text
call status=0
length of the array: 3
```

`uc_stdlib_function` answers `NULL` for a name that is not there, which happens when the standard library
was not loaded into this VM, so check it before pushing it as a callee. The built-in is looked up by name at
the point you ask, so the value you push is the implementation of that moment; if the script replaces the
name in the scope, the pointer you are holding is unaffected — call it through the scope with
`ucv_property_get` if following the script's choice is what you want.

## What the VM does not check

The native interface is thin on purpose, and the checks that a script gets for free are the native's own
responsibility:

- **Argument count.** A call passing three values to a two-argument native gives it three; `uc_fn_arg(2)`
  answers `NULL` if it asks, and nothing says otherwise.
- **Argument type.** Nothing converts or rejects; `ucv_to_double` on a string is the conversion the script
  would get, and `ucv_to_double(NULL)` is `0`.
- **Return type.** Whatever you return is what the script receives.
- **Stack balance.** Extra values left on the operand stack stay there for the rest of the frame's life, and
  the first thing the enclosing code does with the top of the stack will be wrong.
- **Reference counts.** Every rule of chapter 41 applies with nobody watching; a missing `ucv_get` on a value
  you keep is a released value you later touch, and a missing `ucv_put` is a value the collector cannot see.
- **Unwinding.** Do not jump out of a native past the VM's bookkeeping — no `longjmp`, no C++ exception; set
  an exception with `uc_vm_raise_exception` and return; that is the supported unwinding path.

Trace output is worth having while a native is being written, because a native's frame appears in it with
its name: `uc_vm_trace_set(&vm, 1)` prints the frames and every stack push, which is the quickest way to see
that a call left one value too many behind (chapter 42).
