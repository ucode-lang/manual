# resolv and network addresses

The `resolv` module answers DNS questions directly, without help from libc's resolver
routines and without involving the event loop: `query()` sends its packets, waits, and returns
a finished answer structure. It exports exactly two functions, `query` and `error`.

```ucode
import * as resolv from "resolv";
```

`query()` is synchronous. A call blocks the script for as long as the resolver keeps retrying,
which makes it right for a script that resolves a name once before doing its work, and wrong
for a long-lived service that must stay responsive — a service either resolves in a `uloop`
task or accepts the delay.

## Looking up a name

```ucode
import * as resolv from "resolv";

let res = resolv.query("localhost");

printf("%J\n", res);
```
```text
{ "localhost": { "A": [ "127.0.0.1" ], "AAAA": [ "::1" ] } }
```

The result is an object keyed by the name that was queried, holding an object whose keys are
record type names and whose values are arrays of records. With no options, a domain name is
queried for `A` and `AAAA`, and an address is queried for `PTR`:

```ucode
import * as resolv from "resolv";

let res = resolv.query("127.0.0.1");
let ptr = res["1.0.0.127.in-addr.arpa"].PTR;

printf("reverse lookup returned records: %s\n", length(ptr) > 0);
```
```text
reverse lookup returned records: true
```

Keying by the name actually queried matters for reverse lookups: the entry appears under the
generated `in-addr.arpa` or `ip6.arpa` name, not under the address that was passed in. Asking
for `PTR` alongside a forward type makes that visible, since the address then also gets its own
entry with the response code for the nonsensical forward query:

```ucode
import * as resolv from "resolv";

let res = resolv.query(["localhost", "127.0.0.1"], { type: ["A", "PTR"] });

printf("%J\n", sort(keys(res)));
```
```text
[ "1.0.0.127.in-addr.arpa", "127.0.0.1", "localhost" ]
```

Three entries for two inputs: the address `127.0.0.1` is queried as itself for `A`, which no
zone answers, and again after `in-addr.arpa` conversion for `PTR`. Whatever a server makes of
the address itself is environment-dependent; the shape of the keys is not.

## Record types

`type` selects the record types to query, from `A`, `AAAA`, `CNAME`, `MX`, `NS`, `PTR`, `SOA`,
`SRV`, `TXT` and `ANY`. An unrecognised name rejects the whole call rather than being skipped.

```ucode
import * as resolv from "resolv";

let res = resolv.query("openwrt.org", { type: ["MX"] });
let mx = res["openwrt.org"].MX;

printf("records=%d, entry is [number, string]: %s\n", length(mx),
       type(mx[0]) == "array" && type(mx[0][0]) == "int" && type(mx[0][1]) == "string");
```
```text
records=1, entry is [number, string]: true
```

The record itself looks like `[[ 10, "util-01.infra.openwrt.org" ]]`; the example tests its
shape instead of its contents so that the result does not depend on how the zone is configured
today.

Records are returned in one of three shapes. Addresses, host names and text are plain strings;
`MX` records are `[ preference, exchange ]` and `SRV` records are
`[ priority, weight, port, target ]`; an `SOA` record is the seven-element array
`[ mname, rname, serial, refresh, retry, expire, minimum ]`. `NS`, `CNAME`, `PTR` and `SOA`
responses were shown above; a `SOA` answer looks like this:

```ucode
import * as resolv from "resolv";

let soa = resolv.query("openwrt.org", { type: ["SOA"] })["openwrt.org"].SOA[0];

printf("fields=%d, names are strings: %s, timers are numbers: %s\n", length(soa),
       type(soa[0]) == "string" && type(soa[1]) == "string",
       type(soa[3]) == "int" && type(soa[6]) == "int");
```
```text
fields=7, names are strings: true, timers are numbers: true
```

A live answer expands as
`[ "ns1.digitalocean.com", "hostmaster.openwrt.org", 0, 10800, 3600, 604800, 1800 ]` —
primary nameserver, contact mailbox, serial, refresh, retry, expire and minimum TTL. Names are
fully qualified strings; the five numbers are integers, and the contact is `hostmaster.openwrt.org`
rather than `hostmaster@openwrt.org`, following the usual wire encoding of an `SOA` mailbox.
Serial arithmetic is `SERIAL ± n mod 2^32`, which a script has to perform itself — and note
that a serial of `0` here is what the zone serves, not a parse failure; `dig` reports the same
value.

## Text records

TXT records are character-strings, and a single DNS TXT record may contain several of them.
By default the module joins them into one string per record, separated by a space — and it puts
that space in front of the first string as well, so the value carries a leading blank:

```ucode
import * as resolv from "resolv";

let txt = resolv.query("openwrt.org", { type: ["TXT"] })["openwrt.org"].TXT[0];

printf("leading blank: %s, same after trim: %s\n", substr(txt, 0, 1) == " ",
       substr(txt, 1) == trim(txt));
```
```text
leading blank: true, same after trim: true
```

For a single-string record the raw value is `" v=spf1 ip4:46.101.232.90 -all"`, with one space
in front of the text.

`txt_as_array` keeps the structure instead, giving one array of strings per record, with no
joined value and no leading blank:

```ucode
import * as resolv from "resolv";

let res = resolv.query("openwrt.org", { type: ["TXT"], txt_as_array: true });
let txt = res["openwrt.org"].TXT;

printf("at least one record: %s, first is an array: %s\n", length(txt) > 0,
       type(txt[0]) == "array");
```
```text
at least one record: true, first is an array: true
```

For a record shorter than 255 bytes the two forms differ only by that leading space, which is
easy to miss when a value is compared or fed to another program — `trim()` the default form if
the exact bytes matter.

## Nameservers, timeout and retries

Without a `nameserver` option, `query()` reads `/etc/resolv.conf` and falls back to
`127.0.0.1` if that file names nothing. The option takes an array of server addresses; a port
is appended with `#`, not a colon, and IPv6 addresses may carry an interface scope:

```ucode
import * as resolv from "resolv";

let res = resolv.query("example.org", {
	nameserver: ["8.8.8.8#53", "2001:4860:4860::8888"],
	timeout: 1000,
	retries: 1,
});

printf("one entry per queried name: %s\n", length(keys(res)) == 1);
```
```text
one entry per queried name: true
```

Whether that entry carries answers or a `TIMEOUT` status depends on whether the script can
reach those servers; the option syntax is the point here. IPv6 addresses are written bare —
`"2001:4860:4860::8888"` — and not in the bracketed form that URLs and socket addresses use;
`"[2001:4860:4860::8888]"` is rejected with *"Unable to resolve nameserver address"*. Because
`#` separates the port and `%` the interface scope, an address needs no brackets to be
unambiguous.

`timeout` is the total budget for the query in milliseconds, defaulting to 5000, and `retries`
(default 2) is the number of attempts spread across that budget — the interval between sends is
the timeout divided by the number of attempts. Both have to be usable as unsigned integers
within that arithmetic: `retries` must be at least 1 and `timeout` must not be negative, and
either is rejected with `Invalid argument` otherwise.

```ucode
import * as resolv from "resolv";

let res = resolv.query("example.org", { retries: 0 });

printf("res=%J\nerror=%J\n", res, resolv.error());
```
```text
res=null
error="Invalid argument: Retries must be a positive integer"
```

A server that never answers is reported, not thrown: every outstanding name gets a `TIMEOUT`
status.

```ucode
import * as resolv from "resolv";

let res = resolv.query("example.org", {
	nameserver: ["192.0.2.1"],
	timeout: 200,
	retries: 1,
});

printf("%J\nerror=%J\n", res, resolv.error());
```
```text
{ "example.org": { "rcode": "TIMEOUT" } }
error="Connection timed out: Server did not respond"
```

`edns_maxsize` caps the UDP payload size advertised with EDNS0 and defaults to 4096; setting it
to 0 leaves the option out of the query entirely, which is what a path with a small MTU needs.

## Response codes and missing answers

A name that does not exist is a normal result, keyed by the name with a `rcode` in place of
record data:

```ucode
import * as resolv from "resolv";

let res = resolv.query("no-such-host.invalid");

printf("%J\n", res);
```
```text
{ "no-such-host.invalid": { "rcode": "NXDOMAIN" } }
```

The status string is one of the DNS codes — `NOERROR`, `FORMERR`, `SERVFAIL`, `NXDOMAIN`,
`NOTIMP`, `REFUSED`, `YXDOMAIN`, `YXRRSET`, `NXRRSET`, `NOTAUTH`, `NOTZONE` — plus `TIMEOUT`
for a query that ran out of budget. `NOERROR` with no records for the requested type produces
an entry without type keys, so a test for `rcode` alone is not enough to tell success from
emptiness:

```ucode
import * as resolv from "resolv";

let res = resolv.query("example.org", { type: ["NS"] });
let entry = res["example.org"];

printf("rcode=%s, has ns records: %s\n", entry.rcode ? entry.rcode : "NOERROR",
       entry.NS ? length(entry.NS) > 0 : false);
```
```text
rcode=NOERROR, has ns records: true
```

The result carries record data only. There is no TTL, no class, and no distinction between
answers and additional-section records; a script that needs to cache according to TTL has to
pick its own interval.

## Errors

`query()` returns `null` when the call itself is invalid — a non-string name, an unrecognised
record type, a malformed nameserver, a bad option value — and `error()` then explains it. The
message is `strerror()` text for the underlying errno, followed by the module's own message:

```ucode
import * as resolv from "resolv";

printf("%J %J\n", resolv.query(42), resolv.error());
printf("%J %J\n", resolv.query("openwrt.org", { type: ["nope"] }), resolv.error());
printf("%J %J\n", resolv.query("openwrt.org", { nameserver: [{ address: "127.0.0.1" }] }),
       resolv.error());
```
```text
null "Invalid argument: Domain name value not a string"
null "Invalid argument: Unrecognized query type 'nope'"
null "Invalid argument: Nameserver value not a string"
```

The message is consumed by reading it: a second call returns `null`, so ask for it once and
keep it.

## A reusable lookup helper

Pulling the pieces together — query, distinguish names that answered from names that reported a
status, and flatten what is left:

```ucode
import * as resolv from "resolv";

function resolve(names, types) {
	let res = resolv.query(names, { type: types, timeout: 3000, retries: 2 });
	let out = {};
	let answers = 0;

	if (res == null) {
		die("resolv: " + resolv.error());
	}

	for (let name in res) {
		for (let type in res[name]) {
			if (type == "rcode") {
				continue;
			}

			out[name] = { type: type, records: res[name][type] };
			answers++;
		}
	}

	return { answers: answers };
}

let r = resolve(["localhost", "no-such-host.invalid"], ["A"]);

printf("answers=%d\n", r.answers);
```
```text
answers=1
```

`out` is indexed by the names the resolver used, which is where a reverse lookup keyed by an
address would appear under its `arpa` name. For a script that only needs to know whether a
host resolves, the count is enough — and printing the count rather than the address keeps the
result independent of the network it runs on.
