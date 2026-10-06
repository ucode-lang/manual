# ubus

`ubus` is OpenWrt's inter-process bus: a small broker daemon, `ubusd`, over a Unix socket, on
which processes publish named objects with typed methods, call each other's methods, and exchange
notifications and events. The module is a binding to `libubus`, and through it to the event loop —
an ubus connection is registered with `uloop` the moment it is opened, so every reply,
notification and event is delivered while `uloop.run()` runs. That coupling is the first thing to
understand: an ubus program is an event-loop program.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the ubus module](https://ucode-lang.org/module-ubus.html)*.

```ucode
import * as ubus from "ubus";
```

The examples in this chapter need a bus. They are written against a `ubusd` listening on
`/tmp/ub.sock`, started as `ubusd -s /tmp/ub.sock`; an OpenWrt system has its bus on a socket of its
own, which the examples reach by leaving the path out. Only the few that need no daemon — the
module's shape, the status codes, the error reporting — are self-contained.

## The objects of the module

Connecting produces a resource, and almost everything else is a method on it:

| Resource | Created by | Carries |
|---|---|---|
| `ubus.connection` | `connect()`, | a connection to the bus |
| `ubus.object` | `connection.publish()` | an object published on the bus |
| `ubus.request` | a method call arriving at a published object | the incoming call: data, identity, reply |
| `ubus.deferred` | `connection.defer()` | a call awaiting its reply |
| `ubus.notify` | `object.notify()` | a notification in flight |
| `ubus.subscriber` | `connection.subscriber()` | an interest in object notifications |
| `ubus.listener` | `connection.listener()` | an interest in events |
| `ubus.channel` | `open_channel()`, `request.new_channel()` | a stream of data alongside calls |

```ucode
import * as ubus from "ubus";

printf("connect is a function: %s\n", type(ubus.connect) == "function");
printf("open_channel is a function: %s\n", type(ubus.open_channel) == "function");
printf("status codes are integers: %s\n", type(ubus.STATUS_OK) == "int");
```
```text
connect is a function: true
open_channel is a function: true
status codes are integers: true
```

The names of the connection's methods also appear at module scope. Those module-level copies use
the default socket — `/var/run/ubus/ubus.sock` — and not the connection you opened, so a program
that connects anywhere else must call the methods on the connection:

```ucode
//! skip
let c = ubus.connect("/tmp/ub.sock");

printf("connection methods: %s\n", type(c.list) == "function");
printf("module-level list(): %J\n", ubus.list());
printf("error after that: %J\n", ubus.error());
```
```text
connection methods: true
module-level list(): null
error after that: "Unable to connect to ubus socket"
```

## Connecting

```ucode
//! skip
import * as ubus from "ubus";

let c = ubus.connect("/tmp/ub.sock");

printf("connected: %s, type=%s\n", c != null, type(c));
printf("disconnect: %J\n", c.disconnect());
```
```text
connected: true, type=resource
disconnect: true
```

`connect([socket], [timeout])` takes the socket path and a timeout in seconds for subsequent
operations, which defaults to 30. With the path omitted the default socket is used. A failure to
connect returns `null` and leaves the reason in `error()`, which is consumed by reading it:

```ucode
import * as ubus from "ubus";

let c = ubus.connect("/tmp/ucode-manual-absent.sock");

printf("connection: %J\n", c);
printf("error: %J\n", ubus.error());
printf("error again: %J\n", ubus.error());
```
```text
connection: null
error: "Unable to connect to ubus socket"
error again: null
```

## Listing and calling

`list()` returns the names of the objects on the bus; `list(name)` returns the signatures of one
object's methods, with each argument's type given as a blob type code — `3` is a string:

```ucode
//! skip
let c = ubus.connect("/tmp/ub.sock");

printf("%J\n", sort(c.list()));
printf("%J\n", c.list("manual.demo"));
```
```text
[ "manual.demo" ]
[ { "hello": { "name": 3 }, "notes": { } } ]
```

`call(object, method[, data[, return[, fd[, fd_cb]]]])` invokes a method and waits for the reply.
The object may be named or given by numeric id, and `data` is an object whose fields become the
method's arguments:

```ucode
//! skip
let c = ubus.connect("/tmp/ub.sock");

printf("%J\n", c.call("manual.demo", "hello", { name: "world" }));
```
```text
{ "message": "Hello, world" }
```

An object may answer a single call more than once. The fourth argument says what to do with the
several replies: `"single"` (the default) keeps the first, `"multiple"` collects them into an
array, `"ignore"` discards them and returns `null`:

```ucode
//! skip
let c = ubus.connect("/tmp/ub.sock");

printf("single:   %J\n", c.call("manual.demo", "multi", {}));
printf("multiple: %J\n", c.call("manual.demo", "multi", {}, "multiple"));
printf("ignore:   %J\n", c.call("manual.demo", "multi", {}, "ignore"));
```
```text
single:   { "n": 1 }
multiple: [ { "n": 1 }, { "n": 2 }, { "n": 3 } ]
ignore:   null
```

Failure is reported by a `null` return plus a message from `error()`, which combines the status of
the bus with the operation that failed:

```ucode
//! skip
let c = ubus.connect("/tmp/ub.sock");

printf("%J %J\n", c.call("absent.object", "get", {}), ubus.error());
printf("%J %J\n", c.call("manual.demo", "nosuchmethod", {}), ubus.error());
printf("%J %J\n", c.call("manual.demo", "hello", { name: 42 }), ubus.error());
printf("%J %J\n", c.call("manual.demo", "refuse", {}), ubus.error());
```
```text
null "Not found: Failed to resolve object name 'absent.object'"
null "Method not found: Failed to invoke function 'nosuchmethod' on object 'manual.demo'"
null "Invalid argument: Failed to invoke function 'hello' on object 'manual.demo'"
null "Permission denied: Failed to invoke function 'refuse' on object 'manual.demo'"
```

The third line is worth separating from the others: the callee declared `args: { name: "string" }`,
so the mismatched call was rejected by the bus layer and the handler never ran. A method can signal
any of these statuses itself, with `error()` on the request object.

## Publishing an object

`publish(name[, methods[, subscribe_callback]])` registers an object. Each method is an object with
a `call` function and an optional `args` object declaring the arguments the method accepts. The
declaration works by example: the **value** given for each name fixes its type, and the value
itself is discarded. A number exemplar declares a number, a boolean a boolean, an array an array,
an object a table, a string a string — whatever the string says:

```ucode
//! skip
import * as ubus from "ubus";
import * as uloop from "uloop";

let c = ubus.connect("/tmp/ub.sock");

let obj = c.publish("manual.demo", {
	hello: {
		call: function (req) {
			req.reply({ message: "Hello, " + req.args.name });
		},
		args: { name: "string" }
	},
	notes: {
		call: function (req) {
			req.reply({ list: [1, 2, 3], seen: true });
		}
	},
	refuse: {
		call: function (req) {
			req.error(ubus.STATUS_PERMISSION_DENIED);
		}
	}
});

printf("published: %s, type=%s\n", obj != null, type(obj));
uloop.run();
```
```text
published: true, type=resource
```

The declaration is checked on the bus, in the caller's process and before the handler is entered,
so the types involved are the bus's own — blob message types — and `list(name)` reports them by
number:

| Exemplar | Declares | Code |
|---|---|---|
| `"text"`, any string | string | 3 |
| `0`, any integer but 8, 16 or 64 | 32-bit integer | 5 |
| `8` | 8-bit integer | 7 |
| `16` | 16-bit integer | 6 |
| `64` | 64-bit integer | 4 |
| `false` | boolean, carried as an 8-bit integer | 7 |
| `1.0` | double | 8 |
| `[]` | array | 1 |
| `{}` | nested table | 2 |

Two consequences follow, and both are easy to get wrong.

First, an entry is a value, not a type name. The idiom
`{ name: "string", count: "integer" }` reads as a list of types and is in fact two string
declarations, because both exemplars are strings. An integer argument is declared by an integer —
`count: 0`.

Second, the check is exact, in both directions. A number sent by a ucode caller is encoded as a
32-bit integer if it fits in one, and as a 64-bit integer otherwise, so an argument declared with
the exemplar `0` takes a value like a million but refuses one that needs 32 bits unsigned, and an
argument declared `64` is the opposite case:

```ucode
//! skip
// args: { small: 0, big: 64, b: false, d: 1.0 }
printf("%J\n", c.call("manual.demo", "sized", { small: 1000000 }) != null);
printf("%J\n", c.call("manual.demo", "sized", { small: 2 ** 31 }) != null);
printf("%J\n", c.call("manual.demo", "sized", { big: 1 }) != null);
printf("%J\n", c.call("manual.demo", "sized", { big: 2 ** 40 }) != null);
```
```text
true
false
false
true
```

A double is not satisfied by an integer — `1` is not read as `1.0` — and a boolean exemplar accepts
only booleans, since booleans travel as 8-bit integers and the number `1` does not. The practical
rule is to declare integers with an exemplar of `0`, to reserve `8`, `16` and `64` for objects that
must interoperate with a C service using those exact widths, and to keep doubles doubles:

Undeclared arguments are refused too: a payload naming a field the method did not declare fails the
call rather than slipping the extra field through unnoticed. A call rejected by the declaration
never reaches the handler. The caller sees the failure described in the previous section —
`Invalid argument: Failed to invoke function 'name' on object 'name'` — and `error(true)` gives the
status as `2`, `UBUS_STATUS_INVALID_ARGUMENT`.


The handler is called with the request object as its only argument. The incoming data is in
`req.args`; `req.info` describes the call, with the caller's credentials under `info.acl`:

```ucode
//! skip
call: function (req) {
	print(sprintf("%.J", req.args) + "\n");
	print(sprintf("%.J", req.info) + "\n");
	req.reply({ message: "Hello, " + req.args.name });
}
```
```text
{
	"name": "world"
}
{
	"acl": {
		"user": "jow",
		"group": "jow"
	}
}
```

Inside the handler, `this` is the published object, which lets the methods of one object share
state through closures over the object's own declarations. The module's own documentation shows the
handler taking the request as a second argument after the message; the implementation passes the
request alone, and the message arrives as `req.args`.

The request object answers the call:

| Method | Effect |
|---|---|
| `reply([data[, rcode]])` | reply with data and status `STATUS_OK`; a negative `rcode` means further replies follow |
| `error([rcode])` | finish the call with an error status and no data |
| `defer()` | keep the call open so that `reply()` can be called later, from a timer or a callback |
| `get_fd()`, `set_fd(fd)` | read or hand on a file descriptor accompanying the call |
| `new_channel(...)` | open a channel to the caller |

A method that neither replies nor defers leaves the caller waiting until it times out, and a method
that throws is handled by the exception handler described below.

An object published with a third argument is told when its subscriber set changes. The callback is
invoked with no arguments — `subscribed()` answers the question — and it can fire while `publish()`
is still executing, so a callback that refers to the object by name reads a variable that has not
been assigned yet. Declaring the variable before the call and assigning it after avoids the
question entirely:

```ucode
//! skip
let obj = null;

obj = c.publish("manual.demo", methods, function () {
	print("subscriber set changed: " + obj.subscribed() + "\n");
});
```
```text
subscriber set changed: true
```

Writing `let obj = c.publish(...)` with the callback referring to `obj` raises
`Can't access lexical declaration 'obj' before initialization` for each early invocation.

`remove()` on the object takes it off the bus, which the remaining clients see as an empty
`list()`:

```ucode
//! skip
printf("removed: %J\n", obj.remove());
printf("bus now: %J\n", c.list());
```
```text
removed: true
bus now: [ ]
```

## Notifications

A published object can notify its subscribers, which is a different transaction from a call: there
is no reply, and delivery is to a set of subscribers rather than to one caller.

```ucode
//! skip
let n = obj.notify("reload", { source: "manual" });

printf("notify returns a %s\n", type(n));
```
```text
notify returns a resource
```

`notify(type[, data][, data_cb][, status_cb][, cb])` returns a `ubus.notify` resource tracking the
delivery; the optional callbacks observe per-subscriber data, per-subscriber status, and overall
completion, and the resource has `completed()` and `abort()`.

On the receiving side, `subscriber(notify_callback, remove_callback[, patterns])` registers an
interest. With `patterns` — an array of globs — the bus subscribes the caller to matching objects
as they appear. The notification callback is called with one argument, a request-shaped object
carrying `type`, `data` and `info`; the removal callback is called with the id of the object that
went away:

```ucode
//! skip
import * as ubus from "ubus";
import * as uloop from "uloop";

let c = ubus.connect("/tmp/ub.sock");

let s = c.subscriber(
	function (req) {
		print("notification " + req.type + " " + sprintf("%.J", req.data) + "\n");
	},
	function (id) {
		print("object " + id + " is gone\n");
	},
	["manual.demo"]
);

uloop.timer(3000, () => uloop.end());
uloop.run();
```
```text
notification reload {
	"source": "manual"
}
```

The subscriber resource has `subscribe(object)`, `unsubscribe(object)` and `remove()`.

## Events

Events need no publisher object and no registration on the sending side: a program sends a typed
message to the bus, and whoever is listening receives it. The pattern matching `*` and `?` is
available in the listener's pattern.

```ucode
//! skip
let l = c.listener("manual.*", function (type, data) {
	print("event: " + type + " " + sprintf("%.J", data) + "\n");
});

uloop.timer(2000, () => uloop.end());
uloop.run();
```
```text
event: manual.ping {
	"seq": 7
}
```

Sending one is `event(type[, data])`, which returns `true` once the message has been handed to the
bus — delivery is the listeners' concern:

```ucode
//! skip
printf("sent: %J\n", c.event("manual.ping", { seq: 7 }));
```
```text
sent: true
```

A listener is registered against a connection, and `remove()` unregisters it. Note that the event
callback receives the type and the data as two separate arguments, where a subscriber's callback
receives them as properties of one object.

## Calls without waiting

`defer(object, method[, data[, cb[, data_cb[, fd[, fd_cb]]]]])` sends a call and returns
immediately with a `ubus.deferred`. The reply arrives through `cb` when the event loop gets to it;
the resource itself is for status and cancellation:

```ucode
//! skip
let d = c.defer("manual.demo", "slow", {}, function (rc, data) {
	print("rc=" + rc + " reply " + sprintf("%.J", data) + "\n");
});

printf("type=%s completed=%J\n", type(d), d.completed());

uloop.timer(500, () => {
	printf("completed=%J\n", d.completed());
	uloop.end();
});
uloop.run();
```
```text
rc=0 reply {
	"elapsed": 240
}
type=resource completed=false
completed=true
```

The callback is called with the return code first and the reply data second, and is entered with
the deferred resource as `this`. `completed()` says whether the reply has arrived — `false` until
the loop has run — `abort()` gives up on it, and `await()` waits for it. Since the reply is
delivered to the callback, the deferred resource itself carries no result value. Deferring several calls and running the
loop is how a program asks the same question of many services at once.

## File descriptors and channels

A call can carry a file descriptor, and so can a reply. Pass `fileno` as the fifth argument to
`call()`, or `set_fd()` on a request object while handling a call, and read the arriving one with
`get_fd()`. For a longer exchange over one descriptor, `new_channel()` on the request and
`open_channel(fd, cb[, disconnect_cb[, timeout]])` on the receiving side turn a descriptor into a
`ubus.channel`, over which `request()` and `defer()` work as they do on a connection, with the
callback seeing each message as it arrives.

Ownership of the descriptor follows its origin: given a plain integer file descriptor,
`open_channel()` takes it over and closes it on `disconnect()`; given a resource that has a
`fileno()` method — a file from `fs.open()`, a socket — the resource keeps ownership and the
channel merely detaches.

## Status codes

The status codes are the ones defined by the ubus protocol, exported as `STATUS_*`:

```ucode
import * as ubus from "ubus";

printf("ok=%d continue=%d invalid argument=%d method not found=%d\n",
       ubus.STATUS_OK, ubus.STATUS_CONTINUE, ubus.STATUS_INVALID_ARGUMENT,
       ubus.STATUS_METHOD_NOT_FOUND);
printf("not found=%d permission denied=%d timeout=%d unknown=%d\n",
       ubus.STATUS_NOT_FOUND, ubus.STATUS_PERMISSION_DENIED, ubus.STATUS_TIMEOUT,
       ubus.STATUS_UNKNOWN_ERROR);
```
```text
ok=0 continue=-1 invalid argument=2 method not found=3
not found=4 permission denied=6 timeout=7 unknown=9
```

`STATUS_CONTINUE` is the value a handler uses to say "more replies follow"; the rest describe
failures. `error()` renders the last one in words, and `error(true)` returns its number instead:

```ucode
//! skip
let c = ubus.connect("/tmp/ub.sock");

c.call("manual.demo", "nosuchmethod", {});
printf("method not found: %J %J\n", ubus.error(), ubus.error());
```
```text
method not found: 3 null
```

Reading it in either form consumes it, which is why the second read above is `null`; ask for the
text and the number in one expression if both are wanted.

## Errors, and what ends the loop

Two rules cover error handling in this module. `error()` reports the last failure and is consumed
by reading it, so read it in the same breath as the failed result:

```ucode
import * as ubus from "ubus";

ubus.connect("/tmp/ucode-manual-absent.sock");
printf("%J %J\n", ubus.error(), ubus.error());
```
```text
"Unable to connect to ubus socket" null
```

Second, an exception raised inside a callback — a method handler, a notification callback, a
listener — does not propagate to the code that ran the loop. It is passed to the handler registered
with `guard(fn)`, and where there is none, it ends the event loop. Since the loop is what keeps a
service alive, a callback that throws reliably stops the program, which is a reason to keep handlers
short and to install a guard:

```ucode
import * as ubus from "ubus";

printf("no guard installed: %J\n", ubus.guard());

let handler = function (ex) { print("handled: " + ex + "\n"); };

ubus.guard(handler);
printf("guard installed: %s\n", ubus.guard() == handler);
```
```text
no guard installed: null
guard installed: true
```

## A service in full

The shape of a typical ubus service — publish, serve, and stop when the bus goes away:

```ucode
//! skip
import * as ubus from "ubus";
import * as uloop from "uloop";

let c = ubus.connect();

if (!c) {
	fprintf(stderr, "cannot connect: %s\n", ubus.error());
	exit(1);
}

let count = 0;
let obj = null;

obj = c.publish("manual.counter", {
	increment: {
		call: function (req) {
			count += req.args.by;
			req.reply({ count: count });
		},
		args: { by: 0 }
	},
	get: {
		call: function (req) {
			req.reply({ count: count });
		}
	}
}, function () {
	obj.notify("subscribers", { subscribed: obj.subscribed() });
});

uloop.signal("TERM", () => {
	obj.remove();
	c.disconnect();
	uloop.end();
});

uloop.run();
```

```ucode
//! skip
import * as ubus from "ubus";

let c = ubus.connect();
let r = c.call("manual.counter", "increment", { by: 3 });

if (r) {
	printf("count is now %d\n", r.count);
}
```
```text
count is now 3
```
