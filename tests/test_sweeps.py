"""harness/sweeps.py: what the pasted greps missed, what they counted twice, and what must stay out."""
import os
import subprocess
import unittest

from harness import REPO, Case

SWEEPS = os.path.join(REPO, "harness", "sweeps.py")


class Sweeps(Case):
    def source(self, text, path="src/main/Screen.kt"):
        full = os.path.join(self.dir, "app", path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(text)

    def sweep(self, *args):
        return subprocess.run(["python3", SWEEPS, os.path.join(self.dir, "app"), *args], capture_output=True, text=True)

    def lines(self, result):
        return sorted(int(part.split(":")[1]) for part in result.stdout.splitlines() if part.startswith("    "))

    def test_a_dead_control_is_found_however_it_is_formatted(self):
        # Measured on seeded code: the one-line grep found the last of these and none of the others.
        self.source('Button(\n    onClick = {\n        // TODO: open the privacy policy\n    },\n) {}\n'
                    'IconButton({}) { Icon() }\nhelp.setOnClickListener { /* no-op */ }\n'
                    'Button(onClick = { TODO("later") }) {}\nButton(onClick = {}) {}\n')
        self.assertEqual([2, 6, 7, 8, 9], self.lines(self.sweep("--only", "S2")))

    def test_a_handler_that_does_something_is_not_a_candidate(self):
        self.source('Button(onClick = { open() }) {}\nButton(onClick = {\n  // go\n  open()\n}) {}\n'
                    'fun Bar(icon: @Composable () -> Unit = {}) {}\n')
        self.assertEqual([], self.lines(self.sweep("--only", "S2")))

    def test_an_error_logged_and_answered_with_nothing_is_a_swallowed_error(self):
        self.source('try { a() } catch (e: HttpException) {\n  Log.w(TAG, "failed ${e.code()} ${e.message()}")\n  return emptyList()\n}\n'
                    'try { b() } catch (e: Exception) { null }\n')
        self.assertEqual([1, 5], self.lines(self.sweep("--only", "S4")))

    def test_an_error_that_reaches_the_user_is_not_a_candidate(self):
        self.source('try { a() } catch (e: Exception) {\n  Log.w(TAG, "failed", e)\n  state.value = Error(e)\n}\n'
                    'try { b() } catch (e: Exception) { throw Failed(e) }\nrunCatching { c() }.onFailure { show(it) }\n')
        self.assertEqual([], self.lines(self.sweep("--only", "S4")))

    def test_work_that_starts_is_listed(self):
        self.source("_isRefreshing.value = true\nisLoading = true\n_state.value = Loading\nvisible = true\n")
        self.assertEqual([1, 2, 3], self.lines(self.sweep("--only", "S4")))

    def test_a_preview_and_a_test_are_discarded_and_counted(self):
        self.source("@Preview\n@Composable\nfun P() {\n  Row { A(onClick = {}) }\n}\n\n@Composable\nfun Real() { A(onClick = {}) }\n")
        self.source("A(onClick = {})\n", "src/test/ScreenTest.kt")
        r = self.sweep("--only", "S2")
        self.assertSaid(r, "3 candidates · 2 discarded (1 @Preview, 1 test source) · 1 to read and drive")
        self.assertEqual([8], self.lines(r))
        self.assertEqual(3, len(self.lines(self.sweep("--only", "S2", "--all"))))

    def test_a_generated_copy_is_not_a_second_candidate(self):
        self.source("A(onClick = {})\n")
        self.source("A(onClick = {})\n", "build/generated/Screen.kt")
        self.assertSaid(self.sweep("--only", "S2"), "S2: 1 candidates")

    def test_todo_is_a_placeholder_and_todo_in_spanish_is_not(self):
        self.source('<string name="a">TODO write this</string>\n<string name="b">Borrar todo</string>\n', "src/main/res/values/strings.xml")
        self.assertEqual([1], self.lines(self.sweep("--only", "S5")))

    def test_zero_files_read_is_not_a_clean_sweep(self):
        self.source("nothing", "notes.txt")
        r = self.sweep()
        self.assertEqual(2, r.returncode)
        self.assertSaid(r, "this is not a clean sweep")

    def test_web_and_swift_have_their_own_shapes(self):
        self.source("<a href=\"#\">Help</a>\n<button onClick={() => {}}>Go</button>\nload().catch(() => {});\nsetLoading(true)\n", "web/App.tsx")
        self.source("Button(\"Help\", action: {})\ndo { try save() } catch { print(error) }\nisLoading = true\n", "ios/App.swift")
        r = self.sweep()
        self.assertSaid(r, "S2: 3 candidates")
        self.assertSaid(r, "S4: 4 candidates")


if __name__ == "__main__":
    unittest.main()
