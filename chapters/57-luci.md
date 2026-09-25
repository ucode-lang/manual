# Case study: the LuCI ucode runtime

Source files referenced in this chapter: upstream `openwrt/luci` —
`modules/luci-base/ucode/` (`uhttpd.uc`, `http.uc`, `dispatcher.uc`, `runtime.uc`),
`modules/luci-base/src/lib/luci.c`, `modules/luci-base/Makefile`, the `contrib/package/` module packages and
the application packages' `Makefile`s — read from revision `06e111ab07b9` of the `master` branch,
committed 2026-09-16, whose paths and line numbers these are; Appendix G gives an address for
each of them. A page of the shape this chapter describes needs a device running LuCI; the parts written in
the language on its own are readable anywhere.

LuCI is the web management framework of OpenWrt, and its page runtime is written in this language: the
request handler, the dispatcher, the HTTP layer, the page templates and a great deal of the application
back ends are ucode files. The framework arrived at the language from Lua, and the shape of what it carries
still shows that history — a native module that supplies the few things the old runtime got out of its host,
a template engine that is the interpreter's own, and a dispatch layer that reads declarative menu files and
maps a request path onto an action. As a case study it answers a question the earlier chapters of this part
have been circling: what does it take to run a program the size of a web interface in this language, when
the language has no objects, no standard library of note, and no async runtime.

## Where the code is, and what the native part does

The runtime is a directory of ucode files — the dispatcher, the HTTP layer, the request entry point, the
template layer, the system-information and authorisation modules — beside a directory of seven page templates
with the `.ut` extension, all installed under the share tree's ucode directory. Its native part is a single
module, built as `core.so` into a directory of its own beneath the module directory and reaching it as
`luci.core`; the module registers eighteen functions in that namespace, and they are the operations a page
runtime needs that the language itself has no business providing: the loading and querying of translation
catalogs and the two translation functions, a hash, the shadow and password-entry lookups and the crypt
primitive, the identity getters and setters, `kill`, and the three system-information calls.

The division is worth looking at as a decision rather than as a list. The parts of the old runtime that were
routing, templating, session logic and page composition were rewritten in the scripting language, and the
parts that were bindings to `libc` and to the translation machinery were left as native registrations, so a
script has to reach the namespace for them:

```text
import { hash, load_catalog, translate } from 'luci.core';
```

The rest of the namespaces a page sees are ucode modules rather than native code — `luci.http`,
`luci.runtime`, `luci.dispatcher`, `luci.authplugins`, a version module generated at build time — which means
that the boundary between the compiled and the interpreted halves of the framework is one file wide, and that
a feature added to the framework is normally a change to a `.uc` file rather than a change to a module. Two
further packages maintained in the same tree are modules of the ordinary kind, one adding an HTML tokenizer
and entity codec under the name `html` and the other a bridge that embeds a Lua interpreter as a resource type
with a single constructor, and the second of them is what makes the legacy path below work at all.

## How a request becomes a page

The web server is uhttpd, and LuCI installs itself into it as a handler for one prefix by way of the
configuration hook of chapter 53: a UCI list entry naming the prefix and the handler file, which is the
handler's whole registration. That handler file is twelve lines, and it is a good illustration of how thin a
uhttpd handler can be when the work lives in modules:

```text
import dispatch from 'luci.dispatcher';
import request from 'luci.http';

global.handle_request = function(env) {
	let req = request(env, uhttpd.recv, uhttpd.send);

	dispatch(req);

	req.close();
};
```

The request object is what the HTTP module builds around the environment and the two transfer functions of
the host — a plain object with the request's data and methods of its own, which is the same layering
chapter 53 recommends for a handler that intends to grow. Everything after that is the dispatcher, and the
dispatcher's work divides into building a tree, finding a node in it, and carrying out what the node says.

The tree comes from files installed by packages. Menu descriptions are JSON documents in a directory of their
own, and the controller files the old system left behind are found beside them, so the tree is the union of
everything installed on the board. The build reads the JSON directly; a Lua controller can only be read
through the bridge, and the dispatcher checks for the bridge and warns rather than failing when it is absent,
which is the legacy path's visible seam. The result is cached on the filesystem under a name derived from the
set of files it was built from, so the whole traversal of the installed tree happens once per change rather
than once per request — an important property for a page runtime on flash-backed storage, and one that is
eight lines of hashing rather than a service.

Finding a node is a path walk over that tree, with the language of the page chosen per request from the
translation catalogs and with the authorisation checks done against the node's own access specification.
Carrying out what the node says is a switch, and the switch is where the framework's whole mixture of past
and present lives:

| Action type | What the dispatcher does |
|---|---|
| `template` | Renders a template, choosing the template engine by asking whether a ucode template of that name exists and falling back to the Lua path if not. |
| `view` | Renders the framework's generic view template with the node's view named in its scope. |
| `call` | Calls a named function of the dispatcher's own runtime. |
| `function` | Requires a module by name and calls a member of it. |
| `cbi`, `form` | Invokes the model-driven form layers. |
| `alias`, `rewrite` | Restarts the dispatch at another path. |
| `firstchild`, `none` | Ends with the not-found page. |

Read that table as a migration plan and it is a complete one: every row that can be served by the language is
served by the language, and the rows that name the older machinery are guarded by the availability of the
bridge rather than by a version test. A framework that has to keep an ecosystem of third-party pages running
while it changes its runtime has to have a table shaped like that, and the interesting property of this one
is that the fallbacks are a runtime lookup of a template file's existence rather than a configuration setting.

## Rendering a page

A ucode template is found by asking whether a file of its name with the template extension exists in the
framework's template directory, and it is rendered by compiling it in template mode and capturing what it
writes. The language's own contribution is the second of those two steps, and it is one function: `render()`
runs its first argument — a template path or a callable — with the machine's output diverted into a string it
returns, and a path argument carries the scope convention of `include()` with it, so the second argument
supplies the values the template interpolates. Here is that mechanism running against this interpreter, with
a template of four lines and a renderer that hands it a title and a table of links:

```ucode
import { writefile, unlink } from "fs";

writefile("/tmp/ucode-ch57-page.ut",
	"<h1>{{ title }}</h1>\n" +
	"{% for (let name, url in links) { %}" +
	"<li><a href=\"{{ url }}\">{{ name }}</a></li>\n" +
	"{% } %}");

let page = render("/tmp/ucode-ch57-page.ut", {
	title: "Network",
	links: { lan: "/admin/network", wan: "/admin/firewall" }
});

print(page);

unlink("/tmp/ucode-ch57-page.ut");
```
```text
<h1>Network</h1>
<li><a href="/admin/network">lan</a></li>
<li><a href="/admin/firewall">wan</a></li>
```

That is the page runtime's rendering step entire: text out of a file, values in through a scope, and the
result a string that the HTTP layer sends. The template's control blocks are ordinary code, which is
why a page can call a function in the middle of a loop rather than needing the template language to anticipate
every computation a page wants — the property chapter 16 spends most of its length establishing — and note
that the values arrived as a scope object rather than as globals, which is what keeps one template render from
seeing another's state in a process that serves one request after another inside one machine.

The framework's own template set is seven files of this kind — the page furniture, the generic view, the two
error pages and the two authorisation fragments — and its applications add their own: the revision carries
thirty-four template files and thirty module files over the whole repository, in packages ranging from a
status page to container management. The back ends of the newer applications are of the other kind described
by chapter 55: files installed into the procedure daemon's ucode directory, reached through the bus rather
than through the page layer, which is the division of labour the framework settled on — a page renders and
asks the bus, and a service answers without ever knowing that a page asked.

## Porting from Lua

The framework's migration is a decade deep, and the parts of it a page author meets are mechanical. The table
below is the mapping for the constructs that appear in a controller or a template; the left column is what the
older pages say, the right what the same thing is in this language, with the chapter that owns the construct.

| Lua | ucode | Chapter |
|---|---|---|
| `for k, v in pairs(t) do` | `for (let k, v in t) { }` | 7 |
| `a .. b` | `a + b`, or an interpolated string | 9 |
| `#t` | `length(t)` | 22 |
| `require "mod"` | `require("mod")` for a value, `import` for bindings | 17 |
| `local x` | `let x`, with the declaration discipline of strict mode | 5 |
| metatables and `__index` | prototypes and the metamethods | 12 |
| `nil` | `null`, with `undefined` as the not-a-value | 4 |
| one table for everything | arrays and objects as two types | 10, 11 |
| `ngx`-style host globals | the host's object and the request scope | 53 |
| `assert(x, msg)` | `assert(x, msg)`, spelled the same and behaving the same | 14 |

Two of those rows deserve more than a table cell. The `nil` row is where a ported page most often goes wrong,
because the distinction chapter 4 draws between a value that is absent and a name that has no value at all is
a distinction Lua does not make, and a page that tests a field's presence one way in the old runtime has to be
read again before it is trusted in the new one. And the metatable row is a change of shape rather than a
change of spelling: what a metatable does for a table in Lua, a prototype with metamethods does for an object
here, with the semantics of chapter 12 — and, since the rewrite, with the delegation rule of chapter 12 that an
object-valued metamethod is the only kind that delegates to the parent. The framework itself is indifferent to
all of this, being a set of data structures and functions rather than a hierarchy, which is the same lesson
chapter 56 drew from a program of comparable size.

## What the case teaches

Three things follow from the shape of this runtime, and they are general about programs of this kind.

**A page runtime needs an output-capturing renderer, and this language has one.** `render()` is a small
function and it is the thing that makes template files composable — a page is a function from a scope to a
string — and it is the same function that lets a fragment be included in a page or in a mail body or in a log
line. A framework that had to build that itself out of pipes would be a framework with a slower template layer.

**The line between native and interpreted is worth moving deliberately.** Eighteen functions in one file is a
small surface, and every one of them is a binding to something the language has no business owning. The
framework's history is instructive on that point: it kept the translation catalogs, the identity lookups and
the hashes native and moved everything above them, and the seam between the halves is a table of eighteen
registrations.

**A migration survives by probing at run time.** Whether a page is rendered by one engine or the other is
decided by looking for a file, and whether a legacy controller can be read at all is decided by whether a
module loaded. Both are run-time facts about the installed system rather than build-time facts about the
framework, which is why the same framework serves a board that has the legacy packages and a board that has
not, and why the framework's package list is the interesting document about which of the two paths a board is
on: the base package pulls the interpreter, the file, log, configuration, bus and HTML modules and the HTTP
library's binding, and the legacy runtime package is the one that adds the Lua bridge.

## Reading on

* Chapter 12 — prototypes and metamethods, the mechanism behind the metatable row.
* Chapter 16 — templates, and the scoped form of `include()` that a renderer is built on.
* Chapter 17 — the two import systems, which is what a runtime built out of modules organises itself by.
* Chapter 19 — the language's differences from the languages it resembles, in its compressed form.
* Chapter 53 — uhttpd, the host this runtime plugs into, and its handler contract.
* Chapter 55 — the procedure daemon's ucode directory, where these applications' back ends live.
* Chapter 59 — the packaging landscape, including the modules this framework's packages name.
