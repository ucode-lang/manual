# ucode

### A small ECMAScript-like scripting language for Linux systems

*A comprehensive ucode programming manual*

<!-- no pdf -->
**Download.** A PDF edition of this manual — the same text, typeset for print
and offline reading — is available for download
[here](ucode-manual.pdf).
<!-- /no pdf -->

---

**Reading order.** Part I is a tutorial and reads straight through. Parts II–III are a
reference; you can drop into any section. Part IV assumes you want to put ucode inside
your own C program. Part V is about where ucode lives in the wild.

---

## Part I: The language

1. **[Introduction](chapters/01-introduction.md)** · What ucode is, why it exists, how it
   differs from Lua, JavaScript and shell scripts; the shape of the implementation;
   license and authorship.
2. **[Installing ucode](chapters/02-installing.md)** · Building with CMake, the feature
   toggles and what each costs, packaging in OpenWrt and Debian, cross-compiling for a
   router, the runtime library search path.
3. **[A first program](chapters/03-first-program.md)** · `print`, statements and blocks,
   comments, the `-e` one-liner, exit status, shebang lines, `ucc` and `utpl`.
4. **[Values and types](chapters/04-values-types.md)** · The value types, `type()` and
   its tenth name `resource`, truth and coercion, signed and unsigned integers, the
   number line's edge cases.
5. **[Names, scope and bindings](chapters/05-names-scope.md)** · `let`, `const`, global
   variables, function scope, block scope, closures and upvalues, strict mode.
6. **[Operators](chapters/06-operators.md)** · Arithmetic, comparison and the two notions
   of equality, logical and nullish operators, bitwise operators and unsigned results,
   assignment forms, `delete`, `in`, optional chaining, the precedence table, the
   division-by-zero and `**` associativity quirks.
7. **[Control structures](chapters/07-control-structures.md)** · `if`, `while`,
   `for(;;)`, `for ... in` with one and two loop variables, `switch`, the brace-free
   alternative syntax, `break` and `continue`.
8. **[Functions](chapters/08-functions.md)** · Declarations, expressions, arrow functions,
   methods, `this`, forward declarations, arity and missing arguments, recursion limits,
   tail calls, making values callable with `__call__`.
9. **[Strings](chapters/09-strings.md)** · Literals and escapes, byte semantics and
   UTF-8, the length question, `sprintf`/`printf` and every format specifier, the string
   builtins.
10. **[Arrays](chapters/10-arrays.md)** · The array value, indexing and negative indices,
    holes and `length`, growth, the array builtins, copying and aliasing.
11. **[Objects](chapters/11-objects.md)** · Ordered hash tables, key stringification and
    the null-byte rule, insertion order, literal syntax, merging with spread, `keys`,
    `values`, `exists`, `rawget`/`rawset`/`rawdelete`.
12. **[Prototypes and metamethods](chapters/12-prototypes-metamethods.md)** · The
    prototype chain, `proto()`, inheritance without classes, the five metamethods,
    metamethods as fallbacks, `in` and prototypes, the `this` binding.
13. **[Regular expressions](chapters/13-regexp.md)** · POSIX ERE, flags, `regexp()`,
    `match`, `replace`, `wildcard`, capture groups, why patterns are not Perl.
14. **[Errors and exceptions](chapters/14-errors.md)** · Runtime errors, the exception
    types, the exception object, `try`/`catch` (there is no `throw` statement and no `finally`), `die`,
    `assert`, `warn`, `exit`, tracebacks.
15. **[JSON and other notations](chapters/15-json.md)** · `json()` for parsing (text and
    stream), `%J` for serialising, the ucode-literal round trip, what cannot be
    serialised, and why there is no `json.parse`.
16. **[Templates](chapters/16-templates.md)** · Template mode (`-T`), expression / statement /
    comment tags, block bodies and their terminating words, whitespace control, `render()`,
    generating configuration files.
17. **[Modules and program organisation](chapters/17-modules.md)** · `import`/`export`, dynamic
    `import()`, `require()`, `include()`, the search path and the `modules` registry, writing and
    shipping a script module.
18. **[Memory](chapters/18-memory.md)** · Reference counting and the cycle collector, no
    finalisers, `gc()` and `-g`, roots, closures, measuring.
19. **[Idiosyncrasies](chapters/19-idiosyncrasies.md)** · The behaviours that surprise
    people arriving from JavaScript, Lua or shell, and why they are that way; a
    migration appendix in miniature.
## Part II: The standard library

20. **[The core environment](chapters/20-core-environment.md)** · Predefined globals
    (`ARGV`, `SCRIPT_NAME`, …), how builtins are registered, the full builtin index.
21. **[Strings and formatting](chapters/21-lib-strings.md)** · Complete reference for the
    string builtins, with the `printf` specifier table reproduced in full.
22. **[Arrays and objects as containers](chapters/22-lib-containers.md)** · The functional
    toolkit (`map`, `filter`, `sort`, `slice`, `splice`, `push`, `uniq`, …) and the
    recipes built from it: chunking, flattening, grouping, de-duplicating, merging.
23. **[Time](chapters/23-lib-time.md)** · `time`, `clock`, `sleep`, `localtime`,
    `gmtime`, `timelocal`, `timegm`, monotonic versus wall clock.
24. **[math](chapters/24-lib-math.md)** · Every function, the exported constants, seeding,
    platform-dependent results.
25. **[fs](chapters/25-lib-fs.md)** · Paths, stat and the stat fields, directories,
    walking, file helpers, the `/proc` interface, `fs.proc` handles, the `O_*` constants.
26. **[io](chapters/26-lib-io.md)** · File handles, the `io` module, read/write modes,
    buffering, seeking, `popen`, pipes, non-blocking handles.
27. **[struct and binary data](chapters/27-lib-struct.md)** · The `pack`/`unpack` format
    language, byte order, padding, the buffer object.
28. **[digest, zlib, base64 and hex](chapters/28-lib-digest-zlib.md)** · Hashing
    (incremental and one-shot), the available algorithms and how they are selected,
    compression and decompression streams, `b64enc`/`b64dec`, `hex`, `hexenc`.
29. **[ffi: calling C without writing C](chapters/29-lib-ffi.md)** · Declaring symbols,
    type names, calling conventions, callbacks, memory, and the limits of the approach.
30. **[Processes and signals](chapters/30-lib-process.md)** · `system()`, `signal()`,
    `fs.popen`, `uloop` processes, exit codes and the shell's involvement.
31. **[log](chapters/31-lib-log.md)** · Writing to the system log from ucode, priorities
    and facilities, identity and backend selection.
## Part III: Networking and system integration

32. **[socket](chapters/32-lib-socket.md)** · Creating sockets, the address table forms,
    the method set, datagrams and streams, timeouts and non-blocking operation,
    `recvfrom`/`accept` return shapes, the constant tables.
33. **[resolv and netaddr](chapters/33-lib-resolv-netaddr.md)** · Resolver calls, and the
    `netaddr` address/CIDR value model — constructing, validating, matching and containment.
34. **[rtnl: routing and interfaces via netlink](chapters/34-lib-rtnl.md)** · The
    object-schema model, links, addresses, neighbours, routes, rules, traffic control,
    and the mutating `set` calls.
35. **[nl80211: wireless](chapters/35-lib-nl80211.md)** · Interface dumps, station tables,
    scans, the capability/flag enumerations, how this module drove the new Wi-Fi stack.
36. **[uloop: the event loop](chapters/36-lib-uloop.md)** · Timers, intervals, I/O
    watchers, signals, processes, running and stopping, and writing a daemon in ucode.
37. **[ubus](chapters/37-lib-ubus.md)** · Connections, calls and status codes, objects and
    procedures, subscribe/notify, and publishing a service from ucode.
38. **[uci](chapters/38-lib-uci.md)** · Cursors, sections and options, iteration,
    changes and commits, arrays inside UCI, the delta against `uci show`.
39. **[serial](chapters/39-lib-serial.md)** · Serial ports, baud rates and line settings.
## Part IV: Embedding ucode in C

40. **[An embedding overview](chapters/40-capi-overview.md)** · What to link, what to
    include, the shape of the API, a 40-line host program walked line by line.
41. **[Values in C](chapters/41-capi-values.md)** · `uc_value_t`, the tagged representation,
    creation and access for every type, and the ownership rules that decide whether you
    must call `ucv_get`.
42. **[The virtual machine state](chapters/42-capi-vm.md)** · `uc_vm_t`, the scope stack,
    the registry, the globals table, running code and reading results.
43. **[Compiling sources](chapters/43-capi-compiler.md)** · Sources and their names,
    `uc_compile`, the shape of a compile error, writing and loading a program.
44. **[Native functions](chapters/44-capi-native-functions.md)** · `uc_cfn_ptr_t`,
    arguments and their ownership, returning values, raising exceptions, registration
    tables, calling back into the script, and receivers.
45. **[Resource types](chapters/45-capi-resources.md)** · Declaring a type, the plain and
    extended shapes, data accessors and their type checks, value slots, and the release
    callback.
46. **[Exceptions and signals in an embedder](chapters/46-capi-exceptions.md)** · The five
    statuses and what each hands back, the exception record and its handler, break
    requests and resume, and the signal self-pipe.
47. **[Programs, bytecode and precompilation](chapters/47-capi-bytecode.md)** · The
    program API, the file format and its flags, what debug information costs and needs,
    the magic and version checks, precompiled modules, and the compile switches.

48. **[Writing a native module](chapters/48-capi-modules.md)** · The module ABI,
    `uc_module_init`, what the entry point is handed, building a `.so` against the
    installed headers without linking the library, and where a module's state lives.

49. **[The six example programs](chapters/49-capi-examples.md)** · A guided tour of
    `examples/`: `execute-string`, `execute-file`, `native-function`, `exception-handler`,
    `state-reuse` and `state-reset`, what each demonstrates, and what a VM costs to make.

50. **[A worked embedding](chapters/50-capi-worked.md)** · Three assembled hosts covering
    every run outcome including break recovery, three scope-lifetime policies around one script,
    and C-owned objects exposed through typed resources whose methods scripts call directly.

51. **[Inside the interpreter](chapters/51-internals.md)** · Lexer to compiler to
    bytecode to VM: the pipeline, the instruction set in full, the calling convention,
    upvalues and closures, tail calls, the bytecode file format, and how to read a
    disassembly.
## Part V: Deployment and ecosystem

52. **[Deployment models](chapters/52-deployment.md)** · The standalone CLI, scripts in
    `/bin` with a shebang, precompiled bytecode for flash-constrained devices, the
    interpreter as a library, persistent daemons, and a comparison of the four.
53. **[uhttpd: ucode as a web backend](chapters/53-uhttpd.md)** · Dispatch rules, the
    request environment, the `http` API, templates as pages, per-request interpreter
    semantics, configuration and hardening.
54. **[uwsd: a persistent ucode web server](chapters/54-uwsd.md)** · Why a second server,
    its request routing and module API, async handlers on an event loop, TLS and CGI
    compatibility, and migrating a uhttpd script.
55. **[rpcd: ucode as an ubus service](chapters/55-rpcd.md)** · Publishing ubus objects
    from `.uc` scripts, procedure tables, calling them from `ubus call` and LuCI.
56. **[Case study: firewall4](chapters/56-fw4.md)** · The largest ucode program in
    OpenWrt: UCI to nftables, the template pipeline, the module layout, and what it
    teaches about structuring ucode programs.
57. **[Case study: the LuCI ucode runtime](chapters/57-luci.md)** · The `luci` module API,
    page templates and dispatch, the CBI successor, and how a Lua page becomes a ucode
    page.
58. **[Case study: Wi-Fi](chapters/58-wifi.md)** · The `wifi-scripts` detection and
    generation scripts, their use of `nl80211` and JSON schemas, and the ucode support that
    OpenWrt's `hostapd` package carries.
59. **[The wider ecosystem](chapters/59-ecosystem.md)** · Who else embeds or uses ucode:
    a survey of repositories, packaging across distributions, editor and tooling
    support, and how to find ucode in a codebase.
60. **[The debugger](chapters/60-debugger.md)** · `ucode -x` and `-X`, the `udbg` client,
    breakpoints, stepping, inspecting and disassembly, the wire protocol, and driving the
    debugger from a tool.
61. **[Testing and tooling](chapters/61-tooling.md)** · The test suite layout, writing
    tests in ucode, fuzzing, generating this book's own reference from C comments, and
    editor syntax files.
## Appendices

Only G exists today; A to F are the ones still to write.

- **A. Keywords and grammar** · The reserved words and a syntax summary.
- **B. Operator precedence** · The table, verified against the compiler.
- **C. Builtin index** · Every builtin and module function in one alphabetical list.
- **D. C API index** · Every public symbol, grouped by header.
- **E. From Lua, JavaScript and shell** · A translation table for the three languages
  people arrive from.
- **F. Further reading** · Documentation, the reference site, mailing lists, related
  projects.
- **G. [Source revisions and links](appendices/sources.md)** · The commit each quoted file was read at, and an address
  carrying it for every file and line span the book quotes.

---

## Where to find the latest version

The latest version of this book is maintained in its own repository,
`https://github.com/ucode-lang/manual`, and is published as a web page at
`https://ucode-lang.github.io/manual`.
