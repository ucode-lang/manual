# Appendix G: Source revisions and links

This appendix fixes what the book's file quotations refer to. A statement of the form `vm.c:1240` counts lines from
a particular commit of a particular repository, so each repository is pinned here to the revision its files were
read at, and every quoted file is given an address that carries that revision. Addresses are printed in full rather
than tucked behind a label, because the book is meant to be readable on paper as well as on screen.

Two conventions are worth knowing. An address of the form `origin/blob/revision/path` names one file at one commit,
so it keeps describing the text the chapter quoted however far the branch has moved since, and it ends in
`#Lfirst-Llast` where the chapter quoted a span of lines. A path beginning with a slash, such as
`/usr/share/firewall4/main.uc`, names a file as a running system holds it rather than a path in a repository; those
are marked as install paths, and the file they are installed out of is what gets an address.

The list is drawn out of the chapters themselves rather than kept by hand: every path named in them is looked for in
the pinned tree, a span that ran past the end of the file it names would be an error rather than a typo, and a
chapter that starts quoting a new file or a new repository appears here the next time the appendix is generated.

## The revisions

| Repository | Branch | Revision | Committed | Quoted by |
|---|---|---|---|---|
| `ucode-lang/ucode` | `master` | `a2c42eac6369a0bba0315007c7dc7b7130275340` | 2026-10-29 | the interpreter this book documents |
| `ansible-collections/community.openwrt` | `main` | `347f69d78cb9de5da642a707d67ae48ec4a1e852` | 2026-10-27 | the Ansible collection whose modules are ucode programmes |
| `jow-/uwsd` | `master` | `1450021ba05a6a801e8c0ad446e3b2d8458ba976` | 2026-09-10 | the resident websocket and HTTP server |
| `openwrt/firewall4` | `master` | `c2ae8c8940a89407da32fbd662d4010ee2c9bbe6` | 2026-08-27 | the nftables frontend built as ucode programmes |
| `openwrt/luci` | `master` | `06e111ab07b902f2a746fcd465763eb78e2acf35` | 2026-09-16 | the web management interface built on ucode |
| `openwrt/netifd` | `master` | `06d06c86d757196e56bb13a1a8d6d69df7cad04d` | 2026-09-11 | an interface daemon embedding the library |
| `openwrt/openwrt` | `master` | `e2aa1d759647837a9e82e22ed5db9a3b79b27cc2` | 2026-09-24 | the distribution tree carrying the packages |
| `openwrt/openwrt` | `openwrt-24.10` | `352c0791754aba986a2ed7504be7a033189cfca7` | 2026-09-23 | the released branch of the same tree |
| `openwrt/rpcd` | `master` | `e37ed9d814699098eb7e26c8b33c054840782dfb` | 2026-07-19 | the RPC bus daemon with the ucode plugin |
| `openwrt/uhttpd` | `master` | `373145f72c884c36a2b16f7f47e74ffae06bd754` | 2026-08-24 | the HTTP server the ucode plugin serves |

Each revision is the head of its branch as the quoted files were read. The file quotations of the book address these
commits and no other.

## Chapter 06, Operators

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `types.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/types.c#L2113-L2126`
* `vm.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/vm.c#L156-L157`
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/vm.c#L2103-L2105`
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/vm.c#L2198-L2205`

## Chapter 13, Regular expressions

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `compiler.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/compiler.c#L81`
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/compiler.c#L696`
* `types.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/types.c#L1538`

## Chapter 15, JSON and other notations

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `lib.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lib.c#L3774-L3864`
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lib.c#L6343`
* `types.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/types.c#L1747`

## Chapter 19, Idiosyncrasies

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `vm.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/vm.c#L148-L160`

## Chapter 25, fs

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `lib/fs.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lib/fs.c#L118-L121`

## Chapter 49, The six example programs

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `examples/execute-string.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/execute-string.c`
* `examples/execute-file.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/execute-file.c`
* `examples/native-function.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/native-function.c`
* `examples/exception-handler.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/exception-handler.c`
* `examples/state-reuse.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/state-reuse.c`
* `examples/state-reset.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/state-reset.c`
* `examples/CMakeLists.txt`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/CMakeLists.txt`
* `main.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/main.c`

## Chapter 50, A worked embedding

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `examples/execute-string.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/execute-string.c`
* `examples/native-function.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/native-function.c`
* `examples/exception-handler.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/examples/exception-handler.c`
* `include/ucode/lib.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/lib.h`
* `include/ucode/types.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/types.h`

## Chapter 51, Inside the interpreter

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `lexer.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lexer.c`
* `include/ucode/internal/lexer.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/internal/lexer.h`
* `compiler.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/compiler.c`
* `include/ucode/internal/compiler.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/internal/compiler.h`
* `chunk.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/chunk.c`
* `program.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/program.c`
* `vm.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/vm.c`
* `include/ucode/internal/vm.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/internal/vm.h`
* `include/ucode/internal/chunk.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/internal/chunk.h`
* `include/ucode/internal/program.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/internal/program.h`

## Chapter 52, Deployment models

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `CMakeLists.txt`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/CMakeLists.txt`
* `main.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/main.c`
* `program.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/program.c`
* `include/ucode/program.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/program.h`
* `openwrt/ucode/Makefile`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/openwrt/ucode/Makefile`
* `debian/rules`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debian/rules`
* `include/ucode/vm.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/include/ucode/vm.h`

## Chapter 53, uhttpd: ucode as a web backend

Read out of `openwrt/uhttpd`, branch `master`, at revision `373145f72c884c36a2b16f7f47e74ffae06bd754`. Every address
below is that repository's address of the file named, at that revision.

* `CMakeLists.txt`:
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/CMakeLists.txt#L13`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/CMakeLists.txt#L77-L81`
* `ucode.c`:
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L28`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L196-L222`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L230-L318`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L248-L256`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L295-L303`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L320-L323`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L329-L387`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L371-L372`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/ucode.c#L374-L377`
* `uhttpd.h`:
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/uhttpd.h`
* `main.c`:
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/main.c#L159-L162`
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/main.c#L255-L270`
* `examples/ucode/handler.uc`:
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/examples/ucode/handler.uc`
* `examples/ucode/dump-env.uc`:
  * `https://github.com/openwrt/uhttpd/blob/373145f72c884c36a2b16f7f47e74ffae06bd754/examples/ucode/dump-env.uc`

## Chapter 54, uwsd: a persistent ucode web server

Read out of `jow-/uwsd`, branch `master`, at revision `1450021ba05a6a801e8c0ad446e3b2d8458ba976`. Every address
below is that repository's address of the file named, at that revision.

* `script.c`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L317`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L340-L344`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L386-L396`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L440`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L465-L469`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L504-L508`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L504-L518`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L548`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L552-L562`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L592`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L593-L598`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L619-L629`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L769`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L772-L776`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L834-L846`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L1169-L1295`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L1297-L1312`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L1855-L1912`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2133-L2145`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2148`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2159-L2163`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2169-L2172`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2187-L2188`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2189`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2191-L2195`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2201-L2205`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/script.c#L2208-L2209`
* `include/script.h`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/include/script.h`
* `include/config.h`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/include/config.h#L26`
* `config.c`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/config.c#L175-L188`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/config.c#L286-L288`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/config.c#L851-L864`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/config.c#L867-L874`
* `main.c`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/main.c#L81-L85`
* `example/chat.conf`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/example/chat.conf#L7-L13`
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/example/chat.conf#L15-L23`
* `example/handler.uc`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/example/handler.uc#L10-L26`
* `example/chat-server.uc`:
  * `https://github.com/jow-/uwsd/blob/1450021ba05a6a801e8c0ad446e3b2d8458ba976/example/chat-server.uc#L19-L24`

## Chapter 55, rpcd: ucode as an ubus service

Read out of `openwrt/rpcd`, branch `master`, at revision `e37ed9d814699098eb7e26c8b33c054840782dfb`. Every address
below is that repository's address of the file named, at that revision.

* `ucode.c`:
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L35`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L84-L89`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L240-L328`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L384-L408`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L452-L460`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L466-L531`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L564-L641`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L665`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L666-L724`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L687-L798`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L767`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L775-L797`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L791`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L799-L871`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L947-L959`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L961`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L963`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L965`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L1012`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L1071`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L1076`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L1082`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L1084-L1098`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/ucode.c#L1090`
* `examples/ucode/example-plugin.uc`:
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/examples/ucode/example-plugin.uc`

## Chapter 56, Case study: firewall4

Read out of `openwrt/firewall4`, branch `master`, at revision `c2ae8c8940a89407da32fbd662d4010ee2c9bbe6`. Every
address below is that repository's address of the file named, at that revision.

* `root/sbin/fw4`:
  * `https://github.com/openwrt/firewall4/blob/c2ae8c8940a89407da32fbd662d4010ee2c9bbe6/root/sbin/fw4`
* `root/usr/share/ucode/fw4.uc`:
  * `https://github.com/openwrt/firewall4/blob/c2ae8c8940a89407da32fbd662d4010ee2c9bbe6/root/usr/share/ucode/fw4.uc`
* `root/usr/share/firewall4/main.uc`:
  * `https://github.com/openwrt/firewall4/blob/c2ae8c8940a89407da32fbd662d4010ee2c9bbe6/root/usr/share/firewall4/main.uc`
* `root/usr/share/firewall4/templates/`:
  * `https://github.com/openwrt/firewall4/tree/c2ae8c8940a89407da32fbd662d4010ee2c9bbe6/root/usr/share/firewall4/templates`
* `root/etc/init.d/firewall`:
  * `https://github.com/openwrt/firewall4/blob/c2ae8c8940a89407da32fbd662d4010ee2c9bbe6/root/etc/init.d/firewall`
* `tests/lib/mocklib/`:
  * `https://github.com/openwrt/firewall4/tree/c2ae8c8940a89407da32fbd662d4010ee2c9bbe6/tests/lib/mocklib`
* `root/sbin/fw4`, quoted as `fw4`:
  * `https://github.com/openwrt/firewall4/blob/c2ae8c8940a89407da32fbd662d4010ee2c9bbe6/root/sbin/fw4`

## Chapter 57, Case study: the LuCI ucode runtime

Read out of `openwrt/luci`, branch `master`, at revision `06e111ab07b902f2a746fcd465763eb78e2acf35`. Every address
below is that repository's address of the file named, at that revision.

* `modules/luci-base/ucode/`:
  * `https://github.com/openwrt/luci/tree/06e111ab07b902f2a746fcd465763eb78e2acf35/modules/luci-base/ucode`
* `modules/luci-base/ucode/uhttpd.uc`, quoted as `uhttpd.uc`:
  * `https://github.com/openwrt/luci/blob/06e111ab07b902f2a746fcd465763eb78e2acf35/modules/luci-base/ucode/uhttpd.uc`
* `modules/luci-base/ucode/http.uc`, quoted as `http.uc`:
  * `https://github.com/openwrt/luci/blob/06e111ab07b902f2a746fcd465763eb78e2acf35/modules/luci-base/ucode/http.uc`
* `modules/luci-base/ucode/dispatcher.uc`, quoted as `dispatcher.uc`:
  * `https://github.com/openwrt/luci/blob/06e111ab07b902f2a746fcd465763eb78e2acf35/modules/luci-base/ucode/dispatcher.uc`
* `modules/luci-base/ucode/runtime.uc`, quoted as `runtime.uc`:
  * `https://github.com/openwrt/luci/blob/06e111ab07b902f2a746fcd465763eb78e2acf35/modules/luci-base/ucode/runtime.uc`
* `modules/luci-base/src/lib/luci.c`:
  * `https://github.com/openwrt/luci/blob/06e111ab07b902f2a746fcd465763eb78e2acf35/modules/luci-base/src/lib/luci.c`
* `modules/luci-base/Makefile`:
  * `https://github.com/openwrt/luci/blob/06e111ab07b902f2a746fcd465763eb78e2acf35/modules/luci-base/Makefile`
* `contrib/package/`:
  * `https://github.com/openwrt/luci/tree/06e111ab07b902f2a746fcd465763eb78e2acf35/contrib/package`

## Chapter 58, Case study: Wi-Fi

Read out of `openwrt/openwrt`, branch `master`, at revision `e2aa1d759647837a9e82e22ed5db9a3b79b27cc2`. Every
address below is that repository's address of the file named, at that revision.

* `package/network/config/wifi-scripts/`:
  * `https://github.com/openwrt/openwrt/tree/e2aa1d759647837a9e82e22ed5db9a3b79b27cc2/package/network/config/wifi-scripts`
* `package/network/services/hostapd/`:
  * `https://github.com/openwrt/openwrt/tree/e2aa1d759647837a9e82e22ed5db9a3b79b27cc2/package/network/services/hostapd`
* `package/network/services/hostapd/patches/601-ucode_support.patch`, quoted as `patches/601-ucode_support.patch`:
  * `https://github.com/openwrt/openwrt/blob/e2aa1d759647837a9e82e22ed5db9a3b79b27cc2/package/network/services/hostapd/patches/601-ucode_support.patch`
* `package/network/services/hostapd/src/src/utils/ucode.h`, quoted as `src/src/utils/ucode.h`:
  * `https://github.com/openwrt/openwrt/blob/e2aa1d759647837a9e82e22ed5db9a3b79b27cc2/package/network/services/hostapd/src/src/utils/ucode.h`
* `package/network/services/hostapd/files/hostapd.uc`, quoted as `files/hostapd.uc`:
  * `https://github.com/openwrt/openwrt/blob/e2aa1d759647837a9e82e22ed5db9a3b79b27cc2/package/network/services/hostapd/files/hostapd.uc`

## Chapter 59, The wider ecosystem

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `README.md`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/README.md`
* `debian/control`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debian/control`
* `debian/rules`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debian/rules`
* `openwrt/ucode/Makefile`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/openwrt/ucode/Makefile`
* `.github/workflows/`:
  * `https://github.com/ucode-lang/ucode/tree/a2c42eac6369a0bba0315007c7dc7b7130275340/.github/workflows`
* `udbg.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/udbg.c`
* `debug_highlight.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debug_highlight.c`
* `debug_highlight.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debug_highlight.h`
* `debug_lineedit.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debug_lineedit.c`
* `docs/debugger.md`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/docs/debugger.md`

Read out of `openwrt/netifd`, branch `master`, at revision `06d06c86d757196e56bb13a1a8d6d69df7cad04d`. Every address
below is that repository's address of the file named, at that revision.

* `ucode.c`:
  * `https://github.com/openwrt/netifd/blob/06d06c86d757196e56bb13a1a8d6d69df7cad04d/ucode.c#L23-L27`

Read out of `openwrt/rpcd`, branch `master`, at revision `e37ed9d814699098eb7e26c8b33c054840782dfb`. Every address
below is that repository's address of the file named, at that revision.

* `CMakeLists.txt`:
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/CMakeLists.txt#L12`
  * `https://github.com/openwrt/rpcd/blob/e37ed9d814699098eb7e26c8b33c054840782dfb/CMakeLists.txt#L69-L74`

Read out of `ansible-collections/community.openwrt`, branch `main`, at revision
`347f69d78cb9de5da642a707d67ae48ec4a1e852`. Every address below is that repository's address of the file named, at
that revision.

* `galaxy.yml`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/galaxy.yml#L10`
* `meta/runtime.yml`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/meta/runtime.yml#L6`
* `plugins/modules/ucode_wrapper.sh`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/plugins/modules/ucode_wrapper.sh#L8-L12`
* `plugins/plugin_utils/ucode_action.py`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/plugins/plugin_utils/ucode_action.py#L23-L31`
* `plugins/module_utils/_basic.uc`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/plugins/module_utils/_basic.uc#L5-L20`
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/plugins/module_utils/_basic.uc#L30-L41`
* `plugins/modules/uci.uc`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/plugins/modules/uci.uc#L6-L16`
* `plugins/modules/wg_interface.uc`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/plugins/modules/wg_interface.uc#L5-L9`
* `docs/docsite/rst/ucode_mod_dev_guide.rst`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/docs/docsite/rst/ucode_mod_dev_guide.rst#L47-L55`
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/docs/docsite/rst/ucode_mod_dev_guide.rst#L65`
* `docs/docsite/rst/user_guide.rst`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/docs/docsite/rst/user_guide.rst#L14-L18`
* `docs/docsite/rst/testing_guide.rst`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/docs/docsite/rst/testing_guide.rst#L55-L59`
* `tests/ucode/utest.config.uc`:
  * `https://github.com/ansible-collections/community.openwrt/blob/347f69d78cb9de5da642a707d67ae48ec4a1e852/tests/ucode/utest.config.uc#L5-L13`

## Chapter 60, The debugger

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `lib/debug.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lib/debug.c`
* `lib/debug_remote.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lib/debug_remote.c`
* `lib/debug_proto.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lib/debug_proto.c`
* `lib/debug_proto.h`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/lib/debug_proto.h`
* `udbg.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/udbg.c`
* `debug_highlight.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debug_highlight.c`
* `debug_lineedit.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debug_lineedit.c`
* `main.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/main.c`
* `docs/debugger.md`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/docs/debugger.md`

## Chapter 61, Testing and tooling

Read out of `ucode-lang/ucode`, branch `master`, at revision `a2c42eac6369a0bba0315007c7dc7b7130275340`. Every
address below is that repository's address of the file named, at that revision.

* `tests/CMakeLists.txt`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/tests/CMakeLists.txt`
* `tests/cram/CMakeLists.txt`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/tests/cram/CMakeLists.txt`
* `tests/custom/CMakeLists.txt`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/tests/custom/CMakeLists.txt`
* `tests/custom/run_tests.uc`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/tests/custom/run_tests.uc`
* `tests/custom/99_debugger/run_debugger_tests.uc`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/tests/custom/99_debugger/run_debugger_tests.uc`
* `tests/fuzz/CMakeLists.txt`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/tests/fuzz/CMakeLists.txt`
* `jsdoc/conf.json`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/jsdoc/conf.json`
* `jsdoc/c-transpiler.js`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/jsdoc/c-transpiler.js`
* `package.json`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/package.json`
* `.github/workflows/`:
  * `https://github.com/ucode-lang/ucode/tree/a2c42eac6369a0bba0315007c7dc7b7130275340/.github/workflows`
* `debug_highlight.c`:
  * `https://github.com/ucode-lang/ucode/blob/a2c42eac6369a0bba0315007c7dc7b7130275340/debug_highlight.c`
