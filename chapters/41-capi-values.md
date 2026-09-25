# Values in C

Every value a script manipulates, and every value a host passes to or receives from a script, is a
`uc_value_t *`. This chapter is the reference for that pointer: what it can point at, how to create and
read each kind of value, and — the part that takes the most getting used to — who is responsible for
freeing it.

## The representation

The public header defines `uc_value_t` as a bitfield struct:

```c
typedef struct uc_value {
	uint32_t type:4;
	uint32_t mark:1;
	uint32_t ext_flag:1;
	uint32_t refcount:26;
} uc_value_t;
```

That is the common header of heap-allocated values, but not every value is a pointer to one. ucode stores
small values **in the pointer itself**: the low two bits of the pointer are a type tag, and for some types
the remaining bits carry the value.

| Kind | Where it lives |
|------|----------------|
| `null` | the null pointer |
| `boolean` | tag `UC_BOOLEAN`, the value in bit 2 — there are exactly two such "pointers", `true` and `false` |
| small integers | tag `UC_INTEGER`, the number in the upper bits |
| strings up to `sizeof(void *) - 2` bytes | tag `UC_STRING`, the length in the upper bits of the first byte and the characters in the bytes after it |
| everything else | a heap allocation whose first word is the header above |

The consequences are practical rather than academic:

- `ucv_get()` and `ucv_put()` return immediately for null and for any tagged value — there is no reference
  count to touch, and calling them is free.
- Comparing two values by pointer equality is meaningful for booleans (there is only one `true`) but not
  for numbers in general, since the same number can be represented as an immediate integer, a heap
  integer, or a double.
- The `refcount` field is 26 bits wide. `ucv_get()` asserts it has not overflowed, which means a value may
  not be referenced more than 2^26 − 1 times — a limit that in practice only an assertion-free release
  build can sail past, and then silently.
- `ucv_is_marked()`, `ucv_set_mark()` and `ucv_clear_mark()` are the collector's bits; hosts have no reason
  to touch them.

Two helpers report the type, and they take the pointer, not a struct:

```c
uc_type_t  ucv_type(uc_value_t *uv);       /* UC_NULL, UC_INTEGER, ... */
const char *ucv_typename(uc_value_t *uv);  /* "null", "integer", ... */
```

`ucv_typename()` takes the value itself (not a `uc_type_t`) and returns the same name the script's `type()`
gives. Note that the enumeration in `include/ucode/types.h` contains types a script never sees directly —
`UC_UPVALUE`, `UC_PROGRAM`, `UC_SOURCE` — and that both signed and unsigned 64-bit integers report as
`UC_INTEGER`; `ucv_is_u64()` is what distinguishes them.

```c
#include <stdio.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static void
show(uc_vm_t *vm, const char *label, uc_value_t *v)
{
	char *s = ucv_to_string(vm, v);

	printf("%-14s type=%-2d name=%-8s value=%s\n", label, ucv_type(v), ucv_typename(v), s);

	free(s);
}

int main(void)
{
	uc_vm_t vm = { 0 };

	uc_vm_init(&vm, &config);

	show(&vm, "null", NULL);
	show(&vm, "true", ucv_boolean_new(true));
	show(&vm, "integer", ucv_int64_new(42));
	show(&vm, "big integer", ucv_int64_new(1LL << 53));
	show(&vm, "unsigned", ucv_uint64_new(1ULL << 63));
	show(&vm, "double", ucv_double_new(1.5));
	show(&vm, "string", ucv_string_new("hello"));
	show(&vm, "array", ucv_array_new(&vm));
	show(&vm, "object", ucv_object_new(&vm));

	printf("\nthe two booleans are one value: %d\n",
	       ucv_boolean_new(true) == ucv_boolean_new(false));
	printf("small integers are immediates:  %d\n",
	       ucv_int64_new(42) == ucv_int64_new(42));
	printf("the unsigned flag: %d, %d\n",
	       ucv_is_u64(ucv_uint64_new(1ULL << 63)), ucv_is_u64(ucv_int64_new(42)));
	printf("ucv_type(NULL) = %d, ucv_get(NULL) = %d\n", ucv_type(NULL), ucv_get(NULL) == NULL);

	uc_vm_free(&vm);

	return 0;
}
```
```text
null           type=0  name=null     value=null
true           type=2  name=boolean  value=true
integer        type=1  name=integer  value=42
big integer    type=1  name=integer  value=9007199254740992
unsigned       type=1  name=integer  value=9223372036854775808
double         type=4  name=double   value=1.5
string         type=3  name=string   value=hello
array          type=5  name=array    value=[ ]
object         type=6  name=object   value={ }

the two booleans are one value: 0
small integers are immediates:  1
the unsigned flag: 1, 0
ucv_type(NULL) = 0, ucv_get(NULL) = 1
```

## Ownership

Reference counting is manual, and the API is consistent about one thing: **a function that creates a value
gives you a reference you own; a function that fetches a value out of somewhere else gives you a borrowed
pointer you must not release.** The two escaping rules are that anything named
`ucv_get`/`ucv_put`, and the handful of functions documented below as returning a new reference, behave
the other way.

| You receive a **new** reference (you must eventually `ucv_put`) from | You receive a **borrowed** reference (do not `ucv_put`) from |
|---|---|
| `ucv_boolean_new`, `ucv_int64_new`, `ucv_uint64_new`, `ucv_double_new`, `ucv_string_new`, `ucv_string_new_length`, `ucv_stringbuf_finish` | `ucv_array_get`, `ucv_object_get`, `ucv_property_get` |
| `ucv_array_new`, `ucv_array_new_length`, `ucv_object_new`, `ucv_regexp_new` | `uc_fn_arg`, `uc_fn_this`, `uc_vm_stack_peek` |
| `ucv_cfunction_new`, `ucv_closure_new`, `ucv_resource_new` | `ucv_prototype_get`, `ucv_resource_data` |
| `ucv_array_pop`, `ucv_array_shift` | `ucv_object_foreach`'s `val`, and `ucv_array_sort` comparator arguments |
| `uc_vm_stack_pop`, `uc_vm_invoke`, `uc_vm_execute`'s `retval` | the `scope` returned by `uc_vm_scope_get` |
| `ucv_to_string`, `ucv_to_jsonstring`, `ucv_to_number`, `ucv_key_set`'s return | `uc_vm_exception_object`'s return — see chapter 46 |
| `ucv_from_json` | |

The container mutators **take ownership of the value you hand in**, on success:

| Call | Returns | On failure |
|------|---------|-----------|
| `ucv_array_push(array, v)` | `v` | `NULL` for a non-array or a constant array — `v` is still yours |
| `ucv_array_set(array, idx, v)` / `ucv_array_unshift(array, v)` | `true` | `false` — `v` is still yours |
| `ucv_object_add(object, key, v)` | `true` | `false` — `v` is still yours |
| `ucv_prototype_set(value, proto)` | `true` | `false` if `proto` is not an object — `proto` is still yours |

```c
ucv_object_add(scope, "iface", ucv_string_new("br0"));   /* the scope owns the string now */
```

`ucv_key_set()` is the one function that runs the other way, and the header says so: it *retains* the
value it stores and *returns a reference to it*. So the value you pass is not consumed, and what comes
back must be released:

<!-- check: skip -->
```c
uc_value_t *rv = ucv_key_set(&vm, obj, key, val);   /* borrows key and val */

if (rv)
	ucv_put(rv);                                    /* the returned reference is yours */
```

### Replacing what is already stored

Every mutator that overwrites a slot releases the value that was in it, so the replaced value is freed if
the container held its last reference:

| Call | Consumes the new value | Releases the previous value | Safe when the new value is the one being replaced |
|------|------------------------|-----------------------------|---------------------------------------------------|
| `ucv_array_set(array, idx, v)` | yes | yes, when `idx` is inside the array | no |
| `ucv_object_add(object, key, v)` | yes | yes, when the key existed | no |
| `ucv_resource_value_set(resource, idx, v)` | yes | yes | no |
| `ucv_prototype_set(value, proto)` | yes | yes, the previous prototype | no |
| `ucv_key_set(vm, scope, key, v)` | no, it borrows | yes, through the paths above | yes |
| `ucv_array_push`, `ucv_array_unshift` | yes | nothing to release | — |
| `ucv_array_delete`, `ucv_object_delete` | — | yes, the removed values | — |

The two columns that matter together are the last two. The direct mutators release the old value *before*
they store the new one and they take no reference of their own on the way in, so a value that the container
itself is the last holder of is freed during the call and then stored anyway:

```c
uc_value_t *v = ucv_array_get(a, 0);      /* borrowed; the array may hold the only reference */

ucv_array_set(a, 0, v);                   /* releases v, then stores the released pointer */
```

AddressSanitizer, built against `build-asan`, reports the resulting fault as
`attempting double-free on 0x...` inside `ucv_free()`, on the release that follows. The same shape reaches
`ucv_object_add()` through `ucv_object_get()`. `ucv_key_set()` is not exposed to it, because it takes its
own reference to the value before the overwrite happens — which is the pattern to follow by hand when a
store might replace the very value being stored:

```c
ucv_object_add(o, "same", ucv_get(v));    /* the extra reference keeps it alive across the put */
```

A script cannot reach this: `a[0] = a[0]` goes through `ucv_key_set()`, which holds the reference described
above.

`ucv_put(NULL)` is a no-op, so a destructor chain can release unconditionally.

## Scalars

| Type | Constructor | Accessor | Notes |
|------|-------------|----------|-------|
| boolean | `ucv_boolean_new(bool)` | `ucv_boolean_get(v)` | returns one of two constant values |
| signed integer | `ucv_int64_new(int64_t)` | `ucv_int64_get(v)` | `errno` is cleared, then set on out-of-range conversions |
| unsigned integer | `ucv_uint64_new(uint64_t)` | `ucv_uint64_get(v)` | `ucv_is_u64(v)` tells the two apart |
| double | `ucv_double_new(double)` | `ucv_double_get(v)` | |
| string | `ucv_string_new(const char *)`, `ucv_string_new_length(const char *, size_t)` | `ucv_string_get(v)`, `ucv_string_length(v)` | the length form is binary safe |
| regexp | `ucv_regexp_new(src, icase, newline, global, &err)` | — | `err` receives a `malloc`ed `regcomp()` message on failure |

An accessor called on the wrong type does not raise. It clears `errno`, then reports the failure its own
way, and the answer differs per accessor:

| Accessor | Wrong type | Out of range |
|----------|-----------|--------------|
| `ucv_int64_get`, `ucv_uint64_get` | `errno = EINVAL`, returns `0` | `errno = ERANGE`, returns the clamped `INT64_MIN`/`INT64_MAX`/`0` |
| `ucv_double_get` | `errno = EINVAL`, returns NaN | `errno = ERANGE` for an integer beyond 2^53, value returned unchanged |
| `ucv_string_get` | returns `NULL`, `errno` untouched | — |
| `ucv_boolean_get` | returns `false`, `errno` untouched | — |
| `ucv_string_length` | returns `0` | — |

A host that needs to complain should check `ucv_type()` first — which is what the standard library does
before raising its own type errors — and a host that reads `errno` must read it *after* the call, not pass
it as a companion argument to `printf()`, whose argument order is unspecified.

`ucv_string_get` is a macro that takes the **address** of its argument (`(uc_value_t **)&uv`), because
short strings live in the pointer. The practical effect is that its argument must be a `uc_value_t *`
variable, not an expression:

```c
uc_value_t *v = ucv_object_get(o, "name", NULL);

printf("%s\n", ucv_string_get(v));        /* fine */
printf("%s\n", ucv_string_get(ucv_object_get(o, "name", NULL)));   /* does not compile */
```

> **A ucode string is a length, not a C string.** `ucv_string_length()` is authoritative; the bytes may
> contain NULs, and `ucv_string_new_length()` copies exactly `length` bytes without appending a
> terminator. In the current implementation the byte after the characters does happen to be zero — heap
> strings are allocated with `xcalloc()` plus one spare byte, and the short strings stored inside the
> pointer word have zeros in the remaining bytes — so `ucv_string_get()` usually works where a C string is
> expected. Do not depend on it. When calling into C, copy:
>
> ```c
> char *c = strndup(ucv_string_get(v), ucv_string_length(v));
> ```
>
> Strings are immutable by convention. Although `ucv_string_get()` hands out a writable pointer, changing
> the bytes changes every holder of that value at once; build a new string instead.

To build a string incrementally, use the string buffer, which is a `uc_stringbuf_t` (json-c's `printbuf`)
that begins life pre-filled with an empty string header so that finishing it is cheap:
```c
uc_stringbuf_t *ucv_stringbuf_new(void);
void ucv_stringbuf_append(uc_stringbuf_t *, const char *literal);   /* string literal only */
void ucv_stringbuf_addstr(uc_stringbuf_t *, const char *str, size_t len);
void ucv_stringbuf_printf(uc_stringbuf_t *, const char *fmt, ...);
uc_value_t *ucv_stringbuf_finish(uc_stringbuf_t *);                  /* frees the buffer, owns the result */
```

`ucv_stringbuf_append()` takes a string literal (the macro measures it with `sizeof`), `ucv_stringbuf_addstr()`
takes a pointer and a length, and `ucv_stringbuf_printf()` is a macro onto json-c's `sprintbuf()` — so a host
using the buffer must link json-c as well as ucode: `-lucode -ljson-c`.

```c
//! libs: json-c

#include <errno.h>
#include <stdio.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *s;
	uc_stringbuf_t *buf;
	double d;
	int64_t n;
	const char *data = "a\0b\0c";

	uc_vm_init(&vm, &config);

	s = ucv_string_new_length(data, 4);
	printf("binary string: length=%zu, bytes equal=%d\n",
	       ucv_string_length(s), memcmp(ucv_string_get(s), data, 4) == 0);
	ucv_put(s);

	buf = ucv_stringbuf_new();
	ucv_stringbuf_append(buf, "ifname=");
	ucv_stringbuf_printf(buf, "%s-%d", "lan", 1);
	ucv_stringbuf_addstr(buf, "!", 1);

	s = ucv_stringbuf_finish(buf);
	printf("buffer: %s\n", ucv_to_string(&vm, s));
	ucv_put(s);

	s = ucv_string_new("42");
	n = ucv_int64_get(s);
	printf("int64 of a string: %ld, errno: %d\n", (long)n, errno);

	d = ucv_double_get(s);
	printf("double of a string: %f, errno: %d\n", d, errno);

	uc_vm_free(&vm);

	return 0;
}
```
```text
binary string: length=4, bytes equal=1
buffer: ifname=lan-1!
int64 of a string: 0, errno: 22
double of a string: nan, errno: 22
```

### Turning values into numbers

`ucv_to_number(v)` returns a **new** numeric value: integers stay integers, doubles stay doubles, `null`
becomes `0`, booleans become `0` or `1`, and a string is parsed as a number — decimal, or hexadecimal with
an `0x` prefix, or `null` when it does not parse at all. Non-scalars such as arrays have no numeric
value and also yield `null`. Three inline helpers wrap it for the common cases, giving `0` where the
conversion failed:

```c
uc_value_t *ucv_to_number(uc_value_t *v);
double   ucv_to_double(uc_value_t *v);
int64_t  ucv_to_integer(uc_value_t *v);
uint64_t ucv_to_unsigned(uc_value_t *v);
```

```c
#include <stdio.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	const char *inputs[] = { "42", "3.9", "  7abc", "abc", "", "0x10" };
	size_t i;

	uc_vm_init(&vm, &config);

	printf("ucv_to_number:");

	for (i = 0; i < sizeof(inputs) / sizeof(*inputs); i++) {
		uc_value_t *n = ucv_to_number(ucv_string_new(inputs[i]));
		char *s = ucv_to_string(&vm, n);

		printf("  [%s]=%s/%s", inputs[i], ucv_typename(n), s);

		free(s);
		ucv_put(n);
	}

	printf("\nnull=%d true=%d array=%d\n",
	       (int)ucv_to_integer(NULL), (int)ucv_to_integer(ucv_boolean_new(true)),
	       (int)(ucv_to_number(ucv_array_new(&vm)) == NULL));

	uc_vm_free(&vm);

	return 0;
}
```
```text
ucv_to_number:  [42]=integer/42  [3.9]=double/3.9  [  7abc]=null/null  [abc]=null/null  []=integer/0  [0x10]=integer/16
null=0 true=1 array=1
```

## Arrays

```c
uc_value_t *ucv_array_new(uc_vm_t *vm);
uc_value_t *ucv_array_new_length(uc_vm_t *vm, size_t len);
size_t      ucv_array_length(uc_value_t *array);
uc_value_t *ucv_array_get(uc_value_t *array, size_t index);         /* borrowed, NULL if out of range */
uc_value_t *ucv_array_push(uc_value_t *array, uc_value_t *value);   /* owns value, returns it or NULL */
bool        ucv_array_set(uc_value_t *array, size_t index, uc_value_t *value);
uc_value_t *ucv_array_pop(uc_value_t *array);
uc_value_t *ucv_array_shift(uc_value_t *array);
bool        ucv_array_unshift(uc_value_t *array, uc_value_t *value);
bool        ucv_array_delete(uc_value_t *array, size_t index, size_t count);
void        ucv_array_sort(uc_value_t *array, int (*cmp)(const void *, const void *));
void        ucv_array_sort_r(uc_value_t *array, int (*cmp)(uc_value_t *, uc_value_t *, void *), void *ud);
```

Arrays and objects created with a `vm` argument are linked into that VM's list of live containers, which
is also the inventory the cycle collector walks (chapter 18) and the counter behind
`vm->alloc_refs` and `gc_interval`. Two consequences:

- the VM must already have been passed to `uc_vm_init()`. A merely declared `uc_vm_t vm = { 0 };` has a
  null list head, and creating an array or an object through it faults immediately inside `ucv_ref()`;
- passing `NULL` instead of a VM is supported and creates a container that belongs to no VM, invisible to
  the collector's cycle scan. That is right for a temporary you release yourself, and wrong for anything
  that may take part in a reference cycle.

Setting an index past the end grows the array and leaves **holes**, which are `NULL` entries indistinguishable
from stored nulls when read back with `ucv_array_get()`. Out-of-range reads return `NULL` rather than
failing.

`ucv_array_sort()` takes a `qsort()`-style comparator — the elements it hands your comparison function are
pointers *to* the array's `uc_value_t *` slots, so a comparator starts with a double indirection. The
`_r` variant is friendlier: it passes the values directly plus a user pointer, and it is the one to use if
the comparison needs a VM (for calling a script-supplied comparator, say). Note that neither variant runs
the `__lt__` metamethod; the script-level `sort()` function does.

```c
#include <stdio.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static int
by_length(const void *pa, const void *pb)
{
	uc_value_t *a = *(uc_value_t **)pa, *b = *(uc_value_t **)pb;

	return (int)ucv_string_length(a) - (int)ucv_string_length(b);
}

static int
by_name(uc_value_t *a, uc_value_t *b, void *ud)
{
	bool descending = *(bool *)ud;

	return descending ? strcmp(ucv_string_get(b), ucv_string_get(a))
	                  : strcmp(ucv_string_get(a), ucv_string_get(b));
}

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *a, *tmp;
	bool descending = true;

	uc_vm_init(&vm, &config);

	a = ucv_array_new(&vm);
	ucv_array_push(a, ucv_string_new("ccc"));
	ucv_array_push(a, ucv_string_new("a"));
	ucv_array_push(a, ucv_string_new("bb"));

	ucv_array_sort(a, by_length);
	printf("by length: %s\n", ucv_to_string(&vm, a));

	ucv_array_sort_r(a, by_name, &descending);
	printf("by name:   %s\n", ucv_to_string(&vm, a));

	ucv_array_set(a, 5, ucv_boolean_new(true));
	printf("after set(5): length=%zu get(3)=%s get(5)=%s get(99)=%s\n",
	       ucv_array_length(a), ucv_typename(ucv_array_get(a, 3)),
	       ucv_typename(ucv_array_get(a, 5)), ucv_typename(ucv_array_get(a, 99)));

	tmp = ucv_array_pop(a);
	printf("pop: %s, length=%zu\n", ucv_typename(tmp), ucv_array_length(a));
	ucv_put(tmp);

	tmp = ucv_array_shift(a);
	printf("shift: %s, length=%zu\n", ucv_typename(tmp), ucv_array_length(a));
	ucv_put(tmp);

	free(ucv_to_string(&vm, a));
	ucv_put(a);
	uc_vm_free(&vm);

	return 0;
}
```
```text
by length: [ "a", "bb", "ccc" ]
by name:   [ "ccc", "bb", "a" ]
after set(5): length=6 get(3)=null get(5)=boolean get(99)=null
pop: boolean, length=5
shift: string, length=4
```

*(The `printf` calls above leak the string `ucv_to_string()` returns; that is the one shortcut a throwaway
example takes.)*

## Objects

```c
uc_value_t *ucv_object_new(uc_vm_t *vm);
size_t      ucv_object_length(uc_value_t *object);
uc_value_t *ucv_object_get(uc_value_t *object, const char *key, bool *present);
bool        ucv_object_add(uc_value_t *object, const char *key, uc_value_t *value);
bool        ucv_object_delete(uc_value_t *object, const char *key);
void        ucv_object_sort(uc_value_t *object, int (*cmp)(const void *, const void *));
void        ucv_object_sort_r(uc_value_t *object,
                              int (*cmp)(const char *, uc_value_t *, const char *, uc_value_t *, void *),
                              void *ud);
```

`ucv_object_get()` needs the `present` pointer. A stored `null` and a missing key both come back as
`NULL`, and only `*present` tells them apart; pass `NULL` for the third argument if you do not care.
Object keys are C strings; to use an arbitrary ucode value as a key, go through `ucv_key_get()` below.

Iteration is the `ucv_object_foreach(object, key, val)` macro. It declares `key` and `val` itself, so it
cannot be used twice in the same scope, and it gives you a borrowed `val`:

```c
ucv_object_foreach(scope, name, value) {
	printf("%s = %s\n", name, ucv_typename(value));
}
```

`ucv_object_get()` looks at **own keys only**. `ucv_property_get(object, key)` walks the prototype chain
instead, and is the function behind "read this property the way a script would" for a plain object:

```c
#include <stdio.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *o, *proto, *tmp;
	bool present;

	uc_vm_init(&vm, &config);

	o = ucv_object_new(&vm);
	proto = ucv_object_new(&vm);

	ucv_object_add(o, "name", ucv_string_new("lan"));
	ucv_object_add(o, "up", NULL);
	ucv_object_add(proto, "type", ucv_string_new("bridge"));

	tmp = ucv_object_get(o, "name", &present);
	printf("own key:    %s (present=%d)\n", ucv_typename(tmp), present);

	tmp = ucv_object_get(o, "up", &present);
	printf("stored null:%s (present=%d)\n", ucv_typename(tmp), present);

	tmp = ucv_object_get(o, "down", &present);
	printf("missing:    %s (present=%d)\n", ucv_typename(tmp), present);

	ucv_prototype_set(o, proto);   /* the object owns `proto` from here on */

	printf("object_get through prototype: present=%d\n",
	       ucv_object_get(o, "type", &present) != NULL || present);
	printf("property_get through prototype: %s\n", ucv_typename(ucv_property_get(o, "type")));

	printf("iterating: ");
	ucv_object_foreach(o, key, val) {
		printf("%s=%s ", key, ucv_typename(val));
	}
	printf("\n");

	printf("rendered: %s\n", ucv_to_string(&vm, o));

	free(ucv_to_string(&vm, o));
	ucv_put(o);
	uc_vm_free(&vm);

	return 0;
}
```
```text
own key:    string (present=1)
stored null:null (present=1)
missing:    null (present=0)
object_get through prototype: present=0
property_get through prototype: string
iterating: name=string up=null 
rendered: { "name": "lan", "up": null }
```

Note that `ucv_prototype_set()` consumes the prototype reference, so the example does not release `proto`
separately; releasing it as well frees it while the object still refers to it, and the damage surfaces
much later as an unrelated crash in `malloc()`.

Prototypes may be attached to objects and arrays (`ucv_prototype_set`, `ucv_prototype_get`) and the value
stored must be an object. Script-visible behaviour, including the `__get__`-style metamethods and the
dispatching accessors, is chapter 12 for the language side and the next section for the C side.

## Generic key access

The `ucv_key_*` family is what the VM itself uses for `a[b]`, and it is the right choice for a host that
has a `uc_value_t *` key rather than a C string, or that wants script semantics — including the `__get__`,
`__set__` and `__delete__` metamethods — to apply:

```c
uc_value_t *ucv_key_get(uc_vm_t *vm, uc_value_t *scope, uc_value_t *key);
uc_value_t *ucv_key_set(uc_vm_t *vm, uc_value_t *scope, uc_value_t *key, uc_value_t *value);
bool        ucv_key_delete(uc_vm_t *vm, uc_value_t *scope, uc_value_t *key);

uc_value_t *ucv_key_rawget(uc_vm_t *vm, uc_value_t *scope, uc_value_t *key);
uc_value_t *ucv_key_rawset(uc_vm_t *vm, uc_value_t *scope, uc_value_t *key, uc_value_t *value);
bool        ucv_key_rawdelete(uc_vm_t *vm, uc_value_t *scope, uc_value_t *key);
```

Own keys and numeric array indices win over metamethods, and the metamethods are the fallback; with a
`NULL` `vm` nothing is dispatched. The `raw` variants are the escape hatch a `__set__` implementation
needs to reach the storage beneath itself instead of recursing. `ucv_key_set()` retains the value it
stores and returns a new reference to it, or `NULL` on failure; the others return borrowed references.

## Truth, equality and ordering

```c
bool ucv_is_truish(uc_value_t *v);
bool ucv_is_equal(uc_value_t *a, uc_value_t *b);
bool ucv_compare(int how, uc_value_t *a, uc_value_t *b, int *deltap);
```

`ucv_is_truish()` implements the script's notion of truth: numbers are false at zero and — unlike most
languages — also false at NaN, strings are false when empty, and arrays and objects are **always true**,
empty or not.

`ucv_is_equal()` is a strict, type-exact comparison: different types are never equal, so `ucv_is_equal()`
says no for the integer `1` and the double `1.0` even though the script's `==` says yes. Use it when you
want identity in the sense of chapter 6's `===`.

`ucv_compare()` is the general comparison the interpreter itself uses — it applies the numeric coercion of
`ucv_to_number()`, compares strings bytewise, compares two same-typed non-scalars by address, and writes
`-1`, `0` or `1` into `*deltap` (or `2` when an operand has no numeric value, in which case every
comparison but `!=` comes out false). Its `how` argument is however one of the VM's internal instruction
opcodes (`I_EQ`, `I_NE`, `I_LT`, …), which are defined in `ucode/internal/vm.h`, a header that is not
installed. Treat `ucv_compare()` as effectively internal: convert the operands with `ucv_to_number()` and
compare, or use `ucv_is_equal()`.

## Rendering and conversion

```c
char *ucv_to_string(uc_vm_t *vm, uc_value_t *value);            /* malloc'ed, caller frees */
char *ucv_to_jsonstring(uc_vm_t *vm, uc_value_t *value);        /* malloc'ed, caller frees */
char *ucv_to_jsonstring_formatted(uc_vm_t *vm, uc_value_t *value, char indent, size_t level);
void  ucv_to_stringbuf_formatted(uc_vm_t *vm, uc_stringbuf_t *buf, uc_value_t *value,
                                 size_t level, char indent, size_t width);
```

`ucv_to_string()` renders a value the way `print()` would, and it is the quickest way to get something
loggable out of the interpreter; it is the function behind the output of every example in this chapter.
The JSON variants mirror the `%J` conversion of chapter 15, including the same indentation conventions:
pass `'\t'` for tab indentation, `' '` for spaces with the width in `level`, or `'\1'` for the compact
single-line form the macros use.

Because `libucode` itself is built against json-c, hosts that already speak json-c can convert without an
intermediate string. `ucv_to_json()` returns a **new** `json_object` you own, and `ucv_from_json()` reads a
`json_object` you keep owning:

```c
json_object *ucv_to_json(uc_value_t *value);
uc_value_t  *ucv_from_json(uc_vm_t *vm, json_object *jso);
```

```c
//! libs: json-c

#include <stdio.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_vm_t vm = { 0 };
	uc_value_t *v, *back;
	json_object *jso;
	char *s;

	uc_vm_init(&vm, &config);

	v = ucv_object_new(&vm);
	ucv_object_add(v, "ifname", ucv_string_new("lan"));
	ucv_object_add(v, "mtu", ucv_int64_new(1500));
	ucv_object_add(v, "trunk", ucv_array_new(&vm));

	jso = ucv_to_json(v);
	printf("as json: %s\n", json_object_to_json_string(jso));
	json_object_put(jso);

	back = ucv_from_json(&vm, json_tokener_parse("{\"ports\":[1,2],\"up\":true}"));
	s = ucv_to_string(&vm, back);
	printf("from json: %s\n", s);

	free(s);
	ucv_put(back);
	ucv_put(v);
	uc_vm_free(&vm);

	return 0;
}
```
```text
as json: { "ifname": "lan", "mtu": 1500, "trunk": [ ] }
from json: { "ports": [ 1, 2 ], "up": true }
```

A program that names these two functions must link json-c as well as ucode
(`-lucode -ljson-c`); for anything else the library's own json-c dependency stays hidden.

## Functions, and the rest

```c
uc_value_t *ucv_cfunction_new(const char *name, uc_cfn_ptr_t fn);   /* a native function */
bool        ucv_is_callable(uc_value_t *v);
bool        ucv_is_arrowfn(uc_value_t *v);
bool        ucv_is_scalar(uc_value_t *v);
uc_value_t *ucv_metamethod_lookup(uc_value_t *v, const char *name);
```

`ucv_is_callable()` is true for closures and native functions, and also for any object, array or resource
whose prototype chain provides a `__call__` *function* — the check inspects the type of that method, so a
non-callable value stored under `__call__` does not make the value callable.
`ucv_metamethod_lookup()` walks that chain and returns the first non-null value found under the name: a
function, for invocation, or an object, for delegation, so a caller that means to invoke checks
`ucv_is_callable()` on the result first. It looks at the prototype chain only, not at the value's own keys,
and it does not honour `__call__` itself; it is how the runtime finds `__get__`, `__set__` and friends
(chapter 12), and `__len__` and `__tostring__`. A closure over an already-compiled script function is built
by the internal `ucv_closure_new()`, declared in `include/ucode/internal/types.h` and hidden; the public
route to a script-defined function is a lookup in the global scope, and the route to a program's entry
function is `uc_program_main()` (chapter 43). Chapter 44 deals with writing the functions; chapter 45 with
`ucv_resource_*`, which have a lifetime model of their own.

Two remaining groups are worth knowing by name:

- `ucv_is_constant()` / `ucv_set_constant()` flag an array or object as a compile-time constant. Literals
  in a compiled program carry the flag, and mutation attempts on them fail — `ucv_array_push()` returns
  `NULL` and `ucv_object_add()` returns `false` — rather than corrupting a value shared between runs.
  Untagging a value you built yourself is legitimate; untagging a program's literal is not.
- `ucv_gc(uc_vm_t *vm)` runs the cycle collector now instead of at its own threshold, the same call behind
  the script-level `gc()` of chapter 18.
