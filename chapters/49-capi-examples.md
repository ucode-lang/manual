# The six example programs

Source files referenced in this chapter: `examples/execute-string.c`,
`examples/execute-file.c`, `examples/native-function.c`,
`examples/exception-handler.c`, `examples/state-reuse.c`, `examples/state-reset.c`,
`examples/CMakeLists.txt`, `main.c`.

The tree carries six small host programs under `examples/`, and they are the shortest paths that exercise
the parts of the library an embedder really uses. Between them they answer five questions — how to run a
string, how to run a file, how to give scripts a C function, how to see a failure, and what happens to the
variables of a program that runs more than once — and two more that are about what not to do. All six are
under one generic build rule:

```cmake
FILE(GLOB examples "*.c")
FOREACH(example ${examples})
  GET_FILENAME_COMPONENT(example ${example} NAME_WE)
  SET(CLI_SOURCES main.c)
  ADD_EXECUTABLE(${example} ${example}.c)
  TARGET_LINK_LIBRARIES(${example} libucode ${json})
ENDFOREACH(example)
```

Every `.c` file in the directory becomes a program linked against `libucode` and json-c, which is why none of
them has a build file of its own, and why `examples/execute-string.c` can carry its recipe in a comment:

```c
/* Build with  gcc -o execute-string -lucode execute-string.c */
```

That comment describes out-of-tree builds correctly. Building all six outside the tree against
nothing but `-lucode` succeeds, which confirms two things: every name any example uses is visible to an ordinary
link — none carries hidden linkage attributes making it unavailable across shared objects — and json-c does not
have to be mentioned even though several of them call straight through into json-c code via
`ucv_to_jsonstring_formatted()`, which resolves into a routine living inside `libucode` proper instead of
needing the underlying json-c object file to sit on its own command line.

```response
execute-string     links with -lucode only
execute-file       links with -lucode only
native-function    links with -lucode only
exception-handler  links with -lucode only
state-reuse        links with -lucode only
state-reset        links with -lucode only
```

What is behind it is recorded in the shared object itself. `readelf` lists the dependencies recorded in the
library, and those entries name the versioned shared objects directly:

```console
$ cc -std=gnu11 examples/exception-handler.c -o exception-handler -L build -lucode \
      -Wl,-rpath,"$PWD"/build
$ readelf --dynamic build/libucode.so.0 | grep NEEDED
 0x0000000000000001 (NEEDED)             Shared library: [libjson-c.so.5]
 0x0000000000000001 (NEEDED)             Shared library: [libm.so.6]
 0x0000000000000001 (NEEDED)             Shared library: [libc.so.6]
 0x0000000000000001 (NEEDED)             Shared library: [ld-linux-x86-64.so.2]
$ ldd exception-handler | awk '{print $1}' | sort | head -5
/lib64/ld-linux-x86-64.so.2
libc.so.6
libjson-c.so.5
libm.so.6
libucode.so.0
```

`ldd` resolves transitive requirements and prints what finally populates the address space; no separate mention
of json-c or math is required. A system whose installed layout omits versioned `.so.N` files may need different
specification (chapter 40), but these programs need nothing extra.
If a host needs to name json-c explicitly anyway, chapter 40 explains how requesting that behaves.

Three decisions are common to all six, and each one of them is a choice a real host has to make as well:

```c
static uc_parse_config_t config = {
	.strict_declarations = false,
	.lstrip_blocks = true,
	.trim_blocks = true
};
```

* The configuration is one static object used by every call. It holds no state between compilations, so one
  per program is enough.
* `strict_declarations` is off. Some example assigns to a name it has not declared, and with the flag on, the
  compile would have refused it.
* `raw_mode` is left at false, which is the part most likely to cost an afternoon. With a zeroed field the
  parser compiles **templates** (chapter 16), not scripts. Every program below is therefore wrapped in
  `{% ... %}`, which makes it template text whose only statement block happens to be the whole program. The
  alternative is `.raw_mode = true` and plain script source; you will want that whenever the host is a runner
  rather than a page generator, and the later section headed What the two modes do to a source measures the consequences directly.

The skeleton all six follow is the reference order of chapter 40, minus the module path when no
module is loaded: create the source, compile it, release the source, check the program, initialise the VM,
load the standard library, add anything of the host's own to the scope, run, branch on the status, release the
program, release the VM.

## Running a string: `execute-string`

The interesting part is the source text itself. A C string literal holding a program is miserable to read, so
the example defines a stringify helper and writes the program as it would appear in a file:

```c
#define MULTILINE_STRING(...) #__VA_ARGS__

static const char *program_code = MULTILINE_STRING(
	{%
		function add(a, b) {
			c = a + b;

			return c;
		}

		result = add(x, y);

		printf('%d + %d is %d\n', x, y, result);

		return result;
	%}
);
```

Two properties of that macro are worth carrying into your own host. Because arguments keep their commas, the
wrapper is variadic (`...`) and the stringification is of `__VA_ARGS__`; and because a stringifier also keeps
whitespace, the program survives into the binary with its layout intact. What does not survive is any quote
style the language needs but the C literal eats: comments written the C way inside such a wrapper would end
the macro, which is one more reason the examples' embedded programs are brief.

From there the flow is the ordinary one. Note the sequence around the compile, since it is where ownership
changes hands:

```c
	/* create a source buffer containing the program code */
	uc_source_t *src = uc_source_new_buffer("my program", strdup(program_code), strlen(program_code));

	/* compile source buffer into function */
	char *syntax_error = NULL;
	uc_program_t *program = uc_compile(&config, src, &syntax_error);

	/* release source buffer */
	uc_source_put(src);
```

The buffer is given away by copying it into the parse and released right after the compile, before the
program is even tested; the syntax error message is a malloc'd string owned by whoever asks for it, hence the
`free()` on the failure path. The name handed to `uc_source_new_buffer()`, here `"my program"`, is what any
later report will print instead of a filename. It is also the `filename` value in the frames of any stack trace
the program raises, as the failing run under *Watching a failure* shows.

Two values are then put into the scope before the run, which is the standard way to pass data into a program
with no arguments of its own:

```c
	ucv_object_add(uc_vm_scope_get(&vm), "x", ucv_int64_new(123));
	ucv_object_add(uc_vm_scope_get(&vm), "y", ucv_int64_new(456));
```

and the run's outcome is dispatched across the whole set of statuses, with the exit code extracted from the
returned value:

```c
	case STATUS_EXIT:
		exit_code = (int)ucv_int64_get(last_expression_result);
```

That is one of the two places in the six where the rule that "`STATUS_EXIT` gives the exit code back in the
value slot" appears in working code. The way `case ERROR_COMPILE:` sets 1 while `ERROR_RUNTIME` sets 2
shows the other half of the same care: the two failures are distinct conditions a supervisor may treat
differently. Running it gives the arithmetic and the return value:

```console
$ ./build/examples/execute-string
123 + 456 is 579
Program finished successfully.
Function return value is 579
```

## Running a file: `execute-file`

Eleven lines of difference separate this program from the last one, and those eleven are all the machinery a
runner needs:

```c
	if (argc != 2) {
		fprintf(stderr, "Usage: %s sourcefile.uc\n", argv[0]);

		return 1;
	}

	/* create a source buffer from the given input file */
	uc_source_t *src = uc_source_new_file(argv[1]);

	/* check if source file could be opened */
	if (!src) {
		fprintf(stderr, "Unable to open source file %s\n", argv[1]);

		return 1;
	}
```

`uc_source_new_file()` mmaps or reads the file and returns nothing when the path cannot be opened — the one
failure mode the program tests for, and it reports it before touching a VM. After that point the program is
word for word `execute-string`: the same configuration, the same `"x"` and `"y"`, the same switch over the
four statuses. Which means the three cases beyond `STATUS_OK` can be seen in one program instead of six, and
a missing path is enough to bring out the first of them:

```console
$ ./build/examples/execute-file /tmp/no-such-file.uc
Unable to open source file /tmp/no-such-file.uc
$ echo $?
1
```

Feeding it a real file shows the wiring through to the value slot, using a source written with the
configuration the program actually compiled under:

```console
$ cat /tmp/handler-demo.uc
print("file says: ", x + y, "\n");
return x * y;
$ ./build/examples/execute-file /tmp/handler-demo.uc
print("file says: ", x + y, "\n");
return x * y;
Program finished successfully.
Function return value is null
```

The first line is the puzzle this section exists for. Under the default configuration the file's contents are
template text, so the whole program is printed verbatim as text to emit and none of it is executed; the
return value is absent for exactly that reason. With `raw_mode` set, the same binary treats the same file as
a program:

```console
$ ./rawmode /tmp/handler-demo.uc
file says: 579
Program finished successfully.
Function return value is 56088
```

The one change made to produce that second binary was inserting `.raw_mode = true,` into the configuration
initialiser; the section headed *What the two modes do to a source* measures the same contrast directly instead
of relying on the shipped binaries.

## Giving scripts a C function: `native-function`

Here the program's reason for existing is the two native functions, and they are the two shapes nearly every
native binding turns out to be — one fixed-arity and one variadic:

```c
static uc_value_t *
multiply_two_numbers(uc_vm_t *vm, size_t nargs)
{
	uc_value_t *x = uc_fn_arg(0);
	uc_value_t *y = uc_fn_arg(1);

	return ucv_double_new(ucv_to_double(x) * ucv_to_double(y));
}

static uc_value_t *
add_all_numbers(uc_vm_t *vm, size_t nargs)
{
	double res = 0.0;

	for (size_t n = 0; n < nargs; n++)
		res += ucv_to_double(uc_fn_arg(n));

	return ucv_double_new(res);
}
```

`uc_fn_arg(n)` reaches into the current frame's argument slots and `nargs` is how many the call passed, so
the loop is the entire variadic protocol (chapter 44). Notice what the bodies never do: they never convert to
an integer first, because `ucv_to_double()` answers 0 for anything that is not numeric, which suits
arithmetic built to tolerate loose input; and they never return NULL, so the caller always gets a number
object back. Registration is one line each into the global scope:

```c
	uc_function_register(uc_vm_scope_get(&vm), "add", add_all_numbers);
	uc_function_register(uc_vm_scope_get(&vm), "multiply", multiply_two_numbers);
```

and the embedded program calls them the way it would call `sqrt()`:

```console
$ ./build/examples/native-function
add() = 10.1
multiply() = 36.5
```

The one thing worth testing yourself is the arity mismatch: the loop reads past the supplied count when the
caller sends fewer values than the fixed-arity function indexes, giving whatever sits in the slot already,
which is why the argument-count helpers of chapter 44 exist for bindings that must refuse.

This example is also the cheapest illustration of how little output has to be handled: the script's two
`print` calls go to `vm.output`, which `uc_vm_init()` sets to `stdout`, and the host prints nothing of its own.
Nothing prevents the reverse, either, and the section headed *Collecting what a run produced* describes what
changes once a host takes that stream over.

## Watching a failure: `exception-handler`

The point of this example is the third argument to `printf`, which is why its handler serialises rather than
formats by hand:

```c
static void
log_exception(uc_vm_t *vm, uc_exception_t *ex)
{
	char *trace = ucv_to_jsonstring_formatted(vm, ex->stacktrace, ' ', 2);

	printf("Program raised an exception:\n");
	printf("  type=%d\n", ex->type);
	printf("  message=%s\n", ex->message);
	printf("  stacktrace=%s\n", trace);

	free(trace);
}
```

`ex->stacktrace` is an ordinary array of objects; converting it with `ucv_to_jsonstring_formatted()` turns
frames into data a log shipper understands, and the freed pointer is the json-c allocation. The implementation
is the single setter:

```c
	/* register custom exception handler */
	uc_vm_exception_handler_set(&vm, log_exception);
```

Since a VM arrives with `uc_vm_output_exception` installed, this replaces the human-oriented report with the
machine-readable one; a server that wants both reads the old handler with `uc_vm_exception_handler_get()` and
calls it too. What the replacement receives for a failure reached through a higher-order function is the
whole value of the example, reproduced in full:

```console
$ ./build/examples/exception-handler
Program raised an exception:
  type=3
  message=`doesnotexist` is not a function, got null instead
  stacktrace=[
  {
    "filename": "my program",
    "line": 1,
    "byte": 35,
    "statement": {
      "line": 1,
      "byte": 22,
      "endline": 1,
      "endbyte": 37
    },
    "function": "fail",
    "tco": 1,
    "context": "In fail(), file my program, line 1, byte 35:\n  (1 tail call frames omitted)\n  called from function map ([C])\n  called from anonymous function (my program:1:61)\n\n `{% function fail() { doesnotexist(); } map([1], x => fail(x)); %}`\n                       ~~~~~~~~~~~~~^~\n"
  },
  {
    "function": "map"
  },
  {
    "filename": "my program",
    "line": 1,
    "byte": 61,
    "statement": {
      "line": 1,
      "byte": 40,
      "endline": 1,
      "endbyte": 63
    }
  }
]
An error occurred while running the program
$ echo $?
1
```

Four things to read out of that transcript. `type=3` is `EXCEPTION_REFERENCE`, spelled out immediately below under
*Type is a number first*, and the record
also carries the printable wording, so the number is the stable thing to match on. The frames come
innermost first. `map` contributes a bare `{"function":"map"}` entry because a native function has no source
position; a `[C]` frame is told apart from a script frame by having no `filename`. And `context` holds the
same text the default handler would have printed, carriage-return-newline encoded inside a json string, which
means the machine-readable form loses nothing a human reader needed. Script frames also carry a
`statement` object giving the byte span of the failing statement, so a consumer can locate the expression
without parsing the `context` string.

### Type is a number first

`ex->type` is a `uc_exception_type_t`; the enumeration runs from `EXCEPTION_NONE` through `EXCEPTION_USER`,
printed here as a bare decimal. Nothing in the public headers gives the words the reports use
for those numbers except `exception_type_strings[]` (in `internal/vm.h`) — a second reason to serialize the
record rather than format numbers into a log line nobody can interpret.

### The report is assembled elsewhere

Look again at what the example prints, and at what it does not. There is no `filename`, no line, and no caret
drawing in its own code — the example asks for three fields of the record and everything richer than that was
assembled by the machinery it displaced. Concretely: the `context` string above was produced by
`uc_traceback_format_head()` (in `vm.c`, reachable through `uc_traceback_from_frame()` and the traceback
array's `tostring` metamethod) when the frames were captured, and it is stored per frame. A handler therefore
gets a complete report already in hand; assembling positions itself from `struct uc_refframe` data would be
reimplementing that.

## One VM for every event: `state-reuse`

A daemon runs one program many times — once per packet, ubus message, or timer tick. This example is
that loop with five iterations and nothing else:

```c
	/* execute compiled program function five times */
	for (int i = 0; i < 5; i++) {
		printf("Iteration %d: ", i + 1);

		/* execute program function */
		int return_code = uc_vm_execute(&vm, program, NULL);

		/* handle return status */
		if (return_code == ERROR_COMPILE || return_code == ERROR_RUNTIME) {
			printf("An error occurred while running the program\n");
			exit_code = 1;
			break;
		}

		/* perform GC step */
		ucv_gc(&vm);
	}
```

Its companion script reads a value out of the global object, doubles it, and stores it back, which is the
only way a repeatedly run program can carry anything forward:

```c
	static const char *program_code = MULTILINE_STRING(
		{%
			let n = global.value || 1;

			print("Current value is " + n + "\n");

			global.value = n * 2;
		%}
	);
```

Run it and the doubling compounds:

```console
$ ./build/examples/state-reuse
Iteration 1: Current value is 1
Iteration 2: Current value is 2
Iteration 3: Current value is 4
Iteration 4: Current value is 8
Iteration 5: Current value is 16
```

One property deserves emphasis because it surprises people who know Lua: `let` has no effect on persistence
across two runs. The declaration binds a name in the current scope, and for a chunk-level run that scope is
the global object, so `let n` on the next run re-reads the key that `global.value = ...` wrote. Everything a
run declares and everything it assigns lives on until something clears it. That is convenient for passing
results, and it is also why the next example, Fresh state each time, exists.

The `ucv_gc(&vm)` call in the loop is optional in substance and instructive in placement: collection is
reference counted, so values die when the scope forgets them, and this is the cheap incremental sweep on top
(chapter 18 and the closer discussion under Collection cycles). Doing it once per event bounds residency for
services that churn a lot of strings.

## Fresh state each time: `state-reset`

Same loop, same five iterations, opposite construction: the VM is created inside the loop and released at the
end of it:

```c
	/* initialize default module search path */
	uc_search_path_init(&config.module_search_path);

	/* execute compiled program function five times */
	for (int i = 0; i < 5; i++) {
		/* initialize VM context */
		uc_vm_t vm = { 0 };
		uc_vm_init(&vm, &config);
```

with the matching `uc_vm_free(&vm)` closing the iteration, and with `uc_stdlib_load()` called inside for the
same reason. Its script asserts the amnesia it is meant to produce:

```console
$ ./build/examples/state-reset
Iteration 1: Global variable is null? true
Iteration 2: Global variable is null? true
Iteration 3: Global variable is null? true
Iteration 4: Global variable is null? true
Iteration 5: Global variable is null? true
```

The economics follow from the split the pair demonstrates: the compilation sits outside the loop and the VM inside
it, because compiling a program once for many events is free and initialising a VM is comparatively costly. A
VM per request buys a guarantee no careful clearing can really match — the second request cannot observe
anything the first one wrote — at the price of rebuilding the scope and the stdlib's registrations each time.
Where a deployment needs the guarantee and wants to know what it costs, the section headed How much a VM costs
measures both sides; for the middle ground, Resetting without throwing the VM away below sets out the technique
the pair points toward.

Neither example releases the last expression value, because neither requests one: they pass NULL, and with
NULL there is nothing to drop. Both do test the two error codes together rather than branching across the
full switch: a looping host normally restarts the service on the same signal either way, and it breaks out
rather than iterating on a program that just failed.

## What the two modes do to a source

Under the shared configuration the six examples are all template-mode hosts, which suits programs whose
embedded source is delimited visibly, and misleads anyone who then feeds a script file to `execute-file`. The
rule is worth pinning down with one program that tries one source under both readings and captures what the
script prints instead of mixing it into the host's own lines:

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static const char script[] = "print(\"sum: \", x + y, \"\\n\");\nreturn x + y;\n";

static void
try(const char *mode, bool raw)
{
	uc_parse_config_t config = {
		.raw_mode = raw,
		.strict_declarations = false,
		.lstrip_blocks = true,
		.trim_blocks = true
	};
	uc_vm_t vm = { 0 };
	uc_source_t *source;
	uc_program_t *program;
	uc_value_t *rv = NULL;
	FILE *captured;
	char *error = NULL;
	long produced;
	char *emitted;

	uc_vm_init(&vm, &config);

	/* Point the stream at a scratch file after uc_vm_init(), which sets it to stdout. */
	captured = tmpfile();
	vm.output = captured;

	uc_stdlib_load(uc_vm_scope_get(&vm));
	ucv_object_add(uc_vm_scope_get(&vm), "x", ucv_int64_new(123));
	ucv_object_add(uc_vm_scope_get(&vm), "y", ucv_int64_new(456));

	source = uc_source_new_buffer("example", strndup(script, strlen(script)), strlen(script));
	program = uc_compile(&config, source, &error);
	uc_source_put(source);

	if (program == NULL) {
		printf("%s: compiled=no\n", mode);
		free(error);
	} else {
		uc_vm_execute(&vm, program, &rv);
		fflush(captured);
		vm.output = stdout;

		produced = ftell(captured);
		emitted = malloc(produced + 1);
		fseek(captured, 0, SEEK_SET);
		fread(emitted, 1, produced, captured);

		printf("%s: returned=%s, emitted=%s\n", mode,
		       rv == NULL ? "null" : ucv_to_string(&vm, rv),
		       produced == (long)strlen(script) && !memcmp(emitted, script, produced) ?
			"the source text verbatim" : "something else");

		free(emitted);
		ucv_put(rv);
		uc_program_put(program);
	}

	fclose(captured);
	uc_vm_free(&vm);
}

int main(void)
{
	try("raw-mode, plain script ", true);
	try("template-mode, same   ", false);

	return 0;
}
```

```response
raw-mode, plain script : returned=579, emitted=something else
template-mode, same   : returned=null, emitted=the source text verbatim
```

Read the second line against the transcript near the top of *Running a file*: a source that has no tags,
compiled as a template, is one long piece of text: it is *emitted*, unchanged, and nothing in it runs, so the
returned value is absent. Raw mode is the reading that executes it. Neither mode is wrong, and one flag settles
which mode a host uses; what to watch for is the silent case, where template mode accepts your script, compiles
cleanly, and simply declines to run it.

The example also enforces two mechanics stated elsewhere: the assignment to `vm.output` goes **after**
`uc_vm_init()`, because the initializer unconditionally sets the stream to `stdout`, and the stream is restored
before the host prints again, since script output and host output are otherwise interleaved by buffering
rather than by meaning.

## Collecting what a run produced

With the stream pointed at a scratch file the host owns, a run's output becomes a string — usable as the body
of a template response or as a log record's payload. The mechanics of taking that stream over are in
*Collecting, tracing, output* in chapter 42. The summary a host needs there is that the redirect has to happen after
`uc_vm_init()`, that the stream must be handed back to `stdout` before normal printing resumes, and that
exceptions still travel to standard error, since the default handler writes there and not to the stream, so
capturing output does not capture failures. The experiment under *What the two modes do to a source* exercises
the same redirection in passing.

## Resetting without throwing the VM away

The section headed *Fresh state each time* establishes that a new VM starts blank. A service wanting that same clean
start point while keeping its long-lived VM can obtain it out of the scope itself, which is an ordinary object.
Three things determine what a reset involves, two of them properties of the standard library's registration scheme:

* Registered functions and predefined constants become flat keys of the global object. This tree has eighty-one
  of them, counted by a script (`length(keys(global))` answers 81 after `uc_stdlib_load()` with the examples'
  configuration): a mix of builtin functions such as `print`, module tables like `math`, and entries added when
  the scope came into existence, like `NaN`, `Infinity` and `global` itself. None arrives lazily and none arrives
  tagged, so scanning those keys will not tell you which of them are yours.
* Program state likewise arrives as ordinary keys. The write `global.value = ...` that both examples perform
  inserts one key into this very same table, so there is literally no structural separation between data from
  the interpreter's own plumbing and data written by application code: the distinction exists only in naming
  discipline.
* Deleting a key destroys just that binding, without disturbing any sibling. Hence the sound shape of a reset
  is to delete the specific names the program is authorised to own. Anything the host registers itself, as in
  *Giving scripts a C function* above, belongs on that inventory too if it is supposed to vanish.

The test below runs the writer three times and deletes exactly `tick` between each round, leaving the whole
library surface intact:

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


/* Written by the program on every run; the thing a reset has to undo. */
static const char *userkeys[] = { "tick", NULL };

static const char bump[] = "{% global.tick = (global.tick == null) ? 1 : global.tick + 1; %}";

int main(void)
{
	uc_parse_config_t config = { .raw_mode = false, .strict_declarations = false };
	uc_vm_t vm = { 0 };
	uc_source_t *source;
	uc_program_t *program;
	uc_value_t *tick;
	size_t i;

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	source = uc_source_new_buffer("bump.uc", strdup(bump), strlen(bump));
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	for (int round = 1; round <= 3; round++) {
		uc_vm_execute(&vm, program, NULL);

		tick = ucv_object_get(uc_vm_scope_get(&vm), "tick", NULL);

		printf("round %d saw tick=%s\n", round,
		       tick ? ucv_to_string(&vm, tick) : "(absent)");
		if (tick)
			ucv_put(tick);

		for (i = 0; userkeys[i] != NULL; i++)
			ucv_object_delete(uc_vm_scope_get(&vm), userkeys[i]);
	}

	printf("the registered print() survived: %s\n",
	       ucv_object_get(uc_vm_scope_get(&vm), "print", NULL) ? "yes" : "no");

	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```

```response
round 1 saw tick=1
round 2 saw tick=1
round 3 saw tick=1
the registered print() survived: yes
```

Compare against what `state-reuse` prints across the same three rounds without the deletion loop, `1`, `2`,
`4`; deleting precisely an inventory of owned keys buys `state-reset`'s cleanliness while retaining compiled
programs, registered natives, modules already demanded into the cache, and everything else kept besides the
scope's mutable data (chapter 42 describes what the VM's registry retains between runs). If the host has no
authoritative list of its own keys, the scope's contents do not supply one, because standard-library
registrations are mixed in; either keep a list elsewhere or use fresh VMs.

## How much a VM costs

Measuring this pair is cheap: constructing and destroying a whole VM takes roughly ten microseconds, so freshening
one for every incoming message is feasible. The timings below average three hundred iterations, with three
consecutive runs of the same binary against a plain, unoptimised build of the same source tree:

```response
compiling the program: 2.2 us per compile
one whole VM lifetime: 12.2 us per VM
compiling the program: 2.7 us per compile
one whole VM lifetime: 14.3 us per VM
compiling the program: 1.5 us per compile
one whole VM lifetime: 11.8 us per VM
```

Successive trials stay within a factor of two; cross-machine differences are naturally larger. The proportions
matter more than the absolute numbers. Constructing one VM costs about five to eight compiles of this small
program. Populating the scope accounts for most of that, because `uc_stdlib_load()` installs eighty-one entries
(the resetting section above counts them), each requiring a heap allocation. Even so, ten to fifteen microseconds
per VM leaves considerable headroom under realistic loads, so choosing VM-per-request is mainly a question of
isolation requirements rather than throughput.

## Collection cycles

Only `state-reuse` asks for an incremental collection turn, inside its loop body; its counterpart never emits
such a call, since disposing the whole VM discards everything reachable from scope en masse:

```c
		/* perform GC step */
		ucv_gc(&vm);
```

The detailed workings are in chapter 18. Reference counting reclaims most values when their last owner releases
them, so the explicit `ucv_gc()` call is not what frees ordinary strings. The collector matters mainly for
reference cycles, which reference counts cannot break on their own. Calling it once per handled request spreads
the work more evenly than collecting only after a batch. A long-running daemon that holds a steady set of values
should still collect periodically, because cycles can otherwise retain memory without appearing in ordinary
inspections. `state-reset` sidesteps the issue by releasing the whole VM.

## Reading the six as a set

Put the six side by side and a few patterns emerge that no single file states:

| Example | Lives to show | The line to copy |
|---|---|---|
| `execute-string` | the whole lifecycle, exit-code extraction | `exit_code = (int)ucv_int64_get(...)` |
| `execute-file` | sources from disk, and what a mode flag changes | `uc_source_new_file(argv[1])` with its NULL test |
| `native-function` | fixed and variadic argument access | `for (size_t n = 0; n < nargs; n++)` |
| `exception-handler` | records as data rather than as text | `ucv_to_jsonstring_formatted(vm, ex->stacktrace, ' ', 2)` |
| `state-reuse` | the persistent scope, and stepping collection in the loop | one `uc_vm_init()` outside the loop |
| `state-reset` | isolation by construction, compile reused across VMs | `uc_vm_init()` and `uc_vm_free()` inside the loop |

None of the six touches the pieces of the API that belong to larger daemons: pushing arguments and calling a
named function (`uc_vm_push_args()`, `uc_call()`), the resource types of chapter 45, the interrupting
machinery of chapter 46, the precompiled program loading of chapter 47, or exporting a C extension as a module
at all (chapter 48). The natural path outward from these six is along those subjects in turn, ending where a
daemon that reacts to external events needs all of the pieces at once. That composition is the subject of
chapter 50, which threads them into a socket-facing service.

<!-- check: skip -->
