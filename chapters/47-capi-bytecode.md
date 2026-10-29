# Programs, bytecode and precompilation

A program is the compiled form of one or more sources: the functions, the constants they refer to, and the
sources they name. Chapter 43 covered how to get one from text and how to write one back out; this chapter is
about the file itself — what is in it, what the debug information really costs and buys, what the version
check does and does not protect against, and where the shipped command-line tools fit.

```c
uc_program_t *uc_program_new(void);
uc_program_t *uc_program_get(uc_program_t *program);
void          uc_program_put(uc_program_t *program);
uc_value_t *uc_program_main(uc_vm_t *vm, uc_program_t *program);

void          uc_program_write(uc_program_t *program, FILE *fp, bool debug);
uc_program_t *uc_program_load(uc_source_t *source, char **errp);

#define UC_PRECOMPILED_BYTECODE_MAGIC 0x1b756362
#define UCODE_BYTECODE_VERSION_MIN    0x02
#define UCODE_BYTECODE_VERSION        0x03
```

## Getting a program, either way

There are two ways to obtain a program, and one of them usually chooses itself. `uc_compile`
looks at what the source begins with and goes down the appropriate path itself: text is compiled, and the
four magic bytes of a precompiled file are handed to the loader.

```c
	/* a path that may hold text or bytecode, either way it is a program */
	program = uc_compile(&config, uc_source_new_file(argv[1]), &error);
```

`uc_program_load` is the bytecode-only route below it. It is the one to use when you know what you have —
reading your own cache, say — and it is what to avoid when you do not, because text handed to it is
immediately refused:

```c
	/* a path that must be bytecode */
	program = uc_program_load(uc_source_new_file(cachefile), &error);
```

Two details of that call are the opposite of what its header comment says, and both are the sort a host
reads off the declaration rather than out of the code. The load takes no reference to the source, so the
caller releases the source, and the error argument is not optional on the two header checks — a null there dies
in the formatter rather than reporting the mismatch. The source it is given has to be one it can read:
the loader reads from the source's stream, so a buffer source over an in-memory copy works as readily as a
file.

The call that tells you what a file is, `uc_source_type_test()`, is declared in
`ucode/internal/source.h` and marked hidden, so it is not a question a host outside this tree can ask; going
through `uc_compile` is the way to avoid needing it.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static const char script[] =
	"function greet(who) {\n"
	"    return 'hello, ' + who;\n"
	"}\n"
	"return greet('world');\n";

static long
writeout(const char *path, bool debug)
{
	uc_source_t *source = uc_source_new_buffer("greet.uc",
	                                           strndup(script, strlen(script)), strlen(script));
	uc_program_t *program = uc_compile(&config, source, NULL);
	FILE *fp;
	long size;

	uc_source_put(source);

	if (program == NULL)
		return -1;

	fp = fopen(path, "wb");
	uc_program_write(program, fp, debug);
	fclose(fp);
	uc_program_put(program);

	{
		FILE *in = fopen(path, "rb");

		fseek(in, 0, SEEK_END);
		size = ftell(in);
		fclose(in);
	}

	return size;
}

static void
decode(const char *path)
{
	FILE *in = fopen(path, "rb");
	unsigned char header[8];
	uint32_t magic, flags;

	if (fread(header, 1, 8, in) != 8) {
		printf("short file\n");
		fclose(in);

		return;
	}
	fclose(in);

	magic = ((uint32_t)header[0] << 24) | ((uint32_t)header[1] << 16) |
	        ((uint32_t)header[2] << 8) | header[3];
	flags = ((uint32_t)header[4] << 24) | ((uint32_t)header[5] << 16) |
	        ((uint32_t)header[6] << 8) | header[7];

	printf("%s: magic %s, version 0x%02x, flags%s%s%s\n", path,
	       magic == UC_PRECOMPILED_BYTECODE_MAGIC ? "as expected" : "not as expected",
	       (unsigned)(flags >> 24),
	       (flags & 0x1) ? " debug" : "",
	       (flags & 0x2) ? " sourceinfo" : "",
	       (flags & 0x8) ? " exports" : "");
}

int main(void)
{
	long withdebug = writeout("/tmp/ucode-ch47-debug.uc.o", true);
	long bare = writeout("/tmp/ucode-ch47-bare.uc.o", false);

	printf("the same program, %ld bytes with debug and %ld without\n", withdebug, bare);

	decode("/tmp/ucode-ch47-debug.uc.o");
	decode("/tmp/ucode-ch47-bare.uc.o");

	/* a program read back is a program like any other, and runs more than once */
	{
		uc_source_t *source = uc_source_new_file("/tmp/ucode-ch47-debug.uc.o");
		/* a null error pointer is safe on a file that loads, and only there */
		uc_program_t *program = uc_program_load(source, NULL);
		uc_vm_t vm = { 0 };
		uc_value_t *rv = NULL, *entry;
		uc_vm_status_t st;

		uc_source_put(source);

		uc_vm_init(&vm, &config);
		uc_stdlib_load(uc_vm_scope_get(&vm));

		entry = uc_program_main(&vm, program);
		printf("entry closure present: %d\n", entry != NULL);
		ucv_put(entry);

		st = uc_vm_execute(&vm, program, &rv);
		printf("first run status=%d value=%s\n", (int)st,
		       rv ? ucv_to_string(&vm, rv) : "the null value");
		ucv_put(rv); rv = NULL;

		st = uc_vm_execute(&vm, program, &rv);
		printf("second run status=%d value=%s\n", (int)st,
		       rv ? ucv_to_string(&vm, rv) : "the null value");
		ucv_put(rv);
		uc_vm_free(&vm);
		uc_program_put(program);
	}

	/* the text of the script is not a program file */
	{
		char *error = NULL;
		uc_source_t *source;
		uc_program_t *program;
		uc_vm_t vm = { 0 };
		uc_value_t *rv = NULL;
		uc_vm_status_t st;

		source = uc_source_new_buffer("plain.uc", strndup(script, strlen(script)), strlen(script));
		program = uc_program_load(source, &error);
		printf("loading text through uc_program_load: %s", program ? "worked" : error);
		free(error);
		uc_source_put(source);

		/* through uc_compile the same source is fine */
		source = uc_source_new_buffer("plain.uc", strndup(script, strlen(script)), strlen(script));
		program = uc_compile(&config, source, NULL);
		uc_source_put(source);
		uc_vm_init(&vm, &config);
		uc_stdlib_load(uc_vm_scope_get(&vm));
		st = uc_vm_execute(&vm, program, &rv);
		printf(" and through uc_compile: status=%d value=%s\n", (int)st,
		       rv ? ucv_to_string(&vm, rv) : "the null value");

		ucv_put(rv);
		uc_vm_free(&vm);
		uc_program_put(program);
	}

	return 0;
}
```
```text
the same program, 440 bytes with debug and 116 without
/tmp/ucode-ch47-debug.uc.o: magic as expected, version 0x02, flags debug sourceinfo
/tmp/ucode-ch47-bare.uc.o: magic as expected, version 0x02, flags
entry closure present: 1
first run status=0 value=hello, world
second run status=0 value=hello, world
loading text through uc_program_load: Invalid file magic
 and through uc_compile: status=0 value=hello, world
```

The files above carry version 0x02 because the script uses no instruction newer than that. A source
using `typeof`, `throw` or a destructuring rest element makes `uc_program_write` record 0x03.

## What is in the file

Every multi-byte number is big-endian, and every variable-length item is a length followed by the bytes, so
the file can be walked without knowing anything about the machine that wrote it. The command-line tools
put a shebang line in front of all this, so a deployed file is directly executable and a reader has to
skip that line before the magic; a file written by `uc_program_write` starts with the magic itself.
The order after the optional shebang is:

| Item | Present when | Contents |
|------|--------------|----------|
| Magic | always | `0x1b756362` — an escape and `u` `c` `b` |
| Flags | always | the version in the top byte, then the program flags |
| Source information | `F_SOURCEINFO` | a count, then per source: its name, its text if it had one, and its line index |
| Constants | always | the constant pool, as a value list |
| Exports | `F_EXPORTS` | the names the first source exported |
| Function count | always | how many functions follow |
| Functions | that count | one record each |

A function record is a flag word, then the name if it has one, then the two sizes and the two source
positions, then the chunk:

```c
	if (debug && func->name[0])
		flags |= UC_FUNCTION_F_HAS_NAME;

	if (debug && func->chunk.debuginfo.variables.count)
		flags |= UC_FUNCTION_F_HAS_VARDBG;

	if (debug && func->chunk.debuginfo.offsets.count)
		flags |= UC_FUNCTION_F_HAS_OFFSETDBG;
```

and the remaining flag bits record the things the VM has to know before it can run the code: whether the
function is an arrow, whether it takes a variable number of arguments, whether it was compiled in strict
mode, whether it is a module, and whether it has exception ranges — the table against which `try`/`catch`
unwinds. Padding after a variable-length item brings the next one to a four-byte boundary.

The header carries no architecture field, no word size and no checksum. The two things that are checked are
the magic and the version, and both are checked against this library. Everything else is taken on trust,
which is the sentence to read before loading a bytecode file that arrived over a network: it is a program in
exactly the sense that a shared object is, and it will run.

## Debug information

`uc_program_write`'s third argument is the debug switch. Chapter 43 noted that it is not a compression flag,
despite the header; what it does is set `UC_PROGRAM_F_DEBUG` on the file and, with it,
`UC_PROGRAM_F_SOURCEINFO` — function names, per-variable and per-offset debug tables, source names, and
the line index — which for one small script is the difference between 116 bytes and 440.

The value of all that is diagnostic. A program loaded from a bare file reports its position as
`In [no source], line 1, byte 10` with nothing to compare it against, because the loader has to invent a
source to hang the positions on and calls it `[no source]`. A program loaded from a debug file reports the
name, the line and the byte, which is the same report an interpreted run gives.

The one part that is not in the file is the source text, unless the program was compiled from a buffer. A
program compiled from a *file* records the file's name, and on load the loader opens that file — which is
how a deployed program gets its failing line quoted back, and what it means in practice is that a debug
build and its sources travel together. The same example, with the source renamed away between the two runs:

```c
//! merge-stderr: yes

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <ucode/ucode.h>


static uc_parse_config_t config = { .raw_mode = true };

static const char script[] =
	"let x = 1;\n"
	"x();\n";

#define PATH "/tmp/ucode-ch47-lost.uc"

int main(void)
{
	uc_source_t *source;
	uc_program_t *program;
	FILE *fp;

	setvbuf(stdout, NULL, _IOLBF, 0);

	{
		FILE *out = fopen(PATH, "w");

		fputs(script, out);
		fclose(out);
	}

	source = uc_source_new_file(PATH);
	program = uc_compile(&config, source, NULL);
	uc_source_put(source);

	fp = fopen("/tmp/ucode-ch47-lost.uc.o", "wb");
	uc_program_write(program, fp, true);
	fclose(fp);
	uc_program_put(program);

	printf("the source is where it was\n");

	{
		uc_source_t *source = uc_source_new_file("/tmp/ucode-ch47-lost.uc.o");
		uc_vm_t vm = { 0 };
		uc_program_t *loaded = uc_program_load(source, NULL);
		uc_value_t *rv = NULL;
		uc_vm_status_t st;

		uc_source_put(source);

		uc_vm_init(&vm, &config);
		uc_stdlib_load(uc_vm_scope_get(&vm));
		st = uc_vm_execute(&vm, loaded, &rv);
		printf("status=%d\n", (int)st);
		ucv_put(rv);
		uc_vm_free(&vm);
		uc_program_put(loaded);
	}

	printf("the same file after the source is renamed away\n");
	rename(PATH, "/tmp/ucode-ch47-lost.uc.moved");

	{
		uc_source_t *source = uc_source_new_file("/tmp/ucode-ch47-lost.uc.o");
		uc_vm_t vm = { 0 };
		uc_program_t *loaded = uc_program_load(source, NULL);
		uc_value_t *rv = NULL;
		uc_vm_status_t st;

		uc_source_put(source);

		uc_vm_init(&vm, &config);
		uc_stdlib_load(uc_vm_scope_get(&vm));
		st = uc_vm_execute(&vm, loaded, &rv);
		printf("status=%d\n", (int)st);
		ucv_put(rv);
		uc_vm_free(&vm);
		uc_program_put(loaded);
	}

	rename("/tmp/ucode-ch47-lost.uc.moved", PATH);
	unlink(PATH);
	unlink("/tmp/ucode-ch47-lost.uc.o");

	return 0;
}
```
```text
the source is where it was
Type error: `x` is not a function, got 1 instead
In /tmp/ucode-ch47-lost.uc, line 2, byte 3:

 `x();`
  ~~^~


status=4
the same file after the source is renamed away
Type error: left-hand side is not a function, got 1 instead
In /tmp/ucode-ch47-lost.uc, line 2, byte 3:


status=4
```

The second run is what a device looks like when the bytecode was deployed without its sources. Loading
the file does not complain; the position is still reported because it is in the file, and only the quoted
line and its marker are missing. Three ways out, in order of how much they cost: keep the sources next to
the deployed programs; compile from a buffer so the text is embedded, at the cost of having to read the
text in yourself; or ship the bare file and accept that positions are numbers.

The third flag, `UC_PROGRAM_F_SOURCEBUF`, is defined and never written — the buffer branch above is what
that bit was for — so nothing in a real file has it set.

## Precompiled modules

A module can be shipped in compiled form as well, and the shape is not what one might guess: a precompiled
module carries the ordinary module name and extension, because that is what the search path templates can
reach. `uc_require_path()` expands a template into `<prefix><name><suffix>` and then accepts the result
only when the suffix it expanded to is exactly `.so` or `.uc`, so the format is not distinguished by the
name at all — a `.uc` file holding bytecode is a precompiled module, and a name outside those two suffixes
is unreachable however the template is written:

```console
$ ucode -L '*.uc.o' app.uc
Runtime error: No module named 'm' could be found
In app.uc, line 1, byte 19:

 `let m = import("m");`
  ~~~~~~~~~~~~~~~~~~^~
```

Both halves of the import then work the ordinary way. Resolution happens at compile time as ever, so the
module has to be present and findable while the importer is compiled; and since this tree cannot link a
precompiled module into another program, the import is turned into a run-time load:

```c
	/* We do not yet support linking precompiled modules at compile time,
	   turn static import operation into dynamic load one. */
	if (uc_source_type_test(source) == UC_SOURCE_TYPE_PRECOMPILED)
		return uc_compiler_compile_dynload(compiler, modname, imports);
```

The one consequence that matters when deploying is this: a program that imports a precompiled module
still needs that module at run time, in the run-time search path, while a program that imports a *text*
module has the module inside it. A whole application tree can be precompiled with this in mind:

```console
# the module: compiled with the module flag, still named after the module
$ ucode -cmodule -o util.tmp util.uc && mv util.tmp mods/util.uc

# the application: compiled against it, and finding it again at run time
$ ucode -cmodule -L 'mods/*.uc' -o app.tmp app.uc && mv app.tmp app.uc
$ ucode -L 'mods/*.uc' app.uc
printed: mark-value
```

The `-L` entries go in front of the built-in ones, so a deployment path is an override rather than a
fallback:

```console
$ ucode -L 'mods/*.uc' -e 'for (let p in REQUIRE_SEARCH_PATH) print(p, "  |  ");'
mods/*.uc  |  /usr/local/lib/ucode/*.so  |  /usr/local/share/ucode/*.uc  |  ./*.so  |  ./*.uc
```

A precompiled program reports positions as byte offsets into the bytecode file. Without debug information
the file carries no source text, so the report stops after the position and cannot quote a line:

```console
$ ucode app.uc
Runtime error: No module named 'util' could be found
In app.uc, line 2, byte 22:


```

A precompiled module found by the default search path needs no `-L` at all — the installed list ends in
`./*.uc`, which is what makes `/usr/share/ucode/*.uc` and a program's own directory both work. A dotted
module name keeps mapping to directories, so `example.test` resolves to `example/test.uc` whether that file
holds text or bytecode, and a precompiled module can import another precompiled module. The loaded
module lands in `modules` as an object under the name it was imported by, so the same notes about
refreshing that table apply (chapter 17).

Two combinations are worth knowing about. `require()` is not the module route (chapter 17) and the two
failure shapes differ: a text module with exports cannot be required at all, while a precompiled one is
loaded and yields the null value, because the module-ness is already in the file and nothing re-checks it:

```console
$ ucode -e 'require("plain")'                    # a text module with exports
Runtime error: Unable to compile source file './plain.uc':

  | Syntax error: Exports may only appear at top level of a module

$ ucode -e 'let h = require("hello"); print("[", type(h), "]\n");'   # the precompiled one
[]
```

And a debug build of a module remembers where its sources were, so deploying the compiled file without
them produces a complaint per module at load — the module still works:

```console
$ ucode -L 'libs/*.uc' app.uc
Unable to open source file /tmp/ch47h/libs/util.uc: No such file or directory
mark is the-unique-mark-string
```

That is the argument for `-s` on installed modules: nothing is lost that the deployment was going to lose
anyway, since the sources are not on the device. The name in that complaint is the one recorded when the
module was compiled, and it travels with the module — so precompiling an application that reads a
precompiled module can produce it about a source the application never had:

## The version and the magic

`UCODE_BYTECODE_VERSION` is a plain integer in the public header, currently 0x03; `UCODE_BYTECODE_VERSION_MIN`
is 0x02, the oldest version this release accepts. A program that uses no instruction newer than 0x02 is
written with the minimum, so a VM predating `I_STCALL` can still load it; a program that uses `typeof`,
`throw` or a destructuring rest element records 0x03. The version byte is the top byte of the flags word,
which is why the message about a mismatch speaks in two-digit hex:

```console
Bytecode version mismatch, got 0x7f, expected 0x02 to 0x03
```

(That particular pair came from hand-poking a byte in a file's flags word; a real mismatch is between two
builds of ucode, and there is no compatibility promise between versions, which in practice means a
device's bytecode is rebuilt whenever its interpreter is. The two versions in the message are the range
this library accepts, not a single target version.)

There is no other validation. The absence of a checksum and a signature is worth stating plainly, because a
bytecode file is a program in the same sense a shared object is: nothing about it is checked before it runs,
so a device that reads precompiled programs from somewhere it does not control is executing whatever that
somewhere contains. Chapter 53's deployment notes and chapter 40's embedding rules both come back to this.

## From the command line

| | |
|---|---|
| `-c[flags]` | compile and write the program rather than run it |
| `-o file` | where to write it; `-` is standard output, the default is `./uc.out` |
| `-s` | leave out the debug information |
| `-cmodule` | compile in module mode, which a file containing `export` needs |
| `-cno-interp` | leave out the shebang line |
| `-cinterp=path` | use that shebang line, `/usr/bin/env ucode` by default |
| `-cdynlink=name` | leave imports of that name to run time |

Everything the shebang is about is worth the detail, since it is what makes a precompiled file behave like a
script. The tools write it first, the file is created executable, and giving it a shebang means it
runs on its own:

```console
$ ucode -cmodule -L 'libs/*.uc' -o app-embed.uc app.uc
$ ls -l app-embed.uc
-rwxrwxr-x 1 jow jow 609 Sep 18 21:22 app-embed.uc
$ ./app-embed.uc
mark is the-unique-mark-string
```

`-cno-interp` removes the line, which is what to use when the file is an input to something else rather than
a program to run, and `head` shows the difference:

```console
$ ucode -cno-interp -cmodule -L 'libs/*.uc' -o no-shebang.uc app.uc
$ head -c 8 no-shebang.uc | od -c | head -1
0000000 033   u   c   b 002  \0  \0 003
```

`-cmodule` is not optional once the source exports anything: compiling such a file in the ordinary mode
is refused, which is the same rule `import` enforces (chapter 17):

```console
$ ucode -c -o a3.uc upgrade.uc
Syntax error: Exports may only appear at top level of a module
In line 1, byte 1:

 `export function up() { return 1; };`
  ^-- Near here
```

Two ordering and cleanliness details of the tool itself are worth knowing, because both are silent.
The output path is reset by the compile switch, so an `-o` that comes *before* the `-c` it belongs to is
discarded and the output lands in `./uc.out` — the pair has to be written the other way round:

```console
$ ucode -o wanted.uc -cmodule util.uc
$ ls -l wanted.uc uc.out
ls: cannot access 'wanted.uc': No such file or directory
-rwxrwxr-x 1 jow jow 357 Sep 18 21:30 uc.out
```

The same reset means the two switches have to be written the other way round: `-cmodule -o app.uc`, never
`-o app.uc -cmodule`. The words `-c` accepts are checked, so an unknown one is at least announced:

```console
$ ucode -cupgrade.uc.o upgrade.uc
Unrecognized -c flag "upgrade.uc.o", ignoring
```

And the output is opened before the source is compiled, so a run that fails on a compile error has still
created its output, as an empty file — which matters to anything with a build rule keyed on that name:

```console
$ ucode -c -o failed.uc util.uc
Syntax error: Exports may only appear at top level of a module
$ ls -l failed.uc
-rwxrwxr-x 1 jow jow 0 Sep 18 21:30 failed.uc
```

## Programs in a host

A program is reference counted: `uc_program_new` returns one with a single owner, `uc_program_get` and
`uc_program_put` add and drop a reference, and a host gives its reference back with `uc_program_put` (the
`uc_vm_own_program` and `uc_vm_disown_program` pair of chapter 42 are the transfer forms of the same
accounting). The one function of a program a host can name is the entry one, reached as a closure through
`uc_program_main()`; it is the function a run starts at, and it is `NULL` for a program with no functions.
The `uc_function_t` itself is internal. Everything else about a program — the function list, the constants,
the exports table — is reached only through the internal header, so the ways to get named things out of a
program are the two from chapter 40: let it return a namespace, or let it write into a scope.

What a loaded program is good for is being run, more than once: the example above ran the same loaded
program twice and got the same value both times, because nothing about a program is consumed by a run
(chapter 42's state notes cover what *is* consumed — the VM's own state, not the program's).

| To | Do |
|----|----|
| Compile text | `uc_compile()` over a source |
| Read bytecode you wrote | `uc_program_load()` |
| Read a file that may be either | `uc_compile()` — it dispatches |
| Find where a run begins | `uc_program_main()` |
| Keep a program past a VM | `uc_program_get()` and `uc_program_put()` |
| Run it again | run it again |

## Summary

* A program is what a run executes; the compiled form is a file as well, with a magic word, a flags word
  carrying the version, and then the sources, constants, exports and functions.
* The tools write a shebang first and make the file executable, so precompiled programs run directly; the
  reader skips that line before looking for the magic.
* Debug information roughly quadruples a small program, carries the source *names* and line index rather
  than the text, and therefore needs the sources deployed beside it to quote a failing line; `-s` is the
  honest choice when they are not.
* A precompiled module keeps the ordinary `.uc` name, because nothing else is reachable through the search
  path; it is loaded at run time rather than linked in, so it has to be in the run-time path.
* Importing a *text* module embeds it, which is what makes a precompiled application self-contained;
  `-cdynlink=` and a precompiled module are the two ways out of that.
* Only the magic and the version are checked; there is no checksum, no signature, no compatibility promise
  between versions, and no reason to load bytecode from a source you do not control.
* Of a loaded program a host can reach the entry function and nothing else; it runs as often as you like.