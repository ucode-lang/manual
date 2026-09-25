# Testing and tooling

Source files referenced in this chapter: `tests/CMakeLists.txt`, `tests/cram/CMakeLists.txt`,
`tests/custom/CMakeLists.txt`, `tests/custom/run_tests.uc`,
`tests/custom/99_debugger/run_debugger_tests.uc`, `tests/fuzz/CMakeLists.txt`, `jsdoc/conf.json`,
`jsdoc/c-transpiler.js`, `package.json`, `.github/workflows/`, `debug_highlight.c`.

The repository tests the interpreter three ways, documents itself from its own sources, and ships the
highlighting engine that an editor can borrow. Knowing where each piece sits pays off twice: a change can
be checked in the way appropriate to it, and a strange result can be reproduced for whoever has to read
about it.

Everything test-related is behind one build switch, `UNIT_TESTING`. It is off by default, and configuring
with it on is what makes CTest know that there are tests at all:

```console
$ cmake -S . -B build -DUNIT_TESTING=ON
$ cmake --build build
$ cd build && ctest -N
Test project .../ucode/build
  Test #1: cram
  Test #2: custom
  Test #3: debugger

Total Tests: 3
```

Three suites, three ways of working. `cram` runs black-box scenarios of the command line. `custom` runs the
functional corpus through a runner written in ucode. `debugger` drives the debug protocol of chapter 60
against live processes. Beyond the switch, `UNIT_TESTING` also turns on `-DUNIT_TESTING` for the build and,
under Clang, adds a second interpreter binary, `ucode-san`, built with the address, leak and undefined
behaviour sanitisers, and a matching pair of test targets that run the same corpora through that binary.

## The command line suite

Cram tests are text files with indented shell lines and their expected output underneath, and the file
extension marks them: `tests/cram/test_basic.t`. CMake creates a Python virtual environment in the build
tree, installs cram into it, and registers a test that runs the `test_*.t` files with two environment
settings: `BUILD_BIN_DIR` set to the directory the built binaries live in, and `UCODE_BIN` set to the
command that should be invoked as `ucode` — the sanitised binary under Clang, and the ordinary one wrapped
in `valgrind --quiet --leak-check=full` otherwise.

The first lines of the file set up the environment for every scenario in it, and a scenario is a block of
comment-indented commands with the output that must come back:

```text
setup common environment:

  $ [ -n "$BUILD_BIN_DIR" ] && export PATH="$BUILD_BIN_DIR:$PATH"
  $ alias ucode="$UCODE_BIN"

  $ for m in $BUILD_BIN_DIR/*.so; do
  >   ln -s "$m" "$(pwd)/$(basename $m)"; \
  > done

check that ucode provides exepected help:

  $ ucode | sed 's/ucode-san/ucode/'
  Usage:
    ucode -h
```

The module symlinks in the setup are what let a scenario write `import * as fs from "fs"` without a `-L`
argument: cram runs each file in a directory of its own, so the search path finds the module beside the
script. This suite is the right home for anything that is really about the command line — an option, the
shape of a usage message, the behaviour of a script run as an executable file — because it is the only
suite that runs the binary the way a user does.

## The functional suite

The bulk of the coverage is `tests/custom`, and its runner is itself a ucode program, `run_tests.uc`. The
CTest target invokes it in strict mode with the module directory on the search path, and passes the
interpreter to exercise through the environment rather than the command line, which is how the same corpus
runs against the plain binary, the sanitised one or a wrapped one:

```text
COMMAND $<TARGET_FILE:ucode> -L $<TARGET_FILE_DIR:fs_lib>/*.so -S run_tests.uc
WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
```

Coverage is directories, and the layout is a numbered category per area followed by one file per subject:

```text
tests/custom/
├── 00_syntax/          01_arithmetic/       02_runtime/
├── 03_stdlib/          04_modules/          06_metamethods/
├── 05_lib_serial/      06_lib_uloop/        17_lib_ffi/
└── 99_bugs/            99_debugger/
```

The runner globs the category directories, skips any whose name names a library the build does not have,
globs the subjects inside each of them, and prints one line per subject; the last line totals the run, and
the runner's own exit status is the count of failed subjects, which is what CTest reads. Passing the path of
a subject restricts the run to it, which is how a single subject is reworked:

```console
$ cd tests/custom
$ ../../build/ucode -L ../../build -S run_tests.uc 01_arithmetic/01_division
##
## Running arithmetic tests
##

01_division ............................. OK
```

A category whose library is missing is announced rather than failed — "Skipping `uloop` tests (no library
found)" — which is what lets a full run pass on a machine without every optional dependency.

### The subject file

A subject file is a prose description of a behaviour followed by one or more test cases. The header is
documentation and nothing else, and it is written in plain prose, because it is read when a case fails:

```text
While arithmetic divisions generally follow the value conversion rules
outlined in the "00_value_conversion" test case, a number of additional
constraints apply.

-- Expect stdout --
Division by zero yields Infinity:
1 / 0 = Infinity
...
-- End --

-- Testcase --
print("Division by zero yields Infinity:\n");
printf("1 / 0 = %s\n", 1 / 0);
...
-- End --
```

Sections are introduced by a marker line and closed by `-- End --`. The recognised openers are `-- Args --`
for the arguments to pass the interpreter, `-- Vars --` for environment settings of the form `NAME=value`,
`-- Expect stdout --`, `-- Expect stderr --` and `-- Expect exitcode --` for what must come back, `-- File
name --` for the contents of a helper file, and `-- Testcase --` for the program itself. Several `--
Testcase --` sections in one file give several cases sharing one set of expectations, which is the shape most
subjects use. A closing marker written `-- End (no-eol) --` keeps the section's trailing newline out of the
comparison.

The interpreter is started with `-T','`, so a test case is compiled as a template: code goes between `{%`
and `%}`, values between `{{` and `}}`. A file whose subject is template behaviour is therefore written directly
as a template, and one whose subject is ordinary code reads naturally all the same. Two globals are defined
before the case runs: `TESTFILES_PATH`, the absolute path of the case's own `files` directory, and
`UCODE_BIN`, the command line of the binary under test. A case that needs a second script — a module to
import, a file to `include()` — keeps it in that directory and names it through `TESTFILES_PATH` rather than
building paths from the working directory:

```text
-- Testcase --
{%
	let real_printf = printf;

	include(TESTFILES_PATH + "/include.uc");
%}
-- End --
```

The two definitions are visible to the case as ordinary globals, which is what the following case prints when
it is run the way the runner runs it, with `-T`, a module path and the two `-D` definitions:

```ucode
//! opts: -T -D UCODE_BIN=build/ucode -D TESTFILES_PATH=/tmp/ucode-ch61-demo/files
{%
	printf("bin=%s files=%s\n", UCODE_BIN, TESTFILES_PATH);
%}
```
```text
bin=build/ucode files=/tmp/ucode-ch61-demo/files
```

Each case runs as a child whose standard input is the case text, whose standard output and error are
captured to temporary files, and whose working directory is the subject's own directory; the comparison
rewrites that directory out of the captured text before comparing it, so a message that quotes the script's
path is comparable between machines. A mismatch is reported as a labelled unified diff of expectation
against result, on standard output, which is the one part of a failing run worth reading closely:

```text
90_subject_name ......................... !
Testcase #1: Expected stdout did not match:
---
90_subject_name ......................... FAILED (1/1)
```

The `!` marks the case that diverged, the diff follows, and the line closes with the count.

Adding coverage is a directory entry and a file: the subject goes beside the ones on the subject's
behavioural area, with a name continuing the numbering, and the runner finds it without anything being
registered. The suite of chapter 60's protocol is kept apart from the rest for that reason, being
self-selecting by location. The `99_bugs` category is where a case goes when it was written against a
specific report; its subjects are named after the behaviour they pin down, and a failing one of those reads
as a regression rather than as a curious result.

## The debug protocol suite

`tests/custom/99_debugger/run_debugger_tests.uc` is a second runner, registered as its own CTest target and
also reachable on its own the way the functional runner is. It tests the protocol of chapter 60 rather than
the rendering of `udbg`, and it does it without a terminal: each case starts the target program with `-X1` —
attach mode with an initial breakpoint at line one — connects to the process's attach socket with the
`socket` module itself, writes protocol lines, and asserts on the parsed replies and on the target's own
standard output.

That shape is deliberate. Asserting on rendered text would tie the suite to the client's presentation;
driving it over a pty would tie it to a terminal; and starting the target through `debug.listen()` from
inside the script would exercise the nested-resume path rather than the one the interactive flows take, so a
breakpoint installed during a session and reached after a later `CONTINUE` would not behave as it does in
practice. The cases cover breakpoint installation and removal, the four movement commands, variable and
upvalue inspection, backtraces, the source range requests, disassembly and the error shapes. Where the
functional suite pins down what the language computes, this one pins down what a debugger sees.

## Fuzzing

`tests/fuzz` holds the harness: a `test-*.c` per target, each built as a LibFuzzer binary with the fuzzer,
address, leak and undefined-behaviour sanitisers, registered as a test that runs the binary against the
`corpus` directory with a maximum input length of 256 bytes, a ten-second per-input timeout and a total
budget of five minutes. The subdirectory is added only under Clang, and in the current tree it is commented
out of `tests/CMakeLists.txt`, so configuring and building it is a manual step; the corpus directory carries
no seeds, and the one target present is a skeleton whose entry point discards its input. Fuzzing the parser
is therefore an activity to set up rather than one that runs in place.

## Documentation from the sources

The reference pages on the website are generated from the repository, from the same block comments that sit
above the C functions the modules register. The toolchain is JSDoc, driven by `package.json` and
`jsdoc/conf.json`, and the one custom part is a JSDoc plugin, `jsdoc/c-transpiler.js`, which transpiles each
C file — keeping line numbers aligned — so that the doc comments above the registration functions are read
as JSDoc blocks. The configuration takes every `.c` file in the tree, and the output goes to `docs`. The
theme is its own repository, `ucode-lang/ucode-jsdoc-theme`, wired in as a dev dependency of the
toolchain:

```console
$ npm run doc
$ ls docs/*.html | wc -l
76
```

Two families of page come out. `module-`*name*`.html` is the module reference — the functions, the resource
types with their methods, the properties, the constants — and `lib_`*file*`.c.html` carries the same
material with its source attached, which is why reading the two side by side is possible. The tutorials in
`docs/tutorials` are Markdown with a manifest beside them, and they are published as `tutorial-`*nn*-*-*.html`.

This matters here because the comments and the modules are one artefact: a function documented with
`@function module:name#name` in its C file appears in the generated reference, and the same text is what a
manual chapter must agree with. Where this book and the comments disagree, one of the two is wrong, and the
comments have the advantage that they are regenerated; where the generated page documents a behaviour that
the interpreter does not have, the C comment is the thing to correct. The chapters of part II and part III
were checked against the modules by running them, which is the only authority, and against the reference
pages for wording.

The generation runs in continuous integration on every push to the main branch, publishing the directory as
a Pages site, and the workflow is `.github/workflows/jsdoc.yml`; the other workflows build the Debian
packages, the macOS build and the OpenWrt build against both the main branch and open pull requests.

## Highlighting

The interpreter's own syntactic highlighter lives in `debug_highlight.c`, together with the line editor that
`udbg` uses, and it is what produces the coloured source in a debugger session. It highlights both the
language and template files, in the terminal dialect of the client; the client itself supplies the column
layout and the frame path shown in chapter 60. It is in the repository for the debugger's sake rather than as
a filter, and its command line use is the reason a plain `highlight`-style tool is not needed to see a script
in colour where a terminal is all there is.

Third-party editor support — the tree-sitter grammars, the language server, the TextMate grammars, the
TypeScript typings — is surveyed in chapter 59, together with what is absent: there is no Pygments or Rouge
lexer, no Emacs mode, no formatter in the repository, and the `EDITORCONFIG` at the root is the extent of the
in-tree formatting configuration. A chapter of this book that shows a script with a tab in it is showing what
the file holds, and chapter 60 noted the debugger's way of drawing it.

## Summary

* Tests are behind `UNIT_TESTING`; with it on, CTest knows three of them: `cram`, `custom` and `debugger`,
  and under Clang the sanitised `ucode-san` binary and its pair of targets.
* `cram` runs the command line for real, with the built directory on the path and the built modules linked
  beside the script; it is where options and start-up behaviour are pinned down.
* `custom` is the functional corpus, run by `run_tests.uc` in strict mode: numbered categories, one file per
  subject, a prose description followed by cases with expectations, a labelled diff on a mismatch, the
  runner's exit status the count of failures, and categories for absent libraries skipped by name.
* A case is compiled in template mode and runs with `TESTFILES_PATH` and `UCODE_BIN` defined; helper files
  live in the subject's `files` directory, and the working directory is rewritten out of the comparison.
* `debugger` drives the protocol of chapter 60 over a socket against targets started with `-X1`, asserting
  on parsed replies and on the target's own output rather than on rendering.
* The fuzzer harness builds a LibFuzzer binary per target against the `corpus` directory; adding its
  subdirectory is manual today, the corpus carries no seeds and the one target is a skeleton.
* `docs` is generated from the module sources by JSDoc through the `c-transpiler` plugin, yielding the
  `module-` and `lib_` pages published by the `jsdoc` workflow, and it is the same documentation the manual
  chapters are written against.
* `debug_highlight.c` is the in-tree highlighter, used by the debugger client; editor integrations live
  outside the repository and are listed in chapter 59.
