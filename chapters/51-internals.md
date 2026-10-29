# Inside the interpreter

Source files referenced in this chapter: `lexer.c`, `include/ucode/internal/lexer.h`,
`compiler.c`, `include/ucode/internal/compiler.h`, `chunk.c`, `program.c`, `vm.c`,
`include/ucode/internal/vm.h`, `include/ucode/internal/chunk.h`,
`include/ucode/internal/program.h`.

The previous ten chapters treated the interpreter as a machine you program against: you compiled a
source, you ran a program, you handed values in and got values out. This chapter opens the machine. It
matters for three practical jobs: reading a crash or a traceback down to the instruction that caused it,
deciding what to believe about performance and memory, and reading the bytecode listings the debugger and
the trace output produce. None of the later chapters need what is here, and nothing here changes what
they say.

Everything below is specific to this implementation. It is also specific to the internal headers: the
opcode numbers, the operand formats and the chunk layout are declared in `include/ucode/internal/`, which
is installed with the source tree but is not part of the interface chapters 40 to 50 use. Internal names
carry `__hidden` visibility, which means they are not exported from `libucode.so`; a program of the kind
this chapter shows reaches the remaining structures through the header itself rather than through library
calls.

## The pipeline

Four stages, in this order:

```text
source text → tokens → (parse and emit, one pass) → bytecode chunks in a program → the VM
```

The lexer turns the bytes of one `uc_source_t` into tokens. The parser is a precedence-climbing parser —
a table of rules, one per token type, each rule a prefix function for when the token starts an expression
and an infix function for when it continues one. Code generation happens inside the same recursive descent:
there is no syntax tree anywhere in the tree of this repository, and no separate "compile" walk over one.
When the parser decides what a construct means it emits the instructions for it, directly into the chunk of
the function being compiled. Chapter 43 dealt with what the front end receives and what it hands back; here
is what happens in between.

One consequence of the single pass is worth having plainly in mind: a construct can only be compiled with
what the parser has already seen and what the compiler has recorded about the enclosing scopes. That is
why a forward-declared function must be announced before its call site (chapter 5), why a `break` outside a
loop is a syntax error and not a run-time one, and why error recovery skips ahead rather than back. When a
syntax error is reported, `uc_compiler_parse_synchronize()` drops tokens until it reaches something that can
begin a statement — `}`, `;`, `else`, `endif`, `endwhile`, `endfor`, `endfunc`, `return`, `break`,
`continue`, `let` — which is the boundary at which a second diagnostic can be trusted.

## Tokens

`uc_lex_state_t` names the states the scanner moves through, and the list explains the two modes the
language has. In raw mode the scanner is in `UC_LEX_IDENTIFY_TOKEN` between the outermost pair of braces it
recognises as program text; in template mode it alternates between identifying a tag opener and copying
literal text:

```text
UC_LEX_IDENTIFY_BLOCK   looking for the next tag or the end of file
UC_LEX_BLOCK_EXPRESSION_EMIT_TAG   inside {{ … }}
UC_LEX_BLOCK_STATEMENT_EMIT_TAG    inside {% … %}
UC_LEX_BLOCK_COMMENT               inside {# … #}
UC_LEX_IDENTIFY_TOKEN              scanning one ordinary token
UC_LEX_PLACEHOLDER_START/END       substituting an inline placeholder
UC_LEX_EOF
```

Chapter 16 covers the template tags from the language side. From the scanner side what matters is that a
template file produces the token type `TK_TEXT` for its literal runs, and that the compiler emits a `PRINT`
instruction per run; a template and the script that would build the same output by hand differ only in where
those `PRINT` instructions come from.

Token types are one enum, `uc_tokentype_t`, and they are the parser's whole alphabet. Numbers, strings and
regular expressions arrive as prepared `uc_value_t *` payloads on the token rather than as text to be
converted later: `TK_NUMBER` carries an integer, `TK_DOUBLE` a floating-point value, `TK_STRING` an interned
string, `TK_REXP` a compiled pattern. The keyword set is not a separate token type each; words such as `if`,
`while` and `let` do have their own types (`TK_IF`, `TK_WHILE`, `TK_LOCAL`), while contextual words are
matched against the lexeme with `uc_compiler_keyword_check()`. That distinction is why the brace-free block
syntax of chapter 7 works: `endif` is matched as a keyword where a block-end is wanted, not as a reserved
word that would then collide with a variable of that name.

## The precedence table

The parser's notion of precedence is one enum, in ascending binding strength. The order is the whole of the
rule; there is no second table to disagree with it:

```text
P_COMMA      ,
P_ASSIGN     = += -= *= /= %= <<= >>= &= ^= |= **= &&= ||= ??=
P_TERNARY    ?:
P_OR         || ??
P_AND        &&
P_BOR        |
P_BXOR       ^
P_BAND       &
P_EQUAL      == === != !==
P_COMPARE    < <= > >= in
P_SHIFT      << >>
P_ADD        + -
P_MUL        * / %
P_EXP        **
P_UNARY      ! ~ + - ++ -- (prefix)
P_INC        ++ -- (postfix)
```

`uc_compiler_parse_precedence()` climbs this ladder, taking operators while the next token binds tighter
than the level it was called at, which is what gives the familiar shape of expression parsing. The two
details that are visible from the language are where associativity comes from and where it does not.
`**` sits above `*` so that `2 ** 3 ** 2` groups to the right, and assignment sits below everything it
could take on the right — chapter 6 has the resulting table with examples. The table also shows `in`
grouping with the comparisons rather than with the bitwise operators, and `??` grouping with `||`, which is
what makes `a ?? b || c` parse as `(a ?? b) || c`.

## Chunks, the constant pool, and locals

Each function gets one `uc_chunk_t`: a byte vector of instructions, plus debug information. The debug part
is a record of statement spans and of variable spans, and it is what allows a name to be attached to an
operand when a listing is printed; it is also what the debugger turns a breakpoint line into an offset with
(chapter 60), and what the exception report quotes the offending source line from (chapter 14).

Numbers and strings do not travel in the instruction stream. They are added to the program's constant pool
and the instruction carries the index. `uc_vallist_add()` maintains the pool with separate sorted indexes
for integers, floating-point values and strings, so a repeated literal is not duplicated:

```ucode
let a = "same";
let b = "same";
print(a == b, " ", a === b, "\n");
```
```text
true true
```

The two bindings receive the same interned string, which is why the identity comparison holds. Values that
are neither numbers nor strings have no place in the pool; `true`, `false` and `null` are their own
instructions, and literal containers are built by the instructions of the next section.

The other structural fact about compiled code is that **a local variable is a stack slot**. Entering a
function sets a frame base; local slot *n* is then stack position *base + n*. A `let` therefore compiles to
"evaluate the initialiser and leave its value where it lands", with no store instruction at all:

```text
0000  LOAD8   {0x1}
0002  LOAD8   {0x2}
0004  LOAD8   {0x3}
0006  MUL
0007  ADD
```

Those five instructions are the whole of `let x = 1 + 2 * 3;`: the value seven is computed and left in the
slot the new local occupies. A later read is `LLOC` of that slot, and the assignment to such a variable is
`SLOC`, which writes the slot and leaves the value in place because the assignment is itself an expression —
the `POP` that follows a statement-level assignment discards the value the statement is not interested in:

```text
0008  LLOC    {0x1}
000d  LOAD8   {0x1}
000f  ADD
0010  SLOC    {0x1}
0015  POP
```

That is `x = x + 1;` — read the slot, add, store it back, drop the expression's value. A block pops its
locals when it exits, and the same popping at the end of a function body is what makes the frame reusable,
as it will be in the tail-call section.

## The instruction encoding

An instruction is an opcode byte followed by nothing, or by one operand of one, two, or four bytes, big
endian — the most significant byte first. There are seventy-one opcode values, and which of them take an
operand, and of what width and sign, is one table, `uc_vm_insn_format[]`, indexed by opcode: a positive
value is the operand width in bytes and a negative value marks the operand as signed. The table is the
whole of the encoding, and it is exported, which makes it readable from outside the library:

```text
[I_LOAD] = 4      [I_LOAD8] = 1     [I_LOAD16] = 2    [I_LOAD32] = 4
[I_LREXP] = 4
[I_LLOC] = 4      [I_LVAR] = 4      [I_LUPV] = 4
[I_CLFN] = 4      [I_ARFN] = 4
[I_SLOC] = 4      [I_SUPV] = 4      [I_SVAR] = 4
[I_ULOC] = 4      [I_UUPV] = 4      [I_UVAR] = 4      [I_UVAL] = 1
[I_NARR] = 4      [I_PARR] = 4
[I_NOBJ] = 4      [I_SOBJ] = 4
[I_JMP] = -4      [I_JMPZ] = -4     [I_JMPNT] = 4
[I_COPY] = 1
[I_CALL] = 4
[I_IMPORT] = 4    [I_EXPORT] = 4    [I_DYNLOAD] = 4
[I_STCALL] = 4
```

Anything absent from the table takes no operand, including every arithmetic and comparison operator. Four
operands are not plain numbers:

| Instruction | Operand |
|---|---|
| `JMP`, `JMPZ` | a branch distance, biased: the stored value minus `0x7fffffff` is the distance from the opcode byte to the target, so `target = offset + distance` |
| `ULOC`, `UUPV`, `UVAR` | the low 24 bits are a slot, upvalue index or name index; the high 8 bits are an opcode naming the operation, and the handler dispatches through it |
| `CALL` | bits 0–15 the argument count, bits 16–28 the number of spread arguments, bit 31 "method call" |
| `STCALL` | the upper 16 bits are the callee's slot in `uc_stdlib_functions[]`, the lower 16 bits the argument count |
| `CLFN`, `ARFN` | a 1-based function id, followed in the stream by four bytes per upvalue the function captures |

The bias in the branch operand and in a capture word is the same trick: an unbiased signed value cannot be
distinguished from an unpatched zero, and the compiler patches a jump after it has emitted the block it
branches over. A capture word is `-(slot + 1)` for an enclosing *local* — always negative — and the
enclosing function's *upvalue index* for a name that was already an upvalue — never negative.

`NOOP` is opcode zero, is absent from the format table, and has no case in the dispatch switch. Encountered
as an instruction it would raise "unknown opcode". It exists because the compiler emits a single zero byte
immediately after certain `RETURN`s, as the next section describes; nothing executes it.

## The instruction set

Grouped by what they are for. The name column is the mnemonic as the trace and the debugger print it, and
is the identifier `I_` plus that name in the internal header.

Loading values:

| Mnemonic | Operand | Effect |
|---|---|---|
| `LOAD` | constant index | push the constant |
| `LOAD8`, `LOAD16`, `LOAD32` | immediate | push the integer |
| `LNULL`, `LTRUE`, `LFALSE` | — | push the respective value |
| `LREXP` | constant index | push a fresh regexp from the pooled pattern, its first byte the flag bits |
| `LTHIS` | — | push the current frame's `this` |
| `LVAR` | constant index naming a variable | look the name up through the scope chain; push `null` if absent, raise a reference error in strict mode |
| `LLOC`, `LUPV` | slot, upvalue index | push a local, push an upvalue (an open one reads through to its slot) |
| `LVAL` | — | pop a key and the value below it, push the keyed read — dispatching `__get__` |
| `PVAL` | — | as `LVAL` but leaving the container in place, for compound assignment |
| `COPY` | depth | push again the value *depth* places down the stack |

Storing:

| Mnemonic | Operand | Effect |
|---|---|---|
| `SVAR` | name index | store into the scope that owns the name, creating it in the outermost reachable one, then push the value back |
| `SLOC`, `SUPV` | slot, upvalue index | write the top of the stack into a local or upvalue, leaving the value there |
| `SVAL` | — | pop container, key and value, store through `ucv_key_set()` (dispatching `__set__`), push the result |
| `ULOC`, `UUPV`, `UVAR`, `UVAL` | packed index and operator | read, combine with the popped right operand, store, push the new value; the operator is carried in the operand |

Containers:

| Mnemonic | Operand | Effect |
|---|---|---|
| `NARR` | capacity | push a new empty array with room reserved for that many elements |
| `PARR` | count | append the *count* values above the array beneath them, then pop them |
| `MARR` | — | pop an array and append its elements to the array on the stack top; anything else raises "is not iterable" |
| `NOBJ` | (ignored) | push a new empty object |
| `SOBJ` | count, even | raw-store the *count*/2 key and value pairs above the object beneath them, then pop them |
| `MOBJ` | — | spread an object's keys, or an array's elements under index keys, into the object below |

`SOBJ` writes with `ucv_key_rawset()`, so the `__set__` metamethod of chapter 12 does not see the keys an
object literal is built from; a spread by contrast goes through the ordinary object store.

Operators: `ADD`, `SUB`, `MUL`, `DIV`, `MOD`, `EXP` take two values and push one, with the division and
integer-overflow behaviour of chapter 6; `BOR`, `BXOR`, `BAND`, `LSHIFT`, `RSHIFT` do the same for the
bitwise operators, producing unsigned results; `EQ`, `NE`, `EQS`, `NES`, `LT`, `LE`, `GT`, `GE` push a
boolean; `IN` asks whether the lower value is a key or member of the higher one; `NOT` is the logical
negation of truthiness, `COMPL` the bitwise complement, `PLUS` and `MINUS` the unary coercions.

Control:

| Mnemonic | Operand | Effect |
|---|---|---|
| `JMP` | biased distance | branch unconditionally; out of range raises "jump target out of range" |
| `JMPZ` | biased distance | pop a value and branch when it is falsy |
| `JMPNT` | packed type set, depth and distance | pop a value and branch when its type is outside the packed set, pushing `null` in that case |
| `CALL` | packed counts | call, as below |
| `STCALL` | packed slot and argument count | invoke a standard library function by slot, without a call frame; the arguments are the top stack entries and the result is pushed |
| `RETURN` | — | end the frame, leaving its result on the caller's stack |
| `CUPV` | — | close the open upvalues of the frame about to be left, then pop |
| `POP` | — | pop one value, and take one step of the collector |
| `PRINT` | — | pop one value and write it to the VM output, strings raw and containers as JSON |

`PRINT` is what a template's literal text compiles to; `print()` as a language function is a normal call to
a native function, which is why a listing of `print(x, "\n")` shows `LVAR`, `LLOC`, `LOAD`, `CALL`.

`STCALL` calls a standard library function by its slot in the order-frozen `uc_stdlib_functions[]` table,
not by looking its name up in the runtime scope. That is why a user-defined `type`, `die`, `splice` or
`rawdelete` cannot shadow the call, and why an empty or retired slot raises a runtime error rather than
invoking another function. The instruction carries no receiver and is never a tail call. The compiler
emits it for `typeof`, `throw` and the rest elements of destructuring patterns; emitting it also records
bytecode version `0x03`, so only a program actually using one of these features is serialised in a form
an older VM rejects. The trace prints the slot's name beside the operand — `STCALL {0x210001} ; type` —
and the debugger's disassembly carries the same name in its `stdlib_name` field.

Iteration and lifetime:

| Mnemonic | Operand | Effect |
|---|---|---|
| `NEXTK`, `NEXTKV` | — | advance the iterator state on the stack, pushing the next key (with the value, for `NEXTKV`) and the new state; at the end pushing nulls |
| `DELETE` | — | pop key and container, remove the key, push whether it was removed; a non-object raises a reference error |
| `EXPORT` | slot | capture a local as an upvalue and append it to the program's export list |
| `IMPORT` | packed export index and target upvalue | bind an imported name; a target of `0xffff` means the wildcard form, whose following bytes list the exported names to collect into a constant object |
| `DYNLOAD` | packed count and base upvalue | pop a module name, load it, then bind the listed exports, or a copy of the whole module scope when the count is zero |

`IMPORT` and `EXPORT` belong to the compile-time module model of chapter 17 and run once, when the module
body runs; `DYNLOAD` is what a dynamic `import()` or `require()` compiles to, and it can raise. A missing
named export in the static case binds `null` rather than failing — an import that does not resolve is not a
compile error in that form.

## Closures and upvalues

A function value is made by `CLFN`, or by `ARFN` for an arrow function, carrying the function id; the two
differ only in the flag set on the closure. A function that references a name from an enclosing function
declares one upvalue each, and the closure instruction is followed by one four-byte word per upvalue. That
word is the whole of the link between the two frames, and the listing prints it:

```ucode
function counter() {
	let n = 0;

	return function () {
		n++;

		return n;
	};
}

let next = counter();

print(next(), next(), "\n");
```
```text
12
```

(`print()` joins its arguments without a separator, chapter 9.)

Compiled, the same program reads:

```text
; function counter: 0 args, 0 upvalues, 14 bytes
0000  LOAD8   {0x0}
0002  CLFN    {0x3}	; (anonymous), 1 upvalue
             capture -2
000b  RETURN
```

The capture word decodes to `-2`, and the encoder's rule is `-(slot + 1)`, so slot 1 of `counter`'s frame is
what is being captured — which is `n`. Had `counter` itself been nested one level deeper and `n` reached
through an upvalue rather than a local, the word would have been non-negative and named the enclosing
upvalue index instead.

While the enclosing frame is live the upvalue is *open*: it names a slot in that live frame rather than
holding a value, so both functions see the one variable, and a write through either is visible to the
other. When the enclosing frame is about to be left, the upvalues pointing into it are closed: the reference
copies the slot's value into itself and stops aliasing the stack. The closing is driven by the stack height,
so it catches every local that a block is leaving, and the trace prints each one as a `{!slot}` line when
`-t` is on. Once closed, an upvalue is a value cell; the returned closure above keeps `n` alive exactly
because the reference that closed owns it.

Reading and writing an upvalue from the inner function is visible in the listing of the same example:

```text
; function : 0 args, 1 upvalues, 19 bytes
0000  LOAD8   {0x1}
0002  UUPV    {0x0}	; with PLUS
0007  LOAD8   {0x1}
0009  SUB
000a  POP
000b  LUPV    {0x0}	; n
0010  RETURN
```

The body `n++; return n;` is the instruction sequence for a postfix increment: push one, `UUPV` adds it to
upvalue 0 and leaves the new value, subtract one to recover the value the expression evaluates to, discard
that with `POP` because it is a statement, then read the upvalue back for the return.

## The calling convention

At a call site the callee and its arguments are already on the stack in this order, lowest first: an
optional receiver, the function value, then the arguments. `CALL` says how to read that arrangement. The
function value sits at depth *nargs* — one more, `nargs + 1`, when the method bit is set, which is also
where the receiver is taken from. Arrow functions take no receiver at all: they inherit the enclosing
frame's `this`, which is the mechanism behind chapter 8's "arrow functions have no `this`".

Spread arguments complicate the arrangement, because `f(...a, 1, ...b)` does not know its final arity until
it runs. The packed spread count tells the call how many of the pushed arguments are arrays to be flattened;
the call builds a temporary array of what it has, splices each marked argument's elements in, and reshuffles
the stack to the real argument list. Excess arguments beyond a fixed-arity function's parameters are
discarded; a variadic function instead finds an internal ellipsis marker in place of the extras, which is
what `arguments` reports.

The frame that a call pushes records the base of its arguments in the stack, the closure or native function
being run, the receiver, the argument count, whether it is a method call, and whether the function was
compiled in strict mode. Native functions get a frame of the same shape. The count of frames is capped at
1000, and exceeding it raises the runtime error `Too much recursion`; chapter 14 shows the shape of that
report and chapter 8 the depth a recursive script reaches before it.

## Tail calls

A call whose result is returned directly — `return f();` — has nothing left to do in the calling frame, so
the compiler marks the return and the VM replaces the current frame rather than pushing a new one. The
mark is a zero byte after the return instruction, which is why a listing shows a `NOOP` there:

```ucode
function direct() {
	return indirect();
}

function guarded() {
	try {
		return indirect();
	} catch (e) {
		return e;
	}
}
```

The two functions compile as follows. `indirect()` is not defined here, and that does not matter: the
question is what the compiler emits, not what happens when the code runs.

```text
; function direct: 0 args, 0 upvalues, 14 bytes
0000  LVAR    {0x0}
0005  CALL    {0x0}	; 0 args, 0 spreads
000a  RETURN
000b  NOOP
000c  LNULL
000d  RETURN

; function guarded: 0 args, 0 upvalues, 25 bytes
0000  LVAR    {0x0}
0005  CALL    {0x0}	; 0 args, 0 spreads
000a  RETURN
000b  JMP     {+12}
0010  LLOC    {0x1}	; e
0015  RETURN
0016  POP
```

`direct` has the marker; `guarded` does not, and it cannot have one. A `return` inside a `try` block is a
return the block still has to be protected for, because an exception from the callee has to find the
handler; the compiler tracks a nesting count of enclosing `try` blocks and suppresses the marker while that
count is above zero. So the presence or absence of the `NOOP` byte in a listing tells you whether a frame is
kept, and a recursion that is a tail call in one function is a frame per level in another whose body has
acquired a `try` around it. Collapsed frames are counted in the frame, so a backtrace over tail calls
reports the depth that was avoided rather than pretending the frames were never there.

## Exceptions are addressed out of line

A `try` block costs nothing inside the instruction stream: there is no handler instruction to execute on the
way through protected code. What the compiler adds is an entry to the chunk's exception-handling range
table, giving a span of offsets, the offset of the handler code, and the stack slot to unwind to. When an
exception is raised the VM searches the current chunk's ranges for one containing the current offset, and a
hit restores the stack to the recorded slot and sets the instruction pointer to the handler. Nothing on the
normal path is examined at all.

The handler is compiled as code placed after the protected block, which is what the listing of `guarded`
above shows: the `JMP` after the return skips over `LLOC`/`RETURN` to the continuation past the block, and
that skipped section is the handler, entered only by the range table. A `catch` variable is a local of the
handler's own scope, read with `LLOC`, and it goes out of existence with it. A handler whose span has ended
is no longer found, which is why an exception escapes an inner `try` and reaches an outer one without any
instruction being involved. The range table travels in the debug part of the chunk, so a chunk written
without debug information keeps it: it is not decoration, and without it the exception would have nowhere to
land.

## Running the code

`uc_vm_execute()` builds the closure over the program's entry function (chapter 43), pushes a frame based
at slot zero, pushes a placeholder for the result, and enters the dispatch loop. The loop decodes one
instruction — reading its operand into a union and advancing the instruction pointer — and switches on the
opcode. Nothing else drives the interpreter: there is no scheduler and no callback between instructions,
although a breakpoint check does run inside the decode step, which is how a breakpoint at an offset fires
when control reaches that offset (chapter 60).

The collector is driven from that same loop, from one instruction: `POP` calls `uc_vm_gc_step()`, which does
nothing until the VM's allocation count reaches the interval, at which point the cycle collector runs and
the count resets. The interval is the one chapter 18 discusses and `-g` changes: `UC_GC_DEFAULT_INTERVAL`,
one thousand allocations. A program whose allocation rate is high but whose `POP` rate is low can therefore
hold a cycle longer than the interval suggests, and a `gc()` call from the script runs the collector
immediately rather than waiting for a `POP`.

`uc_vm_execute()` finishes by translating the run's end into one of the five statuses of chapter 46, and
on an exception it invokes the installed handler. Nothing in this chapter changes that contract; a host
still sees only the status and the value.

## The compiled file

Chapter 47 has the format in full: the magic word, the version carried in the top byte of the flags word,
the sources, the constant pool, the exports, and then the function chunks in the same byte arrangement this
chapter describes. A program using `I_STCALL` records version `0x03`; one using none of the newer
instructions is written as `0x02`, the oldest version this release accepts. Two facts from it belong here because they explain listings. A loaded program is a
program in every respect — it is dispatched and run the same way, more than once — and the debug information
is what carries the statement spans, the variable name spans and the exception ranges along with the
instructions. A program compiled with `debug = false` is smaller chiefly because that information is
absent, and the consequence is not only cosmetic: the exception still lands on its handler, but nothing can
say which name a slot held.

## Reading a listing

Two facilities produce these listings. The first is the trace: `ucode -t` runs the program while printing
every step, and is the instrument for a question of the form "what is this actually doing". Its output goes
to standard error, and it prints three kinds of line. A source-context line names the file, line and the
bytes of the statement about to run, with the statement highlighted; a frame line prints a frame when one is
pushed; and an instruction line gives the offset, the mnemonic, the operand, and an annotation naming what
the operand means. Under the instruction lines, each stack push, pop and slot write is reported with the
slot it touched. Colour codes surround the source-context lines, dropped from the next listing along with
the rest of the terminal's escapes:

```text
          f.uc:1  let total = 0;
  [*] CALLFRAME[0]
   |- stackframe 0/0
   |- ctx null
   `- 0 upvalues
  [+0] null
          f.uc:1  let total = 0;
00000000  LOAD8 {0}
  [+1] 0
          f.uc:1  let total = 3;
00000002  LOAD8 {3}
  [+2] 3
          f.uc:2  total += 3 * 4;
00000004  LOAD8 {4}
  [+3] 4
          f.uc:2  total += 3 * 4;
00000006  MUL
  [-3] 4
  [-2] 3
  [+2] 12
00000007  ULOC {0x2d000001}	; "total" (ADD)
  [-2] 12
  [+2] 12
  [!1] 12
0000000c  POP
  [-2] 12
```

The annotation on `ULOC` shows both halves of its packed operand, the index and the operation; the three
bracket forms are `[+slot]` for a push, `[-slot]` for a pop and `[!slot]` for a slot write. A call adds a
frame line at the call and a `CALLFRAME[n]` block giving the new frame's base, receiver and upvalue count:

```text
0000000f  CALL {0x1}
  [*] CALLFRAME[1]
   |- stackframe 3/5
   |- ctx null
   `- 0 upvalues
          g.uc:1  function twice(v) {
00000000  LLOC {0x1}	; "v"
  [+5] 21
```

The second facility is a disassembly of a whole function rather than of a run. `udbg`'s `disassemble`
command does it against a live program, and chapter 60 covers it. It needs a process being debugged, so the
listing below comes from a small program of this chapter's own, which compiles a script and walks the bytes
of every chunk, decoding them with the exported format table and naming locals through the exported
variable-span lookup. It is deliberately a straightforward linear sweep, which means it reads the extra
words an instruction carries — the capture words after a closure, the counts after a spread call — from the
width it just decoded, and it prints operand values the way the table gives them, biased where the table is
biased:

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <ucode/ucode.h>
#include <ucode/internal/vm.h>
#include <ucode/internal/chunk.h>
#include <ucode/internal/program.h>

/* The single list of mnemonics is an X-macro in the internal header; expanding it
 * a second time here yields the names belonging to the opcode numbers. */
#undef __insn
#define __insn(_name) #_name,
static const char *insn_names[] = { __insns };
#undef __insn

/* Function ids are 1-based positions in the program's function list. */
static uc_function_t *
function_by_id(uc_program_t *program, size_t id)
{
	size_t i = 1;

	uc_program_function_foreach(program, fn)
		if (i++ == id)
			return fn;

	return NULL;
}

static void
disassemble(uc_program_t *program)
{
	uc_program_function_foreach(program, fn) {
		uc_chunk_t *chunk = &fn->chunk;

		printf("; function %s: %zu args, %zu upvalues, %zu bytes\n",
		       fn->name, fn->nargs, fn->nupvals, chunk->count);

		for (size_t off = 0; off < chunk->count; ) {
			uint8_t op = chunk->entries[off];
			int8_t fmt = op < __I_MAX ? uc_vm_insn_format[op] : 0;
			size_t wide = (size_t)(fmt < 0 ? -fmt : fmt);
			size_t captures = 0;
			uint32_t arg = 0;
			char note[96] = "";

			if (op >= __I_MAX) {
				printf("%04zx  <invalid opcode 0x%02x>\n", off, op);

				break;
			}

			/* operands are big endian, most significant byte first */
			for (size_t i = 0; i < wide; i++)
				arg = arg * 0x100 + chunk->entries[off + 1 + i];

			switch (op) {
			case I_LLOC:
			case I_SLOC:
			case I_LUPV:
			case I_SUPV:
				{
					uc_value_t *name = uc_chunk_debug_get_variable(
					    chunk, off, arg, op == I_LUPV || op == I_SUPV);

					snprintf(note, sizeof(note), "; %s",
					         name ? ucv_string_get(name) : "(?)");

					break;
				}

			case I_ULOC:
			case I_UUPV:
			case I_UVAR:
				snprintf(note, sizeof(note), "; with %s", insn_names[arg >> 24]);
				arg &= 0x00ffffff;

				break;

			case I_JMP:
			case I_JMPZ:
				snprintf(note, sizeof(note), "; to %04zx",
				         off + (size_t)((int32_t)arg - 0x7fffffff));

				break;

			case I_CLFN:
			case I_ARFN:
				{
					uc_function_t *fn2 = function_by_id(program, arg);

					captures = fn2 ? fn2->nupvals : 0;

					snprintf(note, sizeof(note), "; %s, %zu upvalue%s",
					         fn2 && *fn2->name ? fn2->name : "(anonymous)",
					         captures, captures == 1 ? "" : "s");

					break;
				}

			case I_CALL:
				snprintf(note, sizeof(note), "; %u arg%s, %u spread%s%s",
				         arg & 0xffff, (arg & 0xffff) == 1 ? "" : "s",
				         (arg >> 16) & 0x7fff,
				         ((arg >> 16) & 0x7fff) == 1 ? "" : "s",
				         (arg & 0x80000000) ? ", method" : "");

				break;

			default:
				break;
			}

			if (fmt < 0)
				printf("%04zx  %-7s {%+d}\t%s\n", off, insn_names[op],
				       (int32_t)arg - 0x7fffffff, note);
			else if (wide)
				printf("%04zx  %-7s {0x%x}\t%s\n", off, insn_names[op], arg, note);
			else
				printf("%04zx  %-7s\t\t%s\n", off, insn_names[op], note);

			for (size_t i = 0; i < captures; i++) {
				uint32_t raw = 0;

				for (size_t j = 0; j < 4; j++)
					raw = raw * 0x100 +
					      chunk->entries[off + 1 + wide + 4 * i + j];

				printf("             capture %+zd\n",
				       (ssize_t)((int32_t)raw - 0x7fffffff));
			}

			off += 1 + wide + 4 * captures;
		}

		printf("\n");
	}
}

static const char *script =
	"function counter() {\n"
	"	let n = 0;\n"
	"	return function () {\n"
	"		n++;\n"
	"		return n;\n"
	"	};\n"
	"}\n"
	"let next = counter();\n"
	"print(next(), next(), \"\\n\");\n";

int
main(void)
{
	uc_parse_config_t config = { 0 };
	uc_program_t *program;
	uc_source_t *source;
	char *error = NULL;

	config.raw_mode = true;

	source = uc_source_new_buffer("counter.uc", strdup(script), strlen(script));
	program = uc_compile(&config, source, &error);
	uc_source_put(source);

	if (!program) {
		fprintf(stderr, "%s", error);

		free(error);

		return 1;
	}

	printf("; %d opcodes\n\n", __I_MAX);

	disassemble(program);

	uc_program_put(program);

	return 0;
}
```

```text
; 70 opcodes

; function main: 0 args, 0 upvalues, 54 bytes
0000  CLFN    {0x2}	; counter, 0 upvalues
0005  LLOC    {0x1}	; counter
000a  CALL    {0x0}	; 0 args, 0 spreads
000f  LVAR    {0x0}	
0014  LLOC    {0x2}	; next
0019  CALL    {0x0}	; 0 args, 0 spreads
001e  LLOC    {0x2}	; next
0023  CALL    {0x0}	; 0 args, 0 spreads
0028  LOAD    {0x1}	
002d  CALL    {0x3}	; 3 args, 0 spreads
0032  RETURN 		
0033  NOOP   		
0034  LNULL  		
0035  RETURN 		

; function counter: 0 args, 0 upvalues, 14 bytes
0000  LOAD8   {0x0}	
0002  CLFN    {0x3}	; (anonymous), 1 upvalue
             capture -2
000b  RETURN 		
000c  LNULL  		
000d  RETURN 		

; function : 0 args, 1 upvalues, 19 bytes
0000  LOAD8   {0x1}	
0002  UUPV    {0x0}	; with PLUS
0007  LOAD8   {0x1}	
0009  SUB    		
000a  POP    		
000b  LUPV    {0x0}	; n
0010  RETURN 		
0011  LNULL  		
0012  RETURN
```

Read from the top: the main function makes the closure for `counter`, calls it twice through the `next`
local, and calls `print` with three arguments; the `NOOP` after the last `RETURN` is the tail-call marker
for the final `print` call. `counter` loads zero — that is `n`'s initialiser, left in the slot — and makes
the inner closure, capturing one upvalue at the encoded `-2`, slot 1. The anonymous function has the one
upvalue and no arguments, and its body is the postfix increment and read traced above. The names shown for
slots come from the chunk's variable spans, so they are absent where the chunk was compiled without debug
information; the `LVAR` and `LOAD` lines name no constant because the constant pool is not readable through
the public header, which is where the trace output has the advantage: it annotates constant operands with
the value, as its `; "print"` above shows.

A last observation on which of the three names is printed where. A function value's own name comes from the
program's function table, and an anonymous function has an empty one — the third chunk is headed
`; function :` because nothing names it. The debugger resolves the same thing from the variable spans
instead, which is why chapter 60's backtrace can call that closure by the name it was bound to.

## Summary

* Parsing and code generation are one pass: a precedence-climbing parser emits instructions directly into
  the chunk of the function being compiled, so a syntax error is a fact about text the parser cannot use
  and recovery means skipping to a statement boundary.
* A local variable is a stack slot of its frame, so an initialiser is a computation left in place rather
  than a store; a block exit pops its locals.
* An instruction is an opcode byte plus an optional big-endian operand of one, two or four bytes; the
  exported `uc_vm_insn_format[]` table gives every width and sign. Branch distances and closure capture
  words are biased by `0x7fffffff`. Compound updates pack an operator into the top byte of the operand and
  calls pack argument, spread and method counts.
* A closure instruction carries four bytes per upvalue: negative for a captured enclosing local, encoded as
  `-(slot + 1)`, non-negative for an inherited upvalue index. Open upvalues alias a live slot; closing one
  copies the value out.
* `NOOP` after a `RETURN` is the tail-call marker, and a `return` inside a `try` never carries one — the
  frame has to stay for the handler.
* Exception handling lives in a per-chunk range table of spans, handlers and unwind targets, consulted only
  when something is raised; it travels with the chunk even when the rest of the debug information is
  dropped.
* `POP` drives the collector, so the allocation interval of chapter 18 is measured in allocations between
  pops.
* Read a run with `ucode -t`; read a function with `udbg`'s `disassemble`, or with a sweep over the chunk
  bytes against the exported format table.
