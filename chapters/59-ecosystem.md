# The wider ecosystem

Source files referenced in this chapter: `README.md`, `debian/control`,
`debian/rules`, `openwrt/ucode/Makefile`, `.github/workflows/`, `udbg.c`, `debug_highlight.c`,
`debug_highlight.h`, `debug_lineedit.c`, `docs/debugger.md`. The embedder quoted in the second section,
`ucode.c`, is read out of `openwrt/netifd`, branch `master`. The build file quoted beside it,
`CMakeLists.txt`, is read out of `openwrt/rpcd`, branch `master`. The Ansible collection quoted below
is read out of `ansible-collections/community.openwrt`, branch `main`: `galaxy.yml`, `meta/runtime.yml`,
`plugins/modules/ucode_wrapper.sh`, `plugins/plugin_utils/ucode_action.py`,
`plugins/module_utils/_basic.uc`, `plugins/modules/uci.uc`, `plugins/modules/wg_interface.uc`,
`docs/docsite/rst/ucode_mod_dev_guide.rst`, `docs/docsite/rst/user_guide.rst`,
`docs/docsite/rst/testing_guide.rst`, `tests/ucode/utest.config.uc`. The other files named here belong
to the ucode repository.

The chapters before this one describe ucode as something you program against or embed. This one
describes the surroundings: which programs take the interpreter in, how the source tree becomes
installable packages, how a release is identified, what editing and analysis tools exist outside
the repository, and how to recognise ucode inside a tree you did not write.

What is asserted about this repository can be checked in a checkout of it: the paths, the file counts
and the transcripts are those of the tree, and your own copy answers the same questions with the same
commands. What is asserted about other projects is attributed to the upstream file and line it rests
on, and Appendix G gives the revision those line numbers belong to. Web-scale numbers decay, so the
counts quoted below carry the dates they were taken, 2026-07-19 and 2026-09-16, and are to be read as
observations of those days rather than as properties of the projects.

## Where ucode is consumed

Consumers fall into two shapes, separated by who owns the interpreter process. In the first, a C
program links `libucode` and owns the virtual machine: it calls `uc_vm_init()`, compiles or loads a
program, registers native functions and resource types, and drives the event loop itself. netifd,
uhttpd, rpcd and the hostapd build carried by the OpenWrt trees are of this kind. The embedding
interface is the subject of part IV — chapter 40 gives its shape and chapter 49 walks the six
example hosts that ship in `examples/`.

```c
#include <string.h>

#include <ucode/vm.h>
#include <ucode/lib.h>
#include <ucode/compiler.h>
#include "netifd.h"

uc_vm_t vm;
```

That is the whole of what the embedding side looks like from outside the host's own logic: three
headers from the installed `include/ucode/` set and one VM object at file scope
(`ucode.c:23-27` in openwrt/netifd). rpcd shows the same arrangement from
its build side; the plugin target exists only when the project is configured with `UCODE_SUPPORT`,
which is declared `ON` (`CMakeLists.txt:12,69-74` in openwrt/rpcd):

```cmake
OPTION(UCODE_SUPPORT "ucode plugin support" ON)
...
IF(UCODE_SUPPORT)
  FIND_LIBRARY(ucode NAMES ucode)
  SET(PLUGINS ${PLUGINS} ucode_plugin)
  ADD_LIBRARY(ucode_plugin MODULE ucode.c)
  TARGET_LINK_LIBRARIES(ucode_plugin ${ucode})
  SET_TARGET_PROPERTIES(ucode_plugin PROPERTIES OUTPUT_NAME ucode PREFIX "")
```

The second shape leaves the interpreter binary as the entry point. A `.uc` file is installed by a
package and then either runs as a command through its shebang line, as netifd's protocol handler
does, or is loaded by a host that watches a directory of them — rpcd loads plugins from
`/usr/share/rpcd/ucode/`, and that is where LuCI's application back ends are installed (chapter 57).
In that shape the script is a data file to its installer and a program to whoever invokes it, and
nothing in it refers to C.

```ucode
let handlers = {
	init: function (name) { return `hello ${name}`; },
	run: function (job) { return job * 2; }
};

print(keys(handlers), "\n");
print(handlers.init("world"), "\n");
print(handlers.run(21), "\n");
```
```text
[ "init", "run" ]
hello world
42
```

The contract a hosted script fulfils is the small structure above seen from the other side: the
script leaves a value — a dictionary of functions is the usual form — where host code can find it,
and the host calls into it per request or per event. Chapters 53, 54 and 55 cover the three hosts
that do that in OpenWrt.

The census below is reduced to what a reader can act on: the consumer, the shape of
its use, and the job the language does there. It is a pointer to the case-study chapters, not an
analysis of them.

| Consumer | Shape | What ucode is used for |
|---|---|---|
| `openwrt/openwrt` | both | 42 `.uc` package scripts (netifd's library and protocol handler, `wireguard-tools`, `umdns`, the wireless scripts), plus an embedded VM in the hostapd build |
| `openwrt/luci` | hosted scripts | ucode runtime libraries under `modules/luci-base/ucode/` and about thirty `.uc` back-end scripts installed under `/usr/share/rpcd/ucode/` |
| `openwrt/packages` | scripts | eleven shebang scripts across packages; packages such as `shunt` and `uneighbord` declare `DEPENDS:=+ucode` |
| `openwrt/netifd` | embedded | `ucode.c`, `ucode.h`, `proto-ucode.c` run protocol handlers in script; `proto-ucode.uc` is the shipped handler |
| `openwrt/uhttpd` | embedded | `ucode.c` binds the VM to the request path (chapter 53) |
| `openwrt/rpcd` | embedded and hosted | a `ucode` plugin module loads scripts from `/usr/share/rpcd/ucode/` (chapter 55) |
| `jow-/uwsd` | embedded | a single-process HTTP and WebSocket server with script handlers (chapter 54) |
| `ansible-collections/community.openwrt` | hosted scripts | twenty `.uc` modules driven by Ansible action plugins; `fs`, `uci` and `ubus`; ucode unit tests with `utest` |
| hostapd as built in OpenWrt trees | embedded | `src/utils/ucode.c` initialises the VM so host control can be scripted (chapter 58) |
| `immortalwrt/immortalwrt`, `coolsnowwolf/lede`, `lede-project/source`, `istoreos/istoreos`, `Lienol/openwrt`, `Entware/Entware` | both | carry the same integrations as `openwrt/openwrt`, file for file |

Two searches give the relative weight of the two shapes: `uc_vm_init` occurs in 18
results across eight repositories — the language's own tree, netifd, uhttpd, rpcd, openwrt/openwrt
and three OpenWrt-derived trees — while the shebang line `#!/usr/bin/env ucode` occurs in 115
results across eight repositories of OpenWrt-derived trees. The same families appear in both lists,
and the fork rows are not separate ecosystems: file-level checks found the same netifd
handler, the same hostapd `ucode.c` and the same package scripts in each of them. Measured by
repository attention the largest consumers are OpenWrt's own trees: `coolsnowwolf/lede` at 31,583 stars,
`openwrt/openwrt` at 28,425, `immortalwrt/immortalwrt` at 11,598 and `openwrt/luci` at 7,841, against 174 for
the language repository itself (figures as of 2026-07-19).

## Ansible: community.openwrt

The Ansible collection `community.openwrt` is a third shape: a Python control node drives ucode
programmes on the target. It manages OpenWrt devices without Python installed on them; the collection
states that from version 1.9.0 onward all its modules are written in ucode
(`docs/docsite/rst/user_guide.rst:14-18`). The collection is version 1.11.0 and requires
`ansible-core` 2.19 or newer (`galaxy.yml:10`, `meta/runtime.yml:6`).

Its modules are ordinary ucode programs, not embedded VM hosts. There are twenty module scripts under
`plugins/modules/` and four shared utilities under `plugins/module_utils/`: `_basic`, `_file`, `_uci`
and `_wg`. The modules import the interpreter's `fs`, `uci` and `ubus` modules, plus the utilities;
`uci.uc` shows the shape (`plugins/modules/uci.uc:6-16`) and `wg_interface.uc` imports both `uci` and
`ubus` (`plugins/modules/wg_interface.uc:5-9`). The collection's own guide lists `fs`, `math`, `uci`,
`ubus`, `html` and `lucihttp` as the interpreter modules available on all supported releases, with
`log`, `uclient` and `uloop` added on 25.12 (`docs/docsite/rst/ucode_mod_dev_guide.rst:47-55`).

The transfer path is what makes this different from a hosted OpenWrt service. Each module has a
companion action plugin derived from `UCodeActionBase`; that plugin copies the `.uc` module, the
`_basic` utility and every declared module utility into a remote temporary directory, then runs the
module through `community.openwrt.ucode_wrapper` (`plugins/plugin_utils/ucode_action.py:23-31,
54-68, 92-99`). The wrapper sets `WANT_JSON=1`, so Ansible passes the task arguments as a JSON file,
and then executes the module on the target:

```sh
WANT_JSON=1
_dir="$(dirname "$0")"
exec ucode -S -L "$_dir/module_utils" "$_dir/module.uc" "$1"
```

(`plugins/modules/ucode_wrapper.sh:8-12`). The `-L` path is why utilities are imported by name, as in
`import { AnsibleModule } from '_basic';`, rather than by a relative file path. The control node never
runs ucode; only the target does (`docs/docsite/rst/ucode_mod_dev_guide.rst:65`).

`_basic.uc` is the collection's counterpart of Ansible's `AnsibleModule`: ucode has no classes, so it
is a factory returning an object that carries parsed parameters and the methods that act on them
(`plugins/module_utils/_basic.uc:5-20`). Results leave through `exit_json()` and `fail_json()`; the
shared `emit()` prints a single JSON object on a line of its own and exits non-zero when the result says
`failed` (`plugins/module_utils/_basic.uc:30-41`). That is the contract Ansible reads from standard
output, and the same convention as the hosted scripts of the previous chapters, but the caller is the
Ansible module runner rather than a long-lived OpenWrt daemon.

The collection also carries its own ucode test suite: `tests/ucode/` uses the `utest` framework, with a
configuration that sets the module search path and proxies the `_basic` utility
(`tests/ucode/utest.config.uc:5-13`). The tests are run with `nox -e ucode_units`
(`docs/docsite/rst/testing_guide.rst:55-59`), which is a second kind of ucode consumer inside the
collection itself: the language is used both for the modules and for testing them.

## Packaging

Everything that gets installed comes out of one CMake project at the repository root: the shared
library, the two programs, the symlinks that give the same binary its other two names, and one
loadable object per extension module. The install half of `CMakeLists.txt` is short enough to quote
in full:

```cmake
add_executable(udbg udbg.c debug_highlight.c debug_lineedit.c)
target_link_libraries(udbg PRIVATE libucode ${JSONC_LINK_LIBRARIES})
install(TARGETS ucode udbg RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR})
install(TARGETS libucode LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR})
install(TARGETS ${LIBRARIES} LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}/ucode)

add_custom_target(utpl ALL COMMAND ${CMAKE_COMMAND} -E create_symlink ucode utpl)
install(FILES ${CMAKE_CURRENT_BINARY_DIR}/utpl DESTINATION ${CMAKE_INSTALL_BINDIR})

if(COMPILE_SUPPORT)
  add_custom_target(ucc ALL COMMAND ${CMAKE_COMMAND} -E create_symlink ucode ucc)
  install(FILES ${CMAKE_CURRENT_BINARY_DIR}/ucc DESTINATION ${CMAKE_INSTALL_BINDIR})
endif()

file(GLOB UCODE_HEADERS "include/ucode/*.h")
install(FILES ${UCODE_HEADERS} DESTINATION include/ucode)
```

The core library target is `add_library(libucode SHARED ...)`, given `OUTPUT_NAME ucode` and the
`SOVERSION` cache variable, so with the default prefix the artefact is `libucode.so.<soversion>` and
its ELF soname says the same; `SOVERSION` defaults to `0` and its cache entry reads
`"Override ucode library version"`. Each extension module is a `MODULE` target with `OUTPUT_NAME` set
to the bare module name and `PREFIX` cleared, which is why the installed files are `fs.so` and
`ubus.so` rather than `libfs.so`, and why they are installed into a directory of their own,
`${CMAKE_INSTALL_LIBDIR}/ucode/`. In a build directory of a checkout:

```console
$ objdump -p build/libucode.so.0 | grep -i soname
  SONAME               libucode.so.0
```

The soname is part of what an embedder links against, so a packager who wants it to track a release
sets `SOVERSION` at configure time — both packaging routes in this tree do, as shown below. The
headers are installed by the globbing rule above, which is not recursive, so the `internal/`
subtree is not covered by it:

```console
$ ls include/ucode/*.h | wc -l
10
$ ls include/ucode/internal/*.h | wc -l
11
```

At run time a script names a module the way it names any other import; the mapping from that name to
a file is the search path, and the default is compiled in from the install prefix:

```cmake
set(LIB_SEARCH_PATH "${CMAKE_INSTALL_PREFIX}/${CMAKE_INSTALL_LIBDIR}/ucode/*.so:${CMAKE_INSTALL_PREFIX}/share/ucode/*.uc:./*.so:./*.uc" CACHE STRING "Default library search path")
```

Chapter 17 deals with that path and with the `-L` flag that extends it. What the tree does not
install is discovery metadata for build systems: there is no export set, no package configuration
file and no pkg-config file.

```console
$ grep -c "install(EXPORT\|EXPORT_NAME\|PKG_CONFIG\|configure_file" CMakeLists.txt
0
```

An embedder therefore locates the library and the header directory on its own terms, which is what
the rpcd fragment earlier in this chapter does with its single `FIND_LIBRARY` line, and what the
examples in `examples/` do with a plain `-lucode`.

The `debian/` tree is a full upstream Debian source package in native format, producing four binary
packages:

```console
$ grep "^Package:" debian/control
Package: ucode
Package: ucode-modules
Package: libucode
Package: libucode-dev
```

The interpreter and `udbg` go to `ucode` through `usr/bin/*`, the extension modules to
`ucode-modules` through `usr/lib/*/ucode/*.so`, the runtime to `libucode` through
`usr/lib/*/libucode.so.*` and the headers to `libucode-dev`. The source stanza declares
`Section: interpreters`, `Standards-Version: 4.7.2` and a build dependency on debhelper compat
level 13, cmake, `libjson-c-dev`, `libmd-dev` and `zlib1g-dev`; the maintainer of record is Paul
Spooren, not the upstream author. `debian/rules` is a plain `dh` sequence with one configure
override, and it is where the version and the feature set are decided:

```cmake
SOVERSION = $(word 3,$(subst ., ,$(DEB_VERSION_UPSTREAM)))

override_dh_auto_configure:
	dh_auto_configure -- \
		-D SOVERSION=$(SOVERSION) \
		-D BUILD_OPTIMIZE_SIZE=OFF \
		-D ZLIB_CHUNK_SIZE=131072 \
		-D NL80211_SUPPORT=OFF \
		-D RTNL_SUPPORT=OFF \
		-D UBUS_SUPPORT=OFF \
		-D UCI_SUPPORT=OFF \
		-D ULOOP_SUPPORT=OFF
```

`SOVERSION` is read out of the upstream version string as its third dot-separated word, so the
version `0.0.20250529` yields the library name `libucode.so.20250529`; link-time optimisation is
enabled on an explicit architecture list and `hardening=+all` is exported for all of them. The five
`*_SUPPORT` flags switched off there are the two netlink modules, the message bus, the
configuration store and the event loop. The twelve that stay available are `debug`, `digest`, `ffi`,
`fs`, `io`, `log`, `math`, `resolv`, `serial`, `socket`, `struct` and `zlib`; their options default to
`ON` in the source, except `ZLIB_SUPPORT`, `DIGEST_SUPPORT` and `FFI_SUPPORT`, which default to
whatever the library probes found and which the declared build dependencies supply. Whether these
packages have been accepted into a distribution is not stated by the tree, and no published package index
answers it.

OpenWrt is packaged from `openwrt/ucode/Makefile`, which builds out of the same source directory
(`CMAKE_SOURCE_DIR=$(CURDIR)/../../`) and splits the result into eleven packages:

```console
$ grep -o "Package/[a-z0-9-]*" openwrt/ucode/Makefile | sed -n "s|Package/||p" | sort -u
libucode
ucode
ucode-mod-fs
ucode-mod-math
ucode-mod-nl80211
ucode-mod-resolv
ucode-mod-rtnl
ucode-mod-struct
ucode-mod-ubus
ucode-mod-uci
ucode-mod-uloop
```

`PKG_VERSION` and `PKG_ABI_VERSION` are taken from the committer date of the checked-out commit,
formatted `%Y-%m-%d` and `%Y%m%d`, and the date form doubles as the library soname through
`CMAKE_OPTIONS += -DSOVERSION=$(PKG_ABI_VERSION)`. The `ucode` package is in `SECTION:=lang`,
depends on `+libucode` and installs `usr/bin/u*` — `ucode`, `ucc`, `utpl` and `udbg` together;
`libucode` is in `SECTION:=libs`, carries the ABI version and depends on `+libjson-c`; a
`Build/InstallDev` step exposes `usr/include/ucode/*.h` and `libucode.so*` so that a package which
embeds the VM can build against it, which is how rpcd's package pulls it in. Each `ucode-mod-*`
package depends on `ucode` plus whatever library its module was gated on, and installs one file
into `usr/lib/ucode/`. The host-side configure options enable `fs`, `math` and `struct` and switch
off `nl80211`, `resolv`, `rtnl`, `ubus`, `uci` and `uloop`, so a cross build does not need the OpenWrt
libraries present on the build host; the modules that do need them ship as their own subpackages.

The set of packages is smaller than the set of modules the build can produce:

```console
$ for m in $(ls build/*.so | xargs -n1 basename | sed 's/\.so$//' | grep -v '^libucode$' | sort); do
	grep -q "ucode-mod-$m" openwrt/ucode/Makefile || printf '%s\n' "$m"
done
debug
digest
ffi
io
log
serial
socket
zlib
```

Those eight have no subpackage in this Makefile. Two of them are nonetheless depended upon
downstream: `+ucode-mod-log` is named by LuCI's `modules/luci-base/Makefile`
(`Makefile:20-27` in openwrt/luci). Where that package is built from is not recorded in this tree,
and two attempts to reach a `lang/ucode` Makefile, in `openwrt/packages` and in
`openwrt/openwrt`, both came back 404. The practical consequence is that the module set of a device
image has to be read from the image's package list rather than inferred from the CMake feature
toggles.

Automation lives in five workflow files plus a legacy GitLab definition:

```console
$ for f in .github/workflows/*.yml; do
	printf '%-32s %s\n' "${f##*/}" "$(sed -n '1s/^name: //p' "$f")"
done
debian.yml                         Build .deb package
jsdoc.yml                          GitHub pages
macos.yml                          Build on macOS
openwrt-ci-master.yml              OpenWrt CI master branch testing
openwrt-ci-pull-request.yml        OpenWrt CI pull request testing
```

`debian.yml` runs on pushes of tags matching `v*.*.*`, installs the debhelper toolchain, derives a
version from `git describe --long --tags`, adds a changelog entry with `dch` and runs
`dpkg-buildpackage -b -us -uc`, keeping the resulting `*ucode*.deb` files as an artefact.
`macos.yml` builds on every push and pull request with the netlink, bus, configuration-store and
event-loop modules switched off, after installing `json-c` and `libmd` through Homebrew; it is the
continuing check that the core compiles without any OpenWrt library. `jsdoc.yml` regenerates the
API reference under `docs/` with `npm run doc` and publishes it as GitHub Pages on pushes to
`master`, and it is gated on the repository name so that forks skip it. The two
`openwrt-ci-*` workflows run the native test matrix through `ynezz/gh-actions-openwrt-ci-native`
with `CI_ENABLE_UNIT_TESTING=1` and `CI_TARGET_BUILD_DEPENDS="libnl-tiny ubus uci"`; the pull
request variant pins the Clang leg to version 11. `.gitlab-ci.yml` at the root includes the same
OpenWrt CI templates for the GitLab mirror. The test suites those jobs drive are the subject of
chapter 61.

## Releases and versioning

The repository identifies a release by the date it was cut, and it has done so from the beginning. Twelve
lightweight tags exist, of the form `v0.0.YYYYMMDD`, the last of them `v0.0.20250529`; the first is
`v0.0.20220322`. They are lightweight rather than annotated, so a release carries no message of its own beyond
the date in its name. The major and minor components have stayed at zero through all of them, so the third
component is the release, and it is a date.

Neither packaging route invents a version of its own; both read the tree:

```console
$ git tag --list | tail -3
v0.0.20230606
v0.0.20231102
v0.0.20250529
```

The Debian route reads the version out of the changelog and takes its third dot-separated word as the library
version, which is why the rules file carries the `SOVERSION = $(word 3,$(subst .,, $(DEB_VERSION_UPSTREAM)))`
line the previous section quoted; and the Debian workflow derives its version from `git describe` and writes
a changelog entry with `dch`, so a tag of the tree's own form is what produces a package of the matching
number. The OpenWrt route takes the committer date of the commit being built as both its package version and
its ABI version, and passes the second of those to the build as `SOVERSION`, so a device's library soname
tells you which commit's date it came from.

Two absences complete the picture, and both are worth knowing when you need to answer the question "which
version of ucode is this". The interpreter has no version flag: an unknown option is reported as an invalid
option rather than as a version, and nothing in the command-line driver prints a version string. And the
sources carry no version macro to read out of a header, so the two ways to date a build are the library's
soname, which both routes set from the date, and the build's own provenance: the `BUILD_INFO` the CMake probe
records from `git describe` in a checkout, which is a cache entry rather than a queryable property of a
binary. A deployment that cares about versions therefore cares about the soname and the package version, and
a build from a tarball of a tagged tree has to set them by hand.

## Editor and tooling support

Inside the repository there is one highlighter, `debug_highlight.c`, which emits terminal escapes for both the
language and template files and is what gives a debugger session its coloured source; chapter 61 has it and
the line-editing module beside it. It exists for the debugger rather than as a general filter, though a terminal
will accept its output as readily as the debugger does.

Outside it, on the searches of 2025-07 and 2026-09, the language has editor support of three kinds and no official one
of them. There are two tree-sitter grammars: one carried by the language's own author, and one by another contributor
which covers template files and documentation comments in addition to the language, and which is therefore the more
complete of the two for somebody who wants to edit templates with indentation that makes sense. There is one language
server, with its own package on the node package registry and the assets of a Visual Studio Code extension; it carries
the two TextMate grammars that editors of that family use, one for the language and one for templates, so an editor that
reads TextMate grammars can highlight both file kinds out of that package. And there are TypeScript bindings for the
grammar, one on the package registry and one published to the Visual Studio Code marketplace under the identifier
`ucode`, which is what makes the grammar usable from the editors that embed tree-sitter.

The absences are worth listing with the same care, because an integrator looks for them: there is no Pygments
or Rouge lexer, so a documentation generator that uses either of those two frameworks will render a ucode
fence as plain text, and the work-around of borrowing the JavaScript lexer is imperfect for the template
delimiters and the pattern literals in particular; there is no Emacs mode and no standalone Vim plugin, with
the tree-sitter route being the way Neovim gets its support; and there is no formatter, the indentation rules
at the root's editor configuration file being the whole of the enforced style — tabs, a width of four,
trailing whitespace removed, a final newline. That the style is carried by a file rather than by a program
means that a contribution's formatting is a matter of the editor's configuration rather than of a build
step's pass, which is a smaller loss than it sounds with a style as small as this one's, and is the kind of
gap that tends to be filled by whoever minds it most.

## Finding ucode in a codebase

Finding the language in a tree you did not write is a matter of two patterns, one for the scripts and one for
the embeddings, and the two look nothing like each other.

A script is a file with a `.uc` extension, usually with the shebang line at its front and always with imports,
and the forms of those are what distinguish the language's files from a JavaScript file that happens to share
the extension:

```text
import * as fs from "fs";
import { readfile, glob } from "fs";
import { is_equal } from "/usr/share/hostap/common.uc";
const ubus = require("ubus");
```

The first three are the import forms of chapter 17 and the fourth is its older companion; seeing the pair of
them in one tree is normal rather than a sign of confusion, as chapter 58's wireless files showed. A template
file has no imports at all and is found instead by its delimiters, `{%` and `{{`.

An embedding is C that includes the language's headers and calls into it, and the markers are the include
prefix and the entry point of chapter 40:

```text
#include <ucode/vm.h>
#include <ucode/lib.h>

uc_vm_init(&vm, NULL);
```

and a native module rather than an embedding shows the same prefix together with the registration entry point
of chapter 48, `uc_module_init`. A build system announces its use of the library in whichever of the three
styles the project's build system speaks: a `FIND_LIBRARY(ucode)` in a CMake project, `-lucode` in a make
rule or the link line of a configure script, and `+ucode` or `+ucode-mod-`*name* in the dependency line of an
OpenWrt package, which last form is the one that answers the practical question "does this device have the
module I want" without consulting anything but the package list.

One discrimination is needed, because the name is not exclusive. A repository search for the word returns
somewhere about fifteen hundred results, of which the great majority are other things that are also spelled
`ucode`: the microcode of a processor family, and a header of the Nintendo 64 development libraries that has
held that name since the nineties. Neither of them is related, and neither is hard to tell apart, since the
language's own files carry the include prefix `ucode/` or the module-registration symbols and the others do
not carry either.

## What a search returns

The counts below come from the search interfaces of the forge, on the dates named with each of them, and
they are reproduced here because they are the only quantitative answer to "how much of this language is out
there". Treat them as observations of those days: a star count is a popularity measurement rather than a usage
one, and some of the timestamps the forge's interface returned for repository activity were not consistent
with the dates of the queries.

| Query | Result |
|---|---|
| Repositories containing the text `ucode` | About 1500, of which the majority are the unrelated projects above |
| Repositories defining or calling `uc_vm_init` | 18 across 8 repositories, the language's own tree, netifd, uhttpd, rpcd, OpenWrt's main tree and three of its derivatives |
| Files with the interpreter's shebang line | 115 across 8 repositories, all of them OpenWrt or an OpenWrt derivative |
| `.uc` files in `openwrt/openwrt` | 42 |
| `.uc` files in `openwrt/luci` | 30 |
| Stars of the language's own repository | 174 |
| Stars of `openwrt/openwrt`, `coolsnowwolf/lede`, `immortalwrt/immortalwrt`, `openwrt/luci` | 28425, 31583, 11598, 7841 |

Read together, those numbers say something specific about the language's position: that it is used at a
considerable scale and in a narrow place, that the embeddings and the scripts are roughly balanced rather than
one being an accessory of the other, and that the disparity between the language's own repository and the
trees that consume it is a factor of a hundred and a half rather than of two. A reader who came to part V
wondering whether the language has a life outside the firewall that started it has the answer in the second
and third rows of that table; a reader who came wondering whether it has a life outside OpenWrt has it in the
absence of any other name from those rows.

## Reading on

* Chapter 2 — obtaining and installing the interpreter, and what the packages contain.
* Chapter 17 — the module search path, which is what makes the installed layout work.
* Chapter 20 — the two flavours of embedded start-up that an embedding host presents.
* Chapter 48 — writing a native module, which is what the module packages name.
* Chapter 49 and chapter 50 — the example hosts in this tree, and a worked embedding.
* Chapter 52 — the deployment shapes that the consumers of this chapter illustrate.
* Chapters 53 to 58 — the consumers themselves, one chapter each.
* Chapter 60 — the debugger, which is the tool the language carries for itself.
* Chapter 61 — the test suites, the documentation generation and the tooling the repository carries.
