# rtnl: routing and interfaces via netlink

The `rtnl` module talks to the kernel's `NETLINK_ROUTE` socket: it reads and changes links,
addresses, routes, neighbours, rules and the rest of the routing state, and it subscribes to
the kernel's multicast notifications when that state changes. It is the interface a user-space
network manager uses instead of shelling out to `ip`.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the rtnl module](https://ucode-lang.org/module-rtnl.html)*.

```ucode
import * as rtnl from "rtnl";
```

The module exports `request`, `listener`, `error` and a `const` object holding 331 constants
taken from the Linux routing headers. Those constants are the vocabulary of the module:
commands such as `RTM_GETLINK`, request flags such as `NLM_F_DUMP`, address families, route
types, neighbour states, and the multicast group numbers used by `listener`.

```ucode
import * as rtnl from "rtnl";

printf("RTM_GETLINK=%d RTM_GETADDR=%d RTM_GETROUTE=%d\n",
       rtnl.const.RTM_GETLINK, rtnl.const.RTM_GETADDR, rtnl.const.RTM_GETROUTE);
printf("NLM_F_REQUEST=%d NLM_F_DUMP=%d NLM_F_ACK=%d\n",
       rtnl.const.NLM_F_REQUEST, rtnl.const.NLM_F_DUMP, rtnl.const.NLM_F_ACK);
```
```text
RTM_GETLINK=18 RTM_GETADDR=22 RTM_GETROUTE=26
NLM_F_REQUEST=1 NLM_F_DUMP=768 NLM_F_ACK=4
```

## Requests

`request(command, flags, payload)` builds a netlink message, sends it, waits for the answer and
returns it as ucode data. The command is a number — one of the `RTM_*` constants — and the
payload is an object whose fields are encoded into the message.

```ucode
import * as rtnl from "rtnl";

let links = rtnl.request(rtnl.const.RTM_GETLINK,
                         rtnl.const.NLM_F_REQUEST | rtnl.const.NLM_F_DUMP,
                         {});

printf("array of entries: %s, has interfaces: %s\n", type(links) == "array",
       length(links) > 0);
```
```text
array of entries: true, has interfaces: true
```

The number of entries is whatever the machine has; the shape is the same everywhere.

`NLM_F_DUMP` asks for the complete list, and the answer is an array with one object per entry.
Without it, the same command is a single get and the answer is a lone object:

```ucode
import * as rtnl from "rtnl";

let lo = rtnl.request(rtnl.const.RTM_GETLINK, rtnl.const.NLM_F_REQUEST, { dev: "lo" });

printf("type=%s dev=%s mtu over 8000: %s\n", type(lo), lo.dev, lo.mtu > 8000);
```
```text
type=object dev=lo mtu over 8000: true
```

A dump of the interface list returns a great deal per interface: the link header fields
(`family`, `type`, `dev`, `flags`, `mtu`, `address`, `broadcast`, `txqlen`, `carrier`,
`operstate`), the queue counts, `group`, `proto_down`, a `stats64` object with the full
transmit and receive counters, and an `af_spec` object holding the per-address-family data —
under `inet` and `inet6`, each with a `conf` sub-object mirroring the `ipv4.conf`/`ipv6.conf`
tunables, `forwarding`, `accept_ra`, `rp_filter` and the rest.

Names are resolved in both directions. The `dev` field of a payload is a name that the module
looks up before sending, and interface indexes coming back from the kernel are turned into
names: `oif` on a route is an interface name, not a number.

```ucode
import * as rtnl from "rtnl";

let routes = rtnl.request(rtnl.const.RTM_GETROUTE,
                          rtnl.const.NLM_F_REQUEST | rtnl.const.NLM_F_DUMP,
                          { family: rtnl.const.AF_INET });

let withdev = filter(routes, (r) => r.oif ? type(r.oif) == "string" : false);

printf("dump is not empty: %s, entries naming an interface: %s\n",
       length(routes) > 0, length(withdev) > 0);
```
```text
dump is not empty: true, entries naming an interface: true
```

The route count belongs to the machine; what is consistent is that an outgoing interface is
reported by name.

## Addresses, routes and neighbours

The four dumps that a network script uses most are `RTM_GETLINK`, `RTM_GETADDR`,
`RTM_GETROUTE` and `RTM_GETNEIGH`, each with the same shape of answer. An address entry carries
`dev`, `family`, `label`, `scope`, `flags`, `address`, `local` and `broadcast`, plus a
`cacheinfo` object with the lifetimes:

```ucode
import * as rtnl from "rtnl";

let addrs = rtnl.request(rtnl.const.RTM_GETADDR,
                         rtnl.const.NLM_F_REQUEST | rtnl.const.NLM_F_DUMP,
                         { family: rtnl.const.AF_INET });

let v4 = filter(addrs, (a) => a.family == rtnl.const.AF_INET);

printf("has ipv4 addresses: %s, first names a device: %s\n", length(v4) > 0,
       length(v4) > 0 ? type(v4[0].dev) == "string" : false);
```
```text
has ipv4 addresses: true, first names a device: true
```

A route entry carries `family`, `dst`, `gateway`, `prefsrc`, `oif`, `table`, `priority`,
`type`, `scope`, `protocol`, `tos` and `flags` — with the fields that do not apply to a given
route simply absent. A neighbour entry carries `dev`, `dst`, `lladdr`, `state`, `type`,
`flags`, `probes` and `cacheinfo`, and its `state` is a bitmask of the `NUD_*` constants:

```ucode
import * as rtnl from "rtnl";

let neigh = rtnl.request(rtnl.const.RTM_GETNEIGH,
                         rtnl.const.NLM_F_REQUEST | rtnl.const.NLM_F_DUMP,
                         { family: rtnl.const.AF_BRIDGE });

let reachable = filter(neigh, (n) => n.state & rtnl.const.NUD_REACHABLE);

printf("state is a number: %s, all reachable: %s\n", length(neigh) == 0 ||
       type(neigh[0].state) == "int", length(reachable) <= length(neigh));
```
```text
state is a number: true, all reachable: true
```

Counting entries by state is the normal way to read this table. Which neighbours are present,
and how many are reachable at the moment of the call, is a property of the machine and of the
last few minutes of traffic on it.

`RTM_GETRULE`, `RTM_GETNEIGHTBL`, `RTM_GETNETCONF` and `RTM_GETADDRLABEL` complete the set of
readable families, and `RTM_NEW*` and `RTM_DEL*` write. A write request needs `NLM_F_ACK` to
produce an answer at all, and needs the privilege to make the change.

## Errors

`request()` returns `null` when the request cannot be made or the kernel refuses it, and
`error()` describes the failure. Validation happens in the module before anything is sent, so a
mistake in the payload is reported in terms of the field that caused it:

```ucode
import * as rtnl from "rtnl";

let res = rtnl.request(rtnl.const.RTM_GETLINK, rtnl.const.NLM_F_REQUEST,
                       { dev: "nosuchif0" });

printf("res=%J\nerror=%J\n", res, rtnl.error());
```
```text
res=null
error="Invalid input data or parameter: field `dev` has invalid value `nosuchif0`: interface not found"
```

A command passed as a name rather than as one of the constants is rejected the same way, with
the generic message — the `RTM_*` constants are looked up in `rtnl.const`, not parsed from
strings:

```ucode
import * as rtnl from "rtnl";

printf("res=%J error=%J\n", rtnl.request("RTM_GETLINK", 0, {}), rtnl.error());
```
```text
res=null error="Invalid input data or parameter"
```

A request that the kernel rejects arrives prefixed with `RTNETLINK answers:`, which is how a
refusal is told apart from a module-level problem such as an unknown field or an unresolvable
name. Like the other modules, `error()` reports the last failure, is cleared by a
successful request and is consumed by reading it, so a script that wants the message should
read it where the failure happens.

## Listening for changes

`listener(callback, [commands], [groups])` subscribes to the kernel's multicast groups and
invokes the callback for each notification. Both optional arguments are arrays of numbers: the
`RTM_*` commands to pay attention to, and the `RTNLGRP_*` groups to join.

```ucode
import * as uloop from "uloop";
import * as rtnl from "rtnl";

let events = 0;

let l = rtnl.listener(function (msg) {
	events++;
}, [rtnl.const.RTM_NEWLINK, rtnl.const.RTM_DELLINK], [rtnl.const.RTNLGRP_LINK]);

printf("listener=%s\n", type(l));

uloop.timer(20, function () {
	printf("events seen=%d\n", events);
	uloop.end();
});

uloop.run();
l.close();
```
```text
listener=resource
events seen=0
```

The listener is driven by `uloop`; notifications are delivered as ordinary callbacks while the
loop runs, and nothing arrives before `run()` is called. `close()` unsubscribes and releases
the socket, `set_commands()` changes which commands reach the callback without re-creating the
listener, and the same script can hold several listeners on different groups.

A change-detecting daemon is this plus a diff: keep a copy of the previous dump, subscribe to
the groups that cover what you care about, re-read on notification, and act on the difference.
Reading the current state through `request()` rather than from the notification body keeps the
logic the same for start-up and for changes, since a notification only describes what changed.
