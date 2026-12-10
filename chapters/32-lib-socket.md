# socket

The `socket` module is a thin, direct layer over the operating system's socket interface.
It is deliberately not an abstraction: there are no streams, no buffering, no
`read line` helpers and no protocol implementations. What it exposes is the C API's
vocabulary — `create`, `bind`, `listen`, `accept`, `send`, `recv`, `getopt`, `setopt`,
`poll` — with addresses converted into ucode objects and errors converted into `null`
values with a message behind them.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the socket module](https://ucode-lang.org/module-socket.html)*.

```ucode
import * as socket from "socket";
```

The module exports eleven functions and two hundred and thirty-three constants. The
constants are the C names, spelled as in the system headers: address families
(`AF_INET`, `AF_UNIX`, `AF_PACKET`, `AF_CAN`), socket types (`SOCK_STREAM`, `SOCK_DGRAM`,
`SOCK_RAW`, plus the `SOCK_NONBLOCK` and `SOCK_CLOEXEC` modifier bits), message flags
(`MSG_*`), socket levels and options (`SOL_SOCKET`, `SO_*`, `IP_*`, `IPV6_*`, `TCP_*`,
`PACKET_*`, `CAN_*`), shutdown modes (`SHUT_RD`, `SHUT_WR`, `SHUT_RDWR`), resolver flags
(`AI_*`, `NI_*`) and poll events (`POLLIN`, `POLLOUT`, `POLLERR`, `POLLHUP`, `POLLNVAL`,
`POLLRDHUP`). Which of them exist depends on the platform headers the module was built
against; `AF_PACKET` and `AF_CAN`, for instance, are Linux-only.

## Addresses

Everything that names a destination or a bound endpoint accepts the same handful of forms,
and `sockaddr()` is the function that shows what any of them means.

```ucode
import * as socket from "socket";

printf("%J\n", socket.sockaddr("192.168.0.1:8080"));
printf("%J\n", socket.sockaddr([192, 168, 0, 1]));
printf("%J\n", socket.sockaddr("[fe80::1%lo]:8080"));
printf("%J\n", socket.sockaddr("/var/run/daemon.sock"));
```
```text
{ "family": 2, "address": "192.168.0.1", "port": 8080 }
{ "family": 2, "address": "192.168.0.1", "port": 0 }
{ "family": 10, "address": "fe80::1", "port": 8080, "flowinfo": 0, "interface": "lo" }
{ "family": 1, "path": "/var/run/daemon.sock" }
```

The four accepted input forms are:

- **A string** — `"host:port"` for IPv4, `"[addr]:port"` for IPv6 (with an optional
  `%interface` suffix for link-local addresses), or a filesystem path for a Unix socket.
- **An array of address bytes** — four numbers for IPv4, sixteen for IPv6, most significant
  byte first. This form carries no port, so one comes out as `0`; any other length is
  rejected the way a malformed string is.
- **An address object** — `{ address: "192.168.0.1", port: 8080 }`, optionally with
  `family`, `flowinfo` and `interface`. A Unix address is `{ path: "..." }`.
- **An object with `address` omitted but `path` present**, which is a Unix address.

`sockaddr()` is a converter rather than a validator with side effects; it is useful for
normalising user input before handing it to another call.

```ucode
import * as socket from "socket";

let bad = socket.sockaddr("not an address");

printf("bad=%J error=%J\n", bad, socket.error());
```
```text
bad=null error="Unable to parse IP address: Invalid argument"
```

Addresses come back out of the module as objects of the same shape, which is what
`sockname()`, `peername()`, `addrinfo()` and the receive-address out-parameter all produce.
The `family` field is the numeric constant (`2` for `AF_INET`, `10` for `AF_INET6`, `1` for
`AF_UNIX`), never a string.

## Creating sockets

`create(domain, type[, protocol])` makes an unconnected socket. The type argument can carry
the modifier bits, which the module applies with `fcntl()` after the `socket()` call.

```ucode
import * as socket from "socket";

let raw = socket.create(socket.AF_INET, socket.SOCK_STREAM);
let nonblocking = socket.create(socket.AF_INET, socket.SOCK_DGRAM |
                                            socket.SOCK_NONBLOCK | socket.SOCK_CLOEXEC);

printf("raw=%s nb=%s valid descriptor=%s\n", type(raw), type(nonblocking),
       nonblocking.fileno() > 2);
```
```text
raw=resource nb=resource valid descriptor=true
```

A socket value is a resource that owns a file descriptor. It is closed when the resource is
garbage-collected, but a script that should release a descriptor at a known point calls
`close()`.

The third argument is the protocol number. For `AF_INET` and `AF_INET6` it is handed to
`socket()` as given, and `0` means the default protocol for the type. For `AF_PACKET` on
Linux the number is a host-order value that the module byte-swaps before passing it, so
`0x0800` means `ETH_P_IP` — write it the way the C header spells it, not the way it looks
on the wire. The same convention holds for the `protocol` field of an `AF_PACKET` address
object passed to `bind()`.

`AF_PACKET` sockets are Linux-only and a raw one needs root, so creating one usually
succeeds only for a privileged script on the target device.

`open(fd)` goes the other way, wrapping a descriptor that came from somewhere else — an
inherited descriptor, one received through `SCM_RIGHTS`, one opened by an `ffi` call — into
a socket object with all the methods attached.

```ucode
import * as socket from "socket";

let pair = socket.pair();
let wrapped = socket.open(pair[0].fileno());

printf("wrapped=%s same fd=%s\n", type(wrapped),
       wrapped.fileno() == pair[0].fileno());
```
```text
wrapped=resource same fd=true
```

Wrapping does not duplicate the descriptor, so the wrapper and the original both refer to
the same open file; closing either one affects both.

`pair([type])` creates two connected Unix-domain sockets, which is the shortest way to get a
bidirectional channel inside one process, or between a process and a child it is about to
`fork()`-and-exec.

## Connecting and listening

The module-level `connect()` and `listen()` functions are the short path: they create, and
if necessary bind, and then connect or listen, all in one call. Host and service are
separate arguments, or a single address object.

```ucode
import * as socket from "socket";

let server = socket.listen("127.0.0.1", 0, null, 128, true);
let port = server.sockname().port;

printf("kernel assigned an ephemeral port: %s\n", port > 1024);

let client = socket.connect("127.0.0.1", port);
let conn = server.accept();

client.send("status");
printf("server received %J\n", conn.recv(6));

server.close();
client.close();
conn.close();
```
```text
kernel assigned an ephemeral port: true
server received "status"
```

The port above was chosen by the kernel, since `0` was requested; a script that listens on
an ephemeral port and tells someone else about it reads the port back with `sockname()`.

The arguments of `listen(host, service, hints, backlog, reuseaddr)` are all optional except
the host. `hints` is a table of resolver hints in the style of `addrinfo()`, `backlog`
defaults to `128`, and `reuseaddr` sets `SO_REUSEADDR` before binding, which is what makes a
restarted daemon able to rebind its port immediately.

The socket methods are the same operations in the explicit order:

```ucode
import * as socket from "socket";

let srv = socket.create(socket.AF_INET, socket.SOCK_STREAM);

srv.setopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, true);
srv.bind("127.0.0.1:0");
srv.listen(16);

let cli = socket.create(socket.AF_INET, socket.SOCK_STREAM);
cli.connect(srv.sockname());

let incoming = srv.accept();
cli.send("abc");

printf("got %J from the same port the client bound: %s\n", incoming.recv(3),
       incoming.peername().port == cli.sockname().port);

srv.close();
cli.close();
incoming.close();
```
```text
got "abc" from the same port the client bound: true
```

`bind()`, `connect()` and `send()` all take any of the address forms, so
`connect(srv.sockname())` works directly on the object `sockname()` returned.

## Sending and receiving

```
sk.send(data[, flags[, address]])   -> number of bytes written, or null
sk.recv([length=4096][, flags[, peer]])  -> string, "" or null
```

`send()` returns the number of bytes handed to the kernel, which for a datagram socket is
the whole message or nothing, and for a stream socket may be a partial write. The `address`
argument is only meaningful on connectionless sockets, and because it comes after `flags`,
sending a datagram to an explicit destination must pass the flags argument even when there
are none:

```ucode
import * as socket from "socket";

let sender = socket.create(socket.AF_INET, socket.SOCK_DGRAM);
let receiver = socket.create(socket.AF_INET, socket.SOCK_DGRAM);

receiver.bind({ address: "127.0.0.1", port: 0 });
sender.bind({ address: "127.0.0.1", port: 0 });

let to = { address: "127.0.0.1", port: receiver.sockname().port };
let peer = {};

printf("sent %d bytes\n", sender.send("query", 0, to));
printf("received %J, and the recorded sender is the socket that sent it: %s\n",
       receiver.recv(64, 0, peer), peer.port == sender.sockname().port);

sender.close();
receiver.close();
```
```text
sent 5 bytes
received "query", and the recorded sender is the socket that sent it: true
```

`peer` is an out-parameter: an empty object is passed in and filled in with the sender's
address while the data is returned as the call's value. This replaces `recvfrom()`; there is
no separate method by that name.

`recv()` defaults to a 4096-byte buffer, which is large enough for a path-MTU IPv6 datagram.
Its return convention is the one used throughout ucode's I/O layer:

| Return | Meaning |
| --- | --- |
| non-empty string | data received |
| `""` | end of stream — the peer closed its write side |
| `null` | an error; ask `error()` |

```ucode
import * as socket from "socket";

let pair = socket.pair();
let a = pair[0], b = pair[1];

a.send("hello");
printf("read %J\n", b.recv());

a.shutdown(socket.SHUT_WR);
printf("after shutdown: %J error=%J\n", b.recv(), b.error());

a.close();
b.close();
```
```text
read "hello"
after shutdown: "" error=null
```

A stream read that returns `""` will keep returning `""`; it is the loop-termination signal,
not a transient condition. `null` is the failure case, and `error()` distinguishes it:

```ucode
import * as socket from "socket";

let s = socket.create(socket.AF_INET, socket.SOCK_DGRAM);

printf("recv with nothing queued=%J\n", s.recv(16, socket.MSG_DONTWAIT));
printf("error=%J\n", s.error());
printf("strerror(2)=%J\n", socket.strerror(2));
```
```text
recv with nothing queued=null
error="recv(): Resource temporarily unavailable"
strerror(2)="No such file or directory"
```

Receiving from a socket with nothing queued and `MSG_DONTWAIT` set gives `EAGAIN`, reported
as `null`. The text from `error()` names the operation that failed — `"recv(): Resource
temporarily unavailable"` — since the module prefixes the name of the failing call to the C
library's message. `error()` returns a **string**, not a number, and takes no argument — it reports the condition left by the last
failed operation on that socket, or on the module as a whole when called as
`socket.error()`. `strerror(n)` is the separate, general-purpose lookup: it converts a
numeric `errno` value, which the module does not itself hand out, into the same kind of
message.

`sendmsg()` and `recvmsg()` are the structured forms. They take and return message objects
that carry a scatter/gather list of buffers and, for Unix-domain sockets, ancillary data —
file descriptors via `SCM_RIGHTS` and peer credentials via `SCM_CREDENTIALS`. Credentials can
also be read directly with `peercred()`:

```ucode
import * as socket from "socket";

let pair = socket.pair();

let cred = pair[0].peercred();

printf("fields: %s %s %s\n", type(cred.uid), type(cred.gid), type(cred.pid));
printf("uid is this process's: %s\n", cred.uid >= 0);

pair[0].close();
pair[1].close();
```
```text
fields: int int int
uid is this process's: true
```

`peercred()` returns `{ uid, gid, pid }` for a socket connected to a peer on the same
machine. It is the Unix-domain equivalent of asking the kernel who is on the other end, and
it is the reason a local control socket can authenticate its client without a password.

## Options

`setopt(level, option, value)` and `getopt(level, option)` map onto `setsockopt()` and
`getsockopt()`. Each option has its own value type, taken from the module's option table
rather than inferred from the bytes it stores.

```ucode
import * as socket from "socket";

let s = socket.create(socket.AF_INET, socket.SOCK_STREAM);

printf("type=%d recvbuf>0=%s reuseaddr=%s\n", s.getopt(socket.SOL_SOCKET, socket.SO_TYPE),
       s.getopt(socket.SOL_SOCKET, socket.SO_RCVBUF) > 0,
       s.getopt(socket.SOL_SOCKET, socket.SO_REUSEADDR));
printf("set=%s now=%s\n", s.setopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, true),
       s.getopt(socket.SOL_SOCKET, socket.SO_REUSEADDR));

s.close();
```
```text
type=1 recvbuf>0=true reuseaddr=false
set=true now=true
```

Boolean options come back as `false` and `true`, integer options as numbers, and string
options such as `SO_BINDTODEVICE` or `TCP_CONGESTION` as strings. A failed `getopt()`
returns `null` — asking a `SOCK_DGRAM` socket for a `TCP_*` option, for example, fails with
`error()` reporting "Protocol not available" (`ENOPROTOOPT`).

## Polling

`poll()` takes the timeout **first**, then any number of sockets, and returns one entry per
socket in the order given, each an array of the socket and its ready event mask.

```ucode
import * as socket from "socket";

let a = socket.create(socket.AF_INET, socket.SOCK_DGRAM);
let b = socket.create(socket.AF_INET, socket.SOCK_DGRAM);

b.bind({ address: "127.0.0.1", port: 0 });

printf("idle entries: %d\n", length(socket.poll(0, [b, socket.POLLIN])));

let events = socket.poll(0, [b, socket.POLLIN]);

printf("mask before: %d\n", events[0][1]);

a.send("x", 0, { address: "127.0.0.1", port: b.sockname().port });

events = socket.poll(0, [b, socket.POLLIN], [a, socket.POLLIN]);
printf("b readable=%s a readable=%s\n", events[0][1] & socket.POLLIN ? "yes" : "no",
       events[1][1] & socket.POLLIN ? "yes" : "no");

a.close();
b.close();
```
```text
idle entries: 1
mask before: 0
b readable=yes a readable=no
```

A timeout of `-1` blocks until at least one descriptor is ready, `0` returns immediately,
and any positive value is milliseconds. A bare socket instead of a `[socket, events]` pair is
accepted, in which case `POLLIN` is assumed. The returned mask is tested with `&`, since a
socket can report `POLLIN | POLLHUP` together.

`poll()` covers the single-socket wait cases. A daemon with timers, signals and descriptors
to watch is better served by the `uloop` module, whose `handle` watcher registers a socket
descriptor with an event loop and avoids a poll per iteration.

## Names

`addrinfo(node[, service[, hints]])` resolves a host and service into the list of addresses
that `connect()` could use, and `nameinfo(address[, flags])` goes the other way.

```ucode
import * as socket from "socket";

let list = socket.addrinfo("localhost", "domain");

printf("results: %s, port 53: %s, family known: %s\n", length(list) > 0,
       list[0].addr.port == 53,
       list[0].family == socket.AF_INET || list[0].family == socket.AF_INET6);
printf("reverse: %J\n", socket.nameinfo({ address: "127.0.0.1", port: 53 }));
```
```text
results: true, port 53: true, family known: true
reverse: { "hostname": "localhost", "service": "domain" }
```

Each result is an object with `flags`, `family`, `socktype`, `protocol`, `addr` (a socket
address object) and `canonname`. `nameinfo()` returns a two-field object, `hostname` and
`service`, where the service is rendered as a name when one is known — `domain` for port 53.
Numeric output is available with the `NI_NUMERICHOST` and `NI_NUMERICSERV` flags, which have
the usual meanings.

The resolver used is the system resolver, so `/etc/hosts`, `nsswitch.conf` and — on musl —
the behaviour of `resolv.conf` options are all in play. Resolution failures return `null`
with the C library's message:

```ucode
import * as socket from "socket";

printf("result=%J\n", socket.addrinfo("no-such-host.invalid"));
printf("error=%J\n", socket.error());
```
```text
result=null
error="getaddrinfo(): Name or service not known"
```

A daemon that must not block on DNS should call `addrinfo()` before entering its event loop,
or run it in a child process; there is no asynchronous form in the module.

## A small exchange

The pieces fit together into the shape almost every socket program has: bind, accept, loop
over poll, read until the peer stops, answer, close.

```ucode
import * as socket from "socket";

function serve(srv, limit) {
	let conn = srv.accept();
	let buf = "";

	while (length(buf) < limit) {
		let chunk = conn.recv(64);

		if (!chunk) {
			break;
		}

		buf += chunk;
	}

	conn.send("echo:" + buf);
	conn.close();
}

let srv = socket.listen("127.0.0.1", 0, null, 4, true);
let cli = socket.connect("127.0.0.1", srv.sockname().port);

cli.send("hello");
serve(srv, 5);

printf("reply=%J\n", cli.recv(64));

srv.close();
cli.close();
```
```text
reply="echo:hello"
```

The example is deliberately synchronous — the server and the client are the same script, so
it can run to completion without a real event loop. Replacing `poll()` with `uloop.handle()`
and giving each connection its own callback is the step that turns it into a daemon; the
buffering, the `""`-means-done test and the `peername()` bookkeeping carry over unchanged.
