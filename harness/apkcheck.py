#!/usr/bin/env python3
"""What a computer can tell about a release APK without a device (SKILL.md R14 and the publication gate).

    apkcheck.py app/build/outputs/apk/release/app-release.apk

Exit 0 when nothing it reads is wrong, 1 when something is, 2 when it could not tell: a file it cannot
read, an .aab, a zip that is not an APK, a library that is not an ELF file, or native code that lives in
another APK of the same release. When it finds both, 1 wins and both are printed.

- **16 KB pages**, for every .so under lib/arm64-v8a and lib/x86_64: each ELF LOAD segment aligned to
  16384 or more and, when the library is stored uncompressed, its data at a multiple of 16384 in the zip.
- **A build that must not ship**: android:debuggable or android:testOnly.
- **For you to compare**: versionCode with the highest one shipped, and targetSdkVersion with the level
  Google Play asks for today. That level changes every year, so it is not written here: open the page in
  references/play-store.md.

An .aab is not what a device installs. Build an APK from it and check that one:

    bundletool build-apks --mode=universal --bundle=app.aab --output=app.apks
    unzip app.apks -d <folder>          # and check the .apk inside

What it does not cover is printed with every answer.
"""
import argparse
import re
import struct
import sys
import zipfile
import zlib

PAGE = 16384
CHECKED = ("arm64-v8a", "x86_64")
COUNTERPART = {"armeabi": "arm64-v8a", "armeabi-v7a": "arm64-v8a", "x86": "x86_64"}
NOT_COVERED = ("Not covered: RELRO, which the 16 KB page also asks for (APK Analyzer shows it); code that "
               "assumes 4 KB pages, which only a run on a 16 KB device shows; libraries loaded from outside "
               "lib/; who signed it (`apksigner verify --print-certs`).")

# Android finds a manifest attribute by its resource id, not by its name, which some tools blank.
# The ids are public and fixed (`aapt2 dump resources android.jar`).
DEBUGGABLE, TEST_ONLY = 0x0101000F, 0x01010272
VERSION_CODE, MIN_SDK, TARGET_SDK = 0x0101021B, 0x0101020C, 0x01010270
NAME, VALUE = 0x01010003, 0x01010024
SPLIT_REQUIRED, REQUIRED_SPLIT_TYPES = 0x01010591, 0x0101064E


class Unreadable(Exception):
    pass


def refuse(message):
    print(f"COULD NOT TELL: {message}", file=sys.stderr)
    raise SystemExit(2)


# ── native code ─────────────────────────────────────────────────────────────────────────────────────
def load_alignments(zf, info):
    """p_align of every LOAD segment. Only the headers are read: a library can be 100 MB."""
    with zf.open(info) as fh:
        head = fh.read(64)
        if len(head) < 64 or head[:4] != b"\x7fELF":
            raise Unreadable("not an ELF file")
        if head[4:6] != b"\x02\x01":
            raise Unreadable("not a 64-bit little-endian ELF file")
        table, = struct.unpack_from("<Q", head, 32)
        size, count = struct.unpack_from("<HH", head, 54)
        end = table + size * count
        if size < 56 or table < 64 or end > info.file_size:
            raise Unreadable("its ELF program headers are broken")
        data = head + fh.read(end - 64)
    if len(data) < end:
        raise Unreadable("it ends before its ELF program headers do")
    rows = [table + size * i for i in range(count)]
    aligns = [struct.unpack_from("<Q", data, at + 48)[0] for at in rows
              if struct.unpack_from("<I", data, at)[0] == 1]
    if not aligns:
        raise Unreadable("it has no LOAD segment")
    return aligns


def data_offset(raw, info):
    """Where the entry's bytes start. From the LOCAL header: zipalign pads there, and the central
    directory's copy of the extra field may have another length."""
    raw.seek(info.header_offset)
    head = raw.read(30)
    if len(head) < 30 or head[:4] != b"PK\x03\x04":
        raise Unreadable("its local zip header is broken")
    return info.header_offset + 30 + sum(struct.unpack_from("<HH", head, 26))


def check_native(zf, raw, problems, unknown):
    """→ {abi: number of libraries}"""
    abis = {}
    for info in zf.infolist():
        m = re.match(r"lib/([^/]+)/.+\.so$", info.filename)
        if not m:
            continue
        abis[m.group(1)] = abis.get(m.group(1), 0) + 1
        if m.group(1) not in CHECKED:
            continue
        try:
            low = min(load_alignments(zf, info))
            if low < PAGE:
                problems.append(f"{info.filename}: a LOAD segment is aligned to {low}, it needs {PAGE}. Rebuild "
                                "it (NDK r28 does it by default) or update the SDK that ships it")
            if info.compress_type == zipfile.ZIP_STORED:
                off = data_offset(raw, info) % PAGE
                if off:
                    problems.append(f"{info.filename}: stored uncompressed {off} bytes past a {PAGE} boundary of the "
                                    "zip. Package it with AGP 8.5.1 or later, or `zipalign -P 16 4` before signing")
        except (Unreadable, zipfile.BadZipFile, zlib.error, EOFError, OSError, RuntimeError) as e:
            unknown.append(f"{info.filename}: {e}")
    for abi in sorted(set(abis) - set(CHECKED)):
        if abi not in COUNTERPART:
            unknown.append(f"lib/{abi}: this script checks only {' and '.join(CHECKED)}")
        elif COUNTERPART[abi] not in abis:
            # Not a problem by itself: Google Play judges the whole release, and this can be one of
            # several APKs, one per ABI.
            unknown.append(f"lib/{abi} is here and lib/{COUNTERPART[abi]} is not. If this is the only APK of the "
                           "release, Google Play does not take it; if there is one per ABI, check the 64-bit one")
    return abis


# ── the manifest ────────────────────────────────────────────────────────────────────────────────────
def pool_strings(data, at, header):
    count, _, flags, start = struct.unpack_from("<IIII", data, at + 8)
    utf8, out = flags & 0x100, []

    def length(p):
        """One unit, or two when the top bit of the first is set."""
        if utf8:
            n = data[p]
            return (((n & 0x7F) << 8) | data[p + 1], p + 2) if n & 0x80 else (n, p + 1)
        n, = struct.unpack_from("<H", data, p)
        if n & 0x8000:
            return ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p + 2)[0], p + 4
        return n, p + 2

    for i in range(count):
        p = at + start + struct.unpack_from("<I", data, at + header + 4 * i)[0]
        n, p = length(p)
        if utf8:
            n, p = length(p)                    # characters first, then bytes
            out.append(data[p:p + n].decode("utf-8", "replace"))
        else:
            out.append(data[p:p + 2 * n].decode("utf-16-le", "replace"))
    return out


def read_manifest(data):
    """Android's binary XML → [(element, {resource id, or name when it has none: value})].
    A value is an int, a bool or a str; a resource reference is None: what it points to is not here."""
    strings, ids, elements = [], [], []
    try:
        _, at, end = struct.unpack_from("<HHI", data, 0)
        while at < end:
            kind, header, size = struct.unpack_from("<HHI", data, at)
            if size < 8 or at + size > end:
                raise Unreadable("a chunk has an impossible size")
            if kind == 0x0001:
                strings = pool_strings(data, at, header)
            elif kind == 0x0180:
                ids = struct.unpack_from(f"<{(size - header) // 4}I", data, at + header)
            elif kind == 0x0102:
                name, first, step, count = struct.unpack_from("<IHHH", data, at + header + 4)
                attrs = {}
                for i in range(count):
                    row = at + header + first + step * i
                    key, _, _, _, typ, value = struct.unpack_from("<IIHBBI", data, row + 4)
                    attrs[(ids[key] if key < len(ids) else 0) or strings[key]] = (
                        strings[value] if typ == 0x03 else value != 0 if typ == 0x12
                        else value if 0x10 <= typ <= 0x1F else None)
                elements.append((strings[name], attrs))
            at += size
    except (struct.error, IndexError) as e:
        raise Unreadable(f"it is broken ({e})")
    if not elements or elements[0][0] != "manifest":
        raise Unreadable("it does not start with <manifest>")
    if not any(name == "application" for name, _ in elements):
        # Measured: 296 APKs and 953 splits all have one. Without it "not debuggable" would be made up.
        raise Unreadable("it has no <application>")
    return elements


def check_manifest(elements, problems, unknown):
    """→ (lines to print, the split's name or "", whether other APKs of the release are required)"""
    def attr(element, key):
        return next((a[key] for name, a in elements if name == element and key in a), "")

    split = attr("manifest", "split")
    # The list says which splits are missing (base__abi, base__density, camera__module) and the flags only
    # that some are. A density split holds images: an app with no native code asks for that one alone.
    types = str(attr("manifest", REQUIRED_SPLIT_TYPES) or "")
    needs_splits = (any(not t.endswith("__density") for t in types.split(",")) if types
                    else any(a.get(SPLIT_REQUIRED) or (a.get(NAME) == "com.android.vending.splits.required"
                                                       and a.get(VALUE)) for _, a in elements))
    if split:
        # A split does not repeat the base's flags: "debuggable is off" read from one would be made up.
        return [f"{attr('manifest', 'package')}, split {split}: what the manifest says of the app is in the "
                "base APK. Check that one too"], split, needs_splits

    for key, name, why in ((DEBUGGABLE, "debuggable", "a debug build, not the one to ship"),
                           (TEST_ONLY, "testOnly", "Google Play does not take it and only adb installs it. "
                            "Android Studio's Run button sets it: build the release variant")):
        value = attr("application", key)
        if value is None or isinstance(value, str) and value:
            unknown.append(f"android:{name} is not written as true or false in the manifest")
        elif value:
            problems.append(f"android:{name} is true: {why}")
    lines = []
    for element, key, name in (("manifest", VERSION_CODE, "versionCode"), ("uses-sdk", TARGET_SDK, "targetSdkVersion")):
        value = attr(element, key)
        if value == "" and key == TARGET_SDK:
            value = attr("uses-sdk", MIN_SDK)               # what Android itself falls back to
            value = 1 if value == "" else value
            name += " not set, so Android takes minSdkVersion"
        if isinstance(value, int):
            lines.append(f"{name} {value}")
        else:
            unknown.append(f"{name}: " + (f"{value!r} is not a number" if value else "the manifest has no number for it"))
    return [f"{attr('manifest', 'package')}: " + ", ".join(lines)
            + ". Compare them with the last release and with references/play-store.md"], "", needs_splits


# ── the answer ──────────────────────────────────────────────────────────────────────────────────────
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("apk")
    path = p.parse_args().apk
    problems, unknown = [], []
    try:
        with open(path, "rb") as raw, zipfile.ZipFile(raw) as zf:
            names = set(zf.namelist())
            if "BundleConfig.pb" in names or "base/manifest/AndroidManifest.xml" in names:
                refuse(f"{path} is an app bundle (.aab), and a device never installs one. Build an APK from it with "
                       "`bundletool build-apks --mode=universal` and check that (see --help)")
            if "AndroidManifest.xml" not in names:
                refuse(f"{path} is a zip but not an APK: it has no AndroidManifest.xml at its root. An .apks or "
                       ".xapk file is a zip of APKs: unzip it and check those")
            manifest = zf.read("AndroidManifest.xml")
            if manifest[:4] != b"\x03\x00\x08\x00":
                refuse(f"{path} is not an APK: its AndroidManifest.xml is not Android's binary XML (an .aar keeps "
                       "it as text)")
            abis = check_native(zf, raw, problems, unknown)
    except (OSError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, ValueError, struct.error) as e:
        refuse(f"cannot read {path}: {getattr(e, 'strerror', None) or e}")
    lines, split, needs_splits = [], "", False
    try:
        lines, split, needs_splits = check_manifest(read_manifest(manifest), problems, unknown)
    except Unreadable as e:
        unknown.append(f"AndroidManifest.xml: {e}, so debuggable, testOnly and the versions were not read")

    for line in lines:
        print(line)
    if abis:
        print("native code: " + ", ".join(f"{abi} ({n})" for abi, n in sorted(abis.items()))
              + f". Checked for 16 KB pages: {' and '.join(CHECKED)}")
    elif split or needs_splits:
        unknown.append("no native code in this APK, and it is one of several that install together. Check the ABI "
                       "split (split_config.arm64_v8a.apk or similar), or a universal APK")
    else:
        print("no native code: no .so under lib/, so 16 KB pages ask nothing of it")
    for line in problems:
        print(f"PROBLEM: {line}")
    for line in unknown:
        print(f"COULD NOT TELL: {line}")
    if not problems and not unknown:
        print("OK: nothing wrong in what this script reads")
    print(NOT_COVERED)
    sys.exit(1 if problems else 2 if unknown else 0)


if __name__ == "__main__":
    main()
