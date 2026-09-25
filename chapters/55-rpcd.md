# rpcd: ucode as an ubus service

Source files referenced in this chapter: upstream `openwrt/rpcd` — `ucode.c`,
`examples/ucode/example-plugin.uc` — read from revision `e37ed9d81469` of the `master` branch,
committed 2026-07-19, whose line numbers these are; Appendix G gives an address for each of them. For
the side of the arrangement that is language rather than daemon, the repository's own `ubus` module, the
`ubus` command-line client and a bus daemon. A provider or a client of the kind shown below needs a bus to
speak on: an OpenWrt system runs one by default, and elsewhere `ubusd -s /tmp/bus.sock` starts one.

rpcd is a process that publishes a set of remote procedures on the message bus: it is the thing that answers
`ubus call` for the higher-level services of a device, and it is built as a core plus loadable plugins. One
of those plugins is written in the language rather than using it: `ucode.c` turns a directory of ucode files
into bus objects, so that a device service is a script dropped into a directory rather than a C program
compiled into the daemon. For a book about this language that is the arrangement with the most to explain,
because the script does not merely get called — it *declares* the interface it will be called through, in a
value the host reads back out of the machine.

## What the plugin loads

The directory is fixed at build time: `RPC_UCSCRIPT_DIRECTORY` is the install prefix with
`/share/rpcd/ucode` on it (`ucode.c:35`), which is why OpenWrt speaks of `/usr/share/rpcd/ucode/`. At plugin
initialisation the code opens the directory and runs every regular file in it (`ucode.c:1084-1098`), with a
security check on the way: a file writable by anyone but its owner is skipped with a warning
(`ucode.c:1090`), because a world-writable file in that directory is a way to get code into a privileged
daemon. Before any script runs, the plugin re-opens the interpreter's own shared object globally
(`ucode.c:1076`) and initialises the module search path (`ucode.c:1082`) — the first of those is what lets a
native extension module imported by one of these scripts resolve the interpreter's symbols, which is a detail
worth knowing when a `require` of a compiled module succeeds under one host and fails under another.

Each script gets a virtual machine of its own. Its parse configuration is fixed (`raw_mode` on, block
stripping on, strict declarations off — `ucode.c:84-89`), its scope gets the standard library
(`ucode.c:961`) and the thirteen status constants (`ucode.c:947-959`), and the plugin declares into it a
request type and a deferred type of its own (`ucode.c:963,965`). A script that imports the `ubus` module gets
the module's own richer set of status names alongside those — the module exposes fifteen of them plus an
access-control marker, so the constants a script sees depend on whether it reached for the module; using the
module's spelled forms avoids depending on which subset the host injected.

## The signature: a script that declares its own interface

The script's return value is the whole of its configuration. After running a file the plugin takes the
value and stores it in that machine's registry under the name `rpcd.ucode.signature`
(`ucode.c:1012`); a later registration pass reads it back and builds the bus objects
(`ucode.c:687-798`), one object per top-level key, each with the type name `rpcd-plugin-ucode-` followed by
the object's key (`ucode.c:767`), its methods attached one by one (`ucode.c:665`), and the object added to the
bus (`ucode.c:791`). There is no configuration file for this plugin: the returned dictionary is the config
format, and there is accordingly no `config/` and no JSON file in the plugin's area of the tree.

The shape is a three-level dictionary — object name, then method name, then a descriptor — and the validator
(`ucode.c:564-641`) accepts exactly that: a `call` member that is callable, and an optional `args` member
whose values are *type hints* rather than defaults. The hint is read for its type, and the mapping is
mechanical (`ucode.c:666-724`):

| Hint value in `args` | Wire type |
|---|---|
| the integer 8, 16 or 64 | an eight, sixteen or sixty-four bit integer |
| any other integer | a thirty-two bit integer |
| a boolean | an eight bit integer |
| a string | a string |
| a double | a double |
| an array | an array |
| an object | a table |

That is why the shipped example's hints read as odd numbers: `foo: 32` and `bar: 64` are not defaults, they
are the way an author says "thirty-two bit integer" and "sixty-four bit integer". Arguments that a method did
not declare are rejected with the invalid-argument status, with one exception for the session name the bus
attaches for accounting (`ucode.c:240-328`). The validation happens on the way in, before the callback runs,
so a malformed call is a status rather than an exception.

Here is the shipped example, abridged from `examples/ucode/example-plugin.uc`; it cannot run in this
environment, because it needs the plugin to provide the request type, the status constants and the bus:

```ucode
//! skip: needs the rpcd ucode plugin, which supplies the request type and the status constants
'use strict';

let ubus = require('ubus').connect();

return {
	example_object_1: {
		method_1: {
			call: function() {
				return { hello: "world" };
			}
		},

		method_2: {
			args: {
				foo: 32,
				bar: 64,
				baz: true,
				qrx: "example"
			},

			call: function(request) {
				return {
					got_args: request.args,
					got_info: request.info
				};
			}
		},

		method_4: {
			call: function() {
				die("An error occurred");
			}
		}
	},

	example_object_2: {
		method_a: {
			args: { number: 123 },

			call: function(request) {
				request.reply({ got_number: request.args.number });
			}
		}
	}
};
```

Four things in it are the whole of the host's contract. The `return` at top level is unusual in a script and
is the hinge of the design. A method may answer by returning a plain object, or by calling `reply()` on the
request object it is handed — the file shows both, and a method that does neither leaves the caller waiting
for the guard timeout. `request.args` is the call's named arguments and `request.info` is the metadata of the
call, with the caller's user and group under `acl`, the object's identification under `object` and the method
name beside them (`ucode.c:384-408,452-460`), which is what makes an in-script authorisation check like
`method_3`'s comparison of `request.info.acl.user` possible. And an error is expressed by `exit()` with a
status, or by an ordinary runtime exception, which the host catches and turns into the unknown-error status
with a diagnostic on its standard error (`ucode.c:466-531`).

## The same interface without rpcd

The mechanism underneath — declaring objects, methods and argument types to a bus from ucode — is not rpcd's
property: the `ubus` module does it directly and chapter 37 documents it, which makes it the place to see the
shapes move. Below is a provider that publishes an object with one declared
method and then sits in the event loop, the way the plugin's registered objects sit in rpcd's loop:

```ucode
//! skip: needs a running bus daemon; the transcript below shows it running
import * as ubus from "ubus";
import * as uloop from "uloop";

let conn = ubus.connect("/tmp/ucode-ch55-bus.sock");

if (conn == null) {
	die("connect: " + ubus.error() + "\n");
}

let obj = conn.publish("demo.echo", {
	echo: {
		args: { text: "" },

		call: function (req) {
			req.reply({ echoed: req.args.text });
		}
	}
});

if (obj == null) {
	die("publish: " + ubus.error() + "\n");
}

print("serving demo.echo\n");

uloop.run();
```

The provider's declaration is the same three-level shape rpcd's signature uses — a method name, an `args`
dictionary of hints, a `call` function — and it resolves the same way on a call. Started against a bus on a
socket, the object appears in the enumeration and answers a call; a call carrying an argument the method did
not declare is refused before the callback runs, which is the behaviour rpcd's own validator implements:

```console
$ ubus -s /tmp/ucode-ch55-bus.sock list | grep -x demo.echo
demo.echo
$ ubus -s /tmp/ucode-ch55-bus.sock call demo.echo echo '{"text":"hi"}'
{
	"echoed": "hi"
}
$ ubus -s /tmp/ucode-ch55-bus.sock call demo.echo echo '{"text":"hi","spurious":1}'
Command failed: ubus call demo.echo echo {"text":"hi","spurious":1} (Invalid argument)
```

The client prints its usage text after a failed call, which is why the third transcript is cut at the
failure line; the interesting part is the status the call came back with.

The bus used here is one started by hand against a socket path, and the socket path is passed to
`ubus.connect()` explicitly; a deployment on a device reaches the system bus without naming a path, since the
client library's own default is the run-directory socket. On the calling side the same exchange in ucode is a
`call()` on the connection, whose reply's fields land as members of the returned object:

```ucode
//! skip: needs a running bus daemon with the object above published to it
import * as ubus from "ubus";

let conn = ubus.connect("/tmp/ucode-ch55-bus.sock");
let res = conn.call("demo.echo", "echo", { text: "hi" }, 2000);

if (res == null) {
	die("call: " + ubus.error() + "\n");
}

print("keys: ", keys(res), " value: ", res.echoed, "\n");
```

```console
$ ./build/ucode -L build client.uc
keys: [ "echoed" ] value: hi
```

Two shapes differ between the module and the plugin, and both differences matter to a script author who
moves between them. The module's `publish()` is imperative and gives a resource that removes the object when
the script lets it go, whereas the plugin's signature declares objects that live as long as the script's
machine; and the module's deferred calls are values of a type with `await()` and `completed()`, while the
plugin's `defer()` on the request object is the way a handler releases a call it cannot answer yet
(`ucode.c:775-797`), with the reply eventually sent through `reply()` or failed through `error()`
(`ucode.c:799-871`). The plugin's guard is a timeout derived from the daemon's execution-timeout setting
(`ucode.c:1071`), so a handler that neither returns nor replies is failed rather than left hanging.

## Reading the arrangement as a deployment

The rpcd arrangement has properties that follow from the directory rather than from the language, and they are
the ones to have in mind when a service behaves surprisingly. A script is loaded when the daemon starts, so
installing or changing a file needs a restart of the daemon — the arrangement is not a watcher, and the
plugin carries no reload mechanism. A script's file name is irrelevant except as an identity in the daemon's own
reporting, which is why several services can live in several files of one directory without colliding, since
their object names are what they declare rather than what they are called. A script that throws at load time
takes its objects with it rather than the daemon with them: the objects are added in a registration pass over
the recorded signature, so a signature that never arrived is a script that contributes nothing, which is a
quieter failure than a crash and correspondingly easier to miss — the way to see it is to enumerate the bus and
look for the object, which is exactly what the transcript above demonstrates.

On privileges: the plugin hands the caller's user and group to the script and leaves the decision
to it, so an authorisation test inside a method is a policy the script chose, and the object's
presence on the bus is not by itself a permission; the one argument name the validator lets through
undeclared, because the bus attaches it, is the host making the same kind of choice on the script's
behalf. On LuCI: the management framework's server-side back ends are installed under this very
directory and are written as scripts of exactly this shape, which is why chapter 57 can describe a
LuCI application's back end as "a file in the ucode plugin's directory" — the reachability of those
objects through the bus and through the framework's own call layer is that chapter's subject rather
than this one's.

## Reading on

* Chapter 36 — the event loop a provider script sits in.
* Chapter 37 — the ubus module: connections, published objects, deferred calls and the status constants.
* Chapter 53 — uhttpd, which answers HTTP requests instead of bus calls, with a fresh process per request.
* Chapter 54 — uwsd, which keeps connections as values and handlers as exported callbacks.
* Chapter 57 — the LuCI back ends that are installed into this plugin's directory.
* Chapter 45 — resource types and their close callbacks, which is what a published object is.
* Chapter 42 — the state a reused virtual machine keeps, which is the discipline every host in part V needs.
