# uci

`libuci` is OpenWrt's configuration library: the `/etc/config` files that describe the network,
the firewall and everything else, plus the staged-change model that lets a program modify them
without rewriting them until it decides the result is good. The `uci` module binds it.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the uci module](https://ucode-lang.org/module-uci.html)*.

```ucode
import * as uci from "uci";
```

The module exports exactly two names: `cursor` and `error`.

```ucode
import * as uci from "uci";

printf("exports: %s\n", join(",", sort(keys(uci))));
```
```text
exports: cursor,error
```

All the work happens on a cursor, which is a context plus the state of the packages it has read.
`uci.cursor([confdir], [savedir], [conf2dir], [flags])` creates one; every path is optional and
defaults to the compiled-in `/etc/config` and `/tmp/state` areas, and the directories need not
exist yet. Pointing a cursor somewhere else is what makes it possible to experiment with real
UCI files, and the examples in this chapter do exactly that — they write a configuration into a
temporary directory and operate on it, so nothing depends on the machine running them.

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", `config demo 'main'
	option name 'router'
	list ports 'lan'
	list ports 'wan'
	option mtu '1500'

config demo 'spare'
	option name 'spare'
`);

let s = uci.cursor(DIR, SAVE);

printf("packages: %s\n", join(",", s.configs()));
printf("main is of type: %s\n", s.get("demo", "main"));
printf("name=%s mtu=%s ports=%J\n", s.get("demo", "main", "name"),
       s.get("demo", "main", "mtu"), s.get("demo", "main", "ports"));
printf("missing option=%J error=%J\n", s.get("demo", "main", "nope"), s.error());
```
```text
packages: demo
main is of type: demo
name=router mtu=1500 ports=[ "lan", "wan" ]
missing option=null error="Entry not found"
```

## Reading

`get()` is one function with three shapes, and the arity decides what comes back: with a package
and a section it returns the section's **type**, with a package, a section and an option it
returns the option's value, and a package alone is rejected.

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n");

let s = uci.cursor(DIR, SAVE);

printf("pkg only=%J error=%J\n", s.get("demo"), s.error());
printf("section=%J\n", s.get("demo", "main"));
printf("option=%J\n", s.get("demo", "main", "name"));
```
```text
pkg only=null error="Invalid argument"
section="demo"
option="router"
```

Values are always strings, or arrays of strings for `list` options. UCI stores no types — a
number in a configuration file is a sequence of digits in a file, and `s.get(..., "mtu")`
returns `"1500"`, not `1500`. Anything numeric has to be converted explicitly, and a value that
is not a number at all converts to `null`:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption mtu '1500'\n\toption weird 'not a number'\n");

let s = uci.cursor(DIR, SAVE);

printf("mtu type=%s\n", type(s.get("demo", "main", "mtu")));
printf("as number=%d weird as number=%s\n", s.get("demo", "main", "mtu") * 1,
       s.get("demo", "main", "weird") * 1);
```
```text
mtu type=string
as number=1500 weird as number=NaN
```

`get_all(package)` returns the whole package as a table keyed by section name. Each section
carries its own metadata under dotted keys, which is how a script tells an anonymous section
from a named one and learns the order the file used:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n");

let s = uci.cursor(DIR, SAVE);
let all = s.get_all("demo");

printf("sections: %s\n", join(",", keys(all)));
printf("section metadata: %s\n", join(",", sort(keys(all.main))));
printf(".type=%J .index=%J .anonymous=%J\n", all.main[".type"], all.main[".index"],
       all.main[".anonymous"]);
```
```text
sections: main
section metadata: .anonymous,.index,.name,.type,name
.type="demo" .index=0 .anonymous=false
```

`foreach(package, type, callback)` walks the sections of a package, calling the callback with a
section object of the same shape. The second argument filters by section type, and `null` in that
position means no filter at all: the walk then covers every section in the package, whatever its
type.

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n\nconfig other 'spare'\n\toption name 'spare'\n");

let s = uci.cursor(DIR, SAVE);

let all = [];

s.foreach("demo", null, (section) => {
	all[length(all)] = section[".type"];
});

printf("unfiltered: %s\n", join(",", sort(all)));

let names = [];

s.foreach("demo", "demo", (section) => {
	names[length(names)] = section[".name"];
});

printf("filtered to demo: %s\n", join(",", sort(names)));
```
```text
unfiltered: demo,other
filtered to demo: main
```

The arguments are positional, so dropping the filter is not the same as writing `null` in its
place. Given two arguments, the callback is read as the type filter and no callback is left, so
the walk is abandoned at the argument check:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n\nconfig other 'spare'\n\toption name 'spare'\n");

let s = uci.cursor(DIR, SAVE);

let seen = 0;
let rv = s.foreach("demo", (section) => {
	seen++;
});

printf("callback ran: %d\n", seen);
printf("return=%J error=%J\n", rv, s.error());

let n = 0;

s.foreach("demo", "nosuchtype", (section) => {
	n++;
});

printf("a filter matching nothing: ran=%d error=%J\n", n, s.error());
```
```text
callback ran: 0
return=null error="Invalid argument"
a filter matching nothing: ran=0 error=null
```

The two cases differ in kind. A type that matches nothing is an ordinary empty walk: it returns
`false`, and `error()` has nothing to report. A misplaced argument is rejected before the walk
begins — and since `error()` is the only channel it uses, a short call looks like a package with
nothing in it.

`get_first(package, type, option)` is the same lookup in single-section form, except that here the
type is not optional: `null` in that position is refused rather than read as "any type".

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n\nconfig other 'spare'\n\toption name 'spare'\n");

let s = uci.cursor(DIR, SAVE);

printf("unfiltered get_first: %J %J\n", s.get_first("demo", null, "name"), s.error());
printf("filtered get_first: %J\n", s.get_first("demo", "other", "name"));
```
```text
unfiltered get_first: null "Invalid argument"
filtered get_first: "spare"
```

## Changing

Nothing a cursor does takes effect on disk immediately. `set()`, `delete()`, `add()`,
`rename()`, `list_append()` and `list_remove()` modify the in-memory copy of the package, and
`changes()` reports what has diverged:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n");

let s = uci.cursor(DIR, SAVE);

s.set("demo", "main", "name", "gateway");

printf("in memory: %J\n", s.get("demo", "main", "name"));
printf("changes: %J\n", s.changes("demo"));
printf("file still: %J\n", index(fs.readfile(DIR + "/demo"), "router") != null);
```
```text
in memory: "gateway"
changes: { "demo": [ [ "set", "main", "name", "gateway" ] ] }
file still: true
```

Each change is a command tuple — the operation, the section, the option and the new value where
there is one — which is why `changes()` output reads like the `uci` command line. Renaming a
section and deleting an option produce `rename` and `remove` tuples the same way.

The staged model exists so that a set of edits can be abandoned as a unit. `revert(package)`
throws away the differences:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n");

let s = uci.cursor(DIR, SAVE);

s.set("demo", "main", "name", "gateway");
s.delete("demo", "main", "missing");
s.revert("demo");

printf("after revert: %J changes: %J\n", s.get("demo", "main", "name"), s.changes("demo"));
```
```text
after revert: "router" changes: { }
```

Lists are edited by value rather than by position, since the on-disk form has no indices to
offer:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\tlist ports 'lan'\n\tlist ports 'wan'\n");

let s = uci.cursor(DIR, SAVE);

s.list_append("demo", "main", "ports", "wlan");
printf("appended: %J\n", s.get("demo", "main", "ports"));

s.list_remove("demo", "main", "ports", "wan");
printf("removed by value: %J\n", s.get("demo", "main", "ports"));
```
```text
appended: [ "lan", "wan", "wlan" ]
removed by value: [ "lan", "wlan" ]
```

`add(package, type)` creates a section of the given type with a generated name, and returns that
name. Generated names are unique but not predictable, so compare them, never print them. Note
that `add()` is the one entry point that does not load the package on demand — it reports
`Entry not found` against a package the cursor has not read yet, where `get()` and `set()` would
have loaded it:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n");

let s = uci.cursor(DIR, SAVE);

printf("add before load=%J error=%J\n", s.add("demo", "wifi"), s.error());
s.load("demo");

let name = s.add("demo", "wifi");

printf("add after load: generated name=%s\n", index(name, "cfg") == 0 && length(name) == 9);
printf("section exists=%s of type %J\n", name in s.get_all("demo"), s.get("demo", name));

s.set("demo", name, "ssid", "net");

printf("options can be added to it: %J\n", s.get("demo", name, "ssid"));
```
```text
add before load=null error="Entry not found"
add after load: generated name=true
section exists=true of type "wifi"
options can be added to it: "net"
```

## Committing

There are two ways to make changes durable, and they are not interchangeable. `save(package)`
writes the pending delta to the save directory and clears the change set, leaving the
configuration file alone. `commit(package)` rewrites the configuration file itself:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n");

let s = uci.cursor(DIR, SAVE);

s.set("demo", "main", "name", "gateway");
s.save("demo");

printf("after save: changes=%J file untouched=%s\n", s.changes("demo"),
       index(fs.readfile(DIR + "/demo"), "router") != null);

s.set("demo", "main", "name", "border");
s.commit("demo");

let fresh = uci.cursor(DIR, SAVE);

printf("after commit: rc=%J file now has it=%s\n", true,
       index(fs.readfile(DIR + "/demo"), "border") != null);
printf("a new cursor reads: %J\n", fresh.get("demo", "main", "name"));
```
```text
after save: changes={ } file untouched=true
after commit: rc=true file now has it=true
a new cursor reads: "border"
```

The delta in the save directory is what makes a staged configuration survive a program exiting:
another process opening the same directories sees the saved delta applied on top of the file.
That is the mechanism behind `uci show` displaying changes that have not been committed.

The delta is a text file, one operation per line, with the package name qualifying every entry
and a leading character naming the operation — nothing for setting an option, `+` for adding a
section, `-` for removing something, `|` for appending to a list. A `save()` of a few edits
therefore leaves something like this behind:

```text
+demo.cfg021cd4='wifi'
demo.main.name='gw'
|demo.main.ports='wan'
-demo.main.ports
```

`changes()` reports the same information in ucode data structures rather than as text, which is
usually what a script wants; the file form matters when reading a leftover delta by hand.
Committing empties the delta file — it stays in place, at zero length, rather than being
removed.

The name a generated section gets is `cfg` followed by eight hexadecimal digits, built by
`libuci` from a per-package section counter and a hash of the section type. Nothing about it is
meaningful, and the counter means the same edit performed in a different order, or a different
run, can yield a different name — the `cfg` prefix and the length are all that can be relied on.
No interface lets a script ask for a particular name, so code that needs to refer to the new
section keeps the string `add()` returned.

## Errors

`error()` describes the last failure and is consumed by reading it, so a second call reports
nothing. A missing entry and a rejected argument are different messages, and both are worth
distinguishing when a script is driven by a name it got from somewhere else:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const DIR = "/tmp/ucode-manual-uci";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(DIR, 0o755);
fs.writefile(DIR + "/demo", "config demo 'main'\n\toption name 'router'\n");

let s = uci.cursor(DIR, SAVE);

s.get("demo", "nosuch", "nope");
printf("missing=%J error=%J\n", null, s.error());
printf("read again=%J\n", s.error());
```
```text
missing=null error="Entry not found"
read again=null
```

A configuration file that does not parse is listed by `configs()` like any other, but every
lookup against it fails, and the failure is reported as a parse error rather than as a missing
entry. Since `configs()` succeeds, the only sign of the problem is the error text — check it
rather than concluding the section is simply absent:

```ucode
import * as uci from "uci";
import * as fs from "fs";

const BAD = "/tmp/ucode-manual-uci-bad";
const SAVE = "/tmp/ucode-manual-uci-save";

fs.mkdir(BAD, 0o755);
fs.writefile(BAD + "/demo", "config demo ' bad name here\n");

let s = uci.cursor(BAD, SAVE);

printf("listed=%J get=%J error=%J\n", "demo" in s.configs(), s.get("demo", "main", "name"),
       s.error());
```
```text
listed=true get=null error="Parse error"
```

## The cursor API

The cursor's methods, with the return values observed on a working package:

| Method | Purpose |
|---|---|
| `load(pkg)` / `unload(pkg)` | read a package into the cursor / drop it again |
| `configs()` | the package names in the configuration directory |
| `get(pkg, sec[, opt])` | section type, or an option's value |
| `get_all(pkg)` | the whole package, with `.name`/`.type`/`.index`/`.anonymous` |
| `get_first(pkg, type, opt)` | the first section of `type` that has `opt` |
| `set(pkg, sec, opt, value)` | stage a value |
| `delete(pkg, sec[, opt])` | stage a removal |
| `add(pkg, type)` | stage a new section, returns its generated name |
| `rename(pkg, sec, name)` | stage a section rename |
| `list_append(pkg, sec, opt, value)` | add one list entry |
| `list_remove(pkg, sec, opt, value)` | remove one list entry by value |
| `changes([pkg])` | the pending delta as command tuples |
| `revert([pkg])` | discard the pending delta |
| `save([pkg])` | write the delta to the save directory |
| `commit([pkg])` | rewrite the configuration file |
| `foreach(pkg, type, cb)` | call `cb(section)` for each section of `type`, or for every section when `type` is `null` |
| `reorder(...)` | section ordering; its arguments are not exercised here |
| `error()` | the last error, consumed on read |

Three of these take more arguments than their name suggests — `get_first`, `foreach` and the
three-argument `get` — and none of them raises when given the wrong ones: they return `null` and
leave a message such as `Invalid argument` for `error()` to report later, at most once. That is
the shape of the failure to watch for in this module, since a rejected call and an empty
configuration look the same until the error is read.
