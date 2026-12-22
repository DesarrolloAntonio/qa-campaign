"""redcheck.py's contract: a colour only from a report THIS run wrote, and only for the test you named."""
import datetime
import os
import shlex
import time
import unittest

from harness import Case

PASS = '<testcase name="testSave" classname="{cls}" time="0.1"/>'
FAIL = ('<testcase name="testSave" classname="{cls}" time="0.1">'
        '<failure message="expected:&lt;1&gt; but was:&lt;0&gt;" type="org.junit.ComparisonFailure">at Foo</failure>'
        '</testcase>')
VERIFY = ('<testcase name="testSave" classname="{cls}" time="0.1">'
          '<failure message="Wanted but not invoked: dao.insert(item);" '
          'type="org.mockito.exceptions.verification.WantedButNotInvoked">at Foo</failure></testcase>')
CRASH = ('<testcase name="testSave" classname="{cls}" time="0.1">'
         '<failure message="lateinit property db has not been initialized" '
         'type="kotlin.UninitializedPropertyAccessException">at Foo</failure></testcase>')
# An Android connected-test report: no `type` attribute, the exception class only in the message.
COMPOSE_FAIL = ('<testcase name="testSave" classname="{cls}" time="0.1">'
                '<failure message="java.lang.AssertionError: Failed: assertExists. Reason: Expected exactly '
                '\'1\' node but could not find any node that satisfies: (Text = \'[Save]\')">'
                'java.lang.AssertionError: Failed: assertExists.\n\tat androidx.compose.ui.test</failure></testcase>')
SKIP = '<testcase name="testSave" classname="{cls}" time="0"><skipped/></testcase>'


def named(case, name):
    return case.replace('name="testSave"', f'name="{name}"')


def junit(case=PASS, cls="com.a.FooTest", timestamp=None):
    stamp = f' timestamp="{timestamp}"' if timestamp else ""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<testsuite name="{cls}" tests="1" skipped="0" failures="0" errors="0" time="0.1"{stamp}>'
            + case.format(cls=cls) + '</testsuite>')


class Runs(Case):
    def runner(self, reports=None, output="", code=0, sleep=0):
        """A test command that writes exactly the reports it is told to — and sometimes none at all."""
        path = os.path.join(self.dir, "run.sh")
        lines = ["#!/bin/bash", "set -e"]
        if sleep:
            lines.append(f"sleep {sleep}")
        for rel, xml in (reports or {}).items():
            full = os.path.join(self.dir, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            lines += [f"cat > {shlex.quote(full)} <<'XML'", xml, "XML"]
        if output:
            lines.append("printf '%s\\n' " + shlex.quote(output))
        lines.append(f"exit {code}")
        with open(path, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        os.chmod(path, 0o755)
        return path

    def killer(self):
        """A test command that kills redcheck itself: no handler runs, and the break stays in place."""
        path = os.path.join(self.dir, "kill.sh")
        with open(path, "w") as fh:
            fh.write("#!/bin/bash\nkill -9 $PPID\nsleep 5\n")
        os.chmod(path, 0o755)
        return path

    def kept_copies(self):
        """The text of every original redcheck is still keeping, wherever under the test's folder."""
        found = []
        for folder, _, names in os.walk(self.dir):
            for name in names:
                if name.startswith("redcheck-") and not name.endswith(".json") and ".edited-" not in name:
                    with open(os.path.join(folder, name)) as fh:
                        found.append(fh.read())
        return found


class RedCheck(Runs):
    def test_a_green_says_what_it_does_not_prove(self):
        r = self.run_redcheck("--expect", "green", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(PASS)}))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "GREEN")
        self.assertSaid(r, "not proof the test exercised the behaviour")

    def test_a_failed_check_is_red(self):
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}, code=1))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED: 1 of 1 failed")

    def test_a_verification_failure_is_the_tests_own_check(self):
        # Mockito's "wanted but not invoked" is the assertion, not a crash before it — it was read as
        # a crash on a real campaign and the red had to be confirmed by hand.
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(VERIFY)}, code=1))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED: 1 of 1 failed")

    def test_a_crash_is_not_a_red(self):
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(CRASH)}, code=1))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "NOT RED")

    def test_a_compose_assertion_with_no_type_is_a_red(self):
        # Measured: a connected-test XML carries no failure `type`, and the real red read as a crash.
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"build/outputs/androidTest-results/connected/TEST-a.xml": junit(COMPOSE_FAIL)}, code=1))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED: 1 of 1 failed")

    def test_only_skipped_is_not_run(self):
        r = self.run_redcheck("--expect", "green", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(SKIP)}))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "were skipped")

    def test_a_report_this_run_did_not_write_does_not_count(self):
        stale = os.path.join(self.dir, "build/test-results/test/TEST-a.xml")
        os.makedirs(os.path.dirname(stale), exist_ok=True)
        with open(stale, "w") as fh:
            fh.write(junit(FAIL))                      # a red from a previous run, still on disk
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--", self.runner())
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "no report from this run")

    def test_a_task_from_the_cache_is_not_run(self):
        r = self.run_redcheck("--expect", "green", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(PASS)},
                                         output="> Task :feature:ui:testDebugUnitTest FROM-CACHE"))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "FROM-CACHE")

    def test_a_cached_compile_task_does_not_cancel_a_test_that_ran(self):
        # Only the TEST task coming from the cache restores a report; a cached compile step beside a test
        # that ran and wrote a fresh one was a false NOT RUN.
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}, code=1,
                                         output="> Task :feature:ui:compileDebugUnitTestKotlin FROM-CACHE"))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED")

    def test_a_command_that_does_not_exist_is_not_run_not_a_traceback(self):
        r = self.run_redcheck("--expect", "red", "--", os.path.join(self.dir, "no-such-gradlew"))
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "NOT RUN")
        self.assertNotIn("Traceback", r.stderr)

    def test_a_crash_in_the_other_report_file_is_not_called_green(self):
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"a/build/test-results/test/TEST-a.xml": junit(FAIL),
                                          "b/build/test-results/test/TEST-b.xml": junit(CRASH)}, code=1))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "a crash in")
        self.assertNotIn("green in", r.stdout + r.stderr)

    def test_a_filter_that_matches_two_classes_is_not_run(self):
        r = self.run_redcheck("--expect", "green", "--test", "FooTest", "--",
                             self.runner({"a/build/test-results/test/TEST-a.xml": junit(PASS, "com.a.FooTest"),
                                          "b/build/test-results/test/TEST-b.xml": junit(PASS, "com.b.FooTest")}))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "matched 2 different classes")

    def test_one_class_counted_from_two_report_files_is_said_out_loud(self):
        r = self.run_redcheck("--expect", "green", "--test", "com.a.FooTest", "--",
                             self.runner({"a/build/test-results/test/TEST-a.xml": junit(PASS),
                                          "a/build/outputs/androidTest-results/TEST-b.xml": junit(PASS)}))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "counted from 2 report files")

    def test_a_break_is_undone_byte_for_byte(self):
        source = os.path.join(self.dir, "Repo.kt")
        original = "class Repo {\n    fun save() = dao.insert(item)\n}\n"
        with open(source, "w") as fh:
            fh.write(original)
        r = self.run_redcheck("--expect", "green", "--test", "FooTest",
                             "--break", source, "dao.insert(item)", "Unit",
                             "--", self.runner({"build/test-results/test/TEST-a.xml": junit(PASS)}))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "break undone")
        with open(source) as fh:
            self.assertEqual(original, fh.read())

    def test_a_copy_left_by_a_killed_run_is_not_overwritten_by_the_next(self):
        # The copy is the only original once a run is killed with the break in place. The next run, with
        # another break on the same file, printed a note, saved the BROKEN text over it and deleted it.
        source = os.path.join(self.dir, "Repo.kt")
        original = "class Repo {\n    fun save() = dao.insert(item)\n    fun load() = dao.all()\n}\n"
        with open(source, "w") as fh:
            fh.write(original)
        self.run_redcheck("--expect", "red", "--break", source, "dao.insert(item)", "Unit", "--", self.killer(),
                          TMPDIR=self.dir)
        with open(source) as fh:
            self.assertIn("Unit", fh.read(), "the test needs the break left in place by the kill")
        r = self.run_redcheck("--expect", "red", "--break", source, "dao.all()", "emptyList()",
                              "--", self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}),
                              TMPDIR=self.dir)
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "NOT RUN")
        self.assertEqual([original], self.kept_copies(), "the copy of the original must still be there")
        # Put back by hand, the copy says nothing new: the next run goes ahead and clears it.
        with open(source, "w") as fh:
            fh.write(original)
        r = self.run_redcheck("--expect", "red", "--break", source, "dao.all()", "emptyList()",
                              "--", self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}),
                              TMPDIR=self.dir)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertEqual([], self.kept_copies())

    def test_a_break_that_is_not_unique_changes_nothing(self):
        source = os.path.join(self.dir, "Repo.kt")
        original = "fun a() = save()\nfun b() = save()\n"
        with open(source, "w") as fh:
            fh.write(original)
        r = self.run_redcheck("--expect", "red", "--test", "FooTest",
                             "--break", source, "save()", "Unit",
                             "--", self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}, code=1))
        self.assertEqual(2, r.returncode, "a break that cannot be made is NOT RUN, not a colour")
        with open(source) as fh:
            self.assertEqual(original, fh.read())

    def test_a_report_whose_own_clock_predates_the_run_is_not_this_runs(self):
        # The mtime only says the file changed while the run was going: a restore, an rsync or an editor
        # save does that to a report from another run entirely.
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml":
                                          junit(FAIL, timestamp="2020-01-01T10:00:00")}, code=1))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "it did not write it")

    def test_two_report_files_that_disagree_are_not_a_colour(self):
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"a/build/test-results/test/TEST-a.xml": junit(FAIL),
                                          "b/build/test-results/test/TEST-b.xml": junit(PASS)}, code=1))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "disagree")

    def test_reports_from_something_else_running_are_named(self):
        r = self.run_redcheck("--expect", "green", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(PASS),
                                          "other/build/test-results/test/TEST-z.xml":
                                              junit(PASS, "com.z.OtherTest")}))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "something else is writing reports")

    def test_a_break_that_only_moves_whitespace_is_refused(self):
        source = os.path.join(self.dir, "Repo.kt")
        original = "class Repo {\n    fun save() = dao.insert(item)\n}\n"
        with open(source, "w") as fh:
            fh.write(original)
        r = self.run_redcheck("--expect", "red", "--test", "FooTest",
                             "--break", source, "dao.insert(item)", "dao.insert( item )",
                             "--", self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}, code=1))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "differ only in whitespace")
        with open(source) as fh:
            self.assertEqual(original, fh.read())

    def test_a_break_that_leaves_it_green_is_a_mutation_that_proved_nothing(self):
        source = os.path.join(self.dir, "Repo.kt")
        with open(source, "w") as fh:
            fh.write("class Repo {\n    fun save() = dao.insert(item)\n}\n")
        r = self.run_redcheck("--expect", "red", "--test", "FooTest",
                             "--break", source, "dao.insert(item)", "Unit",
                             "--", self.runner({"build/test-results/test/TEST-a.xml": junit(PASS)}))
        self.assertEqual(1, r.returncode, "green where red was expected is still the other colour")
        self.assertSaid(r, "MUTATION NOT VALIDATED")

    def test_a_restore_that_cannot_be_done_exits_three(self):
        source = os.path.join(self.dir, "Repo.kt")
        with open(source, "w") as fh:
            fh.write("class Repo {\n    fun save() = dao.insert(item)\n}\n")
        runner = self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}, code=1)
        wrapper = os.path.join(self.dir, "wrap.sh")      # the run leaves the source unwritable
        with open(wrapper, "w") as fh:
            fh.write(f"#!/bin/bash\n{shlex.quote(runner)}\ncode=$?\nchmod 444 {shlex.quote(source)}\nexit $code\n")
        os.chmod(wrapper, 0o755)
        r = self.run_redcheck("--expect", "red", "--test", "FooTest",
                             "--break", source, "dao.insert(item)", "Unit", "--", wrapper)
        os.chmod(source, 0o644)
        self.assertEqual(3, r.returncode, "a source left broken is the worst outcome and has its own code")
        self.assertSaid(r, "BREAK NOT UNDONE")
        self.assertSaid(r, "original kept at")

    def test_a_test_that_never_ends_is_not_red(self):
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--timeout", "1", "--",
                             self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}, sleep=5, code=1))
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "no end after")

    def test_a_report_stamped_in_utc_with_no_zone_is_still_this_runs(self):
        # Gradle up to 8.x stamps its reports in GMT with no zone marker (Ant's DateUtils). Read as
        # local time east of Greenwich, a report written seconds ago looked hours old, and a real red
        # came back NOT RUN.
        now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--",
                             self.runner({"build/test-results/test/TEST-a.xml":
                                          junit(FAIL, timestamp=now_utc)}, code=1),
                             TZ="Asia/Tokyo")
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED: 1 of 1 failed")

    def test_one_file_broken_twice_under_two_spellings_is_undone(self):
        # `Repo.kt` and `./Repo.kt` are one file. Kept as two, the second "original" was the already
        # broken text, and the restore wrote it back and called it byte for byte.
        source = os.path.join(self.dir, "Repo.kt")
        original = "class Repo {\n    fun save() = dao.insert(item)\n    fun drop() = dao.delete(item)\n}\n"
        with open(source, "w") as fh:
            fh.write(original)
        r = self.run_redcheck("--expect", "green", "--test", "FooTest",
                             "--break", "Repo.kt", "dao.insert(item)", "Unit",
                             "--break", "./Repo.kt", "dao.delete(item)", "Unit",
                             "--", self.runner({"build/test-results/test/TEST-a.xml": junit(PASS)}))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        with open(source) as fh:
            self.assertEqual(original, fh.read())

    def test_a_timeout_stops_what_the_command_started_too(self):
        # Killing only the command left its children running — a test still spinning, and still able
        # to write a report after the break was undone.
        pidfile = os.path.join(self.dir, "child.pid")
        script = os.path.join(self.dir, "spawn.sh")
        with open(script, "w") as fh:
            fh.write(f"#!/bin/bash\nsleep 60 &\necho $! > {shlex.quote(pidfile)}\nwait\n")
        os.chmod(script, 0o755)
        r = self.run_redcheck("--expect", "red", "--test", "FooTest", "--timeout", "1", "--", script)
        with open(pidfile) as fh:
            child = int(fh.read())
        alive = True
        for _ in range(20):
            try:
                os.kill(child, 0)
            except ProcessLookupError:
                alive = False
                break
            time.sleep(0.1)
        if alive:
            os.kill(child, 9)
        self.assertEqual(2, r.returncode)
        self.assertFalse(alive, "the command's own child was still running after the timeout")


class OneTestOneAnswer(Runs):
    """Which test cases answer to `--test`, and what happens when they do not agree."""
    OUTER = "build/test-results/test/TEST-com.a.FooTest.xml"
    NESTED = "build/test-results/test/TEST-com.a.FooTest$WhenOffline.xml"

    def judged(self, expect, test, reports, **runner):
        named_test = ["--test", test] if test else []
        return self.run_redcheck("--expect", expect, *named_test, "--", self.runner(reports, **runner))

    def test_a_red_nested_class_is_the_named_classes_red(self):
        # JUnit 5 @Nested and JUnit 4 Enclosed write one report per class, `Outer$Inner`: the outer one
        # passed, the inner one failed, and `--test FooTest` said GREEN.
        reports = {self.OUTER: junit(PASS), self.NESTED: junit(FAIL, "com.a.FooTest$WhenOffline")}
        r = self.judged("green", "FooTest", reports, code=1)
        self.assertEqual(1, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED: 1 of 2 failed")
        self.assertSaid(r, "counted com.a.FooTest$WhenOffline")

    def test_a_nested_class_named_on_its_own_is_only_itself(self):
        reports = {self.OUTER: junit(PASS), self.NESTED: junit(FAIL, "com.a.FooTest$WhenOffline")}
        r = self.judged("red", "FooTest$WhenOffline", reports, code=1)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED: 1 of 1 failed")

    def test_two_devices_in_one_folder_can_still_disagree(self):
        # A connected run writes one file per device into the same folder: same class, two answers.
        folder = "build/outputs/androidTest-results/connected/"
        both = junit(PASS).replace("</testsuite>", PASS.format(cls="com.a.FooTest$WhenOffline") + "</testsuite>")
        r = self.judged("red", "FooTest", {folder + "TEST-pixel.xml": both, folder + "TEST-tablet.xml": junit(FAIL)},
                        code=1)
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "disagree")

    def test_a_method_is_found_under_the_name_its_runner_writes(self):
        # Kotlin Multiplatform writes the target after the name, JUnit 5 the parentheses (both measured in
        # real reports): a real red came back NOT RUN, with advice about the cache.
        for written in ("testSave", "testSave[iosSimulatorArm64]", "testSave()", "testSave(int, String)[1]"):
            with self.subTest(written):
                r = self.judged("red", "FooTest.testSave", {self.OUTER: junit(named(FAIL, written))}, code=1)
                self.assertEqual(0, r.returncode, r.stdout + r.stderr)
                self.assertSaid(r, "RED: 1 of 1 failed")

    def test_a_method_of_a_nested_class_is_found_however_much_of_the_name_is_given(self):
        # `Foo$WhenOffline.testSave` was refused with "it has no test …", next to a list that had it.
        reports = {self.OUTER: junit(PASS), self.NESTED: junit(named(FAIL, "testSave()"), "com.a.FooTest$WhenOffline")}
        for asked in ("WhenOffline.testSave", "FooTest$WhenOffline.testSave", "com.a.FooTest$WhenOffline.testSave"):
            with self.subTest(asked):
                r = self.judged("red", asked, reports, code=1)
                self.assertEqual(0, r.returncode, r.stdout + r.stderr)
                self.assertSaid(r, "RED: 1 of 1 failed")
        r = self.judged("green", "FooTest.testSave", reports, code=1)
        self.assertEqual(0, r.returncode, "the outer class's own testSave passed\n" + r.stdout + r.stderr)

    def test_words_in_brackets_that_belong_to_the_name_stay_in_it(self):
        two = junit(named(PASS, "saves (offline)")).replace(
            "</testsuite>", named(FAIL, "saves (online)()").format(cls="com.a.FooTest") + "</testsuite>")
        r = self.judged("green", "FooTest.saves (offline)", {self.OUTER: two}, code=1)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "GREEN: 1 passed")
        r = self.judged("green", "FooTest.saves", {self.OUTER: two}, code=1)
        self.assertEqual(2, r.returncode, "`saves` is neither of them")
        self.assertSaid(r, "FooTest.saves (offline)")

    def test_a_method_that_is_not_there_gets_the_names_that_are(self):
        r = self.judged("red", "FooTest.testSvae", {self.OUTER: junit(FAIL)}, code=1)
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "com.a.FooTest.testSave")
        self.assertNotIn("cached", r.stdout, "the class ran: the cache is the wrong advice")
        self.assertNotIn("something else is writing reports", r.stderr)

    def test_a_test_that_failed_and_then_passed_is_flaky_not_red(self):
        # Gradle's test-retry plugin writes one <testcase> per attempt into one file.
        retried = junit(FAIL).replace("</testsuite>", PASS.format(cls="com.a.FooTest") + "</testsuite>")
        merged = junit(PASS).replace('time="0.1"/>', 'time="0.1"><flakyFailure message="expected 1"/></testcase>')
        for how, xml in (("two attempts", retried), ("merged", merged)):
            for expect in ("red", "green"):
                with self.subTest(how, expect=expect):
                    r = self.judged(expect, "FooTest", {self.OUTER: xml})
                    self.assertEqual(2, r.returncode, r.stdout + r.stderr)
                    self.assertSaid(r, "flaky")

    def test_a_test_that_failed_every_attempt_is_red(self):
        twice = junit(FAIL).replace("</testsuite>", FAIL.format(cls="com.a.FooTest") + "</testsuite>")
        r = self.judged("red", "FooTest", {self.OUTER: twice}, code=1)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)

    def test_one_red_parameter_beside_a_green_one_is_red_not_flaky(self):
        two = junit(named(PASS, "testSave[0]")).replace(
            "</testsuite>", named(FAIL, "testSave[1]").format(cls="com.a.FooTest") + "</testsuite>")
        r = self.judged("red", "FooTest.testSave", {self.OUTER: two}, code=1)
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "RED: 1 of 2 failed")


class TheRestOfTheRun(Runs):
    """A green for the named test, beside a run that went wrong."""
    GREEN = "build/test-results/testDebugUnitTest/TEST-com.a.FooTest.xml"

    def green(self, *test, reports=None, **runner):
        return self.run_redcheck("--expect", "green", *test, "--",
                                 self.runner(dict({self.GREEN: junit(PASS)}, **(reports or {})), **runner))

    def test_a_target_that_did_not_compile_is_not_behind_a_green(self):
        # One target ran and passed; the other never compiled, so its copy of the test never ran.
        r = self.green("--test", "FooTest", code=1,
                       output="> Task :s:compileReleaseKotlin FAILED\ne: Foo.kt:1 unresolved\nBUILD FAILED")
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "exited 1")
        self.assertSaid(r, "e: Foo.kt:1 unresolved")

    def test_another_tests_failure_does_not_cancel_a_green_but_is_said(self):
        r = self.green("--test", "FooTest", code=1, output="> Task :s:testDebugUnitTest FAILED",
                       reports={"build/test-results/testDebugUnitTest/TEST-com.a.BarTest.xml":
                                junit(FAIL, "com.a.BarTest")})
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertIn("exited 1", r.stdout)

    def test_a_test_task_that_failed_with_no_red_report_is_not_behind_a_green(self):
        r = self.green("--test", "FooTest", code=1, output="> Task :s:testReleaseUnitTest FAILED")
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, ":s:testReleaseUnitTest FAILED")

    def test_a_failed_command_with_no_test_named_is_never_green(self):
        r = self.green(code=1)
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "exited 1")

    def test_a_report_that_cannot_be_read_is_not_skipped_in_silence(self):
        # The Android tools' own XML writer puts an ESC in a failure as `&#27;`, which XML 1.0 forbids:
        # the red was dropped and the passing copy in another report made it GREEN.
        broken = junit(FAIL).replace("expected:", "&#27;[31mexpected:")
        encoded = junit(FAIL).replace("UTF-8", "shift_jis")
        for how, xml in (("control character", broken), ("cut off", junit(FAIL)[:200]), ("encoding", encoded)):
            with self.subTest(how):
                r = self.green("--test", "FooTest", reports={"b/build/test-results/test/TEST-b.xml": xml}, code=1)
                self.assertEqual(2, r.returncode, r.stdout + r.stderr)
                self.assertSaid(r, "TEST-b.xml")
                self.assertNotIn("Traceback", r.stderr)

    def test_an_unreadable_report_of_another_class_only_warns(self):
        r = self.green("--test", "FooTest", reports={"b/build/test-results/test/TEST-b.xml":
                                                     junit(FAIL, "com.a.BarTest")[:200]})
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "TEST-b.xml")


class KeptOriginal(Runs):
    """Whatever happens during the run, nobody's text is lost and nothing false is said about it."""
    ORIGINAL = "class Repo {\n    fun save() = dao.insert(item)\n    fun load() = dao.all()\n}\n"

    def setUp(self):
        super().setUp()
        self.source = os.path.join(self.dir, "Repo.kt")
        self.write(self.ORIGINAL)

    def write(self, text):
        with open(self.source, "w") as fh:
            fh.write(text)

    def text(self):
        with open(self.source) as fh:
            return fh.read()

    def killed(self, path=None, **over):
        over.setdefault("TMPDIR", self.dir)
        self.run_redcheck("--expect", "red", "--break", path or self.source, "dao.insert(item)", "Unit",
                          "--", self.killer(), **over)
        self.assertIn("Unit", self.text(), "the test needs the break left in place by the kill")

    def second_break(self, path=None, **over):
        over.setdefault("TMPDIR", self.dir)
        return self.run_redcheck("--expect", "red", "--break", path or self.source, "dao.all()", "emptyList()",
                                 "--", self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}), **over)

    def command(self, script):
        path = os.path.join(self.dir, "edit.sh")
        report = self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)})
        with open(path, "w") as fh:
            fh.write(f"#!/bin/bash\n{script}\nexec {shlex.quote(report)}\n")
        os.chmod(path, 0o755)
        return path

    def assertStillKept(self, r):
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "from an earlier run is still at")
        self.assertEqual([self.ORIGINAL], self.kept_copies())

    def test_a_kept_original_is_found_through_a_symlink(self):
        link = os.path.join(self.dir, "Linked.kt")
        os.symlink(self.source, link)
        self.killed(link)
        self.assertStillKept(self.second_break(link))

    def test_a_kept_original_is_found_from_a_shell_with_another_tmpdir(self):
        # A sandboxed shell and a normal one have different temp folders.
        for name in ("tmp1", "tmp2"):
            os.mkdir(os.path.join(self.dir, name))
        self.killed(TMPDIR=os.path.join(self.dir, "tmp1"))
        self.assertStillKept(self.second_break(TMPDIR=os.path.join(self.dir, "tmp2")))

    def test_a_kept_original_is_found_in_another_letter_case(self):
        other = os.path.join(self.dir, "repo.kt")
        if not os.path.exists(other):
            self.skipTest("this disk tells Repo.kt from repo.kt")
        self.killed(other)
        self.assertStillKept(self.second_break())

    def test_one_file_broken_twice_in_two_letter_cases_is_undone(self):
        other = os.path.join(self.dir, "repo.kt")
        if not os.path.exists(other):
            self.skipTest("this disk tells Repo.kt from repo.kt")
        r = self.run_redcheck("--expect", "red", "--break", self.source, "dao.insert(item)", "Unit",
                              "--break", other, "dao.all()", "emptyList()",
                              "--", self.runner({"build/test-results/test/TEST-a.xml": junit(FAIL)}))
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertEqual(self.ORIGINAL, self.text())

    def test_a_home_that_cannot_be_written_does_not_stop_a_break(self):
        r = self.second_break(HOME=self.source, TMPDIR=self.dir)       # a file: no folder fits inside it
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertEqual(self.ORIGINAL, self.text())

    def test_an_edit_saved_during_the_run_is_not_thrown_away(self):
        r = self.run_redcheck("--expect", "red", "--break", self.source, "dao.insert(item)", "Unit", "--",
                              self.command(f"echo '// saved from the IDE' >> {shlex.quote(self.source)}"))
        self.assertEqual(self.ORIGINAL, self.text())
        self.assertIn("changed during the run", r.stdout)
        self.assertIn("changed during the run", r.stderr)
        saved = [os.path.join(d, f) for d, _, fs in os.walk(self.dir) for f in fs if ".edited-" in f]
        self.assertEqual(1, len(saved), r.stdout)
        self.assertIn(saved[0], r.stdout)
        with open(saved[0]) as fh:
            self.assertIn("// saved from the IDE", fh.read())

    def test_a_file_left_as_broken_says_nothing_about_an_edit(self):
        r = self.second_break()
        self.assertEqual(0, r.returncode, r.stdout + r.stderr)
        self.assertNotIn("changed during the run", r.stdout + r.stderr)

    def test_new_work_after_a_killed_run_is_never_told_to_be_overwritten(self):
        self.killed()
        self.write(self.ORIGINAL + "// MY NEW FIX\n")
        r = self.second_break()
        self.assertStillKept(r)
        self.assertNotIn("cp ", r.stderr, "that copy is older than the work in the file")
        self.assertSaid(r, "diff ")

    def test_a_break_still_in_place_is_told_how_to_be_undone(self):
        self.killed()
        r = self.second_break()
        self.assertStillKept(r)
        self.assertSaid(r, "with its break in place")
        self.assertSaid(r, "cp ")

    def test_a_file_that_cannot_be_written_is_refused_not_reported_as_left_broken(self):
        os.chmod(self.source, 0o444)
        if os.access(self.source, os.W_OK):
            self.skipTest("this user writes read-only files")
        r = self.second_break()
        self.assertEqual(2, r.returncode, r.stdout + r.stderr)
        self.assertSaid(r, "Permission denied")
        self.assertNotIn("BREAK NOT UNDONE", r.stderr)
        self.assertEqual([], self.kept_copies())


if __name__ == "__main__":
    unittest.main()
