# uhttpd: ucode as a web backend

Source files referenced in this chapter: upstream `openwrt/uhttpd` — `CMakeLists.txt`, `ucode.c`, `uhttpd.h`,
`main.c`, `examples/ucode/handler.uc`, `examples/ucode/dump-env.uc` — read from revision `373145f72c88` of the
`master` branch, committed 2026-08-24, whose line numbers these are; Appendix G gives an address for each of them.
A handler needs a machine running uhttpd; the pieces written in the language on its own are readable and
runnable anywhere this interpreter is.

uhttpd is a small HTTP server that treats ucode the way it treats CGI: a handler is a script, and a request
is answered by a process that writes its response to its standard output. The difference from a plain CGI
setup is where the interpreter lives. uhttpd embeds it in its own address space as a loadable plugin, and it
creates the virtual machine once per configured URL prefix when the plugin initialises, keeps that machine
alive for the life of the daemon, and runs every matching request inside it. Everything about how a ucode
handler is written follows from that sentence: the file's top level is an initialisation phase that happens
once and whose values stay, and the per-request part is a callback that receives one fresh object and runs
in a machine that has been running since before the first request.

## The prefix table and the callback

The plugin is `uhttpd_ucode`, built from the single file `ucode.c` when the project is configured with
`UCODE_SUPPORT`, which defaults to `ON` (`CMakeLists.txt:13,77-81`). Handlers are declared in pairs of
command-line flags: `-o` gives a URL prefix and `-O` the handler file for it, and both may be repeated in
pairs (`main.c:159-162`, collected by `add_ucode_prefix()` at `main.c:255-270`). OpenWrt's init script
expresses the same through a UCI list option, `ucode_prefix`, whose entries are `prefix=handler-file`
strings translated into those flag pairs, and which is only consulted when the plugin object is present on
the system — a configuration that is quietly inert on a build without the plugin is a fact worth knowing
before debugging a handler that is never called.

A request whose path matches a prefix is dispatched to that handler: the first matching prefix wins, the
remainder of the path after the prefix becomes `PATH_INFO`, and the part after `?` is kept separately
(`ucode.c:329-387`, `389-416`). The dispatch is CGI-shaped — a per-request process created through the same
machinery that serves `.cgi` files — so a handler that dies takes its request with it rather than the
server; a request for which no prefix matches, and a handler that fails to start, are answered with a `500`
of uhttpd's own making.

A handler file must provide a global function named `handle_request`, which is the name the plugin looks
for (`UH_UCODE_CB` at `ucode.c:28`), and it is called with one argument, the request object, once the plugin
has run the file's top level exactly once (`ucode.c:230-318`, execution at `:301`). The shipped example is a
whole handler in five lines, and it shows both halves of the shape at once:

```text
{%

'use strict';

global.handle_request = function(env) {
	include("dump-env.uc", { env });
};
```

The assignment to `global.handle_request` is what the plugin needs; the include inside the function body is
what makes the per-request work happen in a template, and `{ env }` is the scope-passing form of
`include()`, which is how a template that names `env` gets hold of the value — chapter 16 owns the three
forms of that call and this is the third of them.

Because the top level runs once, a handler can compute anything that costs something to compute — a parsed
configuration, a prepared lookup table, an open bus connection — and the second half of the arrangement is
that nothing about it is reset between requests. Chapter 42 makes the same argument for a host that reuses one machine and
chapter 50 measures what a long-lived machine keeps; in a web handler those effects are the
first things to look for, because the machine accumulates for as long as the service does and one handler
file is the whole of the accumulation's source.

## The request object

The object handed to the callback is assembled per request (`ucode.c:329-387`) and carries four kinds of
thing: `PATH_INFO`, the part of the path after the matched prefix; the CGI-style variables that uhttpd hands
a script process — the request method, the query string, the content length and the `HTTP_`-prefixed
headers — copied out of the same table a CGI process would see; `HTTP_VERSION` as a floating-point number,
computed as `0.9 + version / 10.0` (`ucode.c:371-372`); and `headers`, an object of the parsed request
headers in their own casing (`ucode.c:374-377`). It is a plain dictionary, which means it can be walked, and
the shipped companion template does exactly that in order to dump a request:

```text
<h1>Headers</h1>

{% for (let k, v in env.headers): %}
<strong>{{ replace(k, /(^|-)(.)/g, (m0, d, c) => d + uc(c)) }}</strong>: {{ v }}<br>
{% endfor %}

<h1>Environment</h1>

{% for (let k, v in env): if (type(v) == 'string'): %}
<code>{{ k }}={{ v }}</code><br>
{% endif; endfor %}

{% if (env.CONTENT_LENGTH > 0): %}
<h1>Body Contents</h1>

{% for (let chunk = uhttpd.recv(64); chunk != null; chunk = uhttpd.recv(64)): %}
<code>{{ replace(chunk, /[^[:graph:]]/g, '.') }}</code><br>
{% endfor %}
{% endif %}
```

Three things in that file are worth taking as instruction rather than as example. Header names arrive in the
dashed upper-case convention and the template turns one into a title with a regular-expression substitution
carrying a function replacement, which is the idiom chapter 21 gives for `replace()`. Only strings are
listed from the environment, because a walk over the object also yields numbers and a dump that printed `0`
where a variable is unset is a dump that misleads. And the body is read in chunks of sixty-four bytes until
a read returns null, because the body arrives as a stream and not as a value; there is no whole-body member
on the request object, and a handler that wants the body as a value has to assemble it.

## The `uhttpd` object

The plugin installs one global under the name `uhttpd` (`ucode.c:248-256`), and its members are the handler's
whole interface to the connection:

| Member | Behaviour |
|---|---|
| `send(...)` | Writes each argument to the standard output: strings as they are, anything else through its string conversion. Returns the number of bytes written. |
| `sendc` | An alias of `send`, registered as a second name for the same function. |
| `recv(len)` | Reads up to `len` bytes of the request body, or the rest of it with no argument; blocks with a one-second poll; returns a string, or null once the body is exhausted. |
| `flush()` | Flushes the standard output. |
| `urlencode(s)` | Percent-encodes. |
| `urldecode(s)` | Percent-decodes. |
| `docroot` | A read-only string with the configured document root. |

The response is what the handler writes to its standard output, and the convention is the header-block
convention of the shipped examples: a `Status:` line, one or more headers, an empty line, and the entity.
The `Status:` line is not part of the protocol; it is the convention by which uhttpd's CGI machinery learns
the status, and the dump template begins with `Status: 200 OK` for that reason. A handler that forgets the
blank line has produced headers all the way down, and a handler that writes before them has produced a
response that cannot be understood; there is no diagnostic for either case, because at that point the server
is merely a pipe.

The `Status: 500 Internal Server Error` that an exception produces is generated by the plugin's own exception
handler, which adds the exception class and the first frame of the trace to the body (`ucode.c:196-222`);
an `EXIT` exception — what `exit()` raises — is deliberately not reported. The consequence for a handler author
is comfortable: an uncaught error in a handler is a status `500` with a class name rather than a hung or
half-written response, and the detail is in the server's log rather than in the client's page.

The pieces that can be exercised without the server can be exercised here, and it is worth seeing that the
encoding members have plain ucode counterparts for the cases that matter:

```ucode
let path = "/api/status?name=a b&tag=%2f";
let qs = split(path, /\?/)[-1];

print(qs, "\n");
print(join(" ", map(split(qs, /&/), p => replace(p, /%([0-9a-f]{2})/gi,
	(m0, h) => chr(+`0x${h}`)))), "\n");
```
```text
name=a b&tag=%2f
name=a b tag=/
```

## Templates as the page layer

The arrangement in the shipped pair — a handler that assigns the callback and delegates to a template, and
a template that is mostly literal text with control blocks — is the one the plugin is built around, and its
logic is that a page is text with holes in it rather than a program that concatenates. The template's
literal text is the response because in template mode text outside the delimiters goes to the standard
output, and the plugin therefore points the machine's output stream at the standard output before serving
and at the bit bucket while the handler's top level runs (`ucode.c:295-303,320-323`), which is why
`printf()` in a handler's initialiser is invisible rather than leaked into a page.

Chapter 16 has the mode itself; the parts that are specific to being a page layer are these. A template
included with a scope can name values that are not its own, which is the route by which `env` reaches the
page, and the same mechanism means that a page included from two handlers with different scopes can see
different values under one name. A page that needs the request body reads it through `uhttpd.recv()`, so a
page which is included twice in one request would find the body already drained — the body is a stream
belonging to the request, not a value belonging to the scope. And a template can be the handler file
itself, since a template can assign `global.handle_request` inside a code block just as readily as a raw
script can; the shipped example keeps the two apart, which is the arrangement to copy, because a file whose
literal text is a page has an initialiser that emits a page when the plugin runs it once.

## Per-request semantics

What a fresh request object resets is the request: a handler gets new path information, new headers and a
new body on every call, and cannot see the previous request's copies of them. What it does not reset is the
machine, which is the same instance holding the same scope, the same loaded modules, the same registry of
named values and whatever a module keeps in itself. Three concrete results:

* A variable assigned at the top level of the handler file is computed once and read on every request; that
  is the intended way to prepare things, and it is also how a handler keeps growing.
* A counter incremented inside the callback is a request counter with no lifecycle at all, and there is no
  place in this arrangement where it is reset — a handler that accumulates without intending to is holding a
  dictionary in a top-level binding that grows by request.
* A module imported by the handler file is loaded once, and any state it keeps is per prefix: two prefixes
  served by two handler files in two machines get two independent instances, and the same is true of the
  registry, which chapter 42 describes as per machine rather than per process.

The scope-lifetime question that chapters 42 and 50 work through for embedders is therefore settled here in
one particular way: the scope lives as long as the daemon, and the per-request work runs in it. An embedder
who wants a per-request scope has to construct one — a child scope per request, entered and left around the
callback — and uhttpd does not, because it buys the cheapness of an already-warm machine with the retention
of that machine's data. Two consequences of that choice are worth naming for anyone hardening a deployment:
memory that a handler leaks is reclaimed only by restarting the server, so a long-lived handler wants an
occasional look at `debug.memstats()`; and a handler's initialiser runs at daemon start rather than per
request, so a startup failure there is a plugin that fails to initialise and a daemon that will not start,
not a page that does not render.

## Configuration and limits

Beyond the two flags, the knobs that bear on ucode handlers are few: `script_timeout`, `-t`, applies to the
script handlers, including these; the document root is exposed to a handler as `uhttpd.docroot` and is the
value that decides which files a handler's own path arithmetic can reach; and the number of worker processes
the daemon runs determines how many copies of each prefix's machine a deployment holds, which is the
multiplied form of every retention figure this chapter has discussed. What the daemon's tree leaves open is worth
recording with it: the interaction between the one-second poll inside a body read and the script timeout is
not documented anywhere in the daemon's tree, so a handler that reads a body a client never finishes sending
should be assumed to be able to occupy a process for the timeout's duration; and the daemon carries no
manual page for any of this, the usage text printed by `-h` being the closest thing to one.

## Reading on

* Chapter 16 — templates, the three forms of `include()` and what a page is made of.
* Chapter 17 — the module search path a handler file uses to import its libraries.
* Chapter 42 — the machine's registry, the host-side store that lives as long as the machine.
* Chapter 42 — the shared-machine trade, in the embedder's terms.
* Chapter 42 — the state a reused virtual machine keeps, and how a host lets go of it.
* Chapter 50 — the scope-lifetime audit, applied to a long-lived handler.
* Chapter 54 and chapter 55 — the other two embedded servers, one of them keeping sockets open across
  requests and the other answering bus calls.
