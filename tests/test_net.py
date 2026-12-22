"""net.sh's contract: a network state is only reported when it was proved, and from the app's side."""
import http.server
import os
import socketserver
import ssl
import threading
import unittest

from harness import Case, PKG

# A private CA and what it signed, valid until 2120, all for one throwaway key: `ssl` cannot make a
# certificate, and the tests may not depend on an `openssl` command. They protect nothing.
TEST_KEY = """\
-----BEGIN PRIVATE KEY-----
MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQgv7x9BR3RVFv0DROH
CdklMyI/BohfVO2/YB6zt+e5ujmhRANCAASQXqnUHkjizxcUJnmTI8kntyF1mfVJ
e1u5FVf7VSD4+2SkGuEp1qyjTyxloSBIjFDFkh3cej53MSAGtaUeI7qd
-----END PRIVATE KEY-----
"""
TEST_CA = """\
-----BEGIN CERTIFICATE-----
MIIBcTCCARagAwIBAgIUfoRs1YLKOnsKN7n4oJmmwZQg5hswCgYIKoZIzj0EAwIw
FTETMBEGA1UEAwwKUUEgdGVzdCBDQTAgFw0yMDAxMDEwMDAwMDBaGA8yMTIwMDEw
MTAwMDAwMFowFTETMBEGA1UEAwwKUUEgdGVzdCBDQTBZMBMGByqGSM49AgEGCCqG
SM49AwEHA0IABGcQV0i3t4UvD3yZEPbY8lpckb2EMhbxk1W5c7xJgSduIMkupbKU
epw2YxtKyj5THO4yVRjGL7fAtBpkNfYIKsGjQjBAMB0GA1UdDgQWBBRUyjC4hnRy
0UvQxuT/Pe57orEM2jAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwICBDAK
BggqhkjOPQQDAgNJADBGAiEAvmey3xs5DMXEXNLw26L2SOw0cnO22fbGLy4cCjQi
VEYCIQDYZz+0s0VNd4YRZ6GHTVlpizCGKs8ZOmUfxx4iyAQ2Yw==
-----END CERTIFICATE-----
"""
CERTS = {
    "127.0.0.1": """\
-----BEGIN CERTIFICATE-----
MIIBRzCB76ADAgECAhR7iZhRLfLdGEnVh6SFVCYigmDRpjAKBggqhkjOPQQDAjAV
MRMwEQYDVQQDDApRQSB0ZXN0IENBMCAXDTIwMDEwMTAwMDAwMFoYDzIxMjAwMTAx
MDAwMDAwWjAPMQ0wCwYDVQQDDARnb29kMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcD
QgAEkF6p1B5I4s8XFCZ5kyPJJ7chdZn1SXtbuRVX+1Ug+PtkpBrhKdaso08sZaEg
SIxQxZId3Ho+dzEgBrWlHiO6naMhMB8wDwYDVR0RBAgwBocEfwAAATAMBgNVHRMB
Af8EAjAAMAoGCCqGSM49BAMCA0cAMEQCIDGs7i2gUt9X/UbLlA+koL/11lObRNZb
xPErTqMBfSG7AiBJbssbmMGaaLhcNFUs0ZEassHbYIlVSmax2tXvbFiOiw==
-----END CERTIFICATE-----
""",
    "expired in 2021": """\
-----BEGIN CERTIFICATE-----
MIIBSDCB8KADAgECAhRIgxL6ZJ47A8sNgm8r+DyKNytBDTAKBggqhkjOPQQDAjAV
MRMwEQYDVQQDDApRQSB0ZXN0IENBMB4XDTIwMDEwMTAwMDAwMFoXDTIxMDEwMTAw
MDAwMFowEjEQMA4GA1UEAwwHZXhwaXJlZDBZMBMGByqGSM49AgEGCCqGSM49AwEH
A0IABJBeqdQeSOLPFxQmeZMjySe3IXWZ9Ul7W7kVV/tVIPj7ZKQa4SnWrKNPLGWh
IEiMUMWSHdx6PncxIAa1pR4jup2jITAfMA8GA1UdEQQIMAaHBH8AAAEwDAYDVR0T
AQH/BAIwADAKBggqhkjOPQQDAgNHADBEAiAVwKTSnvYouP0ZcMerdXDmAW+Ejbo/
ZjgOIFJ/0lXYmgIgWe7nPUUJ9zw0jL9wH+wcPkGvQ51ZCOxbBBKIihhLLDU=
-----END CERTIFICATE-----
""",
    "for other.test": """\
-----BEGIN CERTIFICATE-----
MIIBTzCB9qADAgECAhRNXtFWhTZDbps8jNo9jbTVkOnSbTAKBggqhkjOPQQDAjAV
MRMwEQYDVQQDDApRQSB0ZXN0IENBMCAXDTIwMDEwMTAwMDAwMFoYDzIxMjAwMTAx
MDAwMDAwWjAQMQ4wDAYDVQQDDAVvdGhlcjBZMBMGByqGSM49AgEGCCqGSM49AwEH
A0IABJBeqdQeSOLPFxQmeZMjySe3IXWZ9Ul7W7kVV/tVIPj7ZKQa4SnWrKNPLGWh
IEiMUMWSHdx6PncxIAa1pR4jup2jJzAlMBUGA1UdEQQOMAyCCm90aGVyLnRlc3Qw
DAYDVR0TAQH/BAIwADAKBggqhkjOPQQDAgNIADBFAiEAzqC4uel8C2/8ANas2L5v
tRSXQFNxCD5RYUtNqmsgyvUCIAYp2xbUbUGlZZA4EKYYaz48NNS3V3CtShjWlaN3
2yhb
-----END CERTIFICATE-----
""",
}


class Quiet(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


class QuietServer(socketserver.TCPServer):         # HTTPServer looks the host up in DNS first (fake_server.py)
    def handle_error(self, *args):                 # a client that refuses the certificate is the test
        pass


class Reach(Case):
    def test_an_open_port_that_answers_no_http_is_not_a_server(self):
        # Measured on API 37: a dangling `adb reverse` takes the connection and exits 0.
        r = self.run_net("reach", STUB_NC_EXIT=0, STUB_HTTP="")
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "answers no HTTP")

    def test_the_http_status_is_reported_whatever_it_is(self):
        r = self.run_net("reach", STUB_NC_EXIT=0, STUB_HTTP="HTTP/1.0 401 Unauthorized")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertSaid(r, "HTTP 401 from the server")

    def test_a_percent_in_the_path_reaches_the_server_as_written(self):
        # The path goes through the device's `printf`: `/a%20b` was read as a format and arrived mangled.
        r = self.run_net("reach", "http://10.0.2.2:18099/a%20b", STUB_NC_EXIT=0, STUB_HTTP="HTTP/1.0 200 OK")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertEqual(1, len([c for c in self.adb_calls() if "GET /a%%20b HTTP/1.1" in c]), self.adb_calls())

    def test_a_host_that_is_not_a_host_never_reaches_the_devices_shell(self):
        # The host goes into a command the device's shell parses: a typo with a `;` in it would run.
        r = self.run_net("reach", "http://10.0.2.2;reboot/x", STUB_NC_EXIT=0)
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertEqual([], [c for c in self.adb_calls() if "reboot" in c])

    def test_help_needs_no_device(self):
        r = self.run_net("--help", STUB_STATE="none")
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertSaid(r, "net.sh off")
        self.assertEqual([], self.adb_calls())

    def test_a_config_that_is_not_json_says_so(self):
        with open(self.config_path, "w") as fh:
            fh.write("{not json")
        r = self.run_net("status")
        self.assertNotEqual(0, r.returncode)
        self.assertSaid(r, "not valid JSON")
        self.assertNotIn("Traceback", r.stderr)

    def test_a_refused_connection_says_the_computer_proves_nothing(self):
        r = self.run_net("reach", STUB_NC_EXIT=1)
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "cannot connect")
        self.assertSaid(r, "The computer reaching it proves nothing")

    def test_without_nc_it_says_it_could_not_check(self):
        r = self.run_net("reach", STUB_NC="no")
        self.assertEqual(2, r.returncode, "2 is 'could not check', not 'unreachable'")
        self.assertSaid(r, "not the same as unreachable")

    def test_an_adb_that_stops_answering_is_not_a_server_that_cannot_be_reached(self):
        for at in ("command -v nc", "nc -w", "printf"):
            with self.subTest(at):
                if os.path.exists(os.path.join(self.dir, "device_state.json")):
                    os.remove(os.path.join(self.dir, "device_state.json"))
                r = self.run_net("reach", STUB_LOST_AT=at, STUB_HTTP="HTTP/1.0 200 OK")
                self.assertEqual(2, r.returncode, f"2 is 'could not check'\n{r.stdout}{r.stderr}")
                self.assertSaid(r, "adb stopped answering")

    def test_a_status_that_was_read_counts_even_when_nc_ends_badly(self):
        # `set -e` ended the script on that assignment: exit 1 and not a word.
        r = self.run_net("reach", STUB_HTTP="HTTP/1.1 200 OK", STUB_HTTP_EXIT=1)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "HTTP 200 from the server")

    def test_a_line_before_the_status_does_not_hide_it(self):
        r = self.run_net("reach", STUB_HTTP="WARNING: linker: unused DT entry\nHTTP/1.1 200 OK")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)

    def test_a_server_gone_between_the_two_probes_says_what_it_said(self):
        r = self.run_net("reach", STUB_HTTP="nc: connect: Connection refused", STUB_HTTP_EXIT=1)
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "answers no HTTP")
        self.assertSaid(r, "Connection refused")


class ReachOverHttps(Case):
    """The device has no TLS client, so this computer checks — and its trust store is not the app's."""

    def reach(self, cert, **over):
        paths = {}
        for name, text in (("key", TEST_KEY), ("cert", CERTS[cert]), ("ca", TEST_CA)):
            paths[name] = os.path.join(self.dir, name + ".pem")
            with open(paths[name], "w") as fh:
                fh.write(text)
        server = QuietServer(("127.0.0.1", 0), Quiet)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(paths["cert"], paths["key"])
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        if over.pop("trusted", False):
            # Not SSL_CERT_FILE: macOS's own python3 is built on LibreSSL, which ignores it (measured).
            with open(os.path.join(self.dir, "sitecustomize.py"), "w") as fh:
                fh.write("import ssl\nknown = ssl.SSLContext.load_default_certs\n"
                         "def load(self, *args):\n    known(self, *args)\n"
                         f"    self.load_verify_locations({paths['ca']!r})\n"
                         "ssl.SSLContext.load_default_certs = load\n")
            over["PYTHONPATH"] = self.dir
        return self.run_net("reach", f"https://127.0.0.1:{server.server_address[1]}/", no_proxy="*", **over)

    def test_a_server_this_computer_trusts_is_reachable(self):
        r = self.reach("127.0.0.1", trusted=True)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "TLS+HTTP 204, checked from THIS COMPUTER")
        self.assertNotIn("NOT PROVEN", r.stdout + r.stderr)

    def test_a_private_ca_this_computer_does_not_know_is_not_a_broken_server(self):
        # The debug build can trust a CA this computer has never heard of; `reach` closed the gate on it.
        r = self.reach("127.0.0.1")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "TLS+HTTP 204")
        self.assertSaid(r, "NOT PROVEN for the app")
        self.assertSaid(r, "intermediate")

    def test_an_expired_or_misnamed_certificate_is_the_servers_fault_whoever_signed_it(self):
        for cert, why in (("expired in 2021", "expired"), ("for other.test", "not valid for '127.0.0.1'")):
            for trusted in (True, False):
                with self.subTest(cert, trusted=trusted):
                    r = self.reach(cert, trusted=trusted)
                    self.assertEqual(1, r.returncode, r.stdout + r.stderr)
                    self.assertSaid(r, why)

    def test_a_port_that_speaks_no_tls_is_not_reachable_over_https(self):
        server = QuietServer(("127.0.0.1", 0), Quiet)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        r = self.run_net("reach", f"https://127.0.0.1:{server.server_address[1]}/", no_proxy="*")
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "An open port is not the server answering")


class BlamingTheApp(Case):
    """R8: "I could not check" must never be reported as "the app cannot reach it"."""

    def test_a_runas_context_that_resolves_nothing_is_not_proven(self):
        # Measured on an API 37 emulator: `run-as` resolved no name at all — a control name failed
        # exactly like the test server — while the app was talking to the server the whole time.
        r = self.run_net("reach", STUB_NC_APP=1, STUB_NC_APP_ERR="nc: bad address 'qa.example.com': "
                                                                 "No address associated with hostname",
                         STUB_NC_CONTROL=1, STUB_NC_EXIT=0, STUB_HTTP="HTTP/1.1 200 OK")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "NOT PROVEN as the app")
        self.assertSaid(r, "the device's shell user")

    def test_an_app_that_really_is_blocked_is_still_reported(self):
        r = self.run_net("reach", STUB_NC_APP=1, STUB_NC_APP_ERR="nc: bad address 'qa.example.com': "
                                                                 "No address associated with hostname",
                         STUB_NC_CONTROL=0, STUB_NC_EXIT=0)
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "block that address")

    def test_an_app_that_is_not_installed_was_not_asked(self):
        # Setup's gate is `reach`, and it closed with exit 0 on the shell's answer: no app was there yet.
        r = self.run_net("reach", STUB_RUNAS="no", STUB_PACKAGES=PKG + ".debug", STUB_HTTP="HTTP/1.0 200 OK")
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, f"{PKG} is not installed")
        self.assertNotIn("server reachable", r.stdout)

    def test_an_app_that_is_not_debuggable_is_not_proven(self):
        r = self.run_net("reach", STUB_RUNAS="no", STUB_HTTP="HTTP/1.0 200 OK")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "NOT PROVEN as the app")
        self.assertSaid(r, "not debuggable")
        self.assertEqual([], [c for c in self.adb_calls() if "run-as" in c and "nc -w" in c],
                         "run-as cannot work on this build")

    def test_a_debuggable_app_that_answers_carries_no_such_note(self):
        r = self.run_net("reach", STUB_HTTP="HTTP/1.0 200 OK")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertNotIn("NOT PROVEN", r.stdout + r.stderr)


class LocalNetworkPermission(Case):
    """Android 17: an app that targets API 37 needs ACCESS_LOCAL_NETWORK for an address on the LAN, and
    without it the connection just times out."""

    def reach(self, url="http://192.168.1.50:8085", target=37, declared=True, granted=False, sdk=37, **over):
        permission = "android.permission.ACCESS_LOCAL_NETWORK"
        dump = (f"  Package [{PKG}] (1a2b3c):\n    versionCode=1 minSdk=26 targetSdk={target}\n"
                "    requested permissions:\n      android.permission.INTERNET\n"
                + (f"      {permission}\n" if declared else "")
                + "    install permissions:\n      android.permission.INTERNET: granted=true\n"
                + (f"    User 0: installed=true\n      runtime permissions:\n        {permission}: "
                   f"granted={str(granted).lower()}, flags=[ USER_SET]\n" if declared else ""))
        r = self.run_net("reach", url, STUB_NC_APP=1, STUB_NC_APP_ERR="nc: connect: Connection timed out",
                         STUB_NC_EXIT=0, STUB_SDK=sdk, STUB_PACKAGE_DUMP=dump, **over)
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        return r

    def test_a_block_by_android_17_is_named_not_worked_around(self):
        # The advice was `adb reverse`: everything goes green, and the app fails for every user whose
        # server is on their own network.
        for declared, word in ((True, "not granted"), (False, "not declared")):
            with self.subTest(word):
                r = self.reach(declared=declared)
                self.assertSaid(r, f"ACCESS_LOCAL_NETWORK is {word}")
                self.assertSaid(r, "a finding")

    def test_nothing_else_is_blamed_on_that_permission(self):
        # An older Android does not know the permission, so it is never granted there, and blocks nothing.
        for how in ({"target": 36}, {"sdk": 36}, {"granted": True}, {"url": "http://203.0.113.9:8085"},
                    {"url": "http://qa.example.com:8085"}):
            with self.subTest(str(how)):
                r = self.reach(**how)
                self.assertNotIn("ACCESS_LOCAL_NETWORK", r.stderr)
                self.assertSaid(r, "block that address")

    def test_other_names_resolving_is_only_said_when_one_was_asked(self):
        self.assertNotIn("resolves other names", self.reach(target=36).stderr)
        r = self.run_net("reach", STUB_NC_APP=1, STUB_NC_CONTROL=0, STUB_NC_EXIT=0,
                         STUB_NC_APP_ERR="nc: bad address 'qa.example.com': No address associated with hostname")
        self.assertSaid(r, "resolves other names")


class Offline(Case):
    def test_offline_is_proved_from_the_apps_side_too(self):
        r = self.run_net("off", STUB_AIRPLANE=1, STUB_VALIDATED="no", STUB_NC_EXIT=1)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertSaid(r, "offline (airplane_mode_on=1)")
        self.assertSaid(r, "cannot reach 10.0.2.2:18099")

    def test_a_server_the_app_still_reaches_is_not_offline(self):
        self.write_config(server={"url": "http://192.168.1.50:8085"})
        r = self.run_net("off", STUB_AIRPLANE=1, STUB_VALIDATED="no", STUB_NC_EXIT=0)
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "NOT offline for the app")

    def test_a_fake_server_on_this_computer_is_named_not_refused(self):
        self.write_config(server={"url": "http://127.0.0.1:18099"})
        r = self.run_net("off", STUB_AIRPLANE=1, STUB_VALIDATED="no", STUB_NC_EXIT=0)
        self.assertEqual(0, r.returncode, r.stderr)
        self.assertSaid(r, "relay or the fake server on this computer")

    def off(self, url, **over):
        self.write_config(server={"url": url})
        return self.run_net("off", STUB_AIRPLANE=1, STUB_VALIDATED="no", **over)

    def test_an_app_probe_that_fails_while_the_shell_connects_is_not_offline(self):
        # `run-as` can resolve no name at all, and can be blocked from an address the shell reaches (both
        # measured): its failure was printed as the proof, and the offline tests ran online.
        for url, why in (("http://qa.example.com:8085", "nc: bad address 'qa.example.com': No address "
                                                        "associated with hostname"),
                         ("http://10.0.2.2:18099", "nc: connect: Connection timed out")):
            with self.subTest(url):
                r = self.off(url, STUB_NC_APP=1, STUB_NC_APP_ERR=why, STUB_NC_CONTROL=1, STUB_NC_EXIT=0)
                self.assertEqual(1, r.returncode, r.stdout + r.stderr)
                self.assertSaid(r, "NOT PROVEN")
                self.assertNotIn("offline for the app too", r.stdout)

    def test_a_fake_server_only_the_shell_reaches_is_still_named_not_refused(self):
        r = self.off("http://127.0.0.1:18099", STUB_NC_APP=1, STUB_NC_EXIT=0)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "relay or the fake server on this computer")

    def test_adb_dying_during_the_check_is_not_proof_of_offline(self):
        for at in ("command -v nc", "nc -w"):
            with self.subTest(at):
                if os.path.exists(os.path.join(self.dir, "device_state.json")):
                    os.remove(os.path.join(self.dir, "device_state.json"))
                r = self.off("http://192.168.1.50:8085", STUB_LOST_AT=at)
                self.assertEqual(1, r.returncode, r.stdout + r.stderr)
                self.assertSaid(r, "adb stopped answering")
                self.assertNotIn("offline for the app too", r.stdout)

    def test_a_device_with_no_nc_says_it_was_not_checked(self):
        r = self.off("http://192.168.1.50:8085", STUB_NC="no")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "the device has no nc")

    def test_adb_losing_the_device_is_not_offline(self):
        r = self.run_net("off", STUB_VALIDATED="no", STUB_SETTINGS_LOST=1)
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "adb lost the device")

    def test_something_else_taking_the_network_down_is_not_offline(self):
        r = self.run_net("off", STUB_AIRPLANE=0, STUB_VALIDATED="no")
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "something else took the network down")


class Online(Case):
    def test_a_network_that_does_not_come_back_says_so_with_no_serial_set(self):
        # bash 4+ stops on `${unset#…}` under `set -u`; only the bash 5 job of CI can turn this red.
        r = self.run_net("on", STUB_VALIDATED="no", QA_NET_TIMEOUT=1)
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "network not validated after 1 s")
        self.assertNotIn("unbound", r.stderr)


class Throttle(Case):
    def test_a_throttle_sets_speed_and_latency_and_says_which(self):
        r = self.run_net("slow", "gprs", STUB_EMU="OK")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "throttled: gprs")
        sent = [c for c in self.adb_calls() if c.startswith("emu network") and "status" not in c]
        self.assertEqual(["emu network speed gprs", "emu network delay gprs"], sent)

    def test_full_takes_both_off(self):
        r = self.run_net("full", STUB_EMU="OK")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "full speed")
        sent = [c for c in self.adb_calls() if c.startswith("emu network") and "status" not in c]
        self.assertEqual(["emu network speed full", "emu network delay none"], sent)

    def test_a_full_the_emulator_refused_is_not_full_speed(self):
        r = self.run_net("full", STUB_EMU="KO: bad")
        self.assertEqual(1, r.returncode)
        self.assertNotIn("full speed", r.stdout)


class Guards(Case):
    def test_a_device_that_is_not_on_the_allow_list_is_refused(self):
        r = self.run_net("status", STUB_SERIAL="R5CT60ABCDE")
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "refusing R5CT60ABCDE")

    def test_a_throttle_the_emulator_refused_is_not_a_throttle(self):
        r = self.run_net("slow", "edge", STUB_EMU="KO: unknown network speed")
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "the emulator refused")

    def test_an_adb_that_is_not_a_file_is_refused_not_replaced(self):
        # ui.py refuses a mistyped $ADB; net.sh fell through to whatever adb was on PATH — a different
        # adb than the one the project named, and nothing said so.
        r = self.run_net("status", ADB=os.path.join(self.dir, "no-such-adb"),
                         PATH=self.dir + os.pathsep + os.environ["PATH"])
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "not a file")
        self.assertEqual([], self.adb_calls(), "the adb on PATH must not be asked instead")

    def test_an_alias_that_is_not_in_devices_is_refused(self):
        r = self.run_net("status", "--device", "tablet")
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "unknown device alias")
        self.assertEqual([], [c for c in self.adb_calls() if c.startswith("shell")])

    def test_no_device_at_all_exits_one(self):
        r = self.run_net("status", STUB_STATE="none")
        self.assertEqual(1, r.returncode)
        self.assertSaid(r, "no device reachable")


if __name__ == "__main__":
    unittest.main()
