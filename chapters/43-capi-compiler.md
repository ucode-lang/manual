# Compiling sources

Compilation is the step that turns text into something a VM can run. Three objects take part in it: a
*source* holds the text or the precompiled bytes, a *program* holds the compiled code, and the VM executes
a program. This chapter is about the first two and about what the compiler tells you when the text is not a
program; the byte format they serialise to is chapter 47.

The public surface is small:

```c
uc_program_t *uc_compile(uc_parse_config_t *config, uc_source_t *source, char **errp);

uc_source_t  *uc_source_new_file(const char *path);
uc_source_t  *uc_source_new_buffer(const char *name, char *buf, size_t len);
uc_source_t  *uc_source_get(uc_source_t *source);
void          uc_source_put(uc_source_t *source);
size_t        uc_source_get_line(uc_source_t *source, size_t *offset);

uc_program_t *uc_program_new(void);
uc_program_t *uc_program_get(uc_program_t *program);
void          uc_program_put(uc_program_t *program);
uc_value_t *uc_program_main(uc_vm_t *vm, uc_program_t *program);
void          uc_program_write(uc_program_t *program, FILE *fp, bool debug);
uc_program_t *uc_program_load(uc_source_t *source, char **errp);
```

One entry point does the compiling. Everything else is ownership, naming and the two conversion
functions that move programs between memory and files.

## Ownership

The headers are explicit, and the rules are the same ones chapter 41 lays out for values:

| Call | Ownership |
|------|-----------|
| `uc_source_new_buffer(name, buf, len)` | the source takes ownership of `buf`, which is freed when the source is released |
| `uc_source_new_file(path)` | opens the file and keeps the `FILE *` for the source's life |
| `uc_source_get` / `uc_source_put` | the only ways to acquire and release a source |
| `uc_compile` | returns a new reference to the program, or `NULL` with a `malloc`ed message in `*errp` |
| `uc_program_load(source, &err)` | takes ownership of the source, including on failure |
| `uc_program_main(vm, program)` | returns a new reference to a closure over the entry function, owned by the caller |
| `uc_program_get` / `uc_program_put` | the only ways to acquire and release a program |

That is why chapter 40's host releases its source right after compiling and still gets source context in
its error reports: the program took its own reference to the sources it was compiled from.

```c
uc_source_t *source = uc_source_new_buffer("config.uc",
                                           strndup(text, strlen(text)), strlen(text));
uc_program_t *program = uc_compile(&config, source, &error);

uc_source_put(source);                        /* the program keeps what it needs */
```

## What the configuration decides

Chapter 40 covered `uc_parse_config_t` as a whole; four of its fields are specifically compile-time:

| Field | Effect on compilation |
|-------|-----------------------|
| `raw_mode` | false compiles the source as a template, so its text is emitted rather than executed |
| `strict_declarations` | requires names to have been declared: an assignment no longer creates a global, and redeclaring a local in the same scope is a syntax error |
| `module_search_path` | the `*` templates that resolve `import` and module names |
| `force_dynlink_list` | names to compile as a run-time load of `<name>.so` rather than to resolve now |
| `compile_module` | compiles the source as a module, so its `export` statements are legal |

The last is the reason a file written as a module can be compiled on its own: the interpreter exposes it as
`-cmodule`, and without it the same file is rejected with "Exports may only appear at top level of a
module".

## When compilation fails

`uc_compile` returns `NULL` and, if you passed an address, a `malloc`ed message in `*errp` that you release
with `free()`. The message is already a complete report — the class of failure, the line and byte, and the
offending line quoted with a marker under the position — because it is built by the same code that formats
run-time errors. Pass `NULL` instead of an address if you only need to know that it failed.

A compile-time report names the position (`In line 1, byte 5:`) while a run-time report names the source
(`In config.uc, line 3, byte 7:`), so it is the run-time reports that a log line has to identify for
whoever reads it.

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static void
try(const char *label, const char *text)
{
	uc_source_t *source = uc_source_new_buffer(label, strndup(text, strlen(text)), strlen(text));
	uc_program_t *program;
	uc_vm_t vm = { 0 };
	char *error = NULL;

	program = uc_compile(&config, source, &error);
	uc_source_put(source);

	if (!program) {
		printf("%s: %s\n", label, error);
		free(error);

		return;
	}

	printf("%s: compiled\n", label);

	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	printf("   status=%d\n", (int)uc_vm_execute(&vm, program, NULL));
	uc_vm_free(&vm);
	uc_program_put(program);
}

int main(void)
{
	/* reports arrive on standard error, so line-buffer standard output to keep a
	   merged transcript in the order the events happened */
	setvbuf(stdout, NULL, _IOLBF, 0);

	try("ok", "return 1;\n");
	try("syntax", "let = ;\n");
	try("text", "1 + 2\n");

	config.strict_declarations = true;
	try("strict", "counter = 1;\nreturn counter;\n");
	config.strict_declarations = false;

	config.raw_mode = false;
	try("as template", "1 + 2\n");

	return 0;
}
```
```text
ok: compiled
   status=0
syntax: Syntax error: Expecting variable name
In line 1, byte 5:

 `let = ;`
      ^-- Near here



text: compiled
   status=0
strict: compiled
Reference error: access to undeclared variable counter
In strict, line 1, byte 11:

 `counter = 1;`
  ~~~~~~~~~~^~


   status=4
as template: compiled
1 + 2
   status=0
```

Three things in that transcript are worth a host's attention. The syntax message ends with a blank line, so
prefixing it is prettier than suffixing it. The strict run compiles and only fails when it runs, because
`strict_declarations` does not make an undeclared name a compile-time error: what it does is stop an
assignment from silently creating a global, and stop a local name from being redeclared in the same scope.
The failure it produces is a `Reference error` at the point of use, which is the behaviour a configuration
author wants and a host has to be ready to see at run time rather than at load time.

The last two lines are the `raw_mode` switch at work on one and the same text. As a program, `1 + 2` is an
expression statement that evaluates and discards its value and prints nothing; as a template, the same text
is literal text and comes out on the other side. Both report "compiled", because a template is not an error
case and a host cannot tell the two modes apart from the return value. Set the mode deliberately.

## Sources and their names

A source carries the name that appears in every report, and for a file source it is also the base for
resolving relative paths — an `include` or a module name given without a slash resolves against the
including source's path, so a file source is named with the path it was opened from and a buffer source
should be named with the path it stands for:

```c
/* a script fetched over the network, compiled as if it lived in /etc/ucode */
uc_source_t *s = uc_source_new_buffer("/etc/ucode/hooks/upgrade.uc", buf, len);
```

`uc_source_new_file` keeps the file open in the source until it is released, which is why a long-lived VM
that keeps many sources compiled holds open descriptors for all of them. Read the text yourself and use `uc_source_new_buffer` if you would rather not hold the descriptor.

The one accessor in the public interface maps a byte offset back to a line:

```c
size_t uc_source_get_line(uc_source_t *source, size_t *offset);
```

It reads a per-line byte index the source may carry, `source->lineinfo`, in which one byte records one
line's length with its high bit marking a line break. The in-out argument is what makes it usable at both
ends of a report: pass the byte offset, and what comes back in it is the one-based position of that byte
inside its line. Rendering the line itself with a marker under the position is what the interpreter's own
reports do, and that formatting lives in `uc_source_context_format()`, declared in
`ucode/internal/lib.h` and therefore not reachable from a host outside this tree. Chapter 46 shows the
portable route to the same text: read the exception object, whose `message` is the formatted report already.

The index is not built for a source that has only been compiled from text — the compiler carries line and
byte information with the code it emits rather than with the source — so on a plain text source the call has
nothing to walk and answers with line 1 and the offset returned unchanged apart from the one-based
adjustment:

```c
uc_source_t *s = uc_source_new_buffer("lines.uc",
                                      strndup("one\ntwo\nthree four\n", 17), 17);
size_t offset = 6;
size_t line = uc_source_get_line(s, &offset);

printf("byte 6 reported as line %zu, position %zu\n", line, offset);

uc_source_put(s);
```

```text
byte 6 reported as line 1, position 7
```

Sources that do carry the index are the ones loaded from a precompiled file written with source information
and the ones the `debug` module has been asked about: it walks `lineinfo` to turn a breakpoint's line and
column into a byte offset. So treat `uc_source_get_line()` as a helper for those, and get position
information out of the exception object or the debug module's location functions in every other case.

## Programs

`uc_program_main` returns a closure over the program's top-level function — the one `uc_vm_execute`
runs — or `NULL` for a program with nothing in it. It is the handle by which a host can tell an empty load
from a usable one, and the way to get at a compiled program as a callable value. The returned value is a
new reference, so a host that does not keep it releases it with `ucv_put()`:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>

static uc_program_t *
compile(const char *tag, const char *text)
{
	uc_parse_config_t config = { 0 };
	uc_program_t *program;
	uc_source_t *source;
	char *error = NULL;

	config.raw_mode = true;

	source = uc_source_new_buffer(tag, strdup(text), strlen(text));
	program = uc_compile(&config, source, &error);
	uc_source_put(source);

	if (!program) {
		printf("%s: %s\n", tag, error);
		free(error);
		exit(1);
	}

	return program;
}

int
main(void)
{
	uc_parse_config_t config = { 0 };
	uc_value_t *entry;
	uc_program_t *empty, *program;
	uc_vm_t vm = { 0 };

	config.raw_mode = true;
	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));

	empty = uc_program_new();
	entry = uc_program_main(&vm, empty);
	printf("empty program entry: %s\n", entry ? "present" : "absent");

	program = compile("demo", "\"entry closure text\";");
	entry = uc_program_main(&vm, program);
	printf("compiled entry: %s, callable: %d\n",
	       ucv_typename(entry), ucv_is_callable(entry));
	ucv_put(entry);

	uc_program_put(empty);
	uc_program_put(program);
	uc_vm_free(&vm);

	return 0;
}
```

```text
empty program entry: absent
compiled entry: closure, callable: 1
```

The entry function itself — `uc_function_t *`, owned by the program — is reached only by the internal
`uc_program_entry()`, declared in `include/ucode/internal/program.h` and hidden; the closure returned by
`uc_program_main()` is the public form of the same thing. Because `uc_program_main()` needs a VM to build
the closure in, the emptiness test is a VM-taking call. A program also holds no other named function: the
rest are reached by name through the globals, as chapter 42 describes.

A program is a reference counted object, and executing it does not consume it: the pattern for a service is
to compile once at start-up, keep the one reference, and call `uc_vm_execute` per request (chapter 42). A
program also holds its sources, so a report from the tenth run still quotes the text.

### Writing and loading

```c
void          uc_program_write(uc_program_t *program, FILE *fp, bool debug);
uc_program_t *uc_program_load(uc_source_t *source, char **errp);
```

`uc_program_write` serialises a program to a stream. Its third argument is **not** a compression flag, in
spite of the header; it selects debug information, and the source text travels with the file only when it is
set. That single bit is the difference between a deployed program that can say where it failed and one that
cannot, and it is roughly four times the size:

```c
//! merge-stderr: yes
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static const char failing[] = "function boom() {\n    let x = 1;\n    x();\n}\n\nboom();\n";

static void
write_out(uc_program_t *program, const char *path, bool debug)
{
	FILE *fp = fopen(path, "wb");

	uc_program_write(program, fp, debug);
	fclose(fp);
}

static void
run_file(const char *label, const char *path)
{
	uc_vm_t vm = { 0 };
	uc_source_t *source = uc_source_new_file(path);
	uc_program_t *program;
	uc_value_t *rv = NULL;
	char *error = NULL;

	program = uc_program_load(source, &error);

	if (!program) {
		printf("%s: %s", label, error);
		free(error);

		return;
	}

	printf("== %s\n", label);
	uc_vm_init(&vm, &config);
	uc_stdlib_load(uc_vm_scope_get(&vm));
	printf("   status=%d\n", (int)uc_vm_execute(&vm, program, &rv));
	ucv_put(rv);
	uc_vm_free(&vm);
	uc_program_put(program);
}

int main(void)
{
	/* reports arrive on standard error, so line-buffer standard output to keep a
	   merged transcript in the order the events happened */
	setvbuf(stdout, NULL, _IOLBF, 0);

	uc_source_t *source = uc_source_new_buffer("boom.uc",
		strndup(failing, strlen(failing)), strlen(failing));
	uc_program_t *program = uc_compile(&config, source, NULL);

	uc_source_put(source);

	write_out(program, "/tmp/ucode-ch43-debug.uc.o", true);
	write_out(program, "/tmp/ucode-ch43-bare.uc.o", false);

	run_file("written with debug set", "/tmp/ucode-ch43-debug.uc.o");
	run_file("written with debug clear", "/tmp/ucode-ch43-bare.uc.o");

	uc_program_put(program);

	return 0;
}
```
```text
== written with debug set
Type error: `x` is not a function, got 1 instead
In boom.uc, line 3, byte 7:
  (1 tail call frames omitted)

 `    x();`
      ~~^~


   status=4
== written with debug clear
Type error: left-hand side is not a function, got 1 instead
In [no source], line 1, byte 10:
  (1 tail call frames omitted)


   status=4
```

The program still runs identically either way, and both runs reach the same type error; only the report
differs. A bare file reports the source as `[no source]`, and its line and byte are meaningless because the
line index is gone. The debug form recovers the name given at compile time, the line, the byte and the
quoted text. Deploy with debug set unless the size matters on the device, in which case keep the source
files around so a byte offset can at least be looked up by hand.

`uc_program_load` accepts either form of source — text or precompiled bytes — and takes ownership of it in
both the success and the failure case, since the source is what a precompiled program quotes its lines
from. The file form is recognised by its magic word, `\033ucb`, and the four-byte version number packed
into the flags that follow it.

### Versions

Bytecode is checked against the library that reads it, and a mismatch is reported through the same error
string rather than by running nonsense. The version is `UCODE_BYTECODE_VERSION`, currently `0x03`; the
oldest version the library accepts is `UCODE_BYTECODE_VERSION_MIN`, `0x02`. A program using no newer
instruction is written as `0x02`, while one using `typeof`, `throw` or a destructuring rest element is
written as `0x03`. A file begins with the magic word and a big-endian flags word whose first byte is the
version, so the check is three lines of C to demonstrate:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

int main(void)
{
	uc_source_t *source;
	uc_program_t *program;
	unsigned char header[8], byte = 0x7f;
	FILE *fp;
	char *error = NULL;

	source = uc_source_new_buffer("tiny.uc", strndup("return 1;\n", 10), 10);
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	fp = fopen("/tmp/ucode-ch43-version.uc.o", "wb");
	uc_program_write(program, fp, false);
	fclose(fp);
	uc_program_put(program);

	fp = fopen("/tmp/ucode-ch43-version.uc.o", "r+b");
	if (fread(header, 1, 8, fp) == 8)
		printf("magic=0x%02x%02x%02x%02x flags=0x%02x%02x%02x%02x\n",
		       header[0], header[1], header[2], header[3],
		       header[4], header[5], header[6], header[7]);

	fseek(fp, 4, SEEK_SET);
	fwrite(&byte, 1, 1, fp);
	fclose(fp);

	program = uc_program_load(uc_source_new_file("/tmp/ucode-ch43-version.uc.o"), &error);

	if (!program) {
		printf("%s", error);
		free(error);

		return 0;
	}

	printf("loaded after all\n");
	uc_program_put(program);

	return 0;
}
```
```text
magic=0x1b756362 flags=0x02000000
Bytecode version mismatch, got 0x7f, expected 0x02 to 0x03
```

Which is the practical form of a rule worth stating plainly: a deployed `.uc.o` belongs to the library
version that produced it, and an update of the library means recompiling the deployed programs. There is no
compatibility promise across versions, which is why the number is checked rather than negotiated. The
message names the accepted range, `0x02` to `0x03`, not a single version. The other
flag bits are what chapter 47 itemises: debug information, source information, embedded source text, and
whether the program exports names.

## Doing it from the build system

The interpreter is also its own compiler driver, chosen by the name it is invoked under. The build creates
two symbolic links to it, and the mode decides the defaults rather than the behaviour:

| Name | Mode |
|------|------|
| `ucode` | run the program |
| `utpl` | compile in template mode (`raw_mode` cleared), for rendering |
| `ucc` | compile and write a program, defaulting the output to `./uc.out` |

```console
$ ucode -cmodule -o upgrade.uc.tmp upgrade.uc && mv upgrade.uc.tmp upgrade.uc
$ ls -l upgrade.uc.tmp
-rwxrwxr-x 1 jow jow 317 Sep 18 21:32 upgrade.uc.tmp
```

`-c` is what selects the compile-mode flags, and its words are `module`, `dynlink=<name>`, `interp=<path>`
and `no-interp` — the same four that appear in `uc_parse_config_t`, with `-o` naming the output and `-s`
stripping debug information. The flag words are attached to the letter (`-cmodule`, `-cdynlink=uci`) for
the reason chapter 40 gives, and `-o` has to come after the `-c` whose output it names, because selecting
compile mode resets the output path (chapter 47). The `interp` words are about the shebang line the output
gets ahead of its bytecode, which is what lets a precompiled file be made executable and run by itself.
A `Makefile` or `CMakeLists.txt` rule that precompiles a device's scripts is then one line, and the device
needs no compiler at run time.
