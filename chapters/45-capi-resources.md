# Resource types

A resource is a value that owns something on the host's side. The script sees an opaque object it can hold,
pass, and call methods on; the host sees a pointer it can rely on being valid for exactly as long as the
value is, and a callback the moment it stops being. That is the whole idea, and it is the reason file
handles, sockets, netlink sockets, UCI contexts and FFI handles are resources rather than integers in an
object member: an integer is forgotten when the script loses it, and a resource is not.

```c
uc_resource_type_t *ucv_resource_type_add(uc_vm_t *vm, const char *name,
                                          uc_value_t *proto, void (*free)(void *));
uc_resource_type_t *ucv_resource_type_lookup(uc_vm_t *vm, const char *name);

uc_value_t *ucv_resource_new(uc_resource_type_t *type, void *data);
uc_value_t *ucv_resource_new_ex(uc_vm_t *vm, uc_resource_type_t *type, void **data,
                                size_t uvcount, size_t datasize);
uc_value_t *ucv_resource_new_with_proto(uc_vm_t *vm, uc_resource_type_t *type, void **data,
                                        size_t uvcount, size_t datasize, uc_value_t *proto);

void *ucv_resource_data(uc_value_t *uv, const char *name);
void **ucv_resource_dataptr(uc_value_t *uv, const char *name);

uc_value_t *ucv_resource_value_get(uc_value_t *uv, size_t idx);
bool ucv_resource_value_set(uc_value_t *uv, size_t idx, uc_value_t *val);

/* ucode/lib.h */
uc_resource_type_t *uc_type_declare(uc_vm_t *vm, const char *name,
                                    const uc_function_list_t *methods, void (*free)(void *));
void *uc_fn_this(const char *name);              /* plain resources: the address of the data */
void *uc_fn_thisval(const char *name);           /* both shapes: the data itself */
```

## The two shapes

A resource is either *plain* or *extended*, and the difference is where its data lives.

```c
typedef struct {
	uc_value_t header;
	uc_resource_type_t *type;
	void *data;                                   /* the host allocated this */
} uc_resource_t;

typedef struct {
	uc_value_t header;
	uc_weakref_t ref;
	uc_resource_type_t *type;

	uint32_t reserved:2;
	uint32_t hasproto:1;
	uint32_t persistent:1;
	uint32_t uvcount:8;
	uint32_t datasize:20;

	uint32_t _pad;
} uc_resource_ext_t;
```

The plain form holds a pointer to memory the host allocated, and `ucv_resource_new` makes one. The extended
form carries the data *inside the value*: `ucv_resource_new_ex` takes a byte count, rounds it up to eight,
and writes the address of that block through its `data` out-parameter, so a host that needs a fixed-shape
struct does not allocate it separately. The same allocation also carries the value slots — `uvcount` of them,
plus one more when the instance has its own prototype — laid out after the data block, which is why the
extended form is the one to use when a resource has to hold script values. `ucv_resource_new_with_proto` is
the extended constructor that also asks for the instance prototype, and passing it `NULL` leaves you with a
plain `ucv_resource_new_ex` result without the prototype slot.

The two counters are bitfields: fewer than 256 value slots and a data block under 8 MiB, both checked by
`assert` rather than by a return value. An extended resource is registered in the VM's value list only when
it actually has slots, which is the reason a plain handle does not appear in the count of live containers of
chapter 41.

## Declaring a type

A type is a name, a prototype, and a release callback:

```c
typedef struct {
	const char *name;
	uc_value_t *proto;
	void (*free)(void *);
} uc_resource_type_t;
```

`ucv_resource_type_add` registers one with the VM, and `uc_type_declare` from `ucode/lib.h` builds the
prototype for you out of a method table, the same `uc_function_list_t` shape chapter 44 used for functions:

```c
static const uc_function_list_t chanmethods[] = {
	{ "write", chan_write },
	{ "name",  chan_name  }
};

type = uc_type_declare(&vm, "chan", chanmethods, chan_free);
```

Types belong to the VM, so a VM that is freed and initialised again has to declare them again, and a loadable
module that adds a type adds it to whichever VM loads it (chapter 48). The name is both the key for
`ucv_resource_type_lookup` and the string the data accessors check against, so it is the thing that stops one
kind of handle being passed where another is expected.

### The same name twice

Registration is keyed on the name and the first one wins. Passing a name that is already registered returns
the type that is already there and releases the prototype handed over with it, so the second declaration is
dropped rather than merged or honoured:

```c
	first = ucv_resource_type_add(&vm, "demo.thing", protofirst, thing_free);
	again = ucv_resource_type_add(&vm, "demo.thing", protosecond, thing_free);

	printf("the second registration returned the same type: %d\n", first == again);
```

What a value made through that name then has is the first prototype's members, including the release
function the first call named:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_value_t *
which_first(uc_vm_t *vm, size_t nargs)
{
	(void)vm;
	(void)nargs;

	return ucv_string_new("first");
}

static uc_value_t *
which_second(uc_vm_t *vm, size_t nargs)
{
	(void)vm;
	(void)nargs;

	return ucv_string_new("second");
}

static uc_value_t *
make_thing(uc_vm_t *vm, size_t nargs)
{
	(void)nargs;

	return ucv_resource_new(ucv_resource_type_lookup(vm, "demo.thing"),
	                        calloc(1, sizeof(int)));
}

static void
thing_free(void *data)
{
	free(data);
}

static const char script[] =
	"let o = demo.make();\n"
	"print(\"the method that ran: \", o.which(), \"\\n\");\n"
	"print(\"a member only the second prototype had: \", exists(o, \"addedlate\"), \"\\n\");\n";

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_resource_type_t *first, *again;
	uc_value_t *protofirst, *protosecond, *scope;

	setvbuf(stdout, NULL, _IOLBF, 0);

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	protofirst = ucv_object_new(&vm);
	ucv_object_add(protofirst, "which", ucv_cfunction_new("which", which_first));

	protosecond = ucv_object_new(&vm);
	ucv_object_add(protosecond, "which", ucv_cfunction_new("which", which_second));
	ucv_object_add(protosecond, "addedlate", ucv_int64_new(9));

	first = ucv_resource_type_add(&vm, "demo.thing", protofirst, thing_free);
	again = ucv_resource_type_add(&vm, "demo.thing", protosecond, thing_free);

	printf("the second registration returned the same type: %d\n", first == again);

	/* make one through the registered name and see which methods it has */
	{
		uc_source_t *source;
		uc_program_t *program;
		uc_value_t *rv = NULL;

		scope = ucv_object_new(&vm);
		uc_function_register(scope, "make", make_thing);
		ucv_object_add(uc_vm_scope_get(&vm), "demo", ucv_get(scope));

		source = uc_source_new_buffer("t.uc", strndup(script, strlen(script)), strlen(script));
		program = uc_compile(&config, source, NULL);
		uc_source_put(source);

		if (program != NULL) {
			printf("status=%d\n", (int)uc_vm_execute(&vm, program, &rv));
			ucv_put(rv);
			uc_program_put(program);
		}
		else {
			printf("the script did not compile\n");
		}

		ucv_put(scope);
	}

	uc_vm_free(&vm);

	return 0;
}
```
```text
the second registration returned the same type: 1
the method that ran: first
a member only the second prototype had: false
status=0
```

Two things follow for the cases where a name does get registered twice. A module reloaded into a VM that
still has its first copy is not refreshed by its own entry point: the type keeps the members it was
first given, and only a VM with no trace of the name installs the new shape (chapter 48). And a program that
takes the return value of a second registration and installs members on it is adding them to the first type,
which is legal and worth knowing — `ucv_resource_type_add` returning the existing type is the only way a
caller learns the name was taken.

The prototype is an ordinary object, reachable afterwards as `type->proto` if you want to add something to it
from C, and from the script side as `proto(handle)`.

## Reading the data back

| Call | Plain resource | Extended resource |
|------|----------------|-------------------|
| `ucv_resource_data(uv, "chan")` | the `data` pointer | the inline block |
| `ucv_resource_dataptr(uv, "chan")` | the address of the `data` slot | `NULL` |
| `uc_fn_this("chan")` | the address of the `data` slot | `NULL` |
| `uc_fn_thisval("chan")` | the `data` pointer | the inline block |
| `ucv_resource_data(uv, "other")` | `NULL` | `NULL` |

Both data accessors answer `NULL` when the value is not a resource of the named type, which is the type
check, and `ucv_resource_dataptr` answers `NULL` for the extended shape because there is no slot there to
point at — so `uc_fn_this` belongs to plain resources and `uc_fn_thisval` to both, despite the names
suggesting a choice. Both return `void *`, so a method casts:

```c
static uc_value_t *
chan_write(uc_vm_t *vm, size_t nargs)
{
	chan_t **slot = (chan_t **)uc_fn_this("chan");
	chan_t *ch = slot ? *slot : NULL;
	..
}
```

The address-of-data form exists because the host may replace the pointer inside the slot. That is how the
file handles of chapter 25 work: `close` puts a fresh `FILE *` into the slot, or `NULL` in it, and every
method that reads the slot through the address sees the change without the value having to be replaced.

## A plain resource, end to end

```c
//! libs: json-c

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

typedef struct {
	FILE *fp;
	const char *name;
} chan_t;

static uc_value_t *
chan_write(uc_vm_t *vm, size_t nargs)
{
	chan_t **slot = (chan_t **)uc_fn_this("chan");
	chan_t *ch = slot ? *slot : NULL;
	uc_value_t *text = uc_fn_arg(0);

	if (ch == NULL || ch->fp == NULL || text == NULL)
		return ucv_int64_new(-1);

	fputs(ucv_to_string(vm, text), ch->fp);

	return ucv_int64_new(ftell(ch->fp));
}

static uc_value_t *
chan_name(uc_vm_t *vm, size_t nargs)
{
	chan_t **slot = (chan_t **)uc_fn_this("chan");

	return ucv_string_new((*slot) ? (*slot)->name : "(closed)");
}

static const uc_function_list_t chanmethods[] = {
	{ "write", chan_write },
	{ "name",  chan_name  }
};

static void
chan_free(void *data)
{
	chan_t *ch = data;

	printf("[released %s]\n", ch->name);

	if (ch->fp != NULL)
		fclose(ch->fp);

	free(ch);
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_resource_type_t *type;
	uc_value_t *handle;
	chan_t *ch;
	uc_program_t *program;
	const char *code =
		"print('type: ', type(ch), '\\n');\n"
		"print('name: ', ch.name(), '\\n');\n"
		"print('bytes: ', ch.write('first line\\n'), '\\n');\n"
		"print('same handle: ', ch == ch, '\\n');\n"
		"print('a method is not an own key: ', exists(ch, 'write'), '\\n');\n";

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	type = uc_type_declare(&vm, "chan", chanmethods, chan_free);
	printf("type declared: %s, lookup %s\n", type->name,
	       ucv_resource_type_lookup(&vm, "chan") == type ? "agrees" : "differs");

	ch = calloc(1, sizeof(*ch));
	ch->fp = fopen("/tmp/ucode-ch45-chan", "w");
	ch->name = "log0";

	handle = ucv_resource_new(type, ch);

	printf("rendered as: %s\n", strncmp(ucv_to_string(&vm, handle), "<chan ", 6) == 0 ?
	       "'<chan ' then the pointer" : "something else");
	printf("asked for the wrong type: %s\n",
	       ucv_resource_data(handle, "socket") == NULL ? "NULL" : "a pointer");
	printf("asked for the right type: %s\n",
	       ucv_resource_data(handle, "chan") == ch ? "the host's pointer" : "another");
	printf("the slot it is kept in: %s\n",
	       *(chan_t **)ucv_resource_dataptr(handle, "chan") == ch ? "where the pointer lives" : "another");

	ucv_object_add(uc_vm_scope_get(&vm), "ch", handle);

	{
		uc_source_t *src = uc_source_new_buffer("chan.uc", strdup(code), strlen(code));

		program = uc_compile(&config, src, NULL);
		uc_source_put(src);

		if (program == NULL)
			return 1;

		printf("status=%d\n", (int)uc_vm_execute(&vm, program, NULL));
		uc_program_put(program);
	}

	printf("the handle goes away with its name\n");
	ucv_object_delete(uc_vm_scope_get(&vm), "ch");

	uc_vm_free(&vm);

	return 0;
}
```
```text
type declared: chan, lookup agrees
rendered as: '<chan ' then the pointer
asked for the wrong type: NULL
asked for the right type: the host's pointer
the slot it is kept in: where the pointer lives
type: resource
name: log0
bytes: 11
same handle: true
a method is not an own key: false
status=0
the handle goes away with its name
[released log0]
```

Read the last line and the one before it together: releasing the last reference to the value is what calls
`chan_free`, and it happens while the object that held it is being modified, not at some later sweep. A
resource is released the moment its reference count reaches zero, which is what makes a file handle written
by a script not outlive the name that held it, and it is also why a host that wants a handle to survive must
keep a reference of its own — the registry of chapter 42 being the place made for keeping one.

## The extended shape

The extended form puts the data and the value slots inside the value. This one keeps its counter in the
inline block, exposes a slot to the script through a native, and adds a method through its own instance
prototype:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

typedef struct {
	char label[8];
	size_t count;
} stat_t;

/* a slot reader, since a script has no accessor for slots of its own */
static uc_value_t *
statvalue(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *res = uc_fn_arg(0);
	uc_value_t *idx = uc_fn_arg(1);

	if (res == NULL || idx == NULL)
		return NULL;

	return ucv_get(ucv_resource_value_get(res, (size_t)ucv_to_integer(idx)));
}

static uc_value_t *
stat_note(uc_vm_t *vm, size_t nargs)
{
	stat_t *st = (stat_t *)uc_fn_thisval("stat");

	if (st == NULL)
		return NULL;

	return ucv_int64_new((int64_t)(++st->count));
}

static uc_value_t *
stat_label(uc_vm_t *vm, size_t nargs)
{
	stat_t *st = (stat_t *)uc_fn_thisval("stat");

	return ucv_string_new(st ? st->label : "(gone)");
}

/* reachable only through the instance prototype */
static uc_value_t *
stat_shout(uc_vm_t *vm, size_t nargs)
{
	(void) vm; (void) nargs;

	return ucv_string_new("COUNTED");
}

static const uc_function_list_t statmethods[] = {
	{ "note",  stat_note  },
	{ "label", stat_label }
};

static void
stat_free(void *data)
{
	stat_t *st = data;

	printf("[released %s after %zu notes]\n", st->label, st->count);
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_resource_type_t *type;
	uc_value_t *handle, *instanceproto;
	stat_t *data = NULL;
	uc_program_t *program;
	const char *code =
		"print('label: ', s.label(), '\\n');\n"
		"print('notes: ', s.note(), s.note(), s.note(), '\\n');\n"
		"print('slot 0: ', statvalue(s, 0), '\\n');\n"
		"print('instance prototype: ', s.shout(), '\\n');\n";

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	type = uc_type_declare(&vm, "stat", statmethods, stat_free);

	handle = ucv_resource_new_with_proto(&vm, type, (void **)&data, 1, sizeof(stat_t),
	                                     ucv_object_new(&vm));
	strcpy(data->label, "rx");

	/* one value slot, set from the host side */
	ucv_resource_value_set(handle, 0, ucv_string_new("a slot"));

	instanceproto = ucv_resource_proto_get(handle);
	ucv_object_add(instanceproto, "shout", ucv_cfunction_new("shout", stat_shout));
	printf("instance prototype: %s\n", ucv_typename(instanceproto));

	ucv_object_add(uc_vm_scope_get(&vm), "s", handle);
	uc_function_register(uc_vm_scope_get(&vm), "statvalue", statvalue);

	{
		uc_source_t *src = uc_source_new_buffer("stat.uc", strdup(code), strlen(code));

		program = uc_compile(&config, src, NULL);
		uc_source_put(src);

		if (program == NULL)
			return 1;

		printf("status=%d\n", (int)uc_vm_execute(&vm, program, NULL));
		uc_program_put(program);
	}

	printf("the slot from C: %s\n", ucv_to_string(&vm, ucv_resource_value_get(handle, 0)));
	printf("the name goes, the handle stays\n");
	ucv_object_delete(uc_vm_scope_get(&vm), "s");
	printf("and now it goes\n");
	ucv_put(handle);

	uc_vm_free(&vm);

	return 0;
}
```
```text
instance prototype: object
label: rx
notes: 123
slot 0: a slot
instance prototype: COUNTED
status=0
the slot from C: a slot
the name goes, the handle stays
[released rx after 3 notes]
and now it goes
```

`uc_fn_thisval` is what a method of an extended resource uses, since the data is the inline block and there
is no slot to take the address of. The instance prototype is an ordinary object the value carries in
addition to the type's, and the two chain: `note` and `label` come from the type and `shout` from the
instance. Only the constructors that are given a prototype set the flag that makes the slot exist, so
`ucv_resource_proto_set` on a value created by `ucv_resource_new_ex` answers false rather than adding the
slot. Releasing the name left the handle alive because the host still held a reference, and the release
callback ran when the host's own `ucv_put` finished the count.

## Value slots

Slots are ordinary `uc_value_t *` slots inside the value, numbered from zero, with the instance prototype in
a slot of its own at `UCV_RESOURCE_PROTO_IDX`. They are roots: the collector marks them, so a value
reachable only from a slot is not collected. `ucv_resource_value_set` consumes the value and releases
whatever was in the slot, the same rule as every other container mutator (chapter 41).

There is no script-visible accessor for them. `s[0]` does not reach slot zero; it is a member lookup on the
value, which finds nothing. The standard library exposes its own state through methods written in C for
the purpose, which is the shape of `statvalue` above.

Because the value accessors neither check the type of the value they were handed nor check the shape, a
`ucv_resource_value_set` on something that is not an extended resource reads a count from unrelated memory
and indexes by it. The discipline is on the host: reach for a slot only from a value you obtained as a
receiver or checked with `ucv_resource_data`.

Slots earn their keep when the resource has to hold on to script values. A watch object that runs a callback
is the smallest case, and it needs no data block at all:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static uc_resource_type_t *watchtype;

static uc_value_t *
watch_new(uc_vm_t *vm, size_t nargs)
{
	(void) nargs;

	/* no data block, one value slot */
	return ucv_resource_new_ex(vm, watchtype, NULL, 1, 0);
}

static uc_value_t *
watch_when(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *self = _uc_fn_this_res(vm);
	uc_value_t *cb = uc_fn_arg(0);

	return ucv_boolean_new(ucv_resource_value_set(self, 0, ucv_get(cb)));
}

static uc_value_t *
watch_fire(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *self = _uc_fn_this_res(vm);
	uc_value_t *cb = ucv_resource_value_get(self, 0);
	uc_value_t *arg = uc_fn_arg(0);

	if (cb == NULL)
		return ucv_int64_new(-1);

	/* the argument is read into a local before anything is pushed: uc_fn_arg
	   addresses from the top of the stack, so a push moves it (chapter 44) */
	uc_vm_stack_push(vm, ucv_get(cb));
	uc_vm_stack_push(vm, ucv_get(arg));

	if (uc_call(1) != EXCEPTION_NONE)
		return NULL;

	return uc_vm_stack_pop(vm);
}

static const uc_function_list_t watchmethods[] = {
	{ "when", watch_when },
	{ "fire", watch_fire }
};

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_program_t *program;
	const char *code =
		"let w = watch();\n"
		"print('armed: ', w.when(function(v) { return 'seen: ' + v; }), '\\n');\n"
		"print('fire: ', w.fire('boot'), '\\n');\n"
		"print('fire again: ', w.fire(42), '\\n');\n"
		"print('no slots of its own: ', keys(w), '\\n');\n";

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	watchtype = uc_type_declare(&vm, "watch", watchmethods, NULL);
	uc_function_register(uc_vm_scope_get(&vm), "watch", watch_new);

	{
		uc_source_t *src = uc_source_new_buffer("watch.uc", strdup(code), strlen(code));

		program = uc_compile(&config, src, NULL);
		uc_source_put(src);

		if (program == NULL)
			return 1;

		printf("status=%d\n", (int)uc_vm_execute(&vm, program, NULL));
		uc_program_put(program);
	}

	uc_vm_free(&vm);

	return 0;
}
```
```text
armed: true
fire: seen: boot
fire again: seen: 42
no slots of its own: 
status=0
```

The callback is a value the script owns and the resource keeps alive, and the resource is the only path to
it, so the pair lives and dies together. The receiver is `_uc_fn_this_res(vm)` in both methods, since a
method's first argument is its first *argument* rather than the object it was called on — getting that
wrong hands a closure to `ucv_resource_value_set`, which is the case the accessors do not check.

## The release callback

`type->free` is called with the data — the host's pointer for a plain resource, the inline block for an
extended one — after the slots have been released, and it is the only teardown hook there is. There is no
`__gc` metamethod and no finaliser a script can install (chapter 18), and `__delete__` is something else
entirely: the key-deletion hook of chapter 11. So whatever a resource must not leak goes in that callback,
and nothing else does.

For a plain resource the callback is where the host frees what it allocated, since the value never owned the
allocation's memory, only the pointer. For an extended resource the block is inside the value and goes with
it, so the callback is for what lives *through* the block: descriptors, `FILE *`, a library handle.

`persistent` is a bit of the extended header, set through `ucv_resource_persist_*` and consulted when the VM
is torn down: a persistent resource outlives the VM it belongs to rather than being released with it, which
is how a loadable module keeps a handle alive across the VMs its host cycles through. Chapter 48 has the
details, and nothing a script can see is affected by the bit.

## What a script can see

- `type(handle)` is `"resource"`; the type's *name* is not visible to the script, so a message that should
  name the kind has to come from a method.
- `==` compares handles by identity: two names for one handle are equal, and two handles for one host
  object are not, which is a reason to hand out one handle per object and let the script copy the name.
- Rendering is `<chan 0x55d9…>` — the type name and the address of the value, or `<chan (nil)>` when the
  value carries no data. `__tostring` is not consulted for a resource, nor anywhere else (chapter 9), so a
  handle that should print usefully gets a method that says what it is.
- `exists(handle, "write")` is false and `keys(handle)` is empty for a resource whose methods all come from
  the type's prototype, because those two look at own keys. Method calls resolve through the prototype
  chain either way.
- Assigning a member is permitted and is per-value: `handle.name = "x"` adds an own key that shadows a
  prototype member for that one handle, which is occasionally the quickest way to attach a label.

Resources are the right tool when the thing behind the value has a lifetime the script should not be able to
get wrong. For configuration and results, an object is cheaper, printable, and serialisable; for a descriptor
or a handle, an object is a leak with a name on it.
