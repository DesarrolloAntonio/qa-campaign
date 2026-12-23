"""The STORE and LOG oracles, and the claim on a device: what they print, what they hide, what they refuse.

Every hiding test also names an ordinary value that must still print: an oracle that hides the evidence
is as useless as one that prints the credential.
"""
import fcntl
import json
import os
import sqlite3
import subprocess
import sys
import time
import unittest

from harness import Case, PKG, UI


class StoreCase(Case):
    def setUp(self):
        super().setUp()
        self.data = os.path.join(self.dir, "appdata")
        for folder in ("databases", "files", "shared_prefs"):
            os.makedirs(os.path.join(self.data, folder))

    def env(self, **over):
        over.setdefault("STUB_DATA", self.data)
        return super().env(**over)

    def put(self, rel, content):
        path = os.path.join(self.data, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(content if isinstance(content, bytes) else content.encode())

    def table(self, script, *rows, name="app.db"):
        """Run `script`, then insert each `(sql, values)`."""
        con = sqlite3.connect(os.path.join(self.data, "databases", name))
        con.executescript(script)
        for sql, values in rows:
            con.execute(sql, values)
        con.commit()
        con.close()

    def sql(self, sql, db="app.db"):
        return self.run_ui("db", db, sql)

    def answers(self, sql, db="app.db"):
        r = self.sql(sql, db)
        self.assertEqual(0, r.returncode, sql + "\n" + r.stderr)
        return r.stdout

    def file(self, content, rel="files/store.txt"):
        self.put(rel, content)
        r = self.run_ui("file", rel)
        self.assertEqual(0, r.returncode, r.stderr)
        return r.stdout

    def applog(self, *messages, pid=4242, name="app.log", tag="Tag"):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            for i, m in enumerate(messages):
                fh.write(f"11-21 10:00:{i:02}.000  {pid}  {pid} D {tag}     : {m}\n")
        return path

    def logged(self, *messages):
        """What `log` prints for these messages, without the headers."""
        r = self.run_ui("log", STUB_PID=4242, STUB_APPLOG=self.applog(*messages))
        self.assertEqual(0, r.returncode, r.stderr)
        return [line.split(": ", 1)[1] for line in r.stdout.splitlines()]

    def hiding(self, *texts, inline=False):
        """hide_secrets_in_text on each text, in one process."""
        code = ("import json, sys; sys.path.insert(0, %r); import ui; "
                "print(json.dumps([ui.hide_secrets_in_text(t, inline=%r) for t in json.load(sys.stdin)]))"
                % (os.path.dirname(UI), inline))
        r = subprocess.run([sys.executable, "-c", code], input=json.dumps(texts), capture_output=True,
                           text=True, env=self.env())
        self.assertEqual(0, r.returncode, r.stderr)
        return json.loads(r.stdout)

    def assertHides(self, cases, inline=False):
        """{text: (the secrets in it, the ordinary words that must still print)}"""
        for (text, (secrets, kept)), out in zip(cases.items(), self.hiding(*cases, inline=inline)):
            for secret in secrets.split():
                self.assertNotIn(secret, out, f"printed from {text!r}")
            self.assertIn("<hidden>", out, text)
            for word in kept.split():
                self.assertIn(word, out, f"an ordinary value is gone from {text!r}")

    def assertUntouched(self, *texts, inline=False):
        self.assertEqual(list(texts), self.hiding(*texts, inline=inline))


class LogLines(StoreCase):
    """R11 on the shapes a log line really has."""

    def test_a_secret_behind_an_innocent_key_is_hidden(self):
        # `https`, `failed` and `body` took the rest of the word as their value, and the scan went on after it.
        out = "\n".join(self.logged("--> GET https://api.example.com/v1/me?token=SEC01&page=2",
                                    "Login failed: password=SEC02 for ana",
                                    "connecting to https://ana:SEC03@db.example.com:5432/x"))
        for secret in ("SEC01", "SEC02", "SEC03"):
            self.assertNotIn(secret, out)
        for word in ("api.example.com/v1/me?token=", "page=2", "Login failed: password=", "for ana",
                     "https://ana:", "@db.example.com:5432/x"):
            self.assertIn(word, out)

    def test_every_place_a_url_carries_a_credential_is_hidden(self):
        self.assertHides({
            "open url=https://h.example.com/cb#access_token=SEC1&state=7": ("SEC1", "h.example.com/cb state=7"),
            "GET https://h.example.com/x;jsessionid=SEC1?page=2": ("SEC1", "h.example.com/x"),
            "POST https://h.example.com/f?_csrf_token=SEC1&page=2": ("SEC1", "page=2"),
            "dsn postgres://ana:SEC1@SEC2@h.example.com/x": ("SEC1 SEC2", "ana h.example.com/x"),
            '{"url":"https://h.example.com/x","msg":"password:SEC1"}': ("SEC1", "h.example.com/x msg"),
            "url=https://h.example.com/x,token:SEC1": ("SEC1", "h.example.com/x"),
        }, inline=True)

    def test_a_url_with_no_credential_prints_whole(self):
        # Inside a URL a colon is a port: `https://auth.example.com:8443/v1` is not `auth: 8443/v1`.
        self.assertUntouched("--> GET https://auth.example.com:8443/v1/items?page=2",
                             "<-- 401 https://example.com/oauth/token: 12ms",
                             "GET https://example.com:8080/items?mail=ana@example.com",
                             '{"url":"https://example.com:8080","mail":"ana@example.com"}',
                             "Uploading: 3 of 7, author=ana, count: 3",
                             inline=True)

    def test_a_quoted_value_or_key_is_hidden(self):
        # console.log, a Python dict and logfmt: the JSON rule wants a double-quoted key, the in-line one no quote.
        self.assertHides({
            "{ user: 'ana', token: 'SEC1 SEC2' }": ("SEC1 SEC2", "'ana'"),
            "{'user': 'ana', 'token': 'SEC1'}": ("SEC1", "'ana'"),
            'refresh token="SEC1 SEC2" user=ana': ("SEC1 SEC2", "user=ana"),
            "{ user: 'ana', tokens: { access: 'SEC1', refresh: 'SEC2' }, page: 2 }": ("SEC1 SEC2", "'ana' page: 2"),
            'refresh token="SEC1 SEC2': ("SEC1 SEC2", "refresh"),
        }, inline=True)

    def test_a_label_that_ends_in_a_colon_does_not_take_the_next_field(self):
        self.assertUntouched('{"label":"Password:","hint":"8 characters"}',
                             "{ label: 'Password:', hint: '8 characters' }", '{"label":"Token: "}', inline=True)

    def test_a_token_that_is_null_or_empty_shows_as_it_is(self):
        # After a logout `token=null` read as `<hidden>`, the same as a session left behind.
        self.assertUntouched("Session(user=ana, token=null)", "Loading(session=null)", "token=None, user=ana",
                             "[token=null]", '{"accessToken":null,"user":null}', '{"tokens":[],"session":{},"n":1}',
                             '{"tokens":[ ],"session":{ }}', '{"user":"{\\"token\\":null}"}', "authorization=null, user=ana",
                             "token='' user=ana", inline=True)
        self.assertEqual('{"accessToken":null,"user":null}\n', self.file('{"accessToken":null,"user":null}'))
        self.assertHides({"Session(user=ana, token=nullSEC1)": ("nullSEC1", "ana"),
                          "Session(user=ana, token=SEC1)": ("SEC1", "ana")}, inline=True)

    def test_a_password_that_is_null_or_empty_shows_as_it_is(self):
        # `null,"pwd` was read as the password: `{"password":<hidden>":"",…}`, a logout that looked like a login.
        self.assertUntouched('{"password":null,"pwd":"","user":"ana"}', '[{"password":null},{"password":null}]',
                             '{"hasPassword":false,"n":1}', "Login(password=, user=ana)", "password=,user=ana",
                             "Login(user=ana, password=)", "Session(user=ana, token=)", inline=True)
        self.assertHides({'{"password":"SEC1","user":"ana"}': ("SEC1", '"user":"ana"'),
                          "Login(password=,SEC1, user=ana)": ("SEC1", "user=ana"),
                          "Login(user=ana, password=.SEC1)": ("SEC1", "ana")}, inline=True)

    def test_a_password_with_punctuation_is_hidden_to_its_end(self):
        self.assertHides({
            "Login(user=ana, password=ab,SEC1!)": ("SEC1", "ana"),
            "Login(password=ab,SEC1;x, user=ana)": ("SEC1", "user=ana"),
            "password=ab;SEC1}SEC2\"SEC3'SEC4 for ana": ("SEC1 SEC2 SEC3 SEC4", "for ana"),
        }, inline=True)

    def test_what_follows_a_password_still_prints(self):
        out = self.hiding("password=ab&user=ana", '{"msg":"password=ab","user":"ana"}', "{password=ab,user=ana}",
                          "Login(password=ab) ok", inline=True)
        self.assertEqual(["password=<hidden>&user=ana", '{"msg":"password=<hidden>","user":"ana"}',
                          "{password=<hidden>,user=ana}", "Login(password=<hidden>) ok"], out)


class NestedSecrets(StoreCase):
    """A secret key's value is not always the string right after it."""

    def test_a_header_kept_as_a_name_and_a_value_is_hidden(self):
        # What an HTTP inspector stores: the key is `value`, and the word that says so is beside it.
        self.assertHides({
            '[{"name":"Authorization","value":"Bearer SEC1"},{"name":"Accept","value":"json"}]': ("SEC1", "Accept json"),
            '[{"value":"SEC1","name":"Cookie"},{"value":"json","name":"Accept"}]': ("SEC1", "Accept json"),
            '{"name":"Authorization","enabled":true,"value":"Bearer SEC1"}': ("SEC1", "enabled"),
            '{"h":"[{\\"name\\":\\"Authorization\\",\\"value\\":\\"Bearer SEC1\\"}]","n":7}': ("SEC1", '"n":7'),
        })
        self.assertUntouched('[{"name":"Accept","value":"json"},{"name":"theme","value":"dark"}]')

    def test_the_name_beside_a_value_is_a_word_not_an_object(self):
        # An object under `key` that said "token" anywhere inside hid the `value` beside it.
        self.assertUntouched('{"key":{"id":3,"kind":"token"},"value":"plain"}')

    def test_four_times_the_text_does_not_take_sixteen_times_as_long(self):
        # Copying the rest of the text at every URL, or reading a nested object again at every level, takes
        # sixteen times as long for four times the text: 40 KB of `{"name":{…` took 14 s. Nor may a key be
        # looked for from every `-` of one long word: 60 KB of `a-a-a-…` took 25 s.
        code = ("import sys, time; sys.path.insert(0, %r); import ui\n"
                "def cost(text):\n"
                "    start = time.process_time(); ui.hide_secrets_in_text(text); return time.process_time() - start\n"
                "for make in (lambda n: '{\"name\":' * 10 * n, lambda n: '{\"u\":\"https://h.example.com/a.png\"},' * 5 * n,\n"
                "             lambda n: 'a-' * 10 * n):\n"
                "    cost(make(50)); print(min(cost(make(2000)) for _ in range(3)) / min(cost(make(500)) for _ in range(3)))\n"
                % os.path.dirname(UI))
        try:
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=self.env(), timeout=60)
        except subprocess.TimeoutExpired:
            self.fail("a second of work took more than a minute")
        self.assertEqual(0, r.returncode, r.stderr)
        for ratio in map(float, r.stdout.split()):
            self.assertLess(ratio, 8, r.stdout)

    def test_a_string_set_under_a_secret_name_is_hidden(self):
        out = self.file('<map>\n    <set name="auth_tokens">\n        <string>SEC1</string>\n'
                        '        <string>SEC2</string>\n    </set>\n    <set name="seen">\n'
                        '        <string>intro</string>\n    </set>\n    <set name="cookies">\n    </set>\n</map>')
        self.assertNotIn("SEC", out)
        self.assertIn('<set name="auth_tokens"><hidden></set>', out)
        self.assertIn("<string>intro</string>", out)
        self.assertIn('<set name="cookies">\n    </set>', out, "an empty set stays empty: a logout can be checked")

    def test_an_object_under_a_secret_key_is_hidden_inside_a_string_too(self):
        self.assertHides({
            '{"user":"{\\"pins\\":{\\"a\\":\\"SEC1\\",\\"b\\":[\\"SEC2\\"]},\\"theme\\":\\"dark\\"}","n":7}': ("SEC1 SEC2", 'dark "n":7'),
            '{"a":"{\\"b\\":\\"{\\\\\\"pin\\\\\\":\\\\\\"SEC1\\\\\\",\\\\\\"theme\\\\\\":\\\\\\"dark\\\\\\"}\\"}"}': ("SEC1", "dark"),
            '{"user":"{\\"token\\":\\"SEC1\\\\\\"SEC2\\",\\"theme\\":\\"dark\\"}"}': ("SEC1 SEC2", "dark"),
        })

    def test_an_object_cut_before_it_closes_is_hidden_to_the_end(self):
        # logcat drops what does not fit in ~4000 bytes, so the closing brace may never come.
        self.assertHides({'{"n":7,"pins":{"user":"SEC1","truck":"SEC2': ("SEC1 SEC2", '"n":7'),
                          '{"n":7,"password":"SEC1 SEC2': ("SEC1 SEC2", '"n":7')})

    def test_json_printed_over_several_log_lines_is_hidden(self):
        out = self.logged("{", '  "user": "ana",', '  "tokens": {', '    "access": "SEC1",', '    "refresh": "SEC2"',
                          "  },", '  "theme": "dark"', "}", "saved 3 items")
        self.assertNotIn("SEC", "\n".join(out))
        self.assertEqual(9, len(out), "a line hidden is still a line")
        self.assertIn("ana", out[1])
        self.assertIn("dark", out[6])
        self.assertEqual("saved 3 items", out[8])

    def test_a_cut_line_does_not_hide_the_lines_after_it(self):
        out = self.logged('{"pins":{"user":"SEC1', "<-- END HTTP", '{"items":[1,2]}', "Refreshing session:", "saved 3 items")
        self.assertNotIn("SEC", out[0])
        self.assertEqual(["<-- END HTTP", '{"items":[1,2]}', "Refreshing session:", "saved 3 items"], out[1:])

    def test_an_xml_entity_does_not_cut_a_password(self):
        out = self.file('<map><string name="password">ab&lt;SEC1&amp;SEC2</string>'
                        '<string name="note">1 &lt; 2</string>'
                        '<string name="user">{&quot;sessionId&quot;:&quot;SEC3&quot;,&quot;theme&quot;:&quot;dark&quot;}</string></map>')
        self.assertNotIn("SEC", out)
        self.assertIn("1 < 2", out)
        self.assertIn('"theme":"dark"', out)


class OwnWords(StoreCase):
    """`android.secretKeys`: the words that are credentials in this product."""

    def own(self, words, **android):
        self.write_config(android={"package": PKG, "secretKeys": words, **android})

    def test_a_listed_word_is_found_however_the_name_is_written(self):
        # They were compared with the PARTS of a name, so a compound word never matched anything.
        self.own(["personalNumber", "nfcCardId", "idnummer"])
        out = self.logged("personalNumber=SEC1 nfcCardId=SEC2 idNummer=SEC3 id_nummer=SEC4 orderNumber=77")
        self.assertNotIn("SEC", out[0])
        self.assertIn("orderNumber=77", out[0])
        self.table("create table driver(name text, personalNumber text)",
                   ("insert into driver values (?, ?)", ("ana", "SEC5")))
        self.assertIn("ana | <hidden>", self.answers("select * from driver"))

    def test_a_short_listed_word_matches_whole_parts_only(self):
        self.own(["nfc", "tan"])
        out = self.logged("nfcId=SEC1 tan=SEC2 standing=high distance=12")
        self.assertNotIn("SEC", out[0])
        self.assertIn("standing=high distance=12", out[0])

    def test_a_list_setting_written_as_a_string_is_refused(self):
        # "nfc" became n, f and c; "phone" became five letters, and the managed phone was rotated.
        self.own("nfc")
        r = self.run_ui("log", STUB_PID=4242, STUB_APPLOG=self.applog("nfc=SEC1"))
        self.assertNotIn("SEC1", r.stdout)
        self.assertSaid(r, "`android.secretKeys`")
        self.assertSaid(r, '["nfc"]')
        self.write_config(managedDevices="phone")
        r = self.run_ui("rotate", "1")
        self.assertNotEqual(0, r.returncode, r.stdout)
        self.assertSaid(r, "`managedDevices`")
        self.assertEqual([], self.adb_calls(), "refused while the config is read, so no device was asked anything")

    def test_a_managed_device_that_matches_nothing_is_said(self):
        self.write_config(managedDevices=["Phone"])
        self.assertSaid(self.run_ui("claim"), "'Phone' in `managedDevices`")
        for fine in ("phone", "emulator-5554"):
            self.write_config(managedDevices=[fine])
            self.assertNotIn("managedDevices", self.run_ui("claim").stderr)


class Queries(StoreCase):
    """`db`: a cell that depends on a secret is hidden, and everything else is answered."""

    def test_an_id_or_a_check_does_not_stop_the_hiding(self):
        # Text written over an INTEGER PRIMARY KEY is a datatype mismatch: the whole table was left as it was.
        self.table("create table sessions(session_id integer primary key, user text, token text);"
                   "create table devices(token_id integer primary key autoincrement, user text, token text);"
                   "create table pinned(user text, token text check (length(token) < 9), pin integer check (pin < 9999))",
                   ("insert into sessions values (7, 'ana', 'SEC1')", ()), ("insert into devices values (7, 'ana', 'SEC2')", ()),
                   ("insert into pinned values ('ana', 'SEC3', 4321)", ()))
        for table in ("sessions", "devices", "pinned"):
            out = self.answers(f"select user, token t, substr(token, 1, 3) p from {table}")
            self.assertIn("ana | <hidden> | <hidden>", out, table)
        self.assertIn("ana | <hidden>", self.answers("select user, pin p from pinned"))

    def test_a_table_that_cannot_be_masked_is_refused_unless_the_name_says_it(self):
        # `collate LOCALIZED` exists on Android only, so an indexed column cannot be written on this computer.
        con = sqlite3.connect(os.path.join(self.data, "databases", "app.db"))
        con.create_collation("LOCALIZED", lambda a, b: (a > b) - (a < b))
        con.executescript("create table u(name text, token text collate LOCALIZED); create index i on u(token);"
                          "insert into u values ('ana', 'SEC1');"
                          "create table prefs(name text, value text collate LOCALIZED); create index j on prefs(value);"
                          "insert into prefs values ('password', 'SEC2'), ('theme', 'dark');"
                          "create table notes(title text collate LOCALIZED); create index k on notes(title);"
                          "insert into notes values ('milk')")
        con.close()
        for sql in ("select name, token t from u", "select name, token || '' x from u",
                    "select name, token, substr(token, 1, 3) p from u",
                    "select value from prefs"):
            r = self.sql(sql)
            self.assertNotIn("SEC", r.stdout, sql)
            self.assertNotEqual(0, r.returncode, sql)
            self.assertSaid(r, "select it by its own name")
        self.assertIn("ana | <hidden>", self.answers("select name, token from u"))
        self.assertIn("ana | <hidden>", self.answers("select * from u"))
        self.assertIn("password | <hidden>\ntheme | dark", self.answers("select name, value from prefs"))
        self.assertIn("ana", self.answers("select name as n from u"))
        self.assertIn("MILK", self.answers("select upper(title) x from notes"), "no secret in it, so nothing to refuse")

    def test_a_number_that_names_a_session_is_an_id(self):
        # Workout, charging, study sessions: every join on their id was refused as a guess at a secret.
        self.table("create table sessions(id integer primary key, day text);"
                   "create table sets(id integer primary key, session_id integer, reps int);"
                   "insert into sessions values (7, 'mon'), (8, 'tue'); insert into sets values (1, 7, 12), (2, 8, 15)")
        self.assertIn("mon | 12", self.answers("select s.day, x.reps from sets x join sessions s on s.id = x.session_id"))
        self.assertIn("7 | 12", self.answers("select session_id, reps from sets where session_id = 7"))
        self.assertIn("12\n15", self.answers("select reps from sets order by session_id"))

    def test_a_number_that_is_a_credential_stays_hidden(self):
        self.write_config(android={"package": PKG, "secretKeys": ["nfc"]})
        self.table("create table a(user text, pin integer, session_token integer, nfc_id integer);"
                   "create table b(nfc_id integer primary key, user text); create table c(pin integer primary key);"
                   "insert into a values ('ana', 4321, 4322, 4323); insert into b values (4324, 'ana'); insert into c values (4325)")
        self.assertIn("ana | <hidden> | <hidden> | <hidden>", self.answers("select * from a"))
        self.assertIn("ana | <hidden> | <hidden>", self.answers("select user, pin x, nfc_id + 0 y from a"))
        self.assertIn("ana | <hidden>", self.answers("select user, nfc_id n from b"))
        self.assertNotIn("4325", self.answers("select pin from c"))
        self.assertNotEqual(0, self.sql("select user from a where pin = 4321").returncode)

    def test_two_tables_join_on_the_same_secret(self):
        self.table("create table s(session_id text, day text); create table x(session_id text, reps int);"
                   "insert into s values ('SEC1', 'mon'), ('SEC2', 'tue'); insert into x values ('SEC1', 12)")
        self.assertIn("mon | 12", self.answers("select s.day, x.reps from x join s on s.session_id = x.session_id"))

    def test_a_token_taken_out_of_a_json_column_is_hidden(self):
        # The copy only changed columns NAMED like a secret, so both runs gave the same token: "does not depend".
        self.table("create table cache(id integer, json text)",
                   ("insert into cache values (1, ?)", ('{"n":12,  "token":"SEC1","pins":{"a":5},"theme":"dark"}',)))
        for sql in ("select json_extract(json,'$.token') t, id from cache",
                    "select json_extract(json,'$.pins.a') t, id from cache",
                    "select substr(json, 20, 4) t, id from cache"):
            self.assertIn("<hidden> | 1", self.answers(sql), sql)
        self.table("create table g(json text, tok text generated always as (json_extract(json, '$.token')));"
                   "insert into g(json) values ('{\"token\":\"SEC2\"}')")
        self.assertIn("<hidden>", self.answers("select tok z from g"))
        out = self.answers("select json from cache")
        self.assertNotIn("SEC1", out)
        self.assertIn('"theme":"dark"', out)

    def test_a_search_index_answers_and_hides_like_any_table(self):
        # Room's @Fts4. Its text lives in `<table>_content`: written twice, the cell came out hidden whole, and
        # where SQLite protects that table every query was refused over a column (`c1body`) nobody named.
        for fts in ("fts4", "fts5"):
            self.table(f"create virtual table {fts} using {fts}(title, body, session_note)",
                       (f"insert into {fts} values ('milk', ?, 'SEC2')", ('{"token":"SEC1","n":1} buy',)))
            self.assertIn("title\nmilk\n", self.answers(f"select title from {fts} where {fts} match 'milk'"))
            self.assertIn('milk | {"token":<hidden>,"n":1} buy | <hidden>', self.answers(f"select * from {fts}"))
            for sql in (f"select session_note x from {fts}", f"select substr(body, 11, 4) x from {fts}"):
                self.assertEqual("x\n<hidden>\n", self.answers(sql), sql)
        self.assertNotIn("SEC", self.answers("select c2 x, substr(c1, 11, 4) y from fts5_content"))

    def test_the_rest_of_a_json_column_still_answers(self):
        text = '{"n":12,  "token":"SEC1","pins":{"a":5},"theme":"dark"}'
        self.table("create table cache(id integer, json text)", ("insert into cache values (1, ?)", (text,)))
        self.assertIn(f"dark | {len(text)}",
                      self.answers("select json_extract(json,'$.theme') t, length(json) n from cache where json like '%\"n\":12,  %'"))

    def test_a_number_under_a_secret_key_leaves_the_json_readable(self):
        self.table("create table cache(id integer, json text)",
                   ("insert into cache values (1, ?)", ('{"refreshInterval":-1.5e3,"pins":[-2.5,true],"theme":"dark"}',)))
        self.assertIn("dark | <hidden> | <hidden>", self.answers(
            "select json_extract(json,'$.theme') t, json_extract(json,'$.refreshInterval') r, json_extract(json,'$.pins[0]') p from cache"))

    def test_bytes_are_counted_not_printed(self):
        # WorkManager's `input` holds a worker's token in clear beside its key. `file` refuses binary too.
        self.table("create table workspec(id text, input blob)",
                   ("insert into workspec values ('w1', ?)", (b"\xac\xed\x00\x05SEC1\x00\nauth_token",)))
        self.assertIn("w1 | <blob, 20 bytes>", self.answers("select * from workspec"))

    def test_a_database_name_with_a_percent_or_a_space_opens(self):
        for name in ("firestore.%5BDEFAULT%5D.proj.%28default%29", "my store#1?.db"):
            self.table("create table t(a); insert into t values (41)", name=name)
            r = self.sql("select a from t", "databases/" + name)
            self.assertEqual(0, r.returncode, r.stderr[-300:])
            self.assertIn("41", r.stdout)

    def test_sql_that_asks_nothing_or_two_things_is_refused_in_words(self):
        self.table("create table t(a); insert into t values (41)")
        for sql, said in (("", "no SQL"), (" ;", "no SQL"), ("-- hi", "no SQL"), ("/* hi */", "no SQL"),
                          ("select 1; select 2", "one statement"), ("-- hi\ndelete from t", "readonly database")):
            r = self.sql(sql)
            self.assertNotEqual(0, r.returncode, sql)
            self.assertNotIn("Traceback", r.stderr, sql)
            self.assertSaid(r, said)
        self.assertIn("41", self.answers("-- the only row\nselect a from t"))


class Copies(StoreCase):
    """What is copied off the device is what was there."""

    def test_a_checkpoint_between_two_reads_is_not_missing_rows(self):
        # The old main file with the restarted log is a database that never existed: it answered 0 rows.
        path = os.path.join(self.data, "databases", "app.db")
        con = sqlite3.connect(path)
        self.addCleanup(con.close)
        con.execute("pragma journal_mode=wal")
        con.execute("pragma wal_autocheckpoint=0")
        con.execute("create table items(id integer primary key, title text)")
        con.commit()
        con.execute("pragma wal_checkpoint(truncate)")
        con.executemany("insert into items values (?, ?)", [(i, "t" * 50) for i in range(100)])
        con.commit()
        busy = os.path.join(self.dir, "busy.py")
        with open(busy, "w") as fh:
            fh.write("import os, sqlite3, sys\nc = sqlite3.connect(sys.argv[1])\n"
                     "c.execute('pragma wal_checkpoint(restart)')\nc.execute(\"insert into items values (200, 'x')\")\n"
                     "c.commit()\nos._exit(0)\n")
        r = self.run_ui("db", "app.db", "select count(*) from items", STUB_AFTER_CAT=busy)
        self.assertEqual("count(*)\n101\n", r.stdout, r.stderr)

    def test_a_write_ahead_log_is_read_on_an_old_phone(self):
        # `head -c` is in toybox since October 2017, after Android 8: without it the header read empty, never matched, and every
        # database with a log was refused as "being written". The stub's `head` has no `-c` either.
        path = os.path.join(self.data, "databases", "app.db")
        con = sqlite3.connect(path)
        self.addCleanup(con.close)
        con.execute("pragma journal_mode=wal")
        con.execute("create table items(id integer)")
        con.execute("insert into items values (41)")
        con.commit()
        self.assertEqual("id\n41\n", self.answers("select id from items"))
        self.assertEqual(4, len([c for c in self.adb_calls() if c.startswith("exec-out")]), "one whole copy, no retries")

    def test_a_file_that_is_there_is_not_said_to_be_missing(self):
        self.put("files/empty.json", "")
        r = self.run_ui("file", "files/empty.json")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertSaid(r, "is empty")
        self.assertIn('{"a":1}', self.file('{"a":1}', "files/my prefs.json"))
        self.assertIn("open failed", self.file("10:00 open failed: No such file or directory\n", "files/app.log"))
        self.assertIn("cat: is an animal", self.file("cat: is an animal\n", "files/notes.txt"))
        self.put("files/Local Storage/log", "x")
        self.assertSaid(self.run_ui("files", "files/Local Storage"), "files/Local Storage/log")

    def test_a_file_that_is_not_there_is_still_said_to_be_missing(self):
        self.put("files/other.json", "{}")
        for cmd in (("file", "files/gone.json"), ("db", "gone.db", "select 1")):
            r = self.run_ui(*cmd)
            self.assertNotEqual(0, r.returncode)
            self.assertSaid(r, "is not in")


class Processes(StoreCase):
    """LOG and crashes: whose lines were read, and whose were not."""

    PS = f"PID NAME\n4242 {PKG}\n5555 {PKG}:sync\n77 {PKG}.other\n"

    def test_a_leak_in_the_apps_other_process_is_read(self):
        # Only the first pid was read: `log --grep token` said "no log lines" over a token in `:sync`.
        logs = {"STUB_APPLOG_4242": self.applog("main ok"), "STUB_APPLOG_77": self.applog("not ours", pid=77, name="o.log"),
                "STUB_APPLOG_5555": self.applog("upload token=SEC1 item=7", pid=5555, name="s.log")}
        r = self.run_ui("log", "--grep", "token", STUB_PID=4242, STUB_PS=self.PS, **logs)
        self.assertIn("upload token=<hidden> item=7", r.stdout, r.stderr)
        r = self.run_ui("log", STUB_PID=4242, STUB_PS=self.PS, **logs)
        self.assertIn("main ok", r.stdout)
        self.assertNotIn("not ours", r.stdout)
        self.assertSaid(r, f"5555 {PKG}:sync")
        r = self.run_ui("log", "--grep", "nothing-like-it", STUB_PID=4242, STUB_PS=self.PS, **logs)
        self.assertSaid(r, "no log lines matching 'nothing-like-it'")
        self.assertSaid(r, f"5555 {PKG}:sync")

    def test_two_processes_are_printed_in_the_order_things_happened(self):
        a = self.applog("a0", "a1", "a2")
        b = os.path.join(self.dir, "b.log")
        with open(b, "w") as fh:
            fh.write("11-21 10:00:00.500  5555  5555 D Tag     : b0\n11-21 10:00:01.500  5555  5555 D Tag     : b1\n")
        r = self.run_ui("log", STUB_PID=4242, STUB_PS=self.PS, STUB_APPLOG_4242=a, STUB_APPLOG_5555=b)
        self.assertEqual(["a0", "b0", "a1", "b1", "a2"], [x.split(": ")[1] for x in r.stdout.splitlines()])

    def test_a_clock_set_back_does_not_reorder_the_log(self):
        # A campaign that tests an expiry moves the date: sorted by time, the end came out before the start.
        path = os.path.join(self.dir, "clock.log")
        with open(path, "w") as fh:
            fh.write("12-31 23:59:59.000  4242  4242 D Tag     : first\n01-01 00:00:01.000  4242  4242 D Tag     : second\n")
        r = self.run_ui("log", STUB_PID=4242, STUB_APPLOG=path)
        self.assertEqual(["first", "second"], [x.split(": ")[1] for x in r.stdout.splitlines()])

    def test_only_the_service_running_is_running(self):
        r = self.run_ui("log", STUB_PS=f"PID NAME\n5555 {PKG}:sync\n",
                        STUB_APPLOG_5555=self.applog("sync ok", pid=5555))
        self.assertIn("sync ok", r.stdout, r.stderr)
        self.assertSaid(self.run_ui("log"), "is not running")

    def test_a_prefix_that_is_two_apps_is_refused_before_it_is_believed(self):
        # `dump` refused it; `crashes` reported the other app's crash as this one's, and `launch` its screen.
        self.write_config(android={"package": PKG, "packagePrefix": "com.example"})
        two = {"STUB_PACKAGES": "com.example.app,com.example.other"}
        crash = ("E AndroidRuntime: FATAL EXCEPTION: main\nE AndroidRuntime: Process: com.example.other, PID: 9")
        for cmd, over in ((("crashes",), {"STUB_CRASHES": crash}), (("crashes",), {}),
                          (("launch",), {"STUB_FRONT": "com.example.other"}),
                          (("key", "enter"), {"STUB_FRONT": "com.example.other"})):
            r = self.run_ui(*cmd, **two, **over)
            self.assertSaid(r, "matches 2 installed packages")
            self.assertNotIn("FATAL", r.stdout)
        self.assertEqual([], [c for c in self.adb_calls() if "monkey" in c or "keyevent" in c])
        r = self.run_ui("crashes", STUB_CRASHES=crash.replace(".other", ".app"))
        self.assertEqual(1, r.returncode, "with one app installed the prefix still answers: " + r.stderr)
        self.assertIn("FATAL", r.stdout)


class Claims(StoreCase):
    """One campaign drives a device, and the claim says which device and which campaign."""

    def setUp(self):
        super().setUp()
        self.locks = os.path.join(self.dir, "locks")
        self.bin = os.path.join(self.dir, "bin")
        os.makedirs(self.bin)
        self.processes()

    def env(self, **over):
        env = super().env(**over)
        env["PATH"] = self.bin + os.pathsep + env["PATH"]
        return env

    def run_ui(self, *args, **over):
        # The real clock: `subprocess` waits for a child with `time.sleep`, so on a busy computer fastclock
        # jumped over 20 minutes and a live claim was stale (14 of 600 runs, load 70).
        return self._run(["python3", UI, *args], over)

    def command(self, name, script):
        path = os.path.join(self.bin, name)
        with open(path, "w") as fh:
            fh.write("#!/bin/sh\n" + script)
        os.chmod(path, 0o755)

    def processes(self, *lines):
        """The computer's process list, so a real emulator open beside the tests is not in it."""
        self.command("ps", "".join(f"echo '{line}'\n" for line in lines))

    def lock(self, name, project, minutes=0):
        os.makedirs(self.locks, exist_ok=True)
        with open(os.path.join(self.locks, name + ".json"), "w") as fh:
            json.dump({"project": project, "at": time.time() - 60 * minutes}, fh)

    def claimed(self):
        return sorted(f[:-5] for f in os.listdir(self.locks) if f.endswith(".json"))

    def emulator(self, avd, port=None):
        return f"/sdk/emulator/qemu/darwin-aarch64/qemu-system-aarch64 -avd {avd}" + (f" -port {port}" if port else "")

    def campaign(self, name, **over):
        folder = os.path.join(self.dir, name)
        os.makedirs(folder)
        path = os.path.join(folder, "qa.config.json")
        with open(path, "w") as fh:
            json.dump({"android": {"package": PKG}, "devices": {"phone": "emulator-5554"}, **over}, fh)
        return path

    def test_two_campaigns_that_start_together_do_not_both_get_the_device(self):
        # Both read "free" before either wrote. A slow `git` (which campaign is this?) sat in that gap.
        self.command("git", "sleep 0.5\nexit 1\n")
        start = [subprocess.Popen([sys.executable, UI, "claim"], env=self.env(QA_CONFIG=self.campaign(name)),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) for name in "AB"]
        said = [p.communicate()[1].decode() for p in start]
        self.assertEqual([0, 1], sorted(p.returncode for p in start), said)
        self.assertIn("in use by another campaign", "".join(said))

    def test_a_claim_waits_for_the_one_being_written(self):
        os.makedirs(self.locks)
        with open(os.path.join(self.locks, ".guard"), "w") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX)
            waiting = subprocess.Popen([sys.executable, UI, "claim"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env=self.env(QA_CONFIG=self.campaign("B", campaign="B")))
            with self.assertRaises(subprocess.TimeoutExpired, msg="it claimed while another claim was being written"):
                waiting.communicate(timeout=1.5)
            self.lock("serial-emulator-5554", "A")
        self.assertIn("in use by another campaign: A", waiting.communicate()[1].decode())

    def test_force_on_one_device_leaves_the_others_claimed(self):
        self.lock("serial-emulator-5554", "dead", minutes=10)
        self.lock("serial-PHYS9", "LIVE")
        r = self.run_ui("claim")
        self.assertSaid(r, "`ui.py --device phone release --force`")
        r = self.run_ui("--device", "phone", "release", "--force")
        self.assertSaid(r, "released: serial-emulator-5554 (was dead)")
        self.assertEqual(["serial-PHYS9"], self.claimed())
        self.lock("serial-emulator-5554", "dead")
        self.run_ui("--serial", "PHYS9", "release", "--force")
        self.assertEqual(["serial-emulator-5554"], self.claimed())
        self.lock("serial-PHYS9", "LIVE")
        self.run_ui("release", "--force")
        self.assertEqual([], self.claimed(), "with no device named, --force still frees them all")

    def test_an_emulator_already_shut_down_is_released_by_its_alias(self):
        self.write_config(devices={"phone": "avd:Pixel_8", "tablet": "avd:Tab"})
        self.lock("avd-Pixel_8", "dead")
        self.lock("avd-Tab", "LIVE")
        r = self.run_ui("--device", "phone", "release", "--force")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(["avd-Tab"], self.claimed())
        self.assertSaid(self.run_ui("--device", "tablte", "release"), "unknown device alias")

    def test_an_emulator_already_shut_down_is_released_by_its_serial_too(self):
        # Claimed under its name while it ran; off, nothing ties `emulator-5554` to that name but the claim.
        self.processes(self.emulator("Pixel_8", 5554))
        self.assertEqual(0, self.run_ui("--device", "phone", "claim").returncode)
        self.lock("avd-Tab", "LIVE")
        self.assertEqual(["avd-Pixel_8", "avd-Tab"], self.claimed())
        self.processes()
        self.assertSaid(self.run_ui("--device", "phone", "release"), "released: avd-Pixel_8")
        self.assertEqual(["avd-Tab"], self.claimed())
        # A serial is handed out again at the next boot: Tab had this one, and is running under another now.
        with open(os.path.join(self.locks, "avd-Tab.json"), "w") as fh:
            json.dump({"project": "LIVE", "at": time.time(), "serial": "emulator-5554"}, fh)
        self.processes(self.emulator("Tab", 5556))
        self.run_ui("--device", "phone", "release", "--force")
        self.assertEqual(["avd-Tab"], self.claimed())

    def test_an_emulator_managed_by_its_name_is_not_rotated(self):
        # `managedDevices` took an alias or a serial; `avd:Pixel_8`, as `devices` writes it, protected nothing.
        self.processes(self.emulator("Pixel_8", 5554))
        self.write_config(devices={"phone": "avd:Pixel_8"}, managedDevices=["avd:Pixel_8"])
        r = self.run_ui("--device", "phone", "rotate", "1")
        self.assertNotEqual(0, r.returncode, r.stdout)
        self.assertSaid(r, "is in managedDevices")

    def test_avds_says_who_has_an_emulator_it_cannot_name(self):
        # Started without -port, its claim is under the serial, and `avds` looked under the name only.
        home = os.path.join(self.dir, "avd")
        os.makedirs(home)
        for name in ("Pixel_8", "Tab"):
            open(os.path.join(home, name + ".ini"), "w").close()
        self.processes(self.emulator("Pixel_8"))
        self.write_config(devices={"phone": "avd:Pixel_8"}, campaign="A")
        self.assertEqual(0, self.run_ui("--device", "phone", "claim").returncode)
        self.lock("serial-PHYS9", "B")
        lines = self.run_ui("avds", ANDROID_AVD_HOME=home).stdout.splitlines()
        self.assertIn("emulator-5554 in use by A", lines[0])
        self.assertNotIn("PHYS9", lines[0])
        self.assertTrue(lines[1].endswith("not running"), lines[1])

    def test_an_emulator_nobody_can_name_does_not_block_the_phone(self):
        self.processes(self.emulator("Pixel_8"), self.emulator("Other"), self.emulator("Tab", 5558))
        attached = {"STUB_DEVICES": "PHYS123,emulator-5554,emulator-5556,emulator-5558"}
        self.write_config(devices={"a": "avd:Pixel_8", "phone": "PHYS123", "tab": "avd:Tab"}, managedDevices=["a"])
        r = self.run_ui("--device", "phone", "rotate", "0", STUB_SERIAL="PHYS123", **attached)
        self.assertEqual(0, r.returncode, r.stderr)
        r = self.run_ui("--device", "tab", "rotate", "0", STUB_SERIAL="emulator-5558", **attached)
        self.assertEqual(0, r.returncode, r.stderr)
        self.write_config(devices={"a": "avd:Pixel_8", "phone": "emulator-5556"})
        r = self.run_ui("--device", "phone", "claim", STUB_SERIAL="emulator-5556", **attached)
        self.assertEqual(0, r.returncode, "listed by its serial, so the other entry is not asked about: " + r.stderr)
        self.write_config(devices={"a": "avd:Pixel_8", "phone": "PHYS123", "tab": "avd:Tab"}, managedDevices=["a"])
        # It still says so when it matters: this one may not be on the list, or may be the managed emulator.
        unnamed = "Pixel_8 is running, but nothing on its command line says which"
        self.assertSaid(self.run_ui("--serial", "emulator-5554", "dump", STUB_SERIAL="emulator-5554", **attached), unnamed)
        self.write_config(devices={"a": "avd:Pixel_8", "phone": "emulator-5554"}, managedDevices=["a"])
        self.assertSaid(self.run_ui("--device", "phone", "rotate", "1", STUB_SERIAL="emulator-5554", **attached), unnamed)
        self.write_config(devices={"a": "avd:Pixel_8", "phone": "PHYS123", "tab": "avd:Tab"})
        r = self.run_ui("--serial", "PHYS777", "dump", STUB_SERIAL="PHYS777", **attached)
        self.assertSaid(r, "refusing PHYS777")


if __name__ == "__main__":
    unittest.main()
