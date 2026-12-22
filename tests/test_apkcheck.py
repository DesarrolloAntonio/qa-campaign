"""apkcheck.py's contract: a defect it can read is a problem, and what it cannot read is never an "OK".

The APKs, the ELF files and the binary manifests are built here, byte by byte. zipfile would write the
same extra field in both headers of an entry; real APKs are padded in the local one only.
"""
import os
import struct
import unittest
import zlib

from harness import Case, PKG

DEBUGGABLE, TEST_ONLY, VERSION_CODE = 0x0101000F, 0x01010272, 0x0101021B
MIN_SDK, TARGET_SDK, SPLIT_REQUIRED, REQUIRED_SPLIT_TYPES = 0x0101020C, 0x01010270, 0x01010591, 0x0101064E
NAME, VALUE = 0x01010003, 0x01010024
ARM = "lib/arm64-v8a/libfoo.so"


class Ref(int):
    """An attribute that points to a resource (`@bool/debug`)."""


def elf(*aligns, bits=2, count=None):
    """A 64-bit library: one LOAD segment per alignment, and a note segment that must not count."""
    rows = [struct.pack("<IIQQQQQQ", 4, 4, 0, 0, 0, 0, 0, 4)]
    rows += [struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, 0, 0, a) for a in aligns]
    head = b"\x7fELF" + bytes([bits, 1, 1]) + bytes(9)
    head += struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 64, 0, 0, 64, 56, count or len(rows), 64, 0, 0)
    return head + b"".join(rows) + b"code" * 50


def chunk(kind, header, body):
    return struct.pack("<HHI", kind, 8 + len(header), 8 + len(header) + len(body)) + header + body


def axml(elements, utf8=False, names=True):
    """Android binary XML. `elements` is [(name, {resource id or plain name: value})]."""
    ids = sorted({k for _, attrs in elements for k in attrs if isinstance(k, int)})
    strings = [f"attr{i:x}" if names else "" for i in ids]

    def ref(s):
        if s not in strings[len(ids):]:
            strings.append(s)
        return strings.index(s, len(ids))

    body = b""
    for name, attrs in elements:
        rows = b""
        for key, value in attrs.items():
            typ, data = ((0x01, value) if isinstance(value, Ref) else (0x12, 0xFFFFFFFF if value else 0)
                         if isinstance(value, bool) else (0x10, value) if isinstance(value, int) else (0x03, ref(value)))
            rows += struct.pack("<IIIHBBI", 0xFFFFFFFF, ids.index(key) if isinstance(key, int) else ref(key),
                                0xFFFFFFFF, 8, 0, typ, data)
        node = struct.pack("<IIHHHHHH", 0xFFFFFFFF, ref(name), 20, 20, len(attrs), 0, 0, 0)
        body += chunk(0x0102, struct.pack("<II", 1, 0xFFFFFFFF), node + rows)
    blob, offsets = b"", []
    for s in strings:
        offsets.append(len(blob))
        blob += (bytes([len(s), len(s.encode())]) + s.encode() + b"\0" if utf8
                 else struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\0\0")
    blob += bytes(-len(blob) % 4)
    pool = chunk(0x0001, struct.pack("<IIIII", len(strings), 0, 0x100 if utf8 else 0, 28 + 4 * len(strings), 0),
                 struct.pack(f"<{len(strings)}I", *offsets) + blob)
    return chunk(0x0003, b"", pool + chunk(0x0180, b"", struct.pack(f"<{len(ids)}I", *ids)) + body)


def manifest(root=None, app=None, sdk=None, more=(), **how):
    return axml([("manifest", {"package": PKG, VERSION_CODE: 4200, **(root or {})}),
                 ("uses-sdk", {MIN_SDK: 24, TARGET_SDK: 36} if sdk is None else sdk),
                 ("application", app or {}), *more], **how)


def zipped(*entries):
    """[(name, data, past)]: `past` is how many bytes after a 16384 boundary the data starts,
    or None to compress it."""
    out, central = b"", b""
    for name, data, past in entries:
        raw = data
        if past is None:
            c = zlib.compressobj(9, zlib.DEFLATED, -15)
            raw = c.compress(data) + c.flush()
        pad = 0 if past is None else (past - (len(out) + 30 + len(name))) % 16384
        common = struct.pack("<HHHHHIII", 20, 0, 0 if past is not None else 8, 0, 0x21, zlib.crc32(data), len(raw), len(data))
        central += (b"PK\x01\x02" + struct.pack("<H", 20) + common + struct.pack("<HHHHHII", len(name), 0, 0, 0, 0, 0, len(out))
                    + name.encode())
        out += b"PK\x03\x04" + common + struct.pack("<HH", len(name), pad) + name.encode() + bytes(pad) + raw
    end = struct.pack("<HHHHIIH", 0, 0, len(entries), len(entries), len(central), len(out), 0)
    return out + central + b"PK\x05\x06" + end


class ApkCheck(Case):
    def check(self, *entries, xml=None, name="app.apk"):
        return self.check_bytes(zipped(("AndroidManifest.xml", manifest() if xml is None else xml, None), *entries), name)

    def check_bytes(self, data, name="app.apk"):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as fh:
            fh.write(data)
        return self.run_apkcheck(path)

    def assertAnswer(self, code, r, *said):
        self.assertEqual(code, r.returncode, r.stdout + r.stderr)
        for text in said:
            self.assertSaid(r, text)
        if code:
            self.assertNotIn("OK:", r.stdout)

    # ── 16 KB pages ────────────────────────────────────────────────────────────────────────────────
    def test_a_library_ready_for_16_kb_is_ok(self):
        r = self.check((ARM, elf(16384, 65536), 0), ("lib/x86_64/libfoo.so", elf(16384), 0))
        self.assertAnswer(0, r, "OK:", "arm64-v8a (1), x86_64 (1)")

    def test_a_4_kb_library_is_a_problem(self):
        self.assertAnswer(1, self.check((ARM, elf(4096), 0)), f"PROBLEM: {ARM}: a LOAD segment is aligned to 4096")

    def test_one_4_kb_segment_among_good_ones_is_a_problem(self):
        self.assertAnswer(1, self.check((ARM, elf(16384, 4096), 0)), "aligned to 4096")

    def test_a_4_kb_library_for_x86_64_is_a_problem(self):
        r = self.check((ARM, elf(16384), 0), ("lib/x86_64/libfoo.so", elf(4096), 0))
        self.assertAnswer(1, r, "PROBLEM: lib/x86_64/libfoo.so")

    def test_a_4_kb_library_only_for_32_bit_is_not_a_problem(self):
        r = self.check((ARM, elf(16384), 0), ("lib/armeabi-v7a/libfoo.so", elf(4096, bits=1), 4096))
        self.assertAnswer(0, r, "OK:")

    def test_a_stored_library_off_the_16_kb_boundary_is_a_problem(self):
        # The library itself is right: only its place in the zip is wrong.
        self.assertAnswer(1, self.check((ARM, elf(16384), 4096)), "stored uncompressed 4096 bytes past a 16384 boundary")

    def test_a_compressed_library_can_start_anywhere_in_the_zip(self):
        self.assertAnswer(0, self.check((ARM, elf(16384), None)), "OK:")

    def test_a_compressed_4_kb_library_is_still_a_problem(self):
        self.assertAnswer(1, self.check((ARM, elf(4096), None)), "aligned to 4096")

    # ── what it could not tell is not an OK ────────────────────────────────────────────────────────
    def test_an_app_without_native_code_says_so(self):
        self.assertAnswer(0, self.check(), "no native code", "OK:")

    def test_native_code_only_for_32_bit_is_not_an_ok(self):
        r = self.check(("lib/armeabi-v7a/libfoo.so", elf(4096, bits=1), 0))
        self.assertAnswer(2, r, "lib/armeabi-v7a is here and lib/arm64-v8a is not")
        self.assertNotIn("no native code", r.stdout)

    def test_an_abi_it_does_not_check_is_not_an_ok(self):
        self.assertAnswer(2, self.check(("lib/riscv64/libfoo.so", elf(4096), 0)), "lib/riscv64: this script checks only")

    def test_a_library_it_cannot_read_is_not_an_ok(self):
        for why, data in (("not an ELF file", b"x" * 500), ("not an ELF file", b""),
                          ("not a 64-bit", elf(16384, bits=1)), ("no LOAD segment", elf()),
                          ("program headers are broken", elf(16384, count=900))):
            with self.subTest(why):
                self.assertAnswer(2, self.check((ARM, data, 0)), f"COULD NOT TELL: {ARM}", why)

    def test_a_problem_is_still_a_problem_beside_a_library_it_cannot_read(self):
        r = self.check((ARM, elf(4096), 0), ("lib/arm64-v8a/libbar.so", b"x" * 500, 0))
        self.assertAnswer(1, r, f"PROBLEM: {ARM}", "COULD NOT TELL: lib/arm64-v8a/libbar.so")

    def test_a_base_apk_whose_libraries_are_in_a_split_is_not_an_ok(self):
        # What `adb pull` of an app installed from Google Play gives: base.apk, with no lib/ at all.
        for how in ({"root": {SPLIT_REQUIRED: True}}, {"root": {REQUIRED_SPLIT_TYPES: "base__abi"}},
                    {"more": [("meta-data", {NAME: "com.android.vending.splits.required", VALUE: True})]}):
            with self.subTest(how):
                self.assertAnswer(2, self.check(xml=manifest(**how)), "one of several that install together")

    def test_a_base_apk_that_only_misses_its_images_has_no_native_code(self):
        # What bundletool writes for an app with no native code: the flag is set, and the list says for what.
        flag = {"more": [("meta-data", {NAME: "com.android.vending.splits.required", VALUE: True})]}
        r = self.check(xml=manifest({REQUIRED_SPLIT_TYPES: "base__density"}, **flag))
        self.assertAnswer(0, r, "no native code: no .so under lib/", "OK:")
        for types in ("base__abi,base__density", "base__density,camera__module"):
            with self.subTest(types):
                self.assertAnswer(2, self.check(xml=manifest({REQUIRED_SPLIT_TYPES: types}, **flag)),
                                  "one of several that install together")

    def test_a_split_does_not_vouch_for_the_app(self):
        # A split carries neither debuggable nor targetSdkVersion: they are the base APK's to say.
        r = self.check((ARM, elf(16384), 0), xml=manifest({"split": "config.arm64_v8a"}, sdk={}))
        self.assertAnswer(0, r, "split config.arm64_v8a", "in the base APK")
        self.assertNotIn("targetSdkVersion", r.stdout)

    # ── the manifest ───────────────────────────────────────────────────────────────────────────────
    def test_a_debuggable_build_is_a_problem(self):
        self.assertAnswer(1, self.check(xml=manifest(app={DEBUGGABLE: True})), "PROBLEM: android:debuggable is true")
        self.assertAnswer(0, self.check(xml=manifest(app={DEBUGGABLE: False})), "OK:")

    def test_a_test_only_build_is_a_problem(self):
        self.assertAnswer(1, self.check(xml=manifest(app={TEST_ONLY: True})), "PROBLEM: android:testOnly is true")

    def test_an_attribute_is_found_by_its_id_when_its_name_is_blank(self):
        for utf8 in (False, True):
            with self.subTest(utf8=utf8):
                r = self.check(xml=manifest(app={DEBUGGABLE: True}, names=False, utf8=utf8))
                self.assertAnswer(1, r, "android:debuggable is true", f"{PKG}: versionCode 4200, targetSdkVersion 36")

    def test_a_debuggable_that_points_to_a_resource_is_not_an_ok(self):
        r = self.check(xml=manifest(app={DEBUGGABLE: Ref(0x7F050001)}))
        self.assertAnswer(2, r, "android:debuggable is not written as true or false")

    def test_a_target_that_is_not_a_number_is_not_an_ok(self):
        self.assertAnswer(2, self.check(xml=manifest(sdk={TARGET_SDK: "NextLetter"})), "'NextLetter' is not a number")
        self.assertAnswer(2, self.check(xml=manifest(sdk={MIN_SDK: Ref(0x7F050001)})), "the manifest has no number for it")

    def test_a_missing_target_is_the_minimum_as_android_reads_it(self):
        self.assertAnswer(0, self.check(xml=manifest(sdk={MIN_SDK: 24})), "targetSdkVersion not set, so Android takes minSdkVersion 24")

    def test_a_broken_manifest_is_not_an_ok(self):
        whole = manifest()
        for name, xml in (("cut short", whole[:-10]), ("no elements", axml([])),
                          # A damaged chunk is skipped like an unknown one, and debuggable goes with it.
                          ("no application", axml([("manifest", {"package": PKG, VERSION_CODE: 4200}),
                                                   ("uses-sdk", {TARGET_SDK: 36})])),
                          ("a chunk of size 0", whole[:8] + struct.pack("<HHI", 1, 28, 0) + whole[16:])):
            with self.subTest(name):
                self.assertAnswer(2, self.check(xml=xml), "COULD NOT TELL: AndroidManifest.xml")

    # ── files that are not an APK ──────────────────────────────────────────────────────────────────
    def test_a_file_it_cannot_read_is_refused(self):
        whole = zipped(("AndroidManifest.xml", manifest(), None), (ARM, elf(16384), 0))
        for name, data in (("empty", b""), ("not a zip", b"hello" * 100), ("half a download", whole[:len(whole) // 2])):
            with self.subTest(name):
                self.assertAnswer(2, self.check_bytes(data), "COULD NOT TELL: cannot read")
        self.assertAnswer(2, self.run_apkcheck(os.path.join(self.dir, "none.apk")), "No such file")
        self.assertAnswer(2, self.run_apkcheck(self.dir), "directory")

    def test_an_app_bundle_is_refused_whatever_its_name(self):
        for name in ("app.aab", "app.apk"):
            with self.subTest(name):
                r = self.check_bytes(zipped(("BundleConfig.pb", b"x", None),
                                            ("base/manifest/AndroidManifest.xml", b"x", None)), name)
                self.assertAnswer(2, r, "app bundle (.aab)", "bundletool build-apks --mode=universal")

    def test_a_zip_that_is_not_an_apk_is_refused(self):
        self.assertAnswer(2, self.check_bytes(zipped(("splits/base-master.apk", b"x", None))), "not an APK")
        self.assertAnswer(2, self.check(xml=b'<manifest package="a.b"/>'), "is not an APK", "binary XML")

    def test_every_answer_says_what_it_does_not_cover(self):
        for code, entry in ((0, (ARM, elf(16384), 0)), (1, (ARM, elf(4096), 0)), (2, (ARM, b"x", 0))):
            with self.subTest(code):
                self.assertAnswer(code, self.check(entry), "Not covered: RELRO")


if __name__ == "__main__":
    unittest.main()
