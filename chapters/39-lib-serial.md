# serial

The `serial` module configures and drives a serial line: baud rate, framing, flow control, the modem
control lines, and the read-behaviour knobs that decide when a `read()` returns. It is a thin
layer over `termios` and a handful of `ioctl`s, and that shape shows in its one unusual design
decision — the module has no function for opening a port.

The full reference — every function, constant and resource method — is generated from the module source and published at ucode-lang.org: *[the serial module](https://ucode-lang.org/module-serial.html)*.

```ucode
import * as serial from "serial";
```

The module exports twenty-one functions and a couple of hundred constants, and `open` is not
among the functions. You open the device node with `fs.open()` and pass the resulting handle to
whatever `serial` function you need:

```ucode
import * as serial from "serial";
import * as fs from "fs";

printf("the module has no open(): %s\n", "open" in serial);
printf("it has the configuration functions: %s\n",
       "setspeed" in serial && "setraw" in serial && "attr" in serial);
```
```text
the module has no open(): false
it has the configuration functions: true
```

Because a port is an ordinary file handle, everything that works on one keeps working on the
other: `f.read()` and `f.write()` move the data, `f.fileno()` gives the descriptor for
`socket.poll`-style waiting, and `f.close()` releases it. `serial` only supplies the parts that
files do not have.

```ucode
import * as serial from "serial";
import * as fs from "fs";

let f = fs.open("/dev/ttyS99999", "r+");

printf("open failure=%J error=%J\n", f, fs.error());
```
```text
open failure=null error="No such file or directory"
```

The handle, or the bare descriptor, is accepted everywhere:

```ucode
//! skip
let f = fs.open("/dev/ttyUSB0", "r+");

let a = serial.attr(f);
let b = serial.attr(f.fileno());
```

## Checking what you have

`isatty(handle)` distinguishes a terminal-like device from a pipe or a regular file, which is
worth doing before configuring anything, because the `termios` calls will fail on the wrong kind
of descriptor:

```ucode
import * as serial from "serial";
import * as fs from "fs";

fs.writefile("/tmp/ucode-manual-serial-file", "");

let f = fs.open("/tmp/ucode-manual-serial-file", "rw+");

printf("isatty=%J\n", serial.isatty(f));
printf("attr=%J error=%J\n", serial.attr(f), serial.error());
printf("error read again=%J\n", serial.error());
```
```text
isatty=false
attr=null error="Inappropriate ioctl for device"
error read again=null
```

That error text is what any `serial` function returns on a descriptor that is not a terminal —
the `termios` and `ioctl` calls report `ENOTTY` and the module passes the operating system's own
wording through.

## Reading and changing the settings

`attr(handle)` returns the current line settings as a plain object, with the flag words as
integers and the control characters as an array indexed by the `V` constants:

```ucode
//! skip
import * as serial from "serial";
import * as fs from "fs";

let f = fs.open("/dev/ttyUSB0", "r+");
let a = serial.attr(f);

printf("%s\n", join(",", sort(keys(a))));
```
```text
cc,cflag,iflag,lflag,oflag,ispeed,ospeed
```

`ispeed` and `ospeed` are the input and output speeds in the same numeric space as the `B`
constants, `cc` is an array of `NCCS` entries, and the four flag words carry the bits named by
the `I`, `O`, `C` and `L` constants.

The four ways to change the settings differ in how much they ask you to know:

| Function | Effect |
|---|---|
| `setspeed(handle, speed[, when])` | set input and output baud rate to one of the `B` constants |
| `setraw(handle)` | switch the line to raw mode, clearing canonical-mode and echo processing |
| `setblocking(handle, vmin, vtime[, when])` | set the `VMIN` and `VTIME` read-behaviour parameters |
| `setattr(handle, attrs[, when])` | write flag words and control characters directly |

`when` is `TCSANOW`, `TCSADRAIN` or `TCSAFLUSH` — change immediately, after the output buffer has
drained, or after the input buffer has been discarded — and defaults to `TCSANOW`.

```ucode
//! skip
import * as serial from "serial";
import * as fs from "fs";

let f = fs.open("/dev/ttyUSB0", "r+");

serial.setraw(f);
serial.setspeed(f, serial.B115200);

let a = serial.attr(f);

printf("canonical=%s echo=%s speed=%d\n", (a.lflag & serial.ICANON) != 0,
       (a.lflag & serial.ECHO) != 0, a.ispeed);
```
```text
canonical=false echo=false speed=115200
```

`setattr` takes an object whose keys are `iflag`, `oflag`, `cflag`, `lflag`, `ispeed`, `ospeed`
and `cc`, and applies only the ones present; the rest are read from the line first. So a typical
edit is read, modify, write:

```ucode
//! skip
import * as serial from "serial";
import * as fs from "fs";

let f = fs.open("/dev/ttyUSB0", "r+");
let a = serial.attr(f);

serial.setattr(f, { lflag: a.lflag & ~serial.ECHO }, serial.TCSAFLUSH);

printf("echo now off: %s\n", (serial.attr(f).lflag & serial.ECHO) == 0);
```
```text
echo now off: true
```

## When a read returns

`setblocking` is the function that decides how `read()` behaves, and its arguments are not a
boolean — it takes `VMIN` and `VTIME`, the two `termios` parameters that govern it. The name
describes the question it answers rather than the form of its arguments.

| `VMIN` | `VTIME` | Behaviour of `read()` |
|---|---|---|
| `n` | `0` | return as soon as `n` bytes are available, blocking indefinitely |
| `0` | `t` | return as soon as one byte is available, or after `t` tenths of a second, whichever comes first |
| `n` | `t` | return after `n` bytes, restarting the timer on each byte; `0` means no timer |
| `0` | `0` | return immediately with whatever is available, possibly nothing |

```ucode
//! skip
import * as serial from "serial";
import * as fs from "fs";

let f = fs.open("/dev/ttyUSB0", "r+");

serial.setraw(f);
serial.setblocking(f, 0, 10);

let a = serial.attr(f);

printf("vmin=%d vtime=%d\n", a.cc[serial.VMIN], a.cc[serial.VTIME]);
```
```text
vmin=0 vtime=10
```

A raw port with `VMIN` 0 and a timeout is the usual arrangement for a device that answers
unpredictably: the script cannot stall forever waiting for a reply that is not coming.

## Moving data

Data moves through the handle's own `read()` and `write()`, with `serial` providing the
buffer-state queries and the queue control around them:

```ucode
//! skip
import * as serial from "serial";
import * as fs from "fs";

let f = fs.open("/dev/ttyUSB0", "r+");

serial.setraw(f);
serial.setspeed(f, serial.B115200);
serial.setblocking(f, 0, 20);

f.write("AT\r\n");

if (serial.input_waiting(f) > 0) {
	printf("reply starts %s\n", slice(f.read(32), 0, 4));
}

printf("output cleared: %s\n", serial.drain(f) && serial.flush(f, serial.TCIOFLUSH));
```
```text
reply starts OK
output cleared: true
```

`input_waiting()` and `output_waiting()` report the bytes queued in the driver in each direction,
`drain()` waits for the output buffer to empty, and `flush([queue])` discards pending data —
`TCIFLUSH` for input, `TCOFLUSH` for output, `TCIOFLUSH` for both.

## The modem lines and the UART itself

These are the reasons to use a serial port rather than a socket, and also the parts that need
real hardware. `mget(handle)` reads the modem status bits, `mbis(handle, bits)` and
`mbic(handle, bits)` set and clear them, `mset(handle, bits)` writes the set directly, and
`dtr(handle, on)` and `rts(handle, on)` are shorthands for the two lines most often toggled.
`mbis(handle, serial.TIOCM_DTR)` asserts `DTR`, and `mbis(handle, serial.TIOCM_RTS)` asserts
`RTS`; the readable lines are `TIOCM_CTS`, `TIOCM_DSR` and `TIOCM_CAR`/`TIOCM_RI`.

`sendbreak(handle)` transmits a break condition, `getinfo(handle)` reads the driver's own report
— port type, irq, baud base, the hardware names carried by the `PORT_` constants — and
`lowlatency(handle, on)` asks the driver for low-latency receive handling at the cost of some
CPU.

A pseudo-terminal has none of this. On a pty, `mget()`, `getinfo()` and `lowlatency()` all fail
with the same `Inappropriate ioctl for device`, which is a useful fact when a script is being
tested without a console cable: the data path works, the control path does not.

## Constants

The constant set comes straight from the system headers — the `TCS*` and `TC*` request codes,
the `I`/`O`/`C`/`L` flag bits, the `V*` control-character indices, the `B*` baud-rate codes, the
`TIOCM*` modem-line bits, and the `ASYNC_*` and `PORT_*` driver values — and it is filtered by
what the build host's headers define. The `#ifdef` guards around every single one mean a constant
that exists on Linux with glibc can be absent on another libc, so the `B` and flag constants are
the only correct way to name a speed or a bit. The numeric encoding of speeds in particular is
not portable: one system's `B9600` is another system's `15`.

```ucode
import * as serial from "serial";

printf("two distinct speeds: %s\n", serial.B9600 != serial.B115200);
printf("VMIN and VTIME are indices: %s\n",
       type(serial.VMIN) == "int" && type(serial.VTIME) == "int" && serial.VMIN != serial.VTIME);
printf("TCSANOW is the default action: %s\n", type(serial.TCSANOW) == "int");
```
```text
two distinct speeds: true
VMIN and VTIME are indices: true
TCSANOW is the default action: true
```

## Errors

Every function reports failure the same way: `null` (or `false` for `isatty`) plus an error
message taken from the operating system's error table, and `error()` is consumed by reading it.
What it does *not* do is clear itself when a later call succeeds — so a script that checks
`error()` instead of the return value can be told about a failure that happened several calls
ago:

```ucode
import * as serial from "serial";
import * as fs from "fs";

fs.writefile("/tmp/ucode-manual-serial-file", "");

let f = fs.open("/tmp/ucode-manual-serial-file", "rw+");

serial.attr(f);
serial.isatty(f);

printf("after a failure then a success: %J\n", serial.error());
printf("and after reading it: %J\n", serial.error());
```
```text
after a failure then a success: "Inappropriate ioctl for device"
and after reading it: null
```

Test the return value, then read the error while it is still the error from that call. This is
the same rule as in `fs` and `io`, and the reason all three put the diagnostic in a single slot
rather than returning it.
