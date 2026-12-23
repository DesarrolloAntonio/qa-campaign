# The harness's own tests

A QA harness that lies is worse than no harness: the agent believes it, writes the claim into the
report, and the defect ships anyway. R8 says the tool is the first suspect — these tests are how that
stops being a good intention.

```bash
tests/run                 # every test
tests/run test_net        # one file
```

**No device, no network, no project.** Every test runs against `stub_adb.py`, a fake `adb` that answers
from environment variables, in a temp folder with its own `qa.config.json`, its own `HOME` and its own
lock folder. They pass on a laptop with nothing plugged in, in about a minute (less on
a computer that is doing nothing else), so there is no excuse for not running them.

What they pin down is the **contract**, not the implementation:

| The harness must | Because |
|---|---|
| refuse a selector that is two different controls | taking the first is how "Delete" hits the wrong Delete and the run still reads green |
| refuse a device that is not on the allow-list, **before** any shell command | that device can be someone's work phone |
| refuse everything when there is no configuration | a harness with nothing configured must say so, never print "0 warnings" |
| refuse input when another app is in front | the other campaign's app stays in the task stack |
| never print a credential | the STORE and LOG oracles are evidence, and evidence gets pasted into reports |
| refuse when it cannot read the density or the screen size | every dp figure and every tap coordinate comes from them; "assuming 420" is a measurement nobody took |
| refuse a `packagePrefix` that matches two installed apps | the vendor's other app's screens would read as this one's |
| ignore a report whose own timestamp predates the run | this run touching a file is not this run writing it |
| refuse two report files for one test that disagree | neither is the test's verdict, and summing them gives whichever colour you asked for |
| refuse a `--break` that only moves whitespace, and call a green under a break a mutation that proved nothing | "I broke it and it stayed green" is read as "this test won't go red" |
| exit 3 when a `--break` cannot be undone | a source left broken is the worst thing this tool can leave behind |
| treat an open port that answers no HTTP as **not reachable** | a dangling `adb reverse` accepts the connection with nothing behind it (measured on API 37) |
| prove offline from the **app's** side, and name a fake server instead of calling it offline | airplane mode is Android's state, not the app's |
| distinguish "adb lost the device" from "offline" | they look identical on a phone on Wi-Fi |
| refuse a throttle the emulator did not accept | `adb emu` prints `KO:` and exits 0 |
| count only reports **this run** wrote | a stale red from the previous run is not a red |
| call a crash NOT RED, and a cached task NOT RUN | neither is the test's own verdict |
| refuse a `--test` that matches two classes | the colour would be a mix of two different tests |
| undo a `--break` byte for byte, and refuse one that is not unique | a half-restored source is the worst thing this tool can leave behind |
| read a report time with no zone marker both ways before calling it stale | Gradle up to 8.x stamps GMT with no zone; read as local time, a fresh red looked hours old |
| stop everything the test command started when it times out | a child left running can write a report after the break was undone |
| count every package `packagePrefix` lists as the app — for input and for crashes | "0 crashes" over a crash of the listed debug variant is a silent all-clear |
| refuse a `$ADB` that is not a file, in `net.sh` as in `ui.py` | falling back to the adb on PATH drives through a different adb than the one named |
| hide a credential in the fake server's request line, and hide before cutting the body | `?api_key=…` and a cut-off object under a secret key both printed |
| say what a green does **not** prove | the runner passing is not the test exercising the behaviour |
| refuse to tap a label whose nearest clickable covers half the screen | its centre is another control: "Remember me" was tapped at (540,1200), toggled nothing, and read as a P1 |
| read typed text back, and type nothing `--into` a field the tap refused | a dropped first letter printed "typed"; a refused tap let the text land in another field |
| never echo what was typed into a password field | `type` printed the password it had just typed |
| mark a checkbox's label that comes from beside it | two unlabeled checkboxes printed a neighbour's text as their own |
| read the exception class from the message when a report has no `type` | an Android connected-test failure read as a crash |
| refuse a screenshot name already saved | the gate's old screenshot was read as the new build's |
| hide a secret key written as one word (`sessionid`, `JSESSIONID`, `accesstoken`) | a name in one case has no parts to read, and Django's own session cookie printed |
| call an item showing in a dropdown present — for `assert --absent` and `wait --gone` too | `find` printed it while `assert --absent` said `ok` and `wait --gone` said `gone` |
| refuse a `--break` on a file whose original is still kept from a killed run | the next run saved the broken text over the only copy of the original, then deleted it |
| answer `launch` for the package `--pkg` names, and take a list-form `packagePrefix` as the app in `a11y` and for popups | "did not bring X to the front: X is there"; `a11y` refused a config its own message suggested |
| print a chunked request body, and answer a request whose `Content-Length` is not a number | the log showed a POST that sent nothing; the app saw a dropped connection instead of the status asked for |
| type shell characters and a literal `%s` as given | each symbol arrived with a backslash in front, and `100%sure` as `100 ure` (seen on API 35) |
| hide a secret in `db` however the query renames it, and refuse a query that picks its rows by a secret's value | `select password p`, a subquery, a CTE and `substr(token, 1, 5)` all printed it: the guard looked for the word `as` |
| call only a cached **test** task NOT RUN, and a crash in the other report file a crash | a cached compile step cancelled a test that ran; a crash-only file was called "green" |
| answer with a sentence, not a traceback, to a command, a port, a routes file or a config that is wrong | a traceback reads like a bug in the harness |
| keep a host that is not a host out of the device's shell, and print usage with no device | the host is part of a command the device parses; `--help` said "no device reachable" |
| let a script gate on a switch (`state --expect`), and never echo a password with `--no-check` | `state` exited 0 either way; `--no-check` printed what it typed into a password field |
| read a rotation and a resize back from the window manager, and fail when the device did not change | a lock the emulator reverted was reported as a rotation; a resize as done 5 s before it was |
| call a process dead only when its pid is gone — `am kill`, then `kill -9` through `run-as` | `am kill` said nothing and left the process alive (measured on API 37.1) |
| send BACK for a keyboard only: not with none up, not for a stylus pill, and fail when the screen went with it | a BACK for the pill closed the app; one BACK closed the keyboard and the sheet holding the field |
| send a `%` in the probe's path as written | the path sits in a `printf` format, and `/a%20b` reached the server mangled |
| never take the control of another item with `--in`, whatever the list is made of — rows, grid, carousel | `--in text=QA_Item2` pressed Delete on QA_Item1 in a list that did not say it scrolls |
| refuse an `--index`, or a first match, that the scroll clear of the system bar made stale | the screen moved between the choice and the tap, and another row was under it |
| pair a switch with the label on its own row, or refuse | `state` answered ON for the neighbour's switch |
| call an absence UNPROVEN when the app is not on screen, and a screen with nothing to check not clean | `assert --absent` passed over the launcher, and `a11y` said "0 warnings" about an empty tree |
| read a field back after `clear`, and a font size, a theme or auto-rotate back after changing it — and remember what was there | "cleared" over a text longer than the keys sent; a campaign left the device locked in landscape |
| refuse a selector it does not understand | a mistyped key matched nothing, and `--absent` read that as proof |
| hide what depends on a secret — nested JSON, a set, a URL, a quoted or escaped value — and show a null as null | `{"user":{"password":…}}` printed; a hidden null reads like a session left behind |
| read one state of a database and its `-wal`, or refuse | a checkpoint between the two copies gives rows that were never there together |
| give a device to one campaign, and free only the one `release` names | two campaigns that start together both got it; `release` freed another device of the same campaign |
| call a test that failed and passed in one run, or a command that failed for something else, NOT RUN | a retry hid the red; a lint task that failed read as the test's green |
| say NOT PROVEN when `reach` could not ask as the app, and exit 2 when the app is not installed | the shell's answer passed for the app's |
| never say OK about an APK it could not read whole | a damaged manifest lost its `<application>`, and a debuggable APK passed |
| print the candidates of a sweep with their file and line, and exit 2 when it read nothing | an empty folder and a clean product looked the same |
| find every file, command, rule and step the documents name | `references/` and SKILL.md are instructions: one that points nowhere is a harness that lies |

## What is still open

Known on 2026-12-23. Take a line out when it is fixed or measured.

- **Not covered by a test**: `installed --apk`, `shot` on a second display.
- **Never seen on a real device**, only on the stub: `fontscale`, `night`, `rotate auto`, `clear` with `FORWARD_DEL`,
  the `ps -A` and `dd` calls of `log` and `db`, the Android 17 local-network message of `reach`.
- **`--in` can still take the neighbour's control** when the items are flat siblings, with no row and no scroll.
- **Secrets that can still print**: a token used as the user name of a URL, and a secret that a logger cut in two.
- **`db`** can read a rollback-journal database while it is being written, and refuses to join by a session id kept as `TEXT`.
- **`log`** does not read a process of the app whose name does not start with its package.
- **`--pkg` with a system dialog in front**: an absence comes out UNPROVEN.

## Adding a test

Put it beside the others, use `harness.Case` (it builds the workspace and the stub), and
name it as the sentence it defends — `test_a_crash_is_not_a_red`. When a friction report says the
harness lied, the fix comes with the test that would have caught it.
