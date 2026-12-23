# Regression tests

The detail behind `SKILL.md` R6, R7 and R13. Read it before writing the first regression test of the campaign.

## Seen red (R6)

**A regression test does not exist until you have watched it fail.** This is not mutation testing;
it is one deliberate break per test, recorded:

- a test for a **fix**: revert the fix, run, see red, restore, see green;
- a **negative pair** (R7): invert the guard it protects;
- a **migration test** (R14): drop the column default or the `ALTER`;
- a fix that **removes** something — a stored field, a parameter, a call — has nothing to revert
  *to* without rewriting the old code: break the part that can come back instead (the clean-up of
  what was stored, the guard that stops the call) and say in the report that this was the break;
- a fix that lives in a **build-type value** (a release or QA `buildConfigField`, a manifest
  placeholder) that no unit-test variant compiles: the red and green are **the generated files of
  each variant** — read the built `BuildConfig` or merged manifest before and after, and say so; it is
  a check, not a test (measured: AGP 9 builds unit tests for debug only — by default:
  `android.onlyEnableUnitTestForTheTestedBuildType=false` in `gradle.properties` brings them back, and a real red
  with them. It changes the build: ask first);
- anything else: name the one-line change that must make it fail, and make it.

**Red for the reason the test names.** Read the failure: it must be the test's own check saying
"expected this, got that". A crash, a compile error, a timeout or a test-runner failure *before* the
check is not red — the test never ran. Measured: on an Android 17 emulator every UI test crashed
inside the testing library before checking anything, and that crash was read as the red. The same
goes for green: the test ran and passed — not skipped, and **not handed back by a build cache**. The
red and the green of the test a fix touches come from a real run — `harness/redcheck.py` runs the test and says RED, GREEN or NOT RUN from
the reports that run wrote, and with `--break FILE OLD NEW` makes the break itself and puts the file
back, checked byte for byte (measured: a break undone by hand left four files broken after a correct
red) (by hand, Gradle: `--rerun --no-build-cache`
on that test task), and **the result you read must be from that run**: check the report's time is
after the run started. Measured twice in a row: a break re-applied after a restore came back
UP-TO-DATE, and the report on disk was the previous run's. **In shared code, name the target:** a
Kotlin Multiplatform test has an Android task and an iOS task, and a final run re-ran only the iOS one
while the Android copy of the very test the fix added was up to date (measured) — the green you report
says which target ran it. The whole identity of a regression test is **task + report file + class +
method**: `--test` gives the last two, the report path `redcheck.py` prints gives the first two, and
`--reports <dir>` narrows the search to one task when a class name is shared. Two report files
answering to one `--test` with different colours is NOT RUN, not a red.

**A green is the runner's verdict, not the product's.** A test that returns early, swallows its
exception, or ends in an assertion that cannot fail passes exactly like one that checks something.
Nothing in a report distinguishes them — which is why the red comes first: *that* is what proves the
test can see the behaviour. A green with no red behind it is an UNPROVEN dressed as a pass.

**A break that was applied is not a mutation that was validated.** When you break the code and the
test stays green, the honest reading is not "this test won't go red": it is one of two findings —
the break missed what the test asserts, or the test does not cover it. Break the line its own
assertion depends on; if it still passes, **the test is the finding**. `redcheck.py` refuses a break
that only moves whitespace and says MUTATION NOT VALIDATED for the rest.

**Check what the test touched.** A red is only as good as the element it acted on:
- **a selector that can match twice** — two panes on screen, each with a back arrow of the same
  description — takes the first one. A test pressed the wrong arrow and "rotating leaves Notes" was a
  finding the selector invented (measured). When a red is surprising, count the matches (`ui.py find`
  lists them) and scope the selector to its pane;
- **what isn't on screen doesn't exist** for UI tests: in landscape, a field below the fold of a
  scrolling dialog is invisible to UiAutomator, and a rotation test looking for it was red with and
  without the fix (measured). Assert on something visible in both orientations, or scroll to it first.

**A test that never ends is neither red nor green.** A regression test for an endless re-save looped
inside the test and held the module's run at full CPU for twenty minutes, in silence (measured).
Give every run a time limit — Gradle `tasks.withType<Test> { timeout.set(Duration.ofMinutes(15)) }`,
JUnit 5 `@Timeout`, JUnit 4 `@Test(timeout = …)`, coroutines `runTest(timeout = …)`; macOS has no
`timeout` command (`gtimeout` from coreutils, or `perl -e 'alarm shift; exec @ARGV' 900 ./gradlew …`),
and a test task has no limit of its own by default. Make a loop *fail* rather than spin — a fake that refuses the call after the few it expects — and a run that
stays silent past its limit is stopped and reported as a hang, which is a finding in itself.

A fix with **no** test is allowed — a visual defect, a device-only behaviour — and the report says
so in those words (`device-only, no test — because …`). What is not allowed is a test that was never
seen red: that is how a suite grows to a thousand green tests that assert nothing. **When the test
environment can't reproduce the defect** — a Compose test window is taller than a phone, so a sheet
cut off on the device shows whole in the test (measured) — a test written anyway stays green whatever
the fix does: delete it, and call the fix device-only with that reason. The same when the test **can't
drive the path reliably** — list rows with no test tag, where every way of tapping them from the test
flaked (measured): verify the fix on the device, call it device-only, and put the missing hook (a
`testTag`, an accessibility id) in the user queue as the change that unblocks the test. A test that
passes one run in three is not kept in the suite, and the fix is not held back waiting for it.

## Negative pairs (R7)

A test that asserts "X is not deleted" needs its twin asserting the case where X *should* be
deleted. Otherwise a fix that simply breaks the whole feature passes.

Every "doesn't happen" test carries its "does happen" pair. Where there is no absence to assert — a
cosmetic fix — there is no pair, and the report says "n/a".

**A break that leaves the test green means the test is wrong**, not that the pair is unnecessary.
Measured: inverting the guard of a "not pruned" test left it green, because its fixture page still
contained the bookmark — the assertion was true for another reason. Find that reason before trusting
either test.

The same shape applies to **authorisation**, and it's cheap: three accounts — **A** owns, **B** is
granted access, **C** is granted nothing. Every share/permission feature is tested from B (sees it,

## Accounts and roles (R7)

campaign that only ever logs in as the owner has not tested permissions at all.

**Roles are permissions too.** An owner and a read-only visitor, an admin and a member: each role
gets its own account, and each is tested for what it can do *and* for what it must not — the
read-only account's write is refused by the server, and the app says so instead of pretending. The
account with the fewest rights is the negative pair. **B is needed wherever the app can have more
than one signed-in identity**, sharing or no sharing; only a product with a single fixed account has
nothing to leave behind. C goes when there is nothing to be denied — no sharing and no roles.

**A second account is still needed whenever the app keeps anything per account** — a session, a
cache, a search, a log — even on a backend where every account sees the same data. There B is not
about permissions: it is about **what one session leaves for the next**. Measured: on a single-library
server with no sharing or roles, B found a leftover search and the previous account's network log.

## What a fix leaves behind (§2.2, step 3)

For each finding the **fix mode** covers: fix it, write the regression test, **see it red**
(R6), add its negative pair where the test asserts an absence (R7). Everything else: write it up
(§2.3) and queue it. Stop only for what R2 lists. **Record which modules the fix touched** —
`git diff --stat` — in its row: a gate closes on the code as it was that day, and a later fix in
shared code can undo it without anything noticing (audit). At the release gate, re-drive the
inventory rows of earlier processes whose module a later fix touched, and list them in that
report.

## Verifying the fix on the device (§2.2, step 5)

Verify each fix **in the running system**, not only in the test — and first prove the running
system **is the build with the fix**. A failed build stops here: never install whatever the last
successful build left behind, and **never hide the build's exit code**: a build piped through
`grep` to shorten its output looked fine, the install pushed the previous APK, and the run that
followed damaged data (measured). Install only when the build command itself exited 0. Measured
again elsewhere: a build failed, the install pushed the previous APK, and old code on the device
read as "the fix does not work". On Android, `ui.py installed --apk <file>`
refuses unless the installed app is that exact file. Then drive it **in the exact state the finding
was measured in** — the same data, an empty account if it was empty — and **the way the user gets
there**: a gesture, not the function behind it. A fix went green in its test, which called
`refresh()` directly, and failed on the device, where an empty list passed no drag to
pull-to-refresh at all (measured). A test proves the function; only the device proves the path.

## The whole suite (R13)

Per-module test runs pass while the repository-wide build is broken — typically stale fakes in
*other* modules after an interface changed. Run the full suite at every gate, not at the end. **A fix
that changes wording** breaks every test that pinned the old words, in modules the fix never touched:
grep the test sources for the old string before running the suite, and update them in the same
change (measured).

A result restored from the build cache counts here: same inputs, same result, and the gate asks
whether the repository as it stands is green. Say it in the report — *"722 tests, 688 from cache"* —
because a cached pass is not the real run R6 needs for the tests the fix touched (measured: 688
results came back in 5 s without running).

Two ways the count lies, both measured: Gradle's `--rerun` applies to **the task just before it** —
`gradlew test --rerun` reran nothing that hadn't changed, so name the task
(`:data:testDebugUnitTest --rerun`) — and a report folder keeps XML from tasks the build no longer
runs, so summing every `TEST-*.xml` inflated three gates' totals. **Count only the reports this run
wrote**: their time is after the run started.

On a multi-module build most modules are up to date and write no report at all, so the honest count
has two parts — say it that way: *"405 tests ran this time; the other modules were up to date with
unchanged inputs (last green at `<commit>`)."* When a process changed no code, the honest line is
*"no code changed in this process, so no test ran; last green at `<commit>`"* — not "0 results",
which reads like a broken command. And **a task that never reached the device is not
green**: a module that failed with *"No compatible devices connected"* inside an otherwise green run,
with the device connected, ran nothing (measured). Run that module alone and report both runs.

**A test that fails and then passes** within the same gate is not noise to be dropped: name it by id
in the suite line — *"1.103 passed, 2 passed on a rerun: `<ids>`"* — and file it as a finding (P2,
unless what it failed on is the product's). Excluding it from the run hides exactly what a campaign
exists to see.

**On a repository with several application modules**, the suite is the app under test plus every
module downstream of what the fix touched — read that from the build files, run them as named tasks,
and say in the report which modules were left out and why.
