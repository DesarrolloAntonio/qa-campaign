"""fake_server.py's contract: it answers like a server, and it never prints a credential back."""
import base64
import http.client
import json
import os
import socket
import subprocess
import time
import unittest

from harness import Case, FAKE_SERVER


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeServer(Case):
    def server(self, *args):
        port = free_port()
        self.out = os.path.join(self.dir, "server.log")
        fh = open(self.out, "w")
        self.addCleanup(fh.close)
        proc = subprocess.Popen(["python3", "-u", FAKE_SERVER, "--port", str(port), *args],
                                stdout=fh, stderr=subprocess.STDOUT)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            self.fail("the fake server never came up")
        return http.client.HTTPConnection("127.0.0.1", port, timeout=5)

    def printed(self):
        for _ in range(20):
            with open(self.out) as fh:
                text = fh.read()
            if text.count("\n") > 1:
                return text
            time.sleep(0.1)
        return text

    def test_a_chunked_body_is_printed_like_any_other(self):
        # A client that streams its body sends no Content-Length: the log showed a POST that sent nothing.
        conn = self.server("--status", "200")
        conn.request("POST", "/api/login", body=iter([b'{"user":"ana",', b'"password":"hunter2"}']),
                     headers={"Transfer-Encoding": "chunked"}, encode_chunked=True)
        conn.getresponse().read()
        printed = self.printed()
        self.assertIn('"user":"ana"', printed)
        self.assertNotIn("hunter2", printed)

    def test_a_content_length_that_is_not_a_number_still_gets_the_answer(self):
        conn = self.server("--status", "503")
        conn.putrequest("POST", "/api/items")
        conn.putheader("Content-Length", "abc")
        conn.endheaders()
        self.assertEqual(503, conn.getresponse().status)
        self.assertIn("not a number", self.printed())

    def test_head_answers_the_headers_and_no_body(self):
        conn = self.server("--status", "200", "--body", '{"ok":true}')
        conn.request("HEAD", "/api/items")
        r = conn.getresponse()
        body = r.read()
        self.assertEqual(200, r.status)
        self.assertEqual(b"", body, "a HEAD with a body hangs a real client")
        self.assertEqual("11", r.getheader("Content-Length"))

    def test_two_headers_with_the_same_name_both_arrive(self):
        conn = self.server("--status", "200", "--header", "Set-Cookie: a=1",
                           "--header", "Set-Cookie: b=2")
        conn.request("GET", "/")
        r = conn.getresponse()
        r.read()
        self.assertEqual(2, len([v for k, v in r.getheaders() if k.lower() == "set-cookie"]))

    def test_options_is_answered(self):
        conn = self.server("--status", "200")
        conn.request("OPTIONS", "/api/items")
        r = conn.getresponse()
        r.read()
        self.assertEqual(200, r.status)

    def test_a_route_answers_its_own_status_and_everything_else_gets_the_default(self):
        routes = os.path.join(self.dir, "routes.json")
        with open(routes, "w") as fh:
            json.dump({"GET /api/items": {"status": 200, "body": "[]"}}, fh)
        conn = self.server("--routes", routes, "--status", "500")
        conn.request("GET", "/api/items")
        r = conn.getresponse()
        self.assertEqual((200, b"[]"), (r.status, r.read()))
        conn.request("GET", "/api/other")
        r = conn.getresponse()
        r.read()
        self.assertEqual(500, r.status)

    def test_a_credential_in_the_request_is_not_printed_back(self):
        conn = self.server("--status", "401")
        conn.request("POST", "/login", body=json.dumps({"user": "ana", "password": "hunter2"}),
                     headers={"Content-Type": "application/json"})
        conn.getresponse().read()
        printed = self.printed()
        self.assertIn("POST /login", printed)
        self.assertNotIn("hunter2", printed, "the request log is evidence for the report: no credentials in it")
        self.assertIn("ana", printed)

    def test_a_credential_in_the_query_string_is_not_printed_back(self):
        conn = self.server("--status", "200")
        conn.request("GET", "/api/items?api_key=QAsecretvalue123&page=2")
        conn.getresponse().read()
        printed = self.printed()
        self.assertIn("GET /api/items", printed)
        self.assertNotIn("QAsecretvalue123", printed, "a key in the URL is a credential like one in the body")
        self.assertIn("page=2", printed)

    def test_a_secret_is_hidden_before_the_body_is_cut_not_after(self):
        # Cut first, the object under a secret key never closes, and what was inside it printed.
        body = json.dumps({"pins": {"pad": "x", "user": "4321", "more": "y" * 400}})
        conn = self.server("--status", "200")
        conn.request("POST", "/api/pins", body=body, headers={"Content-Type": "application/json"})
        conn.getresponse().read()
        printed = self.printed()
        self.assertIn("POST /api/pins", printed)
        self.assertNotIn("4321", printed)

    def routes(self, **routes):
        path = os.path.join(self.dir, "routes.json")
        with open(path, "w") as fh:
            json.dump(routes, fh)
        return path

    def get(self, conn, path):
        conn.request("GET", path)
        try:
            r = conn.getresponse()
        except http.client.RemoteDisconnected:
            self.fail(f"the connection was dropped instead of answering {path}")
        r.read()
        return r

    def test_a_password_is_hidden_in_every_shape_a_sign_in_sends_it(self):
        form, multi = "application/x-www-form-urlencoded", "multipart/form-data; boundary=XX"
        part = '--XX\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
        sent = {
            "Rails form": (form, "login=ana&user%5Bpassword%5D=hunter2&page=77"),
            "PHP form, brackets as they are": (form, "login=ana&user[password]=hunter2&page=77"),
            "form with no type": (None, "login=ana&user%5Bpassword%5D=hunter2&page=77"),
            "multipart": (multi, part % ("login", "ana") + part % ("user[password]", "hunter2\r\nhunter2")
                          + part % ("page", "77") + part % ("token", "hunter2") + "--XX--\r\n"),
            "Rails JSON, the password first": ("application/json", '{"user":{"password":"hunter2","login":"ana"},"page":77}'),
            "GraphQL variables": ("application/json", json.dumps(
                {"query": "mutation($password:String!){login(password:$password){id}}",
                 "variables": {"password": "hunter2", "login": "ana"}, "page": 77})),
            "GraphQL in JSON": ("application/json", json.dumps(
                {"query": 'mutation{login(user:"ana", password:"hunter2"){id}}', "page": 77})),
            "GraphQL, a quote inside": ("application/json", json.dumps(
                {"query": 'mutation{login(user:"ana", password:"a\\"hunter2"){id}}', "page": 77})),
            "GraphQL on its own": ("application/graphql", 'mutation{login(user:"ana", password:"hunter2", page:77){id}}'),
            "XML": ("text/xml", "<login><user>ana</user><w:Password Type='t'>hunter2</w:Password><p>77</p></login>"),
            "XML CDATA": ("text/xml", "<l><user>ana</user><password><![CDATA[hunter2]]></password><p>77</p></l>"),
            "XML attribute": ("text/xml", "<login user='ana' password='hunter2' page='77'/>"),
            "name and value": ("application/json", json.dumps(
                [{"name": "user", "value": "ana"}, {"name": "password", "value": "hunter2{}"}, 77])),
            "value and name": ("application/json", json.dumps(
                [{"value": "hunter2", "name": "password"}, {"value": "ana", "name": "user"}, 77])),
        }
        conn = self.server("--status", "200")
        for n, (kind, body) in enumerate(sent.values()):
            conn.request("POST", f"/{n}", body=body, headers={"Content-Type": kind} if kind else {})
            conn.getresponse().read()
        log = self.printed()
        for n, how in enumerate(sent):
            with self.subTest(how):
                line = log.split(f"POST /{n} ", 1)[1].split("POST /", 1)[0]
                self.assertNotIn("hunter2", line)
                self.assertIn("ana", line, "what is not a secret is what the report is for")
                self.assertIn("77", line)

    def test_a_photo_in_the_body_does_not_hold_the_answer_back(self):
        # The request is logged before it is answered: a hiding rule that reads a long base64 value again
        # from every `-` in it is a timeout to the app, not the status asked for.
        conn = self.server("--status", "200")
        photo = base64.urlsafe_b64encode(bytes(i * i % 251 for i in range(400000))).decode()
        conn.request("POST", "/photo", body=json.dumps({"photo": photo, "password": "hunter2"}))
        try:
            self.assertEqual(200, conn.getresponse().status)
        except socket.timeout:
            self.fail("no answer in 5 s")

    def test_a_password_in_a_query_with_brackets_is_not_printed_back(self):
        conn = self.server("--status", "200")
        self.get(conn, "/login?user%5Bpassword%5D=hunter2&page=2&q=caf%C3%A9")
        printed = self.printed()
        self.assertIn("GET /login", printed)
        self.assertNotIn("hunter2", printed)
        self.assertIn("page=2&q=caf%C3%A9", printed, "the rest stays as the app sent it")

    def test_a_route_can_name_its_query(self):
        # The path was cut at `?` before the lookup: this route never matched, and "the second page
        # fails" was tested against the default 200.
        conn = self.server("--status", "404", "--routes", self.routes(**{
            "GET /api/items?page=2": {"status": 500}, "GET /api/items": {"status": 200}}))
        self.assertEqual(500, self.get(conn, "/api/items?page=2").status)
        self.assertEqual(200, self.get(conn, "/api/items?page=1").status)
        self.assertEqual(200, self.get(conn, "/api/items").status)
        self.assertEqual(404, self.get(conn, "/api/other?page=2").status)

    def test_a_route_that_can_never_match_is_refused_at_start(self):
        for key in ("/api/login", "get /api/x", "GET api/x", "GET  /api/x", "POST"):
            with self.subTest(key):
                said = self.refused_at_start("--port", str(free_port()), "--routes",
                                             self.routes(**{key: {"status": 401}}))
                self.assertIn(repr(key), said)
                self.assertIn("METHOD /path", said)

    def test_a_route_can_set_two_cookies(self):
        conn = self.server("--routes", self.routes(**{
            "GET /": {"status": 200, "headers": {"Set-Cookie": ["a=1", "b=2"], "X-Count": 3}}}))
        r = self.get(conn, "/")
        self.assertEqual(["a=1", "b=2"], r.msg.get_all("Set-Cookie"))
        self.assertEqual("3", r.getheader("X-Count"))

    def test_a_delay_written_as_text_is_a_delay(self):
        conn = self.server("--routes", self.routes(**{"GET /": {"status": 503, "delay": "0.01"}}))
        self.assertEqual(503, self.get(conn, "/").status)

    def test_a_route_the_server_could_not_answer_is_refused_at_start(self):
        # Each of these started, then dropped the connection: a network failure to the app, not the
        # status the test asked for.
        for route, said in (({"delay": "soon"}, "delay"), ({"delay": -1}, "delay"), ({"delay": "nan"}, "delay"),
                            ({"headers": [["Set-Cookie", "a=1"]]}, "headers"),
                            ({"headers": {"X-A": {"b": 1}}}, "X-A"), ({"headers": {"X-A": "a\r\nX-B: b"}}, "X-A"),
                            ({"type": 5}, "type"), ({"type": "text/html\nX: y"}, "type")):
            with self.subTest(str(route)):
                text = self.refused_at_start("--port", str(free_port()), "--routes", self.routes(**{"GET /x": route}))
                self.assertIn("GET /x", text)
                self.assertIn(said, text)

    def test_an_older_server_on_loopback_is_not_hidden_by_a_new_one(self):
        # macOS lets 0.0.0.0 bind beside 127.0.0.1, and what came through `adb reverse` was still
        # answered by the old server. Linux refuses the second bind by itself.
        with socket.socket() as old:
            old.bind(("127.0.0.1", 0))
            old.listen()
            self.assertIn("in use", self.refused_at_start("--host", "0.0.0.0", "--port", str(old.getsockname()[1])))

    def refused_at_start(self, *args):
        try:
            r = subprocess.run(["python3", FAKE_SERVER, *args], capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            self.fail(f"the server started with {args}")
        self.assertNotEqual(0, r.returncode, r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr

    def test_a_port_already_taken_says_so(self):
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            self.assertIn("in use", self.refused_at_start("--port", str(taken.getsockname()[1])))

    def test_a_routes_file_that_is_not_what_it_should_be_says_so(self):
        routes = os.path.join(self.dir, "routes.json")
        for text, said in (("{not json", "not valid JSON"), ("[1, 2]", "must be an object"),
                           ('{"GET /x": 200}', "must be an object")):
            with open(routes, "w") as fh:
                fh.write(text)
            self.assertIn(said, self.refused_at_start("--port", str(free_port()), "--routes", routes), text)

    def test_a_header_with_no_colon_is_refused_at_start(self):
        # It used to start, and then drop every connection: the app saw a network failure, not the
        # status the test asked for.
        proc = subprocess.Popen(["python3", "-u", FAKE_SERVER, "--port", str(free_port()),
                                 "--header", "X-No-Colon"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            out, _ = proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            self.fail("the server started with a header it cannot send")
        self.assertNotEqual(0, proc.returncode)
        self.assertIn("X-No-Colon", out)


if __name__ == "__main__":
    unittest.main()
