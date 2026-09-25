# uwsd: a persistent ucode web server

Source files referenced in this chapter: upstream `jow-/uwsd` — `script.c`, `include/script.h`, `include/config.h`,
`config.c`, `main.c`, `example/chat.conf`, `example/handler.uc`, `example/chat-server.uc` — read from revision
`1450021ba05a` of the `master` branch, committed 2026-09-10, whose line numbers these are; Appendix G gives an address
for each of them. A handler of the shape shown here needs a running uwsd to be connected to.

uhttpd, the previous chapter's host, keeps the interpreter at arm's length: a request becomes a process that
writes a response, and nothing of the machine remains when the process is gone. uwsd turns that around. It
is a single-process HTTP and WebSocket server and proxy whose routing logic is a ucode script, its
connections are values a script can hold on to, and its interpreter keeps running between events. Its build
treats the language as a hard dependency rather than an optional feature — the configuration header includes
the VM header directly (`include/config.h:26`) and the project links the library unconditionally — which is
the clearest possible statement of how central the interpreter is to the thing.

A uwsd deployment runs one server process and, for each configured script, one worker process holding that
script's machine: when the environment carries `UWSD_WORKER_SOCKET` and `UWSD_WORKER_SCRIPT` the binary
becomes a script worker rather than a server (`main.c:81-85`), so a script's fault costs the one worker and
the connections routed to it, not the listening process. The worker's virtual machine is created once, in
`script_context_run()` (`script.c:2148`), with `uc_vm_init(&ctx.vm, NULL)`, an exception handler, the
standard library loaded into its scope and the server's own API installed, and it then runs the bootstrap
program described next and stays in its event loop.

## The bootstrap and its five callback slots

The script a deployment names in its configuration is not run directly. The host generates a short bootstrap
around it (`script.c:2159-2163`) which reads, in the host's own quoting, as:

```text
{%
import * as cb from '<the configured script path>';
return [ cb.onConnect, cb.onData, cb.onRequest, cb.onBody, cb.onClose ];
%}
```

Two things in three lines carry the whole contract. The import is the aliased wildcard form of chapter 17,
so the script is a module: its exported bindings arrive as the members of `cb`, and its file-scope code runs
as an import does, once per worker rather than once per event. And the return value is a positional array of
five slots, which the host stashes as its own dispatch table after recording it in the machine's registry
under the name `uwsd.cb` (`script.c:2189`). The five slots are read by position (`script.c:2191-2195`), and
none of them is required: a name the script does not export is simply read as
`null`, and every call site tests its slot before invoking it (`script.c:317,440,548,592,769`). A script
exporting one callback is therefore a perfectly valid script which handles one kind of event.

What is optional is the coverage rather than the shape, and what each omission costs is set by the guard at
the call site rather than by any general rule. `onData` returning without a handler (`script.c:440`) leaves
the frames of an open WebSocket being read and thrown away, so the socket stays up and silent; an absent
`onBody` does the same to the entity of a streamed request (`script.c:769`); an absent `onClose` skips the
notification (`script.c:548`); and an absent `onConnect` lets the upgrade complete untouched, which is a
WebSocket accepted with no subprotocol agreed (`script.c:317`, `script.c:386-396`). Only one absence is loud:
the host answers an HTTP request with a status 501 and the text `Backend script does not implement an
onRequest() handler.` when there is no `onRequest` (`script.c:619-629`). That asymmetry is worth knowing,
because it is the difference between a handler script which appears to work and one which is visibly
answering nothing.

The language's own contribution to that arrangement is small enough to write out. This is the bootstrap's
expression over a script which exports only `onData`, with the host's guard applied to each slot:

```ucode
// the namespace `import * as cb from '<script>'` would yield for a partial script
let cb = {
	onData: function (conn, message) { return `got ${message}`; }
};

let slots = [ cb.onConnect, cb.onData, cb.onRequest, cb.onBody, cb.onClose ];

printf("slots: %d\n", length(slots));

for (let i = 0; i < length(slots); i++)
	printf("%d: %s\n", i, slots[i] ? "handler" : "null");

let event = 2;
printf("dispatching an event to slot %d: %s\n", event,
	slots[event] ? slots[event]("c1", "x") : "501 Not Implemented");
```
```text
slots: 5
0: null
1: handler
2: null
3: null
4: null
dispatching an event to slot 2: 501 Not Implemented
```

The array is not short and is not an error, it is complete and mostly empty; the emptiness is what the guards
above turn into behaviour.

The five callbacks and the arguments each receives are fixed by the call sites: `onConnect` with the
connection and the offered subprotocols (`script.c:340-344`), `onData` with the connection and the payload — a
string buffer or a decoded object for a WebSocket message, or a string and a final flag for streamed data
(`script.c:465-469,504-518`) — `onRequest` with the connection, the method and the request target
(`script.c:593-598`), `onBody` with the connection and one chunk of the entity (`script.c:772-776`), and
`onClose` with the connection and, for a WebSocket close, the status code and reason (`script.c:552-562`).
The shape of the host's side is a table of slots looked up by name and invoked with a connection as the first
argument throughout, which is the same pattern a plain ucode program uses for any set of hooks:

```ucode
let cb = {
	onConnect: function (conn, protocols) { return `connect ${conn} ${protocols}`; },
	onData: function (conn, data, final) { return `data ${conn} ${data} ${final}`; },
	onRequest: function (conn, method, uri) { return `request ${conn} ${method} ${uri}`; },
	onBody: function (conn, chunk) { return `body ${conn} ${chunk}`; },
	onClose: function (conn, code, msg) { return `close ${conn} ${code} ${msg}`; }
};

print(cb.onConnect("c1", [ "chat" ]), "\n");
print(cb.onData("c1", "ping", true), "\n");
print(cb.onRequest("c1", "GET", "/index.uc"), "\n");
print(cb.onBody("c1", "chunk"), "\n");
print(cb.onClose("c1", 1000, "bye"), "\n");
```
```text
connect c1 [ "chat" ]
data c1 ping true
request c1 GET /index.uc
body c1 chunk
close c1 1000 bye
```

The shipped handler shows the same discipline with the language's own conveniences, at
`example/handler.uc:10-26`; it needs a host to run in, since every path in it goes through the host's objects, and
it is reproduced for its shape — a guard on the offered protocols, per-connection state hung on the
connection itself, a re-arming timer, and an explicit accept:

```ucode
//! skip: needs a running uwsd worker providing the `uwsd` object and connection resources
export function onConnect(connection, protocols)
{
	warn(`Connect! ${connection} ${protocols}\n`);

	if (!('shell' in protocols))
		return connection.close(1003, 'Unsupported protocol requested');

	connection.data({
		counter: 0,
		n_messages: 0,
		n_fragments: 0
	});

	timer(1000, () => timer_cb(connection));

	return connection.accept('shell');
};
```

The `export` keyword is what makes a binding visible to the aliased import, chapter 17 has it, and
`connection.data({...})` is the idiom by which a handler attaches its per-connection state to the connection
rather than to a table it would have to maintain itself.

## What can stop a worker

An absent callback is a handled case, so the ways a script worker fails to serve are few and all of them
belong to loading the script rather than to dispatching events. The first is that the configured path cannot
be resolved by the import, which the compiler reports against the generated bootstrap: a script named by a
path that does not exist fails before the worker ever reaches its loop.

```ucode
//! expect: syntax
//! name: bootstrap-import-unresolvable
import * as cb from './handler.uc';
```

The second is that the script is found but does not compile: the import compiles the module as part of
running the bootstrap, so a syntax error inside the script arrives as an error of the bootstrap and names the
script's own path in the process, which is the one case where the generated wrapper does not obscure the
fault. The host then reports `Failed to compile handler script:` (`script.c:2169-2172`) and the child exits
without entering the loop. The third is that the program runs and then leaves the OK status: a top-level
`exit()` prints `Handler script exited with code N` and the worker takes that as its own status
(`script.c:2201-2205`), and any other status or a fault of the bootstrap itself ends the child without a
message (`script.c:2208-2209`). Exceptions raised later, from inside a callback, are a different matter: those are
answered per event, which the events section below covers.

The practical reading is that a deployment which serves nothing has usually mistaken its path rather than
its exports, and that the diagnostic to look for is the compiler's, naming either the bootstrap or the
script.

## Routing

Configuration decides which connection reaches which script, and its shape is a listener block holding
matches around backends; from `example/chat.conf:15-23`, a whole routing declaration:

```text
listen :8080 {
	match-protocol http { use-backend chat-client; }
	match-protocol ws   { use-backend chat-server; }
}
```

The match axes the configuration understands are the protocol — `http` or `ws` (`config.c:851-864`) — the
hostname (`config.c:867-874`) and the request target, and a backend is a named bundle of actions drawn from
`serve-file`, `serve-directory`, `run-script`, `use-backend`, `proxy-tcp`, `proxy-udp` and `proxy-unix`
(`config.c:175-188`). A script backend is a `run-script` with a path, plus an `environment`, a
`ws-message-format` drawn from `raw`, `buffered` and `json`, and a `ws-message-limit` (`config.c:286-288`,
`example/chat.conf:7-13`). The message format is the setting that decides what `onData` receives, and the
three choices are worth being exact about: `raw` hands over the frame as it came, `buffered` re-assembles a
fragmented message into one string (`script.c:834-846`) and `json` decodes the payload into a value before
the callback sees it (`script.c:504-508`) — a script written against one of the three is not a script that
runs under another, and the format is a property of the deployment rather than of the script.

## The `uwsd` object and its resources

The API the host installs before running the bootstrap is one global, `uwsd`, with four members
(`script.c:2133-2145`), and two resource types declared alongside it (`script.c:2187-2188`):

| Name | Kind | Notes |
|---|---|---|
| `uwsd.connections()` | function | The live connections, which is how a handler reaches every client it has rather than only the one it was called for. |
| `uwsd.sha1digest(data)` | function | The digest the WebSocket handshake needs, exposed rather than required from a module. |
| `uwsd.uuid()` | function | An identifier, for connection or request labels. |
| `uwsd.spawn(...)` | function | Starts a child process and yields a handle for it. |
| `uwsd.connection` | resource | One client connection. |
| `uwsd.spawn` | resource | One child process, with `stdin`, `stdout` and `close`. |

The connection type carries both halves of the request and the handler's controls over the socket. Its
request fields, assembled into the object the handler sees (`script.c:1855-1912`, created at `:2073`), are
the local and peer address and port, the TLS flag and cipher, the peer certificate's issuer and subject, the
HTTP version, the method, the request target and the headers; its methods (`script.c:1297-1312`) are
`version`, `protocol`, `method`, `uri`, `header`, `info` for reading those, and `data`, `store`, `reply`,
`accept`, `expect`, `send` and `close` for acting. The method names say the shape of the model, which is a
great deal closer to a socket than to a request-response pair: `accept` and `close` are the endpoints of a
negotiated connection, `expect` declares what the handler wants handed to it next, `data` is the association
of state to the connection, and `reply` is the one member that speaks HTTP.

`reply` is worth its own paragraph because it is where the two worlds meet. It takes a header object and
builds a whole response from it, reading a `Status:` entry for the status line, defaulting the media type to
`application/octet-stream` when none is given, and patching a placeholder in the content length once the body
length is known (`script.c:1169-1295`). A handler that answers an HTTP request therefore composes a
description of a response rather than writing bytes, which is the opposite of uhttpd's convention of writing
to a standard output, and is what makes the same handler able to serve a WebSocket frame with `send`.
Resources are resources: chapter 45 is about how a host declares a type with a close callback and a method
set and about what it means for the lifetime of the thing, and everything this section says about
`uwsd.connection` and `uwsd.spawn` is an application of it — the close callbacks registered at
`script.c:2187-2188` being the reason a connection whose last reference is dropped is a connection that gets
closed rather than leaked.

The broadcast pattern the shipped chat server shows is the clearest illustration of what the resource
inventory buys, quoted from `example/chat-server.uc:19-24`:

```ucode
//! skip: needs a running uwsd worker; `uwsd.connections()` is supplied by the host
function broadcast(msg) {
	for (let client in uwsd.connections())
		unicast(client, msg);
}
```

with the single send composing its payload as an interpolated object, so that the JSON encoding is the
language's business and the framing the server's.

## Events, timers and children

Nothing in a uwsd handler blocks the loop, because the handler is the loop's callback: control returns to
the server between events, and a handler that wants something to happen later arranges for it rather than
waiting for it. Timers are the host's `timer()` — the shipped handler re-arms one of a second on each
expiry, which is the idiom for periodic work in this shape — and a child process is arranged for through
`uwsd.spawn()`, whose handle is a resource whose `stdin` and `stdout` members are the ordinary file handles of
chapter 25, so the output of a child arrives as another event rather than as a blocking read. The event-loop
discipline is the one chapter 36 lays out for `uloop`: keep callbacks short, do not wait inside one, hold on
to what you registered, and remember that a callback which retains its arguments retains them until the next
event replaces them — with the added obligation of a script that runs for days that a connection's state must
be released with the connection, which is what the close callbacks on the resources do for the host's own
side and what letting go of the connection value does for the script's.

## From a uhttpd handler to a uwsd handler

The two arrangements answer the same question in opposite directions, and the differences are all in what has
a lifetime.

| | uhttpd handler | uwsd handler |
|---|---|---|
| Entry point | `handle_request(env)`, looked up by name | Up to five callbacks, exported and collected positionally by a generated bootstrap |
| The request | The argument: a per-request object of path information, CGI-style variables and headers | Held by the connection: address, TLS and request members read through its methods |
| The response | Bytes written to the standard output, with a `Status:` header by convention | `connection.reply(headers)` for a response, `connection.send()` for a frame |
| Continuity | None; a request is a process | Total; one machine per worker, holding its scope, its modules and its open connections |
| State | Recomputed per request | Attached to the connection with `data()`, or held in the machine between events |
| Failure | A status 500 for that request | The worker, and the connections routed to it |

Written as advice: a uhttpd handler is a function that is told about a request and finishes it, and moving
the same logic to uwsd is mostly the work of deciding where its state lives, since the continuity that makes
uwsd able to hold a socket open is the same continuity that makes a counter, a cache or a table of connections
persist without anybody having chosen to keep them. Chapter 53's per-request section and chapter 50's
worked example of a reused machine read as the two halves of that sentence, and chapter 42's checklist is
what a uwsd handler wants for the same reason it wants a test.

## Reading on

* Chapter 17 — module import, `export`, and the aliased wildcard form the bootstrap relies on.
* Chapter 25 and chapter 30 — file handles, and starting a child and talking to it.
* Chapter 36 — the event-loop discipline these handlers live under.
* Chapter 45 — how a host declares a resource type, and what a close callback guarantees.
* Chapter 42 — the state a reused virtual machine keeps, which is where the callback table and every
  connection's state live between events.
* Chapter 53 — the other shape of embedded web server, with its per-request semantics.
