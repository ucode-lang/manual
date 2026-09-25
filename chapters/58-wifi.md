# Case study: Wi-Fi

Source files referenced in this chapter: upstream `openwrt/openwrt` — the `wifi-scripts` package at
`package/network/config/wifi-scripts/` (both its `files/` and its `files-ucode/` file sets) and the
`hostapd` package at `package/network/services/hostapd/`, including `patches/601-ucode_support.patch`,
`src/src/utils/ucode.h` and `files/hostapd.uc` — read from the `master` branch at revision
`e2aa1d759647`, with the older `wifi-scripts` layout taken from revision `352c0791754a` of the
`openwrt-24.10` branch; Appendix G gives an address for each of them.
The detection logic of the scripts needs no radio to be understood; the scripts themselves need a device with
one.

Wireless configuration is the second place in OpenWrt where a subsystem's logic moved into this language, and
it did so in a way different from the firewall's. The firewall is one program with a template front end;
wireless is a family of cooperating programs — a detector that learns what radios the board has, a generator
that turns that knowledge plus the user's configuration into a device configuration, and a daemon that drives
the access-point software and answers questions about it. The language appears in each of the three, and in
the third of them it appears as an embedded interpreter inside a long-lived C daemon. Reading the three
together shows what the language is used for when the job is hardware.

## The scripts package

The package that carries the reconfiguration logic is `wifi-scripts`, and its dependency line is the
clearest statement of what wireless scripting needs: the interpreter, and the netlink modules for wireless
and for routing, the bus, the configuration store and the file system, declared as packages rather than
assumed.

```makefile
  DEPENDS:=+netifd +ucode +ucode-mod-nl80211 +ucode-mod-rtnl +ucode-mod-ubus +ucode-mod-uci
```

The user-facing command is still a shell script, and it shells out to the interpreter for the two halves of
its work — detection, then generation piped into a batch of configuration changes:

```sh
wifi_config() {
	[ -e /tmp/.config_pending ] && return
	ucode /usr/share/hostap/wifi-detect.uc
	[ ! -f /etc/config/wireless ] && touch /etc/config/wireless
	ucode /lib/wifi/mac80211.uc | uci -q batch
	...
}
```

Read that as a deployment and it is the first shape of chapter 52 twice over, joined by a pipe: two runs of
the interpreter, the first writing a file and the second reading it and emitting commands that another
program consumes. The pending-file test at the top is the reentrancy guard a run-on-demand program needs and
a daemon does not. A three-line hot-plug hook calls the same entry when a device appears, which is how the
detection half gets triggered on a board whose radios show up late.

The package as it stands on the main branch carries two file sets, and the difference between them is a
history of the migration in one directory listing. The older set, which is the one the earlier research read
on the 24.10 branch, is the three modules under `usr/share/hostap/`, the generator at `lib/wifi/mac80211.uc`
and the shell helpers alongside them. The newer set, under a sibling directory of the package, is a
reorganisation into a module namespace with data files beside it:

```text
files-ucode/usr/share/ucode/
├── iwinfo.uc                    a reporting program in its own right
└── wifi/
    ├── common.uc                the shared helpers
    ├── iface.uc                 interface construction
    ├── ap.uc                    access-point specifics
    ├── supplicant.uc            the station back end
    ├── hostapd.uc               the hostapd back end
    ├── netifd.uc                the network-daemon interface
    └── validate.uc              schema-driven option checking

files-ucode/usr/share/schema/
├── wireless.wifi-device.json    one schema per configuration section type
├── wireless.wifi-iface.json
├── wireless.wifi-station.json
└── wireless.wifi-vlan.json

files-ucode/usr/share/
├── wifi_devices.json            the driver capability database
└── iso3166.json                 the country codes
```

Six things about that layout are worth more than a listing. The modules are in the share tree's ucode
directory, so they are reachable by bare import names from anywhere, which is the arrangement chapter 17
recommends for a set of modules that several entry points share. The driver-specific behaviour is a module
per daemon — `wifi/hostapd.uc` against `wifi/supplicant.uc` — so a daemon is a back end selected by name
rather than a case in a conditional. The knowledge is in JSON files rather than in conditionals: the driver
database and the country list are data installed next to the code, and the four schema files describe what
the configuration sections may contain. And `iwinfo.uc` is not part of the configuration path at all: it is a
reporting program, which is what makes it a good illustration of the same modules serving two purposes.

The schema files earn their place by being read as data rather than being duplicated as code. The validation
module loads the four schemas at its top level and derives its option table from them, so a check of the
wireless configuration's vocabulary is a lookup in a file that a human can diff:

```text
const schemas = {
	device: json(fs.readfile('/usr/share/schema/wireless.wifi-device.json')).properties,
	iface: json(fs.readfile('/usr/share/schema/wireless.wifi-iface.json')).properties,
	vlan: json(fs.readfile('/usr/share/schema/wireless.wifi-vlan.json')).properties,
	station: json(fs.readfile('/usr/share/schema/wireless.wifi-station.json')).properties,
};
```

and the same table answers a query from the outside world, since the module also offers the option names and
their encoded types on its standard output through the JSON conversion of `sprintf` — a capability published
by a script out of a data file, with no interface defined anywhere but in the schema.

## Detection, and the board database

The detector's job is to turn what the kernel says about the radios into a description that the generator can
read, and the file it maintains is the `wlan` section of the board's JSON description. Its opening is the
shape of a ucode program of this kind entire: imports of what it needs, two reads of the existing
description, and functions that walk the sys filesystem.

```text
#!/usr/bin/env ucode
'use strict';
import { readfile, writefile, realpath, glob, basename, unlink, open, rename } from "fs";
import { is_equal } from "/usr/share/hostap/common.uc";
let nl = require("nl80211");

let board_file = "/etc/board.json";
let prev_board_data = json(readfile(board_file));
let board_data = json(readfile(board_file));
```

The shebang line is there although every caller names the interpreter explicitly, which is the convention
chapter 52 recommends for a file that is both a program and an inclusion target. The import of `fs` picks
individual names out of the module rather than aliasing the whole of it, the import of the shared module is by
absolute path — the form chapter 17 describes for programs that are started from a working directory nobody
controls — and the native module comes through the older function. Then two reads of one file: the previous
copy and the working copy, because the detector has to know whether it changed anything in order to say so.

The rest of the file's first eighty lines is sysfs traversal and arithmetic, and it is worth reading for what
it does not use. Paths are resolved with `realpath` and enumerated with `glob` and reduced with `basename`, so
a radio's identity is built out of a device path and an index read out of a sys file rather than out of a
name guessed at. A list of physical devices is sorted with a comparator function, which is a closure rather
than a sort key. And a chunk of it is pure arithmetic in the open, the mapping of a frequency to a channel
number:

```ucode
function freq_to_channel(freq) {
	if (freq < 1000) {
		return 0;
	}

	if (freq == 2484) {
		return 14;
	}

	if (freq < 2484) {
		return (freq - 2407) / 5;
	}

	if (freq < 5950) {
		return (freq - 5000) / 5;
	}

	return 0;
}

for (let freq in [ 2412, 2437, 2484, 5180 ]) {
	printf("%-6d channel %d\n", freq, freq_to_channel(freq));
}
```
```text
2412   channel 1
2437   channel 6
2484   channel 14
5180   channel 36
```

The real function carries a few more bands than this excerpt, including the divisions for the ultra-wide
channels and the sixty-gigahertz band's odd stride, and the point of showing the arithmetic is that the
detector has no helper for it: a regulatory table would be a fine thing to have, and what the program has is
a ladder of conditions over integers, which is a perfectly ordinary way for this language to be written. A
function of that shape is also trivially testable, which is the other half of why the arithmetic is kept in
functions rather than inlined at its uses.

The query that gathers the hardware data is one call of the wireless netlink module, asking for a dump of the
physical devices and asking the module to break the answer up per device — and that is the one call in the
program that means nothing without a radio to describe. The module's data surface is where a call of that
shape goes looking for its argument values:

```ucode
import * as nl from "nl80211";

let c = nl.const;

print("members: ", keys(nl), "\n");
print("constants: ", length(c), "\n");
print("get-wiphy command: ", c["NL80211_CMD_GET_WIPHY"], "\n");

let dump = sort(filter(keys(c), k => match(k, /DUMP/)));

print("dump flags: ", join(", ", map(dump, k => `${k}=${c[k]}`)), "\n");
```
```text
members: [ "listener", "waitfor", "request", "error", "const" ]
constants: 188
get-wiphy command: 1
dump flags: NLM_F_DUMP=768, NLM_F_DUMP_FILTERED=32, NLM_F_DUMP_INTR=16
```

Five members and a table of a hundred and eighty-eight constants: the module is small and its vocabulary is
big, which is the usual shape of a netlink binding and the reason chapter 35 spends as much space on the
answer structures as on the calls. A script that reads that table by name, as the detector does, is
insulated from the numbers; a script that hard-codes `768` is not, and the constant table's presence is what
makes the first of those two spellings cost nothing.

## The daemon half

The third piece of the wireless stack is the access-point daemon, and its relationship to the language took
some untangling, because the answer is different on the two sides of the boundary between upstream and
packaging.

Upstream hostap — the daemon maintained at `w1.fi`, covering both the access-point daemon and the supplicant
— carries no ucode at all. That is a checked negative: a search of the whole tree over each of its branches
turns up no directory of ucode glue, no build knob for it and no binding of it, and the one place the word
appears is in commit messages about network-card firmware. Anyone reading an account of a ucode-enabled
access-point daemon and going to the upstream sources to read the interface will find nothing, and should
not conclude that the account was wrong.

The packaging side is where the integration lives. OpenWrt's hostapd package carries a patch whose subject
line says what it does, "Add ucode support, use ucode for the main ubus object", together with the sources it
applies to, a header apiece for the daemon, the access-point code and the supplicant, and two installed
scripts. The patch's own description of its purpose is that it improves dynamic reconfiguration, in that it
can cope with a change to one wireless interface and with interfaces appearing and going away — which is the
same motivation that put a scripting language into the router's main daemon, and which is why the daemon
adopted this particular one.

The interface between the daemon and the script is readable from the header the package carries: functions to
create a machine, to run a named script, to prepare and perform a call into it, to release it, and to keep
lists of script values in the machine's registry, along with a constant giving the directory the scripts are
found in and a handful of native functions registered for the scripts' use — printing into the daemon's own
log, hashing, asking the frequency tables, reading the debug level. The installed script shows the other side
of the same interface: it opens with a mixture of the older and the newer import forms, attaches an exception
handler to the bus module so that a failed call answers with a diagnostic rather than with silence, and
publishes the daemon's bus objects itself:

```text
let libubus = require("ubus");
import * as uloop from "uloop";
import { open, readfile, access } from "fs";
import { wdev_remove, is_equal, vlist_new, phy_is_fullmac, phy_open,
         wdev_set_radio_mask, wdev_set_up } from "common";

let ubus = libubus.connect(null, 60);

function ex_handler(e)
{
	e = split(`${e}\n${e.stacktrace[0].context}`, '\n');
	for (let line in e)
		hostapd.printf(line);
	return libubus.STATUS_UNKNOWN_ERROR;
}
libubus.guard(ex_handler);
```

The import from `"common"` is the module the wireless scripts package installs, reached by bare name — one
directory shared between the scripts and the daemon's script, which is a fact about the packaging rather than
about the language and an easy one to miss while reading either tree alone. The handler is worth two remarks
for a book reader: the value a `catch` binds is an object with the three members `type`, `message` and
`stacktrace`, which is what the handler's use of it assumes and what this interpreter confirms, and
`libubus.guard()` is the mechanism by which a script that answers bus calls decides what a fault costs — here,
the unknown-error status and a line in the daemon's log for each line of the diagnostic.

Further into the same file, the daemon's whole bus surface is script:

```text
hostapd.data.obj = ubus.publish("hostapd", main_obj);
hostapd.data.auth_obj = ubus.publish("hostapd-auth", auth_obj);
```

which is the arrangement of chapter 55 wearing different clothes: a script declaring objects and methods, the
host doing the bus work, and the object's methods being closures over the script's state. What differs is the
lifetime and the reason for it. The procedure daemon's scripts are loaded from a directory so that
installing a service installs a file; this script is started by the daemon that embeds it, because it is part
of that daemon rather than a service that lives beside it, and because the objects it publishes are the
daemon's own control interface rather than an independent service's. Both use the same two mechanisms — the
bus module and the event loop — which is the practical benefit of the language having been designed with the
embedding as one of its modes rather than as an afterthought.

## What the case teaches

Four things, in the order a reader is likely to need them.

**A description file is worth more than a protocol.** The detector and the generator do not speak to each
other; they read and write one JSON document, and a third program, the reporting tool, reads it as well. No
version negotiation, no socket, and no ordering constraint beyond the file's having been written before it is
read, which for programs that run at different moments of a device's life is a better interface than any
call.

**Data files beat conditionals as the place where hardware knowledge lives.** Four JSON schemas, one driver
capability database and a country list carry most of what the newer wireless stack knows about the world,
and the code that reads them is short. The validation module's option table and the published option list are
derived from the schemas rather than maintained beside them, which is the only arrangement in which they stay
true.

**A netlink binding's constants are part of its usability.** The wireless module's five functions are not
much use without its table of a hundred and eighty-eight names, and a script that reads names out of that
table can be read by somebody who does not have the kernel headers in mind. This is the same argument chapter
35 makes, arriving at the place where it matters most.

**The embedding story has to be read at the packaging layer.** Upstream has no ucode; the distribution's patch
adds a machine to the daemon and moves the daemon's bus objects into a script, with a directory shared with
the reconfiguration scripts; the sources that would confirm the split are in the package rather than in the
upstream tree, so a reader who reads only the upstream tree learns the wrong thing. When part V cites an
embedded interpreter, the file and line it names is the authority, and where it names none, that is the
finding rather than an omission.

## Reading on

* Chapter 14 — exception objects and their `stacktrace` member, which the daemon's handler relies on.
* Chapter 15 — JSON, the notations, and the `%J` conversion that publishes a value as data.
* Chapter 17 — the two import systems, the bare-name and absolute-path import forms, and installing modules
  in the share directory.
* Chapter 25 — the file-system module whose sysfs traversals fill the detector.
* Chapter 34 and chapter 35 — the routing and wireless netlink modules the package depends on.
* Chapter 36 — the event loop the daemon's script runs in.
* Chapter 37 — publishing bus objects from a script.
* Chapter 38 — the configuration store the generator writes into.
* Chapter 52 — deployment models, of which the detector and the generator are the standalone instance and the
  daemon is the embedded one.
* Chapter 55 — the procedure daemon's ucode directory, the other way of putting a script behind a bus object.
