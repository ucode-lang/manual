# log

The `log` module writes to the system log. It contains two APIs side by side, because ucode
grew up alongside two logging conventions: the `ulog_*` interface from OpenWrt's `procd`,
which can send to several destinations at once, and the classic C `openlog()` / `syslog()` /
`closelog()` trio. Both are in one module, and the module's exported names make clear which
is which.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the log module](https://ucode-lang.org/module-log.html)*.

```ucode
import * as log from "log";
```

## The ulog interface

`ulog_open()` selects the destination channels, the facility and the identity string;
`ulog()` writes one message.

```ucode
//! merge-stderr: yes
import * as log from "log";

log.ulog_open(log.ULOG_STDIO, log.LOG_USER, "ucode-demo");
log.ulog(log.LOG_INFO, "interface %s is up\n", "wlan0");
```
```text
ucode-demo: interface wlan0 is up
```

Three channels are available, and they are bit values so they can be combined:

| Constant | Value | Destination |
| --- | --- | --- |
| `ULOG_KMSG` | 1 | `/dev/kmsg` — the kernel log buffer |
| `ULOG_SYSLOG` | 2 | the system log daemon via `/dev/log` |
| `ULOG_STDIO` | 4 | the process's standard error |

The default is the system log, which is why a script that logs without calling
`ulog_open()` produces nothing on the terminal. During development, opening `ULOG_STDIO`
makes the output visible; the array form selects several destinations at once, so a daemon
can write to the system log and to stderr while running under `uwsd` in the foreground:

```ucode
import * as log from "log";

printf("opened=%s\n", log.ulog_open(log.ULOG_STDIO | log.ULOG_SYSLOG, log.LOG_DAEMON,
                                     "multi"));
```
```text
opened=true
```

`ulog_open()` returns `true` on success and `false` for an invalid argument — an
unrecognised channel or facility name, or a channel given as an array. Combine the bit
values with `|`; the array form mentioned in the module's own documentation is rejected. The identity string is prefixed to every message,
followed by `": "`, which is the only place it appears: the module does not expose it
again.

### Newlines are your business

`ulog()` does not terminate the message. Writing to stderr without a trailing newline
interleaves messages into one line, which is confusing enough to be worth seeing:

```ucode
//! merge-stderr: yes
import * as log from "log";

log.ulog_open(log.ULOG_STDIO, log.LOG_USER, "nl");
log.ulog(log.LOG_INFO, "first");
log.ulog(log.LOG_INFO, "second\n");
```
```text
nl: firstnl: second
```

The system log strips trailing newlines when it stores a message, so a script that logs to
both places through the array form needs the newline and tolerates its removal there. Every
message is one log entry regardless: there is no multi-line record.

The format string is processed by ucode's own formatter, with the conversions described in
the formatting chapter.

```ucode
//! merge-stderr: yes
import * as log from "log";

log.ulog_open(log.ULOG_STDIO, log.LOG_USER, "fmt");
log.ulog(log.LOG_INFO, "stats %d %.2f %J\n", 42, 3.14159, { rx: 1, tx: 2 });
```
```text
fmt: stats 42 3.14 { "rx": 1, "tx": 2 }
```

### Priorities and filtering

The priority argument uses the `LOG_*` values, which have the standard numeric ordering from
most to least severe: `LOG_EMERG` (0), `LOG_ALERT`, `LOG_CRIT`, `LOG_ERR` (3),
`LOG_WARNING`, `LOG_NOTICE`, `LOG_INFO` (6), `LOG_DEBUG` (7).

`ulog_threshold()` sets the most verbose priority that is still written:

```ucode
//! merge-stderr: yes
import * as log from "log";

log.ulog_open(log.ULOG_STDIO, log.LOG_USER, "thr");
log.ulog_threshold(log.LOG_ERR);
log.ulog(log.LOG_INFO, "this is filtered out\n");
log.ulog(log.LOG_ERR, "this survives\n");
```
```text
thr: this survives
```

Filtering happens inside the module, before the message reaches any channel, so a script
that logs verbosely and sets a threshold once at startup pays nothing for the suppressed
messages beyond the call itself. `ulog_close()` detaches the channels again.

### Convenience functions

Four shorthand functions log at a fixed priority, taking the same format string and
arguments as `ulog()` without the priority argument. Their names are the uppercase priority
abbreviations `INFO`, `NOTE`, `WARN` and `ERR`:

```ucode
//! merge-stderr: yes
import * as log from "log";

log.ulog_open(log.ULOG_STDIO, log.LOG_DAEMON, "conv");
log.INFO("scanned %d networks\n", 12);
log.WARN("no router advertisement from %s\n", "fe80::1");
log.NOTE("reloading\n");
log.ERR("ioctl failed: %s\n", "Operation not permitted");
```
```text
conv: scanned 12 networks
conv: no router advertisement from fe80::1
conv: reloading
conv: ioctl failed: Operation not permitted
```

There is no `DEBUG()` counterpart, and no `EMERG()` either: the shorthand covers the four
priorities that ordinary scripts use. Like `ulog()`, these functions add no newline.

## The classic syslog interface

`openlog()`, `syslog()` and `closelog()` behave as they do in C.

```ucode
import * as log from "log";

log.openlog("ucode-classic", log.LOG_PID, log.LOG_DAEMON);
log.syslog(log.LOG_WARNING, "config reload took %d ms\n", 125);
log.closelog();
```

Nothing is printed to the terminal by this interface: the messages go to the system log
daemon through `/dev/log`. The options are the `LOG_*` option bits — `LOG_PID` appends the
process id to each message, `LOG_CONS` writes to the console if the daemon is unreachable,
`LOG_NDELAY` opens the socket immediately rather than on first use, `LOG_ODELAY` is the
default deferred behaviour, and `LOG_NOWAIT` applies to `vsyslog()` in C and has no effect
here.

The exported facility names are `LOG_AUTH`, `LOG_AUTHPRIV`, `LOG_CRON`, `LOG_DAEMON`,
`LOG_FTP`, `LOG_KERN`, `LOG_LPR`, `LOG_MAIL`, `LOG_NEWS`, `LOG_SYSLOG`, `LOG_USER`,
`LOG_UUCP` and `LOG_LOCAL0` through `LOG_LOCAL7`. On a Linux system, the kernel facilities other than `LOG_KERN` are ignored for
messages written from user space, and `LOG_KERN` itself is only meaningful through
`ULOG_KMSG`.

## Choosing an interface

`ulog` is the better choice for anything that runs on a device. It can write to stderr,
which matters when a service is being supervised and its output is being collected by
`uwsd` or a container runtime; it filters locally through `ulog_threshold()`; and it can
write to `/dev/kmsg`, which is the only way to reach the kernel log buffer from a script —
useful during boot, before a syslog daemon exists.

```ucode
//! merge-stderr: yes
import * as log from "log";

log.ulog_open(log.ULOG_SYSLOG | log.ULOG_STDIO, log.LOG_DAEMON, "wifi-mgr");
log.ulog_threshold(log.LOG_INFO);

function channel_report(chan, dbm) {
	log.INFO("chan %d rssi %.1f dBm\n", chan, dbm);

	if (dbm < -80) {
		log.WARN("chan %d below sensitivity floor\n", chan);
	}
}

channel_report(36, -62.5);
channel_report(149, -88.25);
```
```text
wifi-mgr: chan 36 rssi -62.5 dBm
wifi-mgr: chan 149 rssi -88.2 dBm
wifi-mgr: chan 149 below sensitivity floor
```

The classic interface remains useful for one thing: matching the logging behaviour of an
existing C program, including `LOG_PID` and the option bits, without thinking about channels.
Both write to the same system log, so mixing them in one script is harmless — the identity
string set by `openlog()` applies only to `syslog()` calls, and the one set by `ulog_open()`
only to `ulog()` and its shorthands.
