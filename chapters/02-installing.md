# Installing ucode

## What you need

ucode is written in C99 with GNU extensions, is built with CMake 3.13 or later, and relies on
**json-c**, which is the one hard dependency: it is probed with `pkg_check_modules(JSONC REQUIRED json-c)` and the build stops
without it. Everything else is optional and is enabled by finding the library at configure time.

ucode has been tested with glibc and musl libc on Linux, and on OS X. `_GNU_SOURCE` is always
defined, and a libc beyond those is on its own. `libdl` is
linked if `dlopen` is not already in libc and `libm` if `fmod` is not; the `math` module additionally
links `libm` if `ceil` is missing from libc. Because regular expressions are compiled by the host C
library, the `regexp` feature set is whatever the target's `regcomp()` implements (chapter 13) — a musl
target and a glibc host will not agree on every construct.

## Building

```console
$ git clone https://github.com/ucode-lang/ucode && cd ucode
$ cmake -B build
$ cmake --build build -j4
$ sudo cmake --install build          # or: sudo make -C build install
```

CMake prints what it found and what it therefore will build. A configure run on a machine with only
json-c produces the core, the CLI, the debugger and the modules that need nothing else:

```console
$ cmake -B build
-- Found JSONC: ...
-- Configuring done
$ ls build/*.so
build/debug.so   build/io.so     build/resolv.so  build/socket.so
build/fs.so      build/log.so    build/math.so    build/struct.so
build/serial.so
```

That listing is the answer to "why is `require('uci')` failing on my build host" more often than any
other explanation: the module was never built because its library was absent. The `modules` global and
the failure message of `require` (chapter 17) tell you the same thing at run time.

### Running from the build tree

The built `build/ucode` does not know about `build/*.so` unless the search path says so — pass `-L`:

```console
$ build/ucode -L build -e 'const fs = require("fs"); printf("%J\n", fs.access("/etc"))'
true
```

Without `-L build`, `require("fs")` searches the compiled-in default path — which on a development
checkout points at an installation prefix that holds nothing. For scripts, the same `-L` works, and so
does setting `REQUIRE_SEARCH_PATH` inside the program (chapter 20).

## The feature toggles

Each module is a CMake option. Those with a fixed `ON` default always build; the others default to `ON`
**only if** their library was found, which is why the same source tree configures differently on a laptop,
a build container and a router SDK.

| Option | Needs | Builds |
|---|---|---|
| `FS_SUPPORT` | — | `fs.so` (chapter 25) |
| `IO_SUPPORT` | — | `io.so` (chapter 26) |
| `MATH_SUPPORT` | — (`libm` if `ceil` absent) | `math.so` (chapter 24) |
| `STRUCT_SUPPORT` | — (`libm` optional) | `struct.so` (chapter 27) |
| `SOCKET_SUPPORT` | — | `socket.so` (chapter 32) |
| `SERIAL_SUPPORT` | — | `serial.so` (chapter 39) |
| `LOG_SUPPORT` | — (`libubox/ulog.h` optional) | `log.so` (chapter 31) |
| `RESOLV_SUPPORT` | — (`libresolv` optional) | `resolv.so` (chapter 33) |
| `DEBUG_SUPPORT` | — (`libubox/uloop.h` optional) | `debug.so`, the debugger support module |
| `ZLIB_SUPPORT` | zlib | `zlib.so` (chapter 28) |
| `DIGEST_SUPPORT` | libmd | `digest.so` (chapter 28) |
| `DIGEST_SUPPORT_EXTENDED` | libmd | the extra hash algorithms in `digest.so` |
| `FFI_SUPPORT` | libffi | `ffi.so` (chapter 29) |
| `UBUS_SUPPORT` | libubus + blobmsg_json | `ubus.so` (chapter 37) |
| `UCI_SUPPORT` | libuci + libubox | `uci.so` (chapter 38) |
| `ULOOP_SUPPORT` | libubox | `uloop.so` (chapter 36) |
| `RTNL_SUPPORT` | libnl-tiny + libubox, Linux only | `rtnl.so` (chapter 34) |
| `NL80211_SUPPORT` | libnl-tiny + libubox, Linux only | `nl80211.so` (chapter 35) |

Three more options change the shape of the binaries rather than the set of modules:

| Option | Default | Effect |
|---|---|---|
| `BUILD_OPTIMIZE_SIZE` | `ON` | size-optimising compile flags; this is what keeps `libucode` near 170 KB of text |
| `BUILD_FUNCTION_SECTIONS` | `ON` | `-ffunction-sections`, paired with `LINK_GC_SECTIONS` (`--gc-sections` at link time, off on Apple platforms) |
| `COMPILE_SUPPORT` | `ON` | compiles from source at run time (`loadstring`, `require` of `.uc` sources) and installs the `ucc` name; turning it off defines `NO_COMPILE` |

To build a specific set, name the toggles on the configure line. This is the invocation that produces a
bare router-side interpreter with no compiler and nothing but the three OpenWrt-facing modules:

```console
$ cmake -B build \
    -DCOMPILE_SUPPORT=OFF \
    -DFFI_SUPPORT=OFF -DDIGEST_SUPPORT=OFF -DZLIB_SUPPORT=OFF \
    -DRTNL_SUPPORT=OFF -DNL80211_SUPPORT=OFF -DSERIAL_SUPPORT=OFF \
    -DUBUS_SUPPORT=ON -DUCI_SUPPORT=ON -DULOOP_SUPPORT=ON
```

What the toggles buy in bytes is worth knowing when the target is a small embedded device. On a
size-optimised x86-64 build of the same revision, the modules range from 21 KB for `log.so` to about
105 KB for `nl80211.so`, `ffi.so` and `rtnl.so`, with the core library at 208 KB installed and the
interpreter itself at 32 KB:

| Artifact | Installed size |
|---|---|
| `ucode` | 32 KB |
| `libucode.so.0` | 208 KB |
| `log.so`, `zlib.so` | 21–22 KB |
| `resolv.so`, `io.so`, `math.so` | 27–28 KB |
| `serial.so`, `uci.so` | 31–43 KB |
| `uloop.so`, `fs.so`, `struct.so` | 43–49 KB |
| `ubus.so`, `digest.so`, `socket.so` | 57–83 KB |
| `debug.so`, `nl80211.so`, `ffi.so`, `rtnl.so` | 86–106 KB |

The `debug` module and `udbg` are the pieces to drop first on a device that only runs precompiled
scripts; `ffi` is the one to drop before anything that talks to the kernel, since it drags in a C
declaration parser.

## What gets installed

```
${bindir}/ucode            the interpreter
${bindir}/udbg             the debugger client (chapter 42)
${bindir}/ucc              symlink to ucode, compile mode (chapter 3)
${bindir}/utpl             symlink to ucode, template mode (chapter 16)
${libdir}/libucode.so.0    the VM, with a libucode.so symlink for developers
${libdir}/ucode/*.so       the enabled modules
${prefix}/include/ucode/*.h   the embedding API (part IV)
```

The two extra command names are plain symlinks created at build time — the
interpreter reduces `argv[0]` to its basename and behaves accordingly, so a distribution that installs
only `ucode` can still offer the other two modes with `-c` and `-T`.

The default module search path is a build-time string:

```
<prefix>/<libdir>/ucode/*.so : <prefix>/share/ucode/*.uc : ./*.so : ./*.uc
```

`-L dir` prepends `dir/*.so` and `dir/*.uc` to it (a `-L` argument containing `*` is taken verbatim), and
`-L` may be repeated. Since the path is compiled in, moving an installation means rebuilding it or
carrying `REQUIRE_SEARCH_PATH` in the environment of every program — the packaging in both distributions
keeps the default consistent by installing to the standard prefix.

## Testing the build

Tests are enabled by a CMake definition rather than an option, and run through CTest:

```console
$ cmake -B build -DUNIT_TESTING=ON
$ cmake --build build -j4
$ ctest --test-dir build --output-on-failure
```

The suite is written in ucode itself — `tests/custom/` holds directories named `00_syntax`,
`01_arithmetic`, `02_runtime`, `03_stdlib`, `04_modules`, `06_metamethods`, `99_bugs`, `99_debugger` and
more, driven by `tests/custom/run_tests.uc` — with a handful of `cram` tests for the command line and a
`tests/fuzz` corpus. When the compiler is Clang, `UNIT_TESTING` also builds a `ucode-san` binary with
address, leak and undefined behaviour sanitisers, which is the binary to run the suite against after
changing the value layer or the VM (part IV's chapter on the C API notes where those hooks are).

## Debian

The source tree carries Debian packaging that produces four binary packages:

| Package | Contains | Depends |
|---|---|---|
| `ucode` | `ucode`, `udbg`, `ucc`, `utpl` | `${shlibs}`, and `libucode` through the shared library link |
| `ucode-modules` | `${libdir}/ucode/*.so` | `libucode` at the same version; `Enhances: libucode` |
| `libucode` | `libucode.so.0` | `Recommends: ucode-modules` |
| `libucode-dev` | the headers under `/usr/include/ucode` | `libucode` at the same version, a libc dev package |

The build dependencies are `debhelper-compat (= 13)`, `cmake`, `pkgconf`, `libjson-c-dev`, `libmd-dev`
and `zlib1g-dev`, so a Debian build always has the `digest` and `zlib` modules; the OpenWrt-specific ones
(`uci`, `ubus`, `uloop`, `rtnl`, `nl80211`) appear only if the additional libraries are installed, and
`libnl-tiny` in particular is not in the Debian archive in the form the build expects.

```console
$ dpkg -l 'ucode*' 'libucode*'
ii  libucode      ...  Tiny scripting and templating language (library)
ii  ucode         ...  Tiny scripting and templating language
ii  ucode-modules ...  Tiny scripting and templating language (modules)
$ ucode -e 'const fs = require("fs"); printf("%d modules\n", length(fs.glob("/usr/lib/ucode/*.so")))'
9 modules
```

## OpenWrt

On OpenWrt, ucode is preinstalled on modern releases — the base system needs it for the network and
firewall scripts. The packaging in `openwrt/ucode/Makefile` splits it the same way: a `libucode` package
depending on `libjson-c`, a `ucode` package depending on `libucode`, and one `ucode-mod-*` package per
module, each with its own library dependency:

| Package | Depends on |
|---|---|
| `libucode` | `libjson-c` |
| `ucode` | `libucode` |
| `ucode-mod-fs`, `-math`, `-resolv`, `-struct` | `ucode` alone |
| `ucode-mod-rtnl`, `-nl80211` | `ucode`, `libnl-tiny`, `libubox` |
| `ucode-mod-uloop` | `ucode`, `libubox` |
| `ucode-mod-ubus` | `ucode`, `libubus`, `libblobmsg-json` |
| `ucode-mod-uci` | `ucode`, `libuci` |

The menu entry is `Languages → ucode`, and the modules are individually selectable in
`make menuconfig`, which is the intended way to pay for only what a device uses. On a device image, the
relevant check is not `which ucode` but whether the modules a script requires are present:

```console
# ucode -e 'const fs = require("fs"); printf("%J\n", sort(fs.glob("/usr/lib/ucode/*.so")))'
[ "/usr/lib/ucode/fs.so", "/usr/lib/ucode/math.so", "/usr/lib/ucode/uci.so" ]
```

## Cross-compiling

For an OpenWrt target the package builds inside the SDK or the source tree with the toolchain file that
OpenWrt generates; the CMake probes then find the target's `libubus`, `libuci` and `libnl-tiny` in the
staging directory rather than on the host, which is what turns the corresponding modules on. Outside
OpenWrt, a CMake toolchain file works as it would for any project, with two cautions specific to ucode:
the `rtnl` and `nl80211` modules are guarded on `LINUX`, so a non-Linux target silently loses them, and
the Apple build path links modules with `-undefined dynamic_lookup` and installs to the Homebrew prefix
when one is detected, which is rarely what a cross build wants — pass `-DCMAKE_INSTALL_PREFIX`
explicitly.

A common embedded configuration is: no `COMPILE_SUPPORT` (so no `ucc` and no run-time compilation), no
`ffi`, no `debug`, and the modules the device's scripts actually `require` — although the OpenWrt
package instead ships the standard feature set, with all modules available as `ucode-mod-*`
packages. With `BUILD_OPTIMIZE_SIZE`
and `LINK_GC_SECTIONS` at their defaults, that configuration is a few hundred kilobytes of library plus
the modules chosen.

## Checking an installation

Four commands, in order, tell you whether the interpreter you just built is the one your scripts will
see:

```console
$ which ucode ucc utpl udbg
$ ucode -p '2 ** 8'
256
$ ucode -e 'printf("%J\n", REQUIRE_SEARCH_PATH)'
[ "/usr/lib/ucode/*.so", "/usr/share/ucode/*.uc", "./*.so", "./*.uc" ]
$ ucode -e 'const m = require("fs"); printf("%J\n", type(m))'
"object"
```

A failed `require` raises a `Runtime error` naming the module — `No module named 'fs' could be found` —
and the message is the same whether the file is absent from the search path or was never built. The
`cmake -B build` output, or `fs.glob("/usr/lib/ucode/*.so")` at run time, is what tells the two apart.

## Summary

| Need | How |
|---|---|
| Build it | `cmake -B build && cmake --build build -j4 && cmake --install build` |
| Hard dependency | json-c (`pkg-config`); C99+GNU, CMake ≥ 3.13 |
| Optional libraries | zlib, libmd, libffi, libubox, libubus+blobmsg_json, libuci, libnl-tiny |
| Turn a module off | `-D<NAME>_SUPPORT=OFF` at configure time |
| Run from the tree | `build/ucode -L build script.uc` |
| Search path | compiled-in default, `-L dir` prepends, `REQUIRE_SEARCH_PATH` at run time |
| Tests | `-DUNIT_TESTING=ON` then `ctest --test-dir build`; `ucode-san` under Clang |
| Debian packages | `ucode`, `ucode-modules`, `libucode`, `libucode-dev` |
| OpenWrt packages | `libucode`, `ucode`, one `ucode-mod-*` per module |
| Smallest useful build | no `debug`, no `ffi`, `COMPILE_SUPPORT=OFF`, only required modules |
