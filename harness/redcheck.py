#!/usr/bin/env python3
"""Seen red, for real (SKILL.md R6): run one test command and say RED, GREEN or NOT RUN — from the
reports THIS run wrote, never from what was already on disk.

    redcheck.py --expect red   --test PaneBackStackTest -- ./gradlew :feature:ui:testDebugUnitTest --tests '*PaneBackStackTest' --rerun --no-build-cache
    redcheck.py --expect green --test PaneBackStackTest -- ./gradlew :feature:ui:testDebugUnitTest --tests '*PaneBackStackTest' --rerun --no-build-cache

    redcheck.py --expect red --test PaneBackStackTest \
        --break feature/ui/src/commonMain/kotlin/PaneBackStack.kt 'if (popped) return' 'if (false) return' \
        -- ./gradlew :feature:ui:testDebugUnitTest --tests '*PaneBackStackTest' --rerun --no-build-cache

Exit 0 when the result is the one you expected, 1 when it is the other colour, 2 when the test did not
run at all (a build failure, a timeout, only skipped tests, no report newer than the run, a `--test`
that named more than one class) or its answer cannot be relied on (it failed and passed on a retry, a
report of this run cannot be read, it passed but the command failed on something else), 3 when a `--break` could not be put back (the message says where the
original is).

`--test` is an identity, not a search: it matches the class, its last segment, or `Class.method`, and
every report file it was counted from is printed. A class brings its nested ones (`Foo$WhenOffline`); a
method is found with or without what the runner adds to it (`testSave()`, `testSave[jvm]`). Two different classes answering to it is a NOT RUN,
because the colour would be a mix of both; so is the same class answering red in one report file and
green in another. The full identity of a regression test is **task + report file + class + method**:
`--test` gives the last two and the printed path gives the first two, and `--reports <dir>` narrows the
search to one task or source set when a name is shared.

A report is this run's only if the command changed it **and** its own timestamp is not older than the
run (runners write one; Gradle does). That catches a file this run *touched* rather than wrote — a
restore, a sync, an editor save. It cannot catch another runner writing a fresh report for the same test
at the same time: for that, every report file counted has to agree on the colour, which is checked, and
anything else written during the run is named.

`--break FILE OLD NEW` makes the break for this run and undoes it afterwards: OLD must appear exactly
once in FILE, and the file is written back byte for byte and checked — after this script's own
`--timeout`, after Ctrl-C, and after a SIGTERM or SIGHUP. A copy of every original is written **before
the first byte changes** and its path is printed, so even a kill no handler survives (SIGKILL, or the
tool that launched this one timing out) leaves the original in `~/.qa-campaign/redcheck` (the temp folder
when the home cannot be written). A version of the file somebody saved during the run is kept there too,
and named. Give the caller a timeout above
`--timeout`, or run this in the background: whoever kills this process wins. Repeat it for a break that spans several places. Breaking and restoring by hand is where it goes
wrong: a shell loop that didn't split its file list left four files broken after a correct red, and
only a failed `cp` gave it away (measured).

Why it exists: a break that did not compile left the previous run's report on disk, and only its
unchanged time showed the "red" was never run (measured); a break re-applied after a restore came back
UP-TO-DATE twice in a row. Reading the report by hand is care; this makes it a rule.

Reports: JUnit XML (Gradle, Maven, most runners) under --reports (default: every `test-results` folder
below the working directory, and every `outputs/androidTest-results`, where tests on a device write
theirs). Only report files the command created or changed count.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import tempfile
import types
import xml.etree.ElementTree as ET


# Where the originals wait while a break is in place. A fixed folder first: a sandboxed shell and a normal
# one have different temp folders, and the run after a kill did not find the copy the first one had left.
# The temp folder is for a home that cannot be written — and is where copies used to go.
def keep_folders():
    return [os.path.expanduser("~/.qa-campaign/redcheck"), tempfile.gettempdir()]


def keep_name(path):
    return ("redcheck-" + hashlib.sha256(os.path.realpath(path).encode()).hexdigest()[:12]
            + "-" + os.path.basename(path))


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Kept:
    """One original: its bytes, the copy on disk, and every broken text this run gave the file.

    Beside the copy, `<copy>.json` says which file it is of and what the breaks looked like: a name alone
    missed the copy when the same file came back through another letter case, and could not tell a break
    still in place from work done since.
    """

    def __init__(self, path, data):
        self.path, self.data, self.broken = path, data, []
        for folder in keep_folders():
            self.copy = os.path.join(folder, keep_name(path))
            try:
                os.makedirs(folder, exist_ok=True)
                with open(self.copy, "wb") as fh:
                    fh.write(data)
                self.about()
                return
            except OSError as e:
                failed = e
        raise failed

    def about(self):
        with open(self.copy + ".json", "w") as fh:
            json.dump({"path": self.path, "broken": [digest(b) for b in self.broken]}, fh)

    def write_break(self, data):
        self.broken.append(data)
        self.about()                       # before the file: a kill can land between the two
        with open(self.path, "wb") as fh:
            fh.write(data)


def drop(copy):
    for path in (copy, copy + ".json"):
        if os.path.exists(path):
            os.remove(path)


def kept_before(path):
    """Copies earlier runs left of this file: [(copy, the hashes of its broken texts)]."""
    found = []
    for copy in (c for folder in keep_folders() for c in glob.glob(os.path.join(glob.escape(folder), "redcheck-*"))):
        if copy.endswith(".json") or ".edited-" in copy:
            continue
        try:
            with open(copy + ".json") as fh:
                about = json.load(fh)
            same = os.path.samefile(about["path"], path)
        except (OSError, ValueError, KeyError, TypeError):
            about, same = {}, False
        if same or os.path.basename(copy) == keep_name(os.path.realpath(path)):
            found.append((copy, about.get("broken", [])))
    return found


def apply_breaks(breaks):
    """Apply every --break; return the originals. Refuses — putting back what it already changed —
    unless each OLD is found exactly once.

    The copy of each original is written BEFORE anything changes: no handler runs on SIGKILL, and the
    tool that launched this one can time out and kill it — SIGTERM and SIGHUP left the source broken
    with no copy anywhere (measured).
    """
    originals = []
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(2))
    for path, _, _ in breaks or []:
        for keep, broken in kept_before(path):
            # A copy still there means an earlier run was killed with its break in place, and the copy is
            # the only original. This used to print a note and carry on: a second run with another break on
            # the same file saved the BROKEN text over the copy, "restored" that, and deleted it (measured).
            try:
                with open(keep, "rb") as was, open(path, "rb") as now:
                    was, now = was.read(), now.read()
            except OSError:
                was, now = b"", None
            if was == now:
                drop(keep)                 # put back by hand since: the copy says nothing new
                continue
            still = f"--break {path}: a copy of its original from an earlier run is still at {keep}, and the file "
            if now is None or digest(now) in broken:
                refuse(still + "is different now — that run was stopped with its break in place. Put the original "
                       f"back first (`cp {keep} {path}`, or your version control), then run this again.")
            # Restored and worked on since, as far as anyone can tell: the copy is OLDER than the file, and
            # copying it back was the advice here, over somebody's new work.
            refuse(still + "is neither that original nor that run's break: it has changed since. Look at "
                   f"`diff {keep} {path}`. If no break is left in the file, delete the copy (`rm {keep}`) and run "
                   "this again; if one is, undo it by hand and keep the rest.")
    try:
        for path, old, new in breaks or []:
            # One file, one original: `Repo.kt` and `./Repo.kt` kept as two made the second "original"
            # the already-broken text, and the restore wrote that back.
            path = os.path.realpath(path)
            if old == new:
                refuse(f"--break {path}: OLD and NEW are the same — that breaks nothing")
            if re.sub(r"\s+", "", old) == re.sub(r"\s+", "", new):
                # A break that only moves spaces compiles, runs, and leaves the test green — which reads
                # as "the test won't go red" when what happened is that nothing was mutated.
                refuse(f"--break {path}: OLD and NEW differ only in whitespace — that mutates nothing")
            if not os.path.isfile(path):
                refuse(f"--break {path}: no such file")
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
                n = data.count(old.encode())
                if n != 1:
                    refuse(f"--break {path}: OLD appears {n} times, not once — make it unique")
                kept = next((k for k in originals if os.path.samefile(k.path, path)), None)
                if kept is None:
                    kept = Kept(path, data)
                    originals.append(kept)
                    print(f"break: {path} — original kept at {kept.copy}", file=sys.stderr)
                kept.write_break(data.replace(old.encode(), new.encode(), 1))
            except OSError as e:
                refuse(f"--break {path}: could not make the break — {e.strerror or e} ({e.filename or path})")
    except BaseException:
        restore(originals)
        raise
    return originals


def refuse(message):
    """Nothing ran: exit 2, like any other NOT RUN — 1 means "the other colour"."""
    print(f"NOT RUN: {message}", file=sys.stderr)
    raise SystemExit(2)


def restore(originals):
    """Write every broken file back and check it is byte for byte the original. The copy of each
    original is kept until that check passes."""
    failed = []
    for kept in originals:
        path, data = kept.path, kept.data
        try:
            with open(path, "rb") as fh:
                now = fh.read()
        except OSError:
            now = None                     # gone, or unreadable: putting it back is what matters
        if now is not None and now != data and now not in kept.broken:
            # A run takes minutes in a tree somebody may have open: their save went with the break, and
            # "back byte for byte" was all it said.
            try:
                fd, edited = tempfile.mkstemp(prefix=os.path.basename(kept.copy) + ".edited-",
                                              dir=os.path.dirname(kept.copy))
                with os.fdopen(fd, "wb") as fh:
                    fh.write(now)
                where = f"that version is at {edited} (the break may still be in it)"
            except OSError as e:
                where = f"that version could NOT be saved ({e.strerror or e})"
            for stream in (sys.stdout, sys.stderr):
                print(f"⚠️ {path} changed during the run — an editor, a formatter, another agent: {where}. "
                      "The original is going back in its place, so take your change from there. The run may "
                      "have compiled the changed file: do not trust its colour.", file=stream)
        ok = now == data                   # never changed (a read-only file): nothing to put back
        if not ok:
            try:
                with open(path, "wb") as fh:
                    fh.write(data)
                with open(path, "rb") as fh:
                    ok = fh.read() == data
            except OSError:
                ok = False
        if ok:
            drop(kept.copy)
        else:
            failed.append(f"{path} (original kept at {kept.copy})")
    if failed:
        print("BREAK NOT UNDONE — put these back before anything else: " + "; ".join(failed), file=sys.stderr)
        raise SystemExit(3)
    if originals:
        print(f"break undone: {len(originals)} file(s) back byte for byte")


def default_roots():
    """Where JUnit XML lands below here: `test-results` for tests on the JVM, and
    `outputs/androidTest-results` for connectedAndroidTest, which does not write under test-results
    (measured: a campaign had to pass that folder by hand)."""
    found = glob.glob("**/test-results/*", recursive=True) + glob.glob("**/outputs/androidTest-results/*", recursive=True)
    return sorted({os.path.dirname(d) for d in found}) or ["."]


def snapshot(roots):
    """Every report file and its (mtime, size) before the run."""
    seen = {}
    for root in roots:
        for path in glob.glob(os.path.join(root, "**", "*.xml"), recursive=True):
            st = os.stat(path)
            seen[path] = (st.st_mtime_ns, st.st_size)
    return seen


ASSERTION_TYPES = ("assertionerror", "assertionfailederror", "comparisonfailure", "assertionfailure",
                   "multiplefailureserror", "opentest4j")
# A mocking library's verification failure IS the test's own check — "expected this call, it never
# happened". Mockito throws its own types for it (WantedButNotInvoked, TooFewActualInvocations,
# ArgumentsAreDifferent…), none of which ends in "AssertionError", so a real red was reported as a
# crash and the campaign had to read the report by hand (friction log, Shiori campaign 2026-09-24).
# Only `exceptions.verification`: a misuse (unnecessary stubbing) is the test being wrong, not its
# check failing.
VERIFICATION_PACKAGES = ("mockito.exceptions.verification", "mockk.assertion")


def is_assertion(kind):
    """Did the test's own check fail, or did something blow up before it? (R6)"""
    whole = (kind or "").lower()
    if any(p in whole for p in VERIFICATION_PACKAGES):
        return True
    last = whole.rsplit(".", 1)[-1]
    return any(t in last for t in ASSERTION_TYPES)


# What a runner writes after a method's own name: `testSave()` and `testSave(int)[1]` (JUnit 5),
# `testSave[iosSimulatorArm64]` (Kotlin Multiplatform) — measured in real reports, where
# `--test FooTest.testSave` never matched. Only at the very end and with no space before it: the brackets
# of a Kotlin name like `saves (offline)` are part of the name.
RUNNER_SUFFIX_RE = re.compile(r"(?<=\S)(?:\([^()\s]*(?:, [^()\s]+)*\))?(?:\[[^\]]*\])*\Z")


def enclosing(classname):
    """`a.Foo$In$Deep` → a.Foo, a.Foo$In, a.Foo$In$Deep."""
    parts = (classname or "").split("$")
    return ["$".join(parts[:i]) for i in range(1, len(parts) + 1)]


def names_class(cls, f):
    dotted = cls.replace("$", ".")
    return f == dotted or dotted.endswith("." + f)


def named_class(classname, name, name_filter):
    """The class `--test` names here, or None when this case is not one of its tests.

    `--test Foo` means the class Foo, its last segment, or Foo.method — not any string containing it: a
    plain substring on "classname.name" counted a sibling class and a same-named method in another module
    as the target test (audit). A nested class is part of the one around it: JUnit 5's @Nested writes
    `Foo$WhenOffline`, in a report of its own, and its red sat beside a GREEN for `--test Foo`.
    """
    if not name_filter:
        return classname
    f = name_filter.replace("$", ".")
    for cls in enclosing(classname):
        if names_class(cls, f):
            return cls
    short = classname.replace("$", ".").rsplit(".", 1)[-1]
    for method in (name, RUNNER_SUFFIX_RE.sub("", name)):
        if f in (method, f"{short}.{method}", f"{classname.replace('$', '.')}.{method}"):
            return classname
    return None


def in_named_class(classname, name_filter):
    """`--test Foo.method`, on a case of Foo whose method is another one."""
    f = (name_filter or "").replace("$", ".")
    return any(names_class(cls, f[:dot]) for cls in enclosing(classname)
               for dot in range(len(f)) if f[dot] == ".")


# How far a report's own clock may sit before this run started before it stops counting. Generous on
# purpose: a wrong guess here turns a real red into NOT RUN.
STALE_MARGIN_S = 120


def suite_time(root):
    """The report's own start time, when the runner wrote one (Gradle does).

    The mtime only says the file changed while this run was going: a restore, an rsync, an editor save
    or another build touching an old report all do that, and the result would be read as this run's.
    The suite's own timestamp is the runner's word for when it ran. What this does NOT catch is another
    runner writing a *fresh* report for the same test at the same time — for that, the per-file colours
    below have to agree, and `--reports` scopes the search to one task.
    """
    raw = (root.get("timestamp") or "").strip()
    if not raw:
        return None
    try:
        when = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        # No zone marker says nothing about the zone: Gradle up to 8.x (Ant's DateUtils) writes GMT,
        # other runners write local time. Read as local only, a report written seconds ago looked
        # hours old east of Greenwich and a real red came back NOT RUN. Take the later reading: a
        # report is stale only when it is stale either way.
        return max(when.timestamp(), when.replace(tzinfo=datetime.timezone.utc).timestamp())
    return when.timestamp()


def reports_written_since(roots, before, name_filter, started):
    r = types.SimpleNamespace(
        tests=0, failures=0, skipped=0, messages=[], crashes=[],
        counted={},          # class as the report writes it → the files it was counted from
        named=set(),         # the class(es) --test turned out to name
        per_path={},         # file → [tests, failures, skipped, crashes] counted in it
        stale=[], unreadable=[], flaky=[],
        others=[],           # files written now with none of the named class in them
        other_reds=0,        # failing tests written now that are not the named one
        siblings=set())      # tests of the named class, when the method asked for is another
    for root in roots:
        for path in glob.glob(os.path.join(root, "**", "*.xml"), recursive=True):
            st = os.stat(path)
            # Written by THIS run: new, or changed since the snapshot. A time margin instead let a red from
            # the previous run, under a second old, count for a run that never compiled (measured here).
            if before.get(path) == (st.st_mtime_ns, st.st_size):
                continue
            try:
                tree = ET.parse(path)
            except (ET.ParseError, ValueError, LookupError) as e:      # the last two: an encoding it can't read
                r.unreadable.append((path, e))
                continue
            when = suite_time(tree.getroot())
            if when is not None and when < started - STALE_MARGIN_S:
                r.stale.append((path, when))
                continue
            here = [0, 0, 0, 0]
            answers = {}                              # one test → did it pass, did it fail, in THIS file
            the_class = False
            for case in tree.iter("testcase"):
                cls, name = case.get("classname", ""), case.get("name", "")
                bad = case.find("failure")
                if bad is None:
                    bad = case.find("error")
                named = named_class(cls, name, name_filter)
                if named is None:
                    r.other_reds += bad is not None
                    if in_named_class(cls, name_filter):
                        the_class = True
                        r.siblings.add(f"{cls}.{name}")
                    continue
                r.named.add(named)
                r.tests += 1
                here[0] += 1
                # Every report the class was counted from, not just the first: the same class name in two
                # modules, or one class run on two devices, look identical in the totals otherwise.
                if path not in r.counted.setdefault(cls, []):
                    r.counted[cls].append(path)
                skipped = bad is None and case.find("skipped") is not None
                if not skipped:
                    said = answers.setdefault((cls, name), set())
                    said.add(bad is None)
                    if case.find("flakyFailure") is not None or case.find("flakyError") is not None:
                        said.add(False)
                if bad is not None:
                    first = (bad.get("message") or (bad.text or "")).strip().splitlines()
                    line = f"{name}: {first[0][:160] if first else '(no message)'}"
                    # An Android connected-test report has no `type`: the class is the message's first word.
                    # A Compose assertion read as a crash there, and two real reds were read by hand (measured).
                    kind = bad.get("type") or (re.match(r"\s*([\w.$]+)", bad.get("message") or bad.text or "") or [None, None])[1]
                    if is_assertion(kind):
                        r.failures += 1
                        here[1] += 1
                        r.messages.append(line)
                    else:
                        # R6: a crash before the check is not the test saying "expected this, got that".
                        r.crashes.append(f"{line}  [{kind or 'no type'}]")
                        here[3] += 1
                elif skipped:
                    r.skipped += 1
                    here[2] += 1
            r.flaky += [f"{cls}.{name} in {path}" for (cls, name), said in answers.items() if len(said) == 2]
            if here[0]:
                r.per_path[path] = here
            elif not the_class and next(tree.iter("testcase"), None) is not None:
                # A report written during this run that holds none of the test you named: something else
                # is running tests here, and the next one it writes could be for the same class.
                r.others.append(path)
    return r


def verdicts(r):
    """The counted files as answers that can disagree: [(files, [tests, failures, skipped, crashes])].

    A class and its nested ones are ONE answer split over several files of a folder. Two files of a folder
    holding the same class are two answers — a connected run writes one file per device there.
    """
    groups = []
    for path in sorted(r.per_path):
        folder, classes = os.path.dirname(path), {c for c, paths in r.counted.items() if path in paths}
        for g in groups:
            if g[0] == folder and not g[1] & classes:
                g[1].update(classes)
                g[2].append(path)
                g[3][:] = [a + b for a, b in zip(g[3], r.per_path[path])]
                break
        else:
            groups.append((folder, classes, [path], list(r.per_path[path])))
    return [(paths, total) for _, _, paths, total in groups]


def may_hold(path, name_filter):
    """Could this report, which nobody can parse, be the named test's?"""
    if not name_filter:
        return True
    parts = re.split(r"[.$]", name_filter)
    word = next((p for p in parts if p[:1].isupper()), parts[-1])        # the class, else the method
    with open(path, "rb") as fh:
        return word.encode() in fh.read() or word in os.path.basename(path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--expect", choices=["red", "green"], required=True)
    p.add_argument("--test", help="the one test to judge: its class, the class's last segment, or Class.method — an identity, not a substring")
    p.add_argument("--reports", action="append", help="folder with JUnit XML, repeatable; default: every test-results and outputs/androidTest-results folder below .")
    p.add_argument("--timeout", type=float, default=900, help="seconds; a test that never ends is not red (R6)")
    p.add_argument("--break", dest="breaks", nargs=3, action="append", metavar=("FILE", "OLD", "NEW"),
                   help="make this break for the run and undo it after, checked byte for byte; OLD must appear once")
    p.add_argument("command", nargs=argparse.REMAINDER)
    a = p.parse_args()
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        p.error("give the test command after --")
    if "gradle" in os.path.basename(cmd[0]) and "--rerun" not in cmd:
        print("note: no --rerun — Gradle may call the task up to date and write no report (it will say NOT RUN)",
              file=sys.stderr)

    originals = apply_breaks(a.breaks)
    try:
        judge(a, cmd)
    finally:
        restore(originals)


def kill_tree(proc):
    """The command and everything it started (it runs in its own session)."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        proc.kill()


def judge(a, cmd):
    roots = a.reports or default_roots()
    before = snapshot(roots)
    started = time.time()
    # Its own session, so the whole tree can be stopped: killing only the command left its children
    # running — a test still spinning, able to write a report after the break was undone.
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                errors="replace", start_new_session=True)
    except OSError as e:
        # A traceback reads like a bug in this script; it is the command that is not there (R8).
        print(f"NOT RUN: could not start {cmd[0]!r} — {e.strerror or e}. Run it from the folder that has it.")
        sys.exit(2)
    try:
        out, err = proc.communicate(timeout=a.timeout)
        output, code = out + err, proc.returncode
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        try:
            tail = (proc.communicate(timeout=5)[0] or "")[-300:].strip()
        except subprocess.TimeoutExpired:
            tail = ""
        print(f"NOT RUN: no end after {a.timeout:.0f} s — a hang is a finding, not a red (R6). Last output: {tail or '(none)'}")
        sys.exit(2)
    except BaseException:                  # Ctrl-C, SIGTERM: the break is undone next, so stop the run first
        kill_tree(proc)
        raise
    if not a.reports:
        roots = default_roots()

    r = reports_written_since(roots, before, a.test, started)
    tests, failures, skipped, messages, crashes = r.tests, r.failures, r.skipped, r.messages, r.crashes
    counted, others = r.counted, r.others
    for path, when in r.stale:
        print(f"   ignored {path}: the report says it ran at "
              f"{time.strftime('%H:%M:%S', time.localtime(when))}, before this run started — this run "
              "touched the file, it did not write it")
    if others:
        print(f"   note: {len(others)} report file(s) changed during this run with no test matching "
              f"{a.test!r} ({os.path.basename(others[0])}…) — something else is writing reports here "
              "(another Gradle, the IDE, a watcher). Scope with --reports if a colour looks wrong.",
              file=sys.stderr)
    for cls, paths in sorted(counted.items()):
        for path in paths:
            print(f"   counted {cls} from {path}")
        if len(paths) > 1:
            print(f"   note: {cls} counted from {len(paths)} report files — two variants, two source sets or two "
                  "devices. The colour below is all of them together.")
    if not a.test and len(counted) > 1:
        # Without --test, any report the command touched counts: an unrelated module's tests turned an
        # up-to-date target into GREEN (audit). Name what was counted instead of hiding it.
        print(f"   ⚠️ {len(counted)} test classes counted and no --test: this colour is the whole run's, "
              "not one test's", file=sys.stderr)
    # Only a TEST task from the cache restores a report. A cached compile step beside a test task that
    # ran said NOT RUN over a fresh report. A test task is named `test…`, `…Test` or `…Tests`
    # (`testDebugUnitTest`, `connectedDebugAndroidTest`, `jvmTest`, `allTests`) — not `compile…TestKotlin`.
    def is_test_task(line):
        m = re.search(r"> Task (\S+)", line)
        name = m.group(1).rsplit(":", 1)[-1] if m else ""
        return name.startswith("test") or name.endswith(("Test", "Tests"))
    for path, e in r.unreadable:
        # It used to be skipped without a word, and the red in it with it: the Android tools' own writer
        # puts an ESC in a failure message as `&#27;`, which is not valid XML.
        what = f"{path} was written by this run and cannot be read as XML — {e}"
        if may_hold(path, a.test):
            print(f"NOT RUN: {what}. It may hold the answer: read it by hand, or fix what the test prints "
                  "into its failure, then run this again.")
            sys.exit(2)
        print(f"   note: {what}. Nothing in it names {a.test!r}, so it is left out.")
    cached = [l for l in output.splitlines() if "FROM-CACHE" in l and "> Task" in l and is_test_task(l)]
    if cached:
        print(f"NOT RUN: the task came FROM-CACHE, so the report on disk is a restored one, not this run's "
              f"({cached[0].strip()[:120]}). Re-run with --rerun --no-build-cache.")
        sys.exit(2)
    if r.flaky:
        # A retry plugin runs a failed test again and reports both attempts, or the pass with the failure
        # inside. Counted as cases, that was a RED nobody could rely on, or a GREEN that hid a failure.
        print(f"NOT RUN: the same test failed and passed in this run — {r.flaky[0]}. That is flaky, not a "
              "colour: turn the retry off for this command, and look at why it changes its answer.")
        sys.exit(2)
    answers = verdicts(r)
    reds = [next(p for p in paths if r.per_path[p][1]) for paths, (t, f, s, c) in answers if f]
    greens = [paths[0] for paths, (t, f, s, c) in answers if not f and not c and t > s]
    crashed = [next(p for p in paths if r.per_path[p][3]) for paths, (t, f, s, c) in answers if not f and c]
    if a.test and reds and (greens or crashed):
        # The same test, two report files, two different answers — two variants, two source sets or two
        # devices. Summing them gives whichever colour was asked for; neither file is the test's verdict.
        other = f"green in {greens[0]}" if greens else f"a crash in {crashed[0]}"
        print(f"NOT RUN: two report files for --test {a.test!r} disagree — red in {reds[0]}, {other}. "
              "Name the one task you mean with --reports, and look at why they differ.")
        sys.exit(2)
    if a.test and len(r.named) > 1:
        # `--test Foo` names ONE test. Two classes answering to it are two different tests — sibling
        # classes, or the same name in another module — and the colour would be a mix of both (audit).
        print(f"NOT RUN: --test {a.test!r} matched {len(r.named)} different classes: " + ", ".join(sorted(r.named))
              + ". Name the class with its package, or point --reports at the one module.")
        sys.exit(2)
    # Only when the command actually failed: `error:` appears in plenty of successful output, and an
    # up-to-date run was reported as a failed build because of it (audit).
    compile_lines = [l for l in output.splitlines() if l.startswith("e: ") or "Compilation error" in l
                     or "compilation failed" in l.lower() or re.search(r"\.(java|kt):\d+: error:", l)] if code != 0 else []
    if tests == 0:
        if compile_lines:
            print(f"NOT RUN: the build failed before the test — {compile_lines[0][:200]}")
        elif r.siblings:
            names = sorted(r.siblings)
            print(f"NOT RUN: the class ran, and it has no test {a.test!r}. The names in this run's reports: "
                  + ", ".join(names[:12]) + (f" … and {len(names) - 12} more" if len(names) > 12 else ""))
        else:
            tasks = [l.strip()[:120] for l in output.splitlines()
                     if "> Task" in l and ("UP-TO-DATE" in l or "FROM-CACHE" in l or "NO-SOURCE" in l)]
            print(f"NOT RUN: no report from this run{' for ' + repr(a.test) if a.test else ''} (exit {code}). "
                  "Up to date or cached? Rerun with --rerun --no-build-cache and name the test task."
                  + ("\n   " + "\n   ".join(tasks[:3]) if tasks else ""))
        sys.exit(2)
    if crashes and not failures:
        print(f"NOT RED: {len(crashes)} of {tests} ended before their check — a crash, not the test's own "
              "verdict (R6). Fix the crash, then look again:")
        for m in crashes[:5]:
            print(f"   {m}")
        sys.exit(2)
    if crashes:
        print(f"   note: {len(crashes)} more ended in a crash rather than a failed check: {crashes[0][:120]}")
    if failures:
        result = "red"
        print(f"RED: {failures} of {tests} failed, from reports this run wrote")
        for m in messages[:5]:
            print(f"   {m}")
        print("   Read the message: it must be the test's own check (R6), not a crash before it.")
    elif tests == skipped:
        print(f"NOT RUN: all {tests} test cases were skipped")
        sys.exit(2)
    else:
        # The reports are green and the command failed: something it was asked to do did not happen, and
        # that can be the other target's copy of this very test. A red report of another test explains a
        # failed test task; a compile error, or a task nothing explains, does not go behind a GREEN.
        blocked = compile_lines or [l.strip() for l in output.splitlines()
                                    if re.search(r"> Task \S+ FAILED", l) and not (r.other_reds and is_test_task(l))]
        if code != 0 and (blocked or not a.test):
            print(f"NOT RUN: {tests - skipped} passed, but the command exited {code}"
                  + (f" — {blocked[0][:200]}" if blocked else "")
                  + ". What did not run is not in the reports: fix that, or run only the task you mean"
                  + ("." if a.test else ", with --test."))
            sys.exit(2)
        result = "green"
        print(f"GREEN: {tests - skipped} passed{f', {skipped} skipped' if skipped else ''}, from reports this run wrote")
        if code != 0:
            print(f"   ⚠️ the command itself exited {code}: "
                  + ("another test of this run failed." if r.other_reds else "read its output for why."))
        print("   A green is the runner's verdict, not proof the test exercised the behaviour: an early `return`, a "
              "swallowed exception or a missing assertion all pass. The red you saw first is what proves it (R6).")
        if a.breaks:
            # "I broke it and it stayed green" is read as "this test won't go red". It means one of two
            # things, and neither is the code being right: the mutation missed what the test checks, or
            # the test does not cover it. Applied is not validated.
            print("   ⚠️ MUTATION NOT VALIDATED: the break was applied, it compiled, the test ran — and "
                  "nothing failed. That is not evidence the code is right: either the mutation did not "
                  "touch what this test asserts, or the test does not cover it. Break the line its own "
                  "assertion depends on, and if it still passes, the test is the finding.")
    sys.exit(0 if result == a.expect else 1)


if __name__ == "__main__":
    main()
