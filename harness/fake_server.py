#!/usr/bin/env python3
"""A fake server for the error paths (SKILL.md R10: never break the real server to see an error).

Answers every request with what you tell it, and prints each request it got — method, path, and the
body — so the run report can show what the app actually sent.

    fake_server.py --port 18099 --status 500
    fake_server.py --port 18099 --status 401 --body '{"ok":false,"message":"unauthorized"}'
    fake_server.py --port 18099 --status 502 --body '<html>Bad gateway</html>' --type text/html
    fake_server.py --port 18099 --status 200 --delay 40          # a server that answers too late
    fake_server.py --port 18099 --routes routes.json --status 404  # {"GET /api/items": {"status": 200, "body": "[]"}}
                                                                   # --status is what every OTHER path gets
                                                                   # "GET /api/items?page=2" answers that query only,
                                                                   # written exactly as the app sends it

    fake_server.py --port 18099 --status 200 --body '{"ok":true}' --header "Set-Cookie: sessionid=QA_fake"

Reaching it from an emulator: `adb reverse tcp:<port> tcp:<port>` and http://127.0.0.1:<port> in the
app. http://10.0.2.2:<port> reaches the computer from the device's SHELL, but on API 37 the app's own
uid timed out on it (measured) — check with `net.sh reach`, which asks **as the app** on a debuggable
build with `android.package` set, and from the device's shell otherwise (it says which). A physical phone
needs --host 0.0.0.0 and the computer's address.

Signing in against it: a cookie session needs the `Set-Cookie` header (--header, or "headers" in a
route; two cookies there are a list, {"Set-Cookie": ["a=1", "b=2"]}). An account switch as a fake
account (SKILL.md R11) also needs every screen it visits to get a route — empty lists, not errors — or
the errors hide what the previous account left behind.

Why it exists: Python's own `HTTPServer` looks the host up in DNS (`getfqdn`) before listening; on a
Mac that hung, the port sat in CLOSED, and it looked exactly like a blocked sandbox (measured).
"""
import argparse
import errno
import json
import math
import os
import re
import socket
import socketserver
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote_plus

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "android"))
from ui import HIDDEN, hide_secrets_in_text, looks_secret   # noqa: E402  — one hiding rule for the whole harness (R11)

FORM_RE = re.compile(r"(?<![^&\s])(?P<key>[^=&\s]+)=(?P<val>[^&\s]*)")
# `password:"…"` in a GraphQL query — with every quote escaped when the query travels inside JSON — and
# `password='…'` in an XML tag. A key starts where its run of characters does: from every `-` of a long
# base64 value, 240 KB took 11 s (measured).
QUOTED_RE = re.compile(r"""(?<![\w.\-])(?P<key>[\w.\-]+)\s*[=:]\s*"""
                       r"""(?P<val>\\"(?:\\\\(?:\\.|.)|\\[^"\\]|[^"\\])*\\"|"(?:\\.|[^"\\])*"|'[^']*')""", re.S)
# The rule for JSON in hide_secrets_in_text takes an object as the value of the key before it, and
# `{"user":{"password":"…"}}` — a Rails sign-in, GraphQL variables — printed its password (measured).
JSON_STRING_RE = re.compile(r'"(?P<key>[^"\\]+)"\s*:\s*(?P<val>"(?:[^"\\]|\\.)*")', re.S)
TAG_RE = re.compile(r"<(?P<key>[\w.:\-]+)(?:\s[^<>]*)?(?<!/)>")
JSON_OBJECT_RE = re.compile(r'\{(?:"(?:[^"\\]|\\.)*"|[^{}"])*\}')          # one with no object inside
PAIR_NAME_RE = re.compile(r'"(?:name|key)"\s*:\s*"(?P<key>[^"]*)"')
PAIR_VALUE_RE = re.compile(r'("value"\s*:\s*)("(?:[^"\\]|\\.)*"|[^,}\s]+)')


def hide_keyed(m):
    if not looks_secret(unquote_plus(m["key"])) or m["val"].strip("\\\"'") in ("", "true", "false"):
        return m[0]                            # a flag is not a secret, as in hide_secrets_in_text
    return m[0][:m.start("val") - m.start()] + HIDDEN


def hide_pair(m):
    name = PAIR_NAME_RE.search(m[0])
    return PAIR_VALUE_RE.sub(rf'\1"{HIDDEN}"', m[0]) if name and looks_secret(name["key"]) else m[0]


def hide_tags(text):
    """`<password>…</password>`, whatever is inside."""
    out, at = [], 0
    for m in TAG_RE.finditer(text):
        if m.start() < at or not looks_secret(m["key"]):
            continue
        end = text.find(f"</{m['key']}", m.end())
        if end > m.end():
            out += [text[at:m.end()], HIDDEN]
            at = end
    return "".join(out) + text[at:]


def hide_body(text, kind="", boundary=None):
    """What a client sent, with the credentials out of it, in the shapes requests have and stores do not:
    a form, a multipart form, a GraphQL query, XML, `{"name": "password", "value": "…"}`. A sign-in in
    each of them printed its password (measured). hide_secrets_in_text does the rest."""
    if boundary:
        parts = text.split("--" + boundary)
        for i, part in enumerate(parts):
            head, blank, content = part.partition("\r\n\r\n")
            name = re.search(r'\bname="?(?P<key>[^";\r\n]*)', head)
            secret = name and looks_secret(unquote_plus(name["key"]))
            parts[i] = head + blank + (HIDDEN + "\r\n" if secret else hide_body(content))
        return ("--" + boundary).join(parts)
    if "urlencoded" in kind or re.fullmatch(r'[^\s{}<>"]+', text):
        text = FORM_RE.sub(hide_keyed, text)
    text = JSON_STRING_RE.sub(hide_keyed, QUOTED_RE.sub(hide_keyed, hide_tags(text)))
    text = JSON_OBJECT_RE.sub(hide_pair, text)
    return hide_secrets_in_text(text)


def hide_query(path):
    path, mark, query = path.partition("?")
    return hide_secrets_in_text(path + mark + FORM_RE.sub(hide_keyed, query), inline=True)


def header_pairs(pairs, where):
    """[(name, value)] ready to send: an object holds a name once, so a list is that header repeated."""
    out = []
    for name, value in pairs:
        for v in value if isinstance(value, list) else [value]:
            text = v.strip() if isinstance(v, str) else json.dumps(v)
            try:
                if isinstance(v, (list, dict)) or re.search(r"[\r\n]", name + text):
                    raise ValueError
                (name + text).encode("latin-1")
            except ValueError:
                raise SystemExit(f"{where}: {name!r} cannot be sent with the value {v!r} — it takes one line of "
                                 "plain text, or a list of them to send it more than once")
            out.append((name.strip(), text))
    return out


class NoLookupServer(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer.server_bind() calls socket.getfqdn(): the hang. Bind without it.
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name, self.server_port = host, port


def answers(port):
    try:
        socket.create_connection(("127.0.0.1", port), 0.3).close()
        return True
    except OSError:
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--status", type=int, default=500)
    p.add_argument("--body", default="")
    p.add_argument("--type", default="application/json")
    p.add_argument("--delay", type=float, default=0, help="seconds before answering")
    p.add_argument("--header", action="append", default=[], help='"Name: value", repeatable — e.g. a Set-Cookie')
    p.add_argument("--routes", help='JSON file: {"METHOD /path": {"status": …, "body": …, "type": …, "delay": …, "headers": {…}}}')
    a = p.parse_args()
    for h in a.header:
        # It used to start and then fail inside every request: the app saw a dropped connection,
        # which reads as a network failure, not as the status the test asked for.
        if ":" not in h:
            raise SystemExit(f'--header {h!r}: expected "Name: value"')
    default_headers = header_pairs([h.split(":", 1) for h in a.header], "--header")
    # A traceback at start reads like a bug in this script (R8): say what is wrong with the file.
    try:
        routes = json.load(open(a.routes)) if a.routes else {}
    except OSError as e:
        raise SystemExit(f"--routes {a.routes}: {e.strerror or e}")
    except ValueError as e:
        raise SystemExit(f"--routes {a.routes} is not valid JSON: {e}")
    if not isinstance(routes, dict):
        raise SystemExit(f'--routes {a.routes} must be an object: {{"GET /path": {{"status": 200, "body": "…"}}}}')
    for key, route in routes.items():
        # It was accepted and never matched, and the request got the default answer: a test of the 401
        # was a test of the 500, and nothing said so.
        if not re.fullmatch(r"(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS) /[^\s#]*", key):
            raise SystemExit(f'route {key!r} would never match: write "METHOD /path", as in "GET /api/items"')
        if not isinstance(route, dict):
            raise SystemExit(f'route {key!r} must be an object ({{"status": …, "body": …}}), not {route!r}')
        # A route whose body is written as JSON (an object, a number) used to crash the handler thread
        # and the app saw a connection reset, which reads as a network failure (audit).
        if "body" in route and not isinstance(route["body"], str):
            route["body"] = json.dumps(route["body"])
        try:
            route["status"] = int(route.get("status", a.status))
        except (TypeError, ValueError):
            raise SystemExit(f'route {key!r}: "status" must be a number, not {route.get("status")!r}')
        try:
            route["delay"] = float(route.get("delay", a.delay))
            if not 0 <= route["delay"] < math.inf:
                raise ValueError
        except (TypeError, ValueError):
            raise SystemExit(f'route {key!r}: "delay" must be a number of seconds, not {route.get("delay")!r}')
        kind, headers = route.get("type", a.type), route.get("headers", {})
        if not isinstance(kind, str) or not isinstance(headers, dict):
            raise SystemExit(f'route {key!r}: "type" must be text and "headers" an object ({{"Name": "value"}})')
        route["type"] = header_pairs([("type", kind)], f"route {key!r}")[0][1]
        route["headers"] = header_pairs(headers.items(), f"route {key!r}")

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            sent, unread = self.body()
            route = (routes.get(f"{self.command} {self.path}")
                     or routes.get(f"{self.command} {self.path.split('?')[0]}") or {})
            status, body = route.get("status", a.status), route.get("body", a.body)
            kind, delay = route.get("type", a.type), route.get("delay", a.delay)
            # The body goes into the run report, and a sign-in or a token refresh posts the credential
            # in it (audit). Same hiding as everywhere else (R11).
            # Hidden first, cut second: cut first, an object under a secret key never closes and what
            # was inside it printed. The query string too — `?api_key=…` is a credential like any other.
            shown_body = hide_body(sent.decode(errors="replace"), self.headers.get_content_type(),
                                   self.headers.get_boundary())[:300] if sent else ""
            shown_path = hide_query(self.path)
            print(f"{time.strftime('%H:%M:%S')} {self.command} {shown_path} → {status}"
                  + (f"  body: {shown_body}" if sent else "") + unread, flush=True)
            if delay:
                time.sleep(delay)
            raw = body.encode()
            self.send_response(status)
            # A list of pairs, not a dict: two `--header "Set-Cookie: …"` are two headers, and a dict
            # kept only the last one (audit) — which is exactly how a server sets two cookies.
            for name, value in default_headers + route.get("headers", []):
                self.send_header(name, value)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            # HEAD carries the headers and no body — a client that reads one hangs or errors.
            if self.command != "HEAD":
                self.wfile.write(raw)

        def body(self):
            """What the client sent, and a word for the log when it could not be read."""
            if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
                # A client that streams its body sends no Content-Length (OkHttp does for a body of
                # unknown size): the log showed a request that sent nothing, in a report whose point is
                # what the app sent.
                sent = b""
                try:
                    while True:
                        size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                        if size == 0:
                            while self.rfile.readline().strip():      # trailers, up to the blank line
                                pass
                            return sent, ""
                        sent += self.rfile.read(size)
                        self.rfile.readline()
                except ValueError:
                    return sent, "  (the chunked body could not be read to its end)"
            raw = self.headers.get("Content-Length") or "0"
            try:
                length = int(raw)
            except ValueError:
                # It used to end the handler: the app saw a dropped connection — a network failure,
                # not the status the test asked for.
                return b"", f"  (Content-Length {raw!r} is not a number: body not read)"
            return (self.rfile.read(length) if length > 0 else b""), ""

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = answer

        def log_message(self, *args):
            pass

    try:
        if a.host in ("", "0.0.0.0", "127.0.0.1", "localhost") and answers(a.port):
            # macOS lets 0.0.0.0 and 127.0.0.1 hold one port at the same time: the new server started, and
            # what came through `adb reverse` was still answered by the old one.
            raise OSError(errno.EADDRINUSE, os.strerror(errno.EADDRINUSE))
        server = NoLookupServer((a.host, a.port), Handler)
    except OSError as e:
        raise SystemExit(f"cannot listen on {a.host}:{a.port} — {e.strerror or e}. Another fake server "
                         "still running? Pick another port, or stop that one.")
    print(f"fake server on http://{a.host}:{a.port} — every request gets {a.status} unless a route says otherwise", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
