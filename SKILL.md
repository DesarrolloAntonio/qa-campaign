---
name: qa-campaign
description: Test a whole product before release and come out with evidence instead of confidence — gated processes, every control inventoried, sweeps for what the product is MISSING, every claim checked against more than one oracle, and no regression test that has not been watched failing first. Use when asked to test an app or a feature properly, to audit one end to end, to prepare a release or a store submission, or when "we tested it" has to mean something. An Android device harness is included; other platforms need their own. Not for writing unit tests, chasing one known bug, or setting up CI.
license: MIT
metadata:
  keywords: "qa, release, testing, android, ios, web, offline-first, regression"
---

# QA campaign

A process for testing a whole product before release, in a way that produces evidence instead of
confidence.

> **After a compaction you may only have the beginning of this file.** A campaign takes hours, and when the
> conversation is summarised only the first part of a skill comes back. If you did not just read this file
> to its end, **re-read it from disk now**, then the top of `CAMPAIGN.md` and its queue, before the next tap,
> fix or gate. The same at the start of every process, and in every new session.

**The fourteen rules, one line each** — §1 says what each one asks and why:

| | |
|---|---|
| **R1** | Processes in sequence, each closed by a gate. *Unproven* is a result, and never a pass |
| **R2** | What needs the human goes to one queue; stop only for a P0, a blocker, leaving the agreed ground, and one calibration |
| **R3** | List every control and entry point before testing any |
| **R4** | Sweep for what the product does *not* have |
| **R5** | Never one oracle: a write needs two of screen, store and server. A screenshot counts once opened |
| **R6** | A regression test does not exist until it was seen failing, for the reason it names |
| **R7** | "X is not deleted" needs its twin "X is deleted"; permissions are tested from who must not have them |
| **R8** | When the tool reports a defect, the tool is the first suspect |
| **R9** | Recreate the UI on every screen, and check that it really happened |
| **R10** | Destroy only what the campaign created, on a server you may break |
| **R11** | Never type, print or pass on a command line a real credential |
| **R12** | Report your own mistakes, and what was *not* driven, in the same message as what was |
| **R13** | The whole suite at every gate, counting only what this run wrote |
| **R14** | A store change ships with its migration, and the upgrade is tested over real old data |

**The scripts in `harness/` are the cheap half.** What finds defects is the set of rules below. Each
earned its place on a real release campaign — most because its absence let a real bug through, a few
because they stopped the campaign from lying about what it had done. **(measured)** marks something that
happened on one, not a hypothesis. The rules are generic and the examples are not: read a trash, a shared
note or a server quirk as *"the kind of thing"*, and substitute your own.

**How to read this.** This file is the whole method, short: read it once, now, before running anything.
Each rule says what to do and why; the file it names has the detail — the commands, the traps and what
each one cost — and is **read when the campaign reaches that point**, not before:

| When you are about to… | Read |
|---|---|
| set a campaign up (§2.1) | [`references/setup.md`](references/setup.md) |
| run the absence sweeps (R4) | [`references/sweeps.md`](references/sweeps.md) |
| write the API adapter | [`adapters/README.md`](adapters/README.md) |
| build the session, or test sign-in and sign-out (R11) | [`references/session.md`](references/session.md) |
| create the first fixture, or provoke a server error (R10) | [`references/server-and-fixtures.md`](references/server-and-fixtures.md) |
| drive the first screen, or judge what an oracle said (R5, R9) | [`references/oracles.md`](references/oracles.md) |
| test anything offline (R1) | [`references/offline.md`](references/offline.md) |
| write the first regression test, or close a gate on the suite (R6, R7, R13) | [`references/regression-tests.md`](references/regression-tests.md) |
| change the local store, or test the release build (R14) | [`references/release.md`](references/release.md) |
| prepare a Google Play submission | [`references/play-store.md`](references/play-store.md) |
| close the campaign (§2.4) | [`references/friction-log.md`](references/friction-log.md) |
| decide that a screen or a crash is the app's fault, on Android | [`harness/android/GOTCHAS.md`](harness/android/GOTCHAS.md) |
| work on another platform | [`harness/README.md`](harness/README.md) — the seven capabilities a harness must provide |

The plan, the process report and the inventory have their shapes in [`templates/`](templates/).

---

## 1. The rules

### R1 — Gates, not a checklist

Split the product into **sequential processes**, each ending in a **gate**. A flat checklist of
N scenarios × M devices is never executed; a short list of gates with a hard stop at each one is.
A *module* here is a feature area — a top-level destination and the screens under it — not a build
module. The order, one platform at a time:

```
shell → one process per feature module (primary target, online)
→ second form factor / window size → offline → second device or account → release build
```

Later processes are the ones that can invalidate earlier work if they change; that is why they come
after. Drop what does not apply. When the product's devices are **shared between people** (a fleet app, a
shift terminal), switching the signed-in person belongs in the shell gate.

**A gate closes when** the full suite is green (R13; in *report only*, no redder than setup's baseline), the fixtures are cleaned (R10), the run report is
written, and every finding is dealt with as the **fix mode** says (§2.1): in *fix severe* and *fix all*,
the ones the mode covers are fixed and verified in the running system and the rest are deferred with an
id in the queue (R2); in *report only*, each is documented to the standard of §2.3 and nothing in the
product changes. Items in the queue are not open work for gate purposes — that is what the queue is for.

**UNPROVEN is a result, and it is never a pass.** Three outcomes look alike in a report and are not: it
works, it is broken, and *nobody could tell*. The third is written down with that word, next to what it
was about and what stopped you: a selector that matched two controls, a measurement the device would not
give, an oracle that was not available, a flow that needs an account you don't have. The harness says it
in its own words — a refusal, `NOT RUN`, `NOT PROVEN`, `MUTATION NOT VALIDATED` — and none of those is a
pass. An unproven item either keeps the gate open or goes to the human queue as itself (R2). Turning one
into a pass, quietly, is the cheapest way there is to make a whole campaign worthless.

**A gate that needs the human** — one question tells the two cases apart: *can the process be driven at
all without the answer?*

- **No** (a device to create, an account to fill in): the gate waits, but reading doesn't. Prepare the
  next process from the code — its inventory, its suspects — and drive, fix or commit nothing for it
  until the gate closes; re-read what was prepared then, because the answer can change it.
- **Yes, one criterion is missing** ("every entry point reachable" needs them signed in to another app):
  close it **assuming the queue item**, name the item in the log, and reopen it if the answer comes back
  different.

**How deep offline goes** is decided once, at setup, from the code, and written at the top of
`CAMPAIGN.md` with the clue that decided it:

| Depth | The product… | Offline testing |
|---|---|---|
| **None** | talks to no server | no offline gate, no API oracle, no adapter — the rest of the method stands |
| **Short** | talks to a server and keeps nothing of its own, or only a **read-only cache** | inside each module's process, no gate of its own: every screen says clearly that it can't reach the server, nothing spins forever (S4), nothing pretends a write was saved — and, **as a check of its own**, it recovers when the network returns |
| **Full** | **writes locally first** (offline-first): a queue of the user's own pending writes, or edits that land locally before the server answers | every control driven online *and* offline, the **mix** of both on one record, **and** a gate of its own for the drain: every write queued, sent, conflicts resolved, nothing lost |

A queue that carries only telemetry or logs is not an offline-first store. When the clues disagree, take
the deeper level. The clues, and the checks at full depth that a control-by-control pass lets through —
the mix, a child of a parent made offline, copies field by field, discarding a pending change, a `401`
with writes waiting — are in `references/offline.md`.

### R2 — Defer everything that needs the user

Anything that needs a human — a real login, a physical device, a product decision, any **irreversible
action on real data** — goes into a **single queue at the end of the plan**, not inline; otherwise the
campaign stalls on its first blocker and never restarts. Every entry records **which gates were closed
assuming what**, so that an answer that changes the assumption reopens them.

**At the close of every gate, show the queue as it stands and carry on without waiting.** Two groups, in
this order: the few items that **change what the campaign does next**, one at a time; then everything
else in **one list**, each with your recommendation and why in one line, answered in one go. Thirteen
questions in a row tire the human, who stops reading them halfway (measured).

**Don't stop for each finding** — that turns the human into the bottleneck. Stop **at once**, and only, for:

1. **A P0** — data loss, a security hole, real data at risk. First check **which builds reach it**: a
   screen gated by build type or flavor is rated for the builds users get (§2.3; a campaign stopped for a
   P0 in a debug screen — measured). One found while setup is still looking goes first in setup's round of
   questions.
2. **A blocker** — the rest of the process can't be tested (the app won't launch, login is broken). Say
   what is blocked and what can still be tested.
3. **Leaving the agreed ground** (§2.1): creating or deleting a device, building or starting a server,
   downloading and running something, pointing at a server that is not the agreed one, **changing the
   build configuration or a device setting** (a new build type, a cleartext exception, a system setting),
   or any irreversible action on data the campaign did not create. Ask first.
4. **Calibration, once per campaign** — after the **first P1-or-worse finding**, show it and confirm that
   the severity and the fix mode match what the human expects. Then carry on uninterrupted.

### R3 — Inventory before catalogue

Before testing a module, **enumerate its controls** from the code: every button, menu entry, dialog,
gesture and field of its UI state — *and* every entry point that is not a control: deep links, share
targets, notification actions, widgets, shortcuts. Those live in the manifest or the router, not the UI
layer. `templates/inventory.md` is the shape. Most plans never do this, so they test a guess at the
product instead of the controls that exist.

- **Some entry points exist only with certain data** — a Home section shown only when something is
  coming up wasn't there on the day it was tested (measured). Note them as such, and re-check when the
  data changes, not only when the code does.
- **A delegated inventory is a list of suspects.** A subagent reads a large area fast and states guesses
  with the same confidence as facts; two didn't hold on the device (measured). A finding exists only once
  driven.

### R4 — The absence sweeps (what the product does NOT have)

R3 is **structurally blind to missing features**: what doesn't exist leaves nothing to enumerate. So run
five sweeps — **once, for the whole product, at setup** — and file each finding under its module. *The
whole product* is the app under test plus the shared modules it depends on. Before a module's process,
re-read its findings; re-run its sweeps only if its code changed since.

| # | Sweep | In one line | Catches |
|---|---|---|---|
| **S1** | Data held but never shown | fields of the UI state or domain model that no screen paints, and values a screen decides with but never states | a settings screen that never says which server you're connected to |
| **S2** | Dead control | empty or TODO handlers, including empty lambdas passed down; routes with no destination | a "Privacy Policy" button that does nothing (a store blocker) |
| **S3** | Expected absence | walk the **reference** (REF, R5), write down every feature name, grep your code for each | no quota, no changelog, no clear-cache |
| **S4** | Stuck when something fails | where work starts, is it undone on the **failure** path too? Then error handlers that are empty or only log | a spinner nothing clears after the server says no |
| **S5** | Placeholder that ships | lorem, TODO, test strings and raw resource keys in what users read | a "TODO" label in a dialog |

`harness/sweeps.py <source folders>` prints the candidates of S2, S4 and S5. How to do S1 and S3, **the discard list that is part of each sweep**, and what to do with a candidate you can't
provoke: `references/sweeps.md`. Three things hold for all five:

- **A candidate is not a finding** until it is driven. Each sweep reports numbers that add up: `27
  candidates · 19 discarded (previews, default values) · 8 driven · 3 confirmed`, and unproven when nobody
  could tell. Zero hits is not zero problems either: say which grep returned zero.
- **Without a REF, don't invent one**: a list you write yourself has the same blind spot as your code. Queue
  "is there a reference?" and do only the platform half of S3, from the platform's own published list
  (`references/play-store.md` for Android). A sibling (the other platform's client, the previous version) is a
  *different* net: it says nothing when both lack something.
- **An absence is not automatically a defect.** Write which of the six it is, beside it: **defect** —
  something in the product already promises it (a menu, a label, a plan), the only one that is a finding ·
  platform difference on purpose · the backend does not offer it · **product decision** (→ queue, with what
  you found, not with a severity you chose) · not applicable · unknown (→ queue).

### R5 — Never one oracle

An oracle is something you can query that answers yes or no:

| Oracle | What it is | Where it comes from |
|---|---|---|
| **UI** | the screen as text — accessibility tree, DOM | the harness |
| **STORE** | the client's own persistence — SQLite, IndexedDB, settings files, the background work queue | the harness — and a project-side reader for formats it can't decode |
| **API** | the server, queried independently of the client | your adapter |
| **EYE** | a screenshot, opened and read by a human or a model | the harness |
| **LOG** | what the app writes to the system log — where secrets leak, and which path ran; never proof that anything was saved | the harness (`ui.py log`, secrets hidden) |
| **REF** | the implementation that is the **full list of what the domain supports** — the vendor's web client, the spec. Siblings are not REF: they share your blind spots | you |

- **A claim that something was written, synced, granted or deleted needs at least two of UI / STORE /
  API.** An optimistic UI reporting success for a write the server refused is invisible to any single one;
  a form that closes on save has told you nothing. A pure-UI claim needs the UI plus a second look: EYE,
  or the UI again after a recreation (R9).
- **Two oracles only agree when they are about the same thing.** A claim names the fixture (`QA_Item_17`,
  not "the item"), the account, the build, and the order the oracles were read in — the second reading
  *after* the write. Two correct answers about different rows read exactly like one.
- **Every screen a gate calls verified has had its screenshot opened and described.** The dump says what
  text is there, not whether it is cut off, overlapping or crowded: opening screenshots that had only been
  saved found eight more defects (measured).
- **When oracles disagree**, that is a finding until R8 shows an oracle wrong. Online, API decides.
  Offline, STORE's pending queue decides, and API only after the drain.
- **Permissions are a screen too**: asked, denied, "don't ask again", and revoked between runs.
- **When it is unclear what the product should do, REF decides.** What REF does not settle is a product
  decision: queue, not a guess.

What the UI tree leaves out (modals, maps, chip states), servers that contradict themselves or settle
late, and how to drive permissions: `references/oracles.md`.

### R6 — Seen red, always

**A regression test does not exist until you have watched it fail**, for the reason it names. One
deliberate break per test, recorded: revert the fix, run, see red, restore, see green. For a negative
pair, invert the guard; for a migration, drop the `ALTER`; for anything else, name the one-line change
that must make it fail, and make it.

- **Red is the test's own check saying "expected this, got that".** A crash, a compile error, a timeout
  or a runner failure *before* the check is not red: the test never ran (measured: a crash inside the
  testing library was read as the red).
- **Red and green come from a real run, this one** — not skipped, not from a build cache, not last run's
  report. `harness/redcheck.py` runs the test and says RED, GREEN or NOT RUN from the reports that run
  wrote; `--break FILE OLD NEW` makes the break and puts the file back byte for byte.
- **A break that leaves the test green is a finding about the test** (or the break missed what it
  asserts): break the line its own assertion depends on; if it still passes, rewrite or delete the test. A
  green with no red behind it is an UNPROVEN dressed as a pass.
- **Give every run a time limit.** A test that never ends is neither red nor green; it is a hang, and a
  finding.
- **A fix with no test is allowed** — a visual defect, a device-only behaviour, a path no test can drive
  reliably — and the report says so: `device-only, no test — because …`. What is not allowed is a test
  never seen red, or one that passes one run in three.

Selectors that match twice, build-type values, multiplatform targets, shared class names, timeouts per
framework: `references/regression-tests.md`.

### R7 — Negative pairs

A test that asserts "X is not deleted" needs its twin asserting the case where X *should* be deleted;
otherwise a fix that breaks the whole feature passes. Where there is no absence to assert — a cosmetic
fix — the report says "n/a".

The same shape applies to **authorisation**. Three accounts: **A** owns, **B** is granted access, **C** is
granted nothing. Test every share and permission from B (what was granted and nothing more) *and* from C
(nothing); a campaign that only signs in as the owner has not tested permissions at all. **Roles are
permissions too**: one account per role, and the server refuses what the role must not do, and the app
says so. **B is needed wherever the app can have more than one signed-in identity**, sharing or not: it
is also what one session leaves for the next. C goes only when there is nothing to be denied.

### R8 — The harness is under test too

When your tooling reports a defect, **its first suspect is itself**. A false positive costs more than a
miss: a tool that cries wolf gets ignored, and then it misses everything. The mirror image is a **silent
all-clear**: a tool that cannot reach the device, or has no configuration, must refuse, never print "0
warnings".

When you change a harness, prove it in **both directions**: the false positives are gone *and* a real
finding is still caught. This one has its own tests — `tests/run`, a fake `adb` and no device; run them
after touching anything under `harness/`, and bring the test that would have caught it with every fix.

### R9 — "The UI gets recreated" is an axis of its own

Every platform has a moment where it throws the UI away and rebuilds it from whatever state you bothered
to save. No catalogue derived from the UI will ever cover it, because nothing in the code enumerates it.
Ask it of every screen, especially with a **half-filled form, an open dialog or a scrolled list**.

| Platform | What recreates the UI |
|---|---|
| Android | rotation, process death (`ui.py kill`), font size (`fontscale`), dark theme (`night`), split-screen |
| Web | reload, restore from bfcache, tab discard |
| iOS | rotation, jetsam, scene reconnection, multitasking resize (Split View / Stage Manager — a compact↔regular size-class change) |
| Desktop | window resize across a breakpoint, sleep/wake |

- **First find out what recreates the UI in *this* app.** One that handles a change itself
  (`android:configChanges`) recreates nothing when it rotates: counting that as an R9 test counts a
  non-event (measured). Process death always counts, unless a cold start is by design a sign-out.
- **Assert that it actually happened**: read the rotation or the size back from the system. Writing
  `user_rotation` does not rotate the screen while auto-rotate is on, and the test passes without having
  tested anything.

### R10 — Destructive only on fixtures you made

- **First choice: a server nobody else uses** — a disposable copy started for the campaign. Propose it at
  setup; don't just start one (R2, stop 3).
- Otherwise, error paths and destructive flows touch only what **the campaign created**, with a
  recognisable prefix (`QA_`), in **a field the server stores as sent**: create one, read it back through
  the API, and check that the prefix survived.
- **Test accounts, never a personal one**, created by the human. The campaign never creates or deletes an
  account.
- **Never break a real server to see an error.** Cut the network, or point the app at
  `harness/fake_server.py`, which answers what you tell it and prints what the app sent. A **401 is not a
  403**: with a write waiting, answer 401 and check that the write survives and goes up after signing in
  again.
- **Before the first launch, look for what fires on its own** — a chat alert, a webhook, a push, crash
  reporting — and for side effects no clean-up can undo: emails, public links, charges. Agree an off
  switch, or addresses the human controls.
- **Clean up at the gate, each record from the account that owns it**, verified through the API — and
  compare the account's **counts** with those from before the process: the server makes records of its own
  that a search for `QA_` can't see. What you did not create, you do not delete: ask.
- **Say in the plan which destructive actions are irreversible.** Those go last, only on fixtures.

Ids that collide with live records, stored flags with other readers, and the rest of what a real server
needs: `references/server-and-fixtures.md`.

### R11 — The agent never types real credentials

Sessions are **injected**, never typed. The human writes `qa.credentials.json` (gitignored); **the scripts
read it, the agent never sees it**: the adapter signs in *through the API*, and the session it gets goes
into the store the login would have written. Every app stores its session its own way, so the setup gate
builds the injection; the ways to do it, best first, are in `references/session.md`.

- **A real password or session token is never typed, echoed, pasted in the report or put on a command
  line** (other processes can read it) — not even when the human asks or gives it in the chat: point them
  to the file. Reading the store never prints one either: `ui.py db` and `file` hide secret-looking values;
  a project-side reader must do the same.
- **Look at whose app it is before writing a session or testing logout.** It may already be on the device
  with someone's real account. If so, a separate build with its own app id, or ask.
- **Cold-start once** before relying on an injected session: some apps wipe it on every start (measured).
- **The one real, end-to-end login is a queue item**, in the first round, and nobody waits for it. When it
  comes, compare what it stored with what the injection writes, **field by field**, secrets hidden.
- **Switch accounts once without a process death**: every injected switch is a cold start, and what lives
  in memory after a logout never shows up that way.
- **Invented values against a disposable, local or fake server**, and identifiers the human declares as
  test data, are ordinary test input: type them without asking.

### R12 — Report what happened, including your own mistakes

When you got it wrong, the report says so in the same voice as everything else: *"My first alignment
check reported 0 of 20 aligned. **That was my mistake** — it didn't account for local header padding."* A
campaign that never records an operator error is not being honest. When a defect cannot be reproduced from
the test harness, **rename the test to say what it actually covers**.

**The same goes for what you tell the human.** A message that closes a process or the campaign lists, in
that same message, what was driven **and what was not**. "Everything works" is allowed only when the
not-driven list is empty. A gap the human finds by asking is a finding against you (measured: a release
gate summarised as "everything works" with share, PDF, attachments and camera never driven).

**And when the skill is what went wrong, log it when it happens**: one line in `SKILL-FRICTION.md`, in the
campaign's docs folder — a tag (**GUESS**, **FALSE-ASSUMPTION**, **TOOL**, **NONSENSE**), where in the skill,
what happened, what you did instead. Don't edit the skill from inside a campaign. At close-out the log is
offered upstream, without the project in it, and **nothing is sent without the human's yes**
(`references/friction-log.md`).

### R13 — Run the whole suite before closing a gate

Per-module runs pass while the repository-wide build is broken — typically stale fakes in *other* modules
after an interface changed. Run the full suite at every gate, not at the end.

- **Count only the reports this run wrote**, and say what came from cache: *"405 tests ran this time; the
  other modules were up to date (last green at `<commit>`)."* If the process changed no code, say that.
- **A task that never reached the device is not green**, even inside a green build.
- **A test that fails and then passes is named, by id**, and filed as a finding, not dropped as noise.

What counts as the suite in a repository with several apps, and how the count lies:
`references/regression-tests.md`.

### R14 — Every change to the local store ships with its migration, and the migration with a test

A released version has users with data in the **old** shape: a schema change without a migration is data
loss on upgrade, and a migration without a test is a guess. Test it against the real engine and see it red
(R6). The release process then does the thing the test only models: **install the previous release, create
data, install the new build over it**, and check STORE and API.

- **"Once" means once per device, not once per version**: a one-time job must do nothing on the second
  upgrade. Test it by upgrading twice.
- **The version must be above the highest one shipped from any branch**, not only from this one.
- **The release build is scoped from what the build type changes** — everything R8, signing and
  build-type values can reach — not from a sample. Each path is driven, or named as not driven.
- **It isn't debuggable: no injected session, no STORE.** Plan the human's login, or the fake server with
  recorded answers, when the process is planned.

Signing, how to build the previous release, and the fake-server route: `references/release.md`.

---

## 2. Running a campaign

What is true lives in files, written as it happens and not at the end: the plan and the queue in
`CAMPAIGN.md`, each process in its `NN-<area>.md`. Your memory of them does not survive a compaction.

### 2.1 Set up (once per project)

`references/setup.md` has each step in full, with what went wrong in each. Read it now.

**Is there a `CAMPAIGN.md` already?** *Open*: resume it — read the plan, the process files and the queue,
check each step below against it, and ask what is missing **before** any more work. *`Status: closed`*: start a
**new** campaign in a dated folder beside it (`docs/qa/<date>/`); the closed one is a baseline that is
never edited, and its fixed defects are re-checked, not re-reported. What changed since — the commits, the
server's version, the target OS — sets the **order**, not what is skipped.

**Look first, without touching** — `git status`, devices and what runs on them (`ui.py avds`), whether the
server answers, manifest and build files, whether the release build can ship at all (from the computer only:
nothing is installed yet), what QA work the repo has. **Then ask once, in one round of at most four questions:**

1. **Fix mode** — *fix severe* (default: P0 and P1 fixed, each with its test seen red; P2s and product decisions to the
   queue), *fix all* (P2s too), or *report only* (nothing in the repository's source changes, not even
   tests). After a closed campaign, also the **scope** of this one: everything, what changed since, or only
   what newer rules can see — each with what it costs.
2. **Commits, and where the work goes** — may the agent commit at each gate? On a branch of its own
   (`qa/<date>`, the default) or on this one? Where do the campaign's docs live, and is that folder served
   anywhere?
3. **Devices and build** — propose one; name the ones that are busy or off-limits. Which app, when there are
   several, and **which build users get**, because severity is rated for that one.
4. **Server, accounts and data** — which server, whose data it holds, which account per role, what must not
   be touched, what fires on its own. No test server: propose a disposable one.

Say in each question the default you will use for whatever it leaves out, so that silence is an answer too.
Uncommitted changes are part of that round: **commit them, stash them, or accept them as the baseline —
the human's choice, never yours**, or the campaign's diff mixes with someone's work.

Then, in this order:

1. Record the answers — and the commit as **Build at start**, the skill's as **Skill at start** — at the
   top of `CAMPAIGN.md`, from `templates/CAMPAIGN.md`, in the campaign's docs folder. Nobody asks them again.
2. Create the branch, if that was the answer, from a clean tree, and **run the whole suite once**: that is the
   baseline, in `00-setup.md`. A test already red is a finding of its own, not the campaign's doing.
3. Decide the offline depth (R1) and fill in the process list.
4. Add `qa.config.json`, `qa.credentials.json` and `qa-shots/` to the project's `.gitignore` **before
   creating any of them**.
5. Write `qa.config.json` from `qa.config.example.json`. List **only** the test devices, an emulator **by its
   AVD** (`avd:<name>`) and not by its serial. From then on the scripts refuse any other device — **but raw
   `adb` and Gradle don't**: `S="$(ui.py serial <alias>)" && ANDROID_SERIAL="$S" <command>`, the `&&` included: with
   an empty serial Gradle installs on, and uninstalls from, **every** device attached.
6. Write the **API adapter** (`adapters/README.md`). Look at whose install is on the device (R11), put **the build
   under test** on it, and check that **the app on the device reaches that same
   server** (`net.sh reach`): this computer reaching it says nothing about the device.
7. Run the five absence sweeps (R4), before writing any catalogue.
8. Build what every process stands on, each a line in `00-setup.md`: **the session** (R11 — the
   injection, the cold start), **one fixture end to end** (R10), **`SKILL-FRICTION.md`** (R12), and the
   sweep candidates that needed a signed-in app.

The setup gate closes when the harness drives the app, reads its store, and the app reaches the server.

### 2.2 Per process

**Before the first tap**, three reads, each a row in the run report: the device runs **the build under
test** (`ui.py installed --apk <file>`) signed in as the account this process names; where the crash log
stands (`ui.py clear-crashes`, or the time on a managed device); and **the account's counts** (R10).

1. **Inventory** the area's controls and entry points (R3): the first section of `NN-<area>.md`.
2. **Drive them**, asserting against the oracles (R5). Owed on every screen, each with its row in the report:
   - **recreate the UI** (R9) with whatever the screen holds, read back from the system;
   - **offline**, at the depth setup chose (R1);
   - **`ui.py a11y`**, with everything fully in view — and what it cannot see (R5);
   - **for every edit form, once: change the record elsewhere first** — through the API or the web client —
     **then save from the app**, and check that the other change is still there, or that the app reports the
     conflict. It found a lost update on an app with no sync at all (measured). Forms that save through one
     code path share one check;
   - when the driving ends, **`ui.py crashes`**.
3. **Each finding** is written up (§2.3), **a P0 or P1 after somebody tried to refute it**. The ones the fix mode
   covers are fixed, with a regression test seen red (R6) and its negative pair (R7); the rest are queued. In
   *report only* they stay in the report as `reported`, and only decisions and unproven items are queued. Record which modules the fix touched
   (`git diff --stat`): the release gate re-drives earlier processes whose module a later fix touched.
4. **Run the whole suite** (R13). Tests on a device carry its serial (§2.1 step 5) and uninstall the app when they
   finish: inject the session again before driving by hand.
5. **Verify each fix in the running system, and first prove that it is the build with the fix.** Install only
   when the build command itself exited 0 — never through a pipe that hides its exit code — and check with
   `ui.py installed --apk <file>` (measured, twice: a failed build, the previous APK installed, and old code
   read as "the fix does not work"). Then drive it **in the exact state the finding was measured in**, **the
   way the user gets there**: a gesture, not the function behind it. A test proves the function; only the
   device proves the path.
6. **Open the screenshot of every screen you are about to call verified**, and write down what you see (R5).
7. **Clean up the fixtures**, verified through the API, and compare the counts (R10).
8. **Finish the report** in the shape of `templates/run-report.md` — unproven items, and what was not driven,
   included — and link it from the log in `CAMPAIGN.md`.
9. **Commit** if setup allowed it; otherwise say what is left uncommitted. **Show the queue** (R2) and go on.
   If the campaign stops here, `ui.py release`.

### 2.3 What a finding looks like

An id, a severity, **what actually happens** (not what is wrong in the code), the file:line, the evidence
from each oracle, and its status. Severity, the same everywhere in the campaign:

| | |
|---|---|
| **P0** | data loss — including a state that only clearing the app's data gets out of — or **a security hole**: a password, a session token or private data readable by someone or something that shouldn't have it (another app, a backup) |
| **P0** | a secret in the system log, **where anyone but the developer collects logs** from the devices users have — a company's device management, bug-report or crash tools |
| **P1** | a secret in the system log on a plain phone, where reading it needs adb or a privileged app |
| **P1** | the user is lied to (told "saved" when it wasn't), or blocked with no workaround while their data is intact |
| **P1** | it stops the release: a store or fleet requirement the build does not meet (a missing privacy policy, a dead "Help" link the review checks, a version below what is already published). It blocks everyone, and there is no workaround |
| **P2** | a workaround exists, or it is cosmetic. Harness `a11y` warnings (small target, unnamed icon) are P2 unless they block a flow. Hardening that exposes nothing by itself (a too-wide file-sharing path, a session not revoked on the server) is P2 |

- **A secret in the system log** has two rows: say which one applies, and why.
- **Rate for the build users get.** Check that the screen or path exists in *that* build
  (`BuildConfig.DEBUG`, the flavor, a debug-only menu) before calling anything P0: a leak visible only in a
  build nobody receives is a finding for that build. In a managed fleet, users may be running the **debug** build
  (measured): that is why setup asks.
- **If you cannot point at the row, it is not your call.** Every severity names the line of that table it
  matches. A finding that matches none, or whose severity depends on what the product is *meant* to do,
  goes to the queue with your reasoning, not into the report with a number you picked.
- **A P0 or P1 is attacked before it is reported.** Hand a subagent only the evidence — screenshot, dump,
  store and server output, no reasoning — and ask it to refute the finding. What it refutes goes back to
  you; what it cannot settle goes to the queue. No subagent available: reproduce it once more from a clean
  start, and write down what would have refuted it.

The "what" is written so that someone who has never seen the code understands the consequence:

> **P1 — "Note updated" over an edit the server refused.** A note shared read-only answers the PUT
> with **412**, not 403, so it fell into the conflict branch: the row was correctly reverted, but
> `updateNote` still returned success. The editor closed, the user read "Note updated", and the
> screen was left showing the rejected text as if it were the note.

If you can't write that sentence, you haven't understood the defect yet.

### 2.4 Closing the campaign

When the last gate closes, in this order:

1. **Fixtures gone, counts compared** (R10), on every account.
2. **The queue, put to the human** in its two groups (R2), with whatever is still **unproven** in it as itself.
3. **The close-out** in `CAMPAIGN.md` §9: totals, the biggest finding per process, the final full suite (R13),
   what remains open and why. The message to the human names every gap (R12).
4. **The friction log**, offered upstream without the project in it: `references/friction-log.md`.
5. **`Status: closed <date> at <commit>`** at the top of `CAMPAIGN.md`: a later campaign starts from there.
6. **The device as it was**: the network on (`net.sh on`, `net.sh full`), `ui.py demo off`, `rotate auto`, `fontscale
   reset`, `night reset`, `size`, any setting changed, no fake session left in the app. Then `ui.py release`.

---

## 3. The harness

A **harness** makes the rules executable on one platform, and provides exactly seven things: enumerate the
screen as text, act on it, read the local store, screenshot, cut the network, force a UI recreation, and
read crashes. [`harness/README.md`](harness/README.md) is that contract; `harness/android/` implements it over
`adb`, reading the accessibility tree rather than pixels. On any other platform you write the seven behind the
same command names, and nothing above this line changes.

```bash
# Run it from the project root, so it finds qa.config.json:
#   python3 <the folder this file is in>/harness/android/ui.py --device phone dump
ui.py --device phone dump               # the screen as text; device by alias (or --serial / ANDROID_SERIAL)
ui.py tap "text=Add item"               # selectors: text= text~= desc= desc~= id= id~= class= class~=
                                        #            clickable= scrollable= enabled= checked= selected=
                                        # several DIFFERENT controls = a refusal, not the first one (--index N / --any)
ui.py tap "text=Save" --expect "text=Edit item"   # only if that screen is showing; stops otherwise
ui.py tap "desc=Delete" --in "text=QA_Item1"      # the Delete of THAT item — refuses if it can't be sure
ui.py assert "text=Delete" --absent     # exit 1 if wrong — what a script gates on (`wait`, `watch`, `state --expect on|off` too)
ui.py installed --apk <file>            # does the device run that exact build? (§2.2 step 5)
ui.py kill                              # process death that KEEPS saved state (R9); `stop` discards it
ui.py db <alias> "select ..."           # the app's own store, secrets hidden (`files`, `file`, `log` too)
ui.py shot <name>                       # with `demo on` first, so two screenshots are comparable
ui.py crashes                           # crashes/ANRs OF THE APP, not of the harness (R8)
ui.py avds · serial <alias> · release   # which AVDs exist and are in use · alias → serial · free the device
ui.py --help · ui.py <cmd> --help       # every command and every flag, from the script itself

net.sh on|off|status|slow|full          # airplane mode, and waits until the change is real
net.sh reach                            # can the DEVICE open a connection to the test server?
redcheck.py --expect red --break F OLD NEW --test T -- <test command>    # RED, GREEN or NOT RUN (R6)
fake_server.py --port 18099 --status 401   # a server that fails on purpose, and prints what the app sent (R10)
sweeps.py <source folders>              # the candidates of S2, S4 and S5 (R4)
apkcheck.py <release.apk>               # what a computer can tell about a release APK (R14)
```

Package, databases and devices come from `qa.config.json`, and every command refuses, saying why, when it cannot
tell. When `reach` fails, try **another address for the same server** first (a VPN or Tailscale name the device
resolves) before building a relay. If this computer resolves the name and the device doesn't, that is DNS.
That and the other traps that each cost a session — managed devices, two campaigns on one computer, Compose
`id=` selectors, the keyboard's stylus pill, Toasts, tests that uninstall the app when they finish — are in
[`harness/android/GOTCHAS.md`](harness/android/GOTCHAS.md).

---

## 4. What this does not do

- It does not replace unit tests. It finds the defects unit tests were never pointed at.
- It does not run unattended. The judgement calls — is this a defect or my tool lying? — are the work.
- It does not know your product. Oracles come from your backend and your reference implementation; the skill
  knows *that* you need them, not *what* they say.
- It ships one harness. Any other platform is a real piece of work, not a shim.

**Blind spots, by design.** The process is strong on state, sync, permissions and dead controls — things a
driver can provoke and an oracle can confirm. It does **not** cover: performance under load; concurrency beyond
what surfaces as a sync conflict; **time** — token and session expiry, scheduled sync while backgrounded or
killed, date rollover; localisation, RTL and non-ASCII data; accessibility beyond touch targets and names
(screen-reader flow, contrast); security beyond authorisation. Each of those needs its own method. Knowing that
is the point of R4 applied to the process itself.
