# Setting a campaign up

The detail behind `SKILL.md` §2.1, in the same order. Read it in full when setup starts: most of what goes
wrong in a campaign was decided here.

## Resuming, or starting a new one

**Resuming a campaign that already exists?** When `CAMPAIGN.md` is already there, don't start setup
over — and don't skip it either. Read the plan, the process files and the queue; then check each
step below against what the plan records, **including steps the skill has added since the campaign
began** (compare with *Skill at start* in `CAMPAIGN.md`), and ask the missing ones **before** doing
any more work. Uncommitted changes left by the earlier run belong to the round of questions. Measured: a
resumed campaign got the setup questions after the fixes they were meant to shape.

**Unless that campaign is closed.** When its last gate closes, `CAMPAIGN.md` says `Status: closed`,
with the date and the commit. A closed campaign is not resumed: running the skill again starts a
**new** campaign, in a dated folder inside the same docs folder (`docs/qa/<date>/`), and the closed
one is earlier QA work for it (below).

## Look first, without touching

**Look first, then ask once.** Good questions need facts, so setup starts by **looking without
touching**: which AVDs exist and which are already running (`ui.py avds`), whether the server
answers, what the manifest and the build files say, `git status`, **whether the release build is even
shippable** — from the computer only: its version number against the highest one already published from any
branch, the signing key, and the release variant **building** (launching it waits for step 8, on the device
agreed in the questions: it is the production id, and it may be somebody's real install) — and **what QA work the repo already
has** — test plans, an earlier campaign's reports, QA scripts, a client for the server, test credentials kept in
some file (below, and step 5).

**The signing key** depends on how the app is distributed, so ask that first. *Google Play*: Play App Signing
(every app created since August 2021) signs what users get with a key Google holds, so compare the local key
with the **upload** certificate in Play Console; an APK that came from Play is not expected to match, and that
is not a blocker. *Anything else* (a GitHub release, a fleet manager): `apksigner verify --print-certs` on the
last published artefact against the local key.

## The round of questions

They go to the human **in one round of at most four** — question tools take four, and a second round gets
skipped. Four questions hold about a dozen decisions, so say in each one the default you will use for what it
leaves out: silence is then an answer. Record the answers at the top of `CAMPAIGN.md`, and never ask them again
per finding.

### 1. Fix mode, and the scope of a second campaign

| Mode | What happens to a finding | When it fits |
|---|---|---|
| **Fix severe** *(default)* | P0 and P1 are fixed, with their test seen red (R6). P2s and anything that is a **product decision** (wording, whether to confirm, what to show) go to the user queue | your own product before a release |
| **Fix all** | also fixes P2s — product decisions still go to the queue | polishing your own product |
| **Report only** | nothing in the product is touched. Each finding is written up to §2.3 with exact reproduction steps, the oracles' evidence, file:line and the likely fix | code you don't own, a frozen release branch, an audit |

In the fix modes every fix ships with its regression test (R6, R7) — that is part of fixing, not
an extra. *Report only* changes nothing in the repository's source: no fixes and **no test
files**; the report names the test that would prove each fix instead. The harness, the adapter
and the campaign docs are written in every mode.

**When an earlier campaign here is closed, ask the scope of this one**: everything again, what changed since
it closed, or only what the rules added since can see — each with what it costs. The answer narrows what is
driven, never the absence sweeps.

### 2. Commits, and where the work goes

May the agent commit at each gate, or only leave the
changes for the human to review? **On a branch of its own (`qa/<date>`) or on the branch that is
checked out?** Ask; don't assume: a project forbade new branches as a standing rule (measured).
Where do campaign docs live if `docs/` is not versioned in this repo — **and is `docs/` served
anywhere?** Grep for that before asking (a GitHub Pages `/docs` source, a deploy or sync script, a
static-site config): one repo copied its whole `docs/` folder to a web host on every sync, which
would have put run reports — server addresses, account names, defect detail — on the open web
(audit). When something serves it, propose a folder nothing serves. Notes kept only on this
machine have **no backup** — say so when that is the answer.

**Uncommitted changes are part of this question.** If there are uncommitted changes, **stop and ask** — commit them, stash them, or explicitly
accept them as part of the baseline — because otherwise the campaign's diff mixes with
someone's work in progress, a finding can come from a half-done change instead of the product,
and reverting a fix to see its test red (R6) touches code that was never the campaign's.

### 3. Devices, the app, and the build users get

- **Devices** — propose one from what you saw, and name the ones that are busy or off-limits;
- **which app**, when the repo holds several: the module, the flavor and the build type (below, step 5);
- **which build users get** (a store release, a flavor, or the debug build a device manager pushes), because
  that decides how findings are rated (`SKILL.md` §2.3).

### 4. Server, accounts and data

- **a test server** — is there one already, at what address, and does it hold anyone's real data? When there
  is none, propose a disposable copy (`server-and-fixtures.md`);
- **test accounts** — which ones, and for which roles (R7);
- **test data** — anything that must not be touched, and anything already prepared. It defaults to *"only what
  the campaign creates, marked `QA_`, is touched"*; say so in the question, and the human corrects it only if
  something else must be protected;
- **any outbound channel that fires on its own** (R10): ask for its off switch.

Use what exists. Build, start or create only what is missing — and ask before doing it (R2, stop 3). The
answers are the "agreed ground" every later stop refers to.

## QA work already in the repo

It is found by looking, not asked, and it is a **baseline, not the plan**:
- the inventory is still derived from the product (R3); the old one is a cross-check — a control
  it lists that you didn't find was either removed or missed;
- defects it records as fixed are **re-checked, not re-reported**: still fixed, or a regression —
  and a regression is a finding;
- scripts that work are reused once proven (R8): an existing client for the server becomes the
  adapter (step 6) instead of being written again;
- nothing of it is overwritten or moved. The campaign's docs go in their own folder, and the
  earlier ones stay the record of that campaign;
- **what changed since it closed** — the commits since its closing commit (or its date, when it
  recorded none), the server's and its apps' versions, the target OS — sets the **order**, not what
  is skipped: untouched screens still break through shared code and a changed server. Changed
  areas go first, and every finding says whether it comes **from a change** or was **missed
  last time**. The misses are what the earlier campaign could not see; the close-out names them;
- **`QA_` records already on the server** are an earlier run's fixtures, not this campaign's.
  Count them per account **by owner** while looking, and say so in the setup round: a record
  shared with another account shows up in that account too, and cleaned from there it takes the
  share with it (measured: a cleanup would have deleted a read-only note B shared with A, counted
  as A's leftover). Clean a record up only from the account that owns it. Reuse them when the seed
  script finds and reuses existing ones; otherwise ask before cleaning them up (R10).

## The steps

### Step 1 — `CAMPAIGN.md`

Copy `templates/CAMPAIGN.md` into the campaign's docs folder, write the answers at its top — with the commit
the campaign starts from as **Build at start**, so every gate's diff is that process and nothing else. The
other two templates are **models, not files to copy now**: each process writes **one file**,
`NN-<area>.md` (`01-shell.md`, `02-bookmarks.md`), shaped like `templates/run-report.md`, with
the process's inventory (`templates/inventory.md`) as its first section. Only an inventory too big
to read inside the report gets its own `NN-<area>-inventory.md`. Never leave a blank template in
the folder: it reads as a process that was never done.

### Step 2 — The branch

A branch of its own, `qa/<date>` from the current commit, is the default when the human has no preference;
stay on the branch that is checked out only when they ask for it.

**Then run the whole suite once** and write the result in `00-setup.md`, with the ids of whatever is already red.
It is the baseline every gate is compared with (R13). Without it a red found at the first gate belongs to
nobody, and in *report only*, where no test may be touched, that gate could never close.

### Step 3 — Offline depth, then the process list

None, short or full, from the clues in the code (`offline.md`), written at the top of `CAMPAIGN.md` with the
clue that decided it. It sets whether the campaign has an offline gate at all, so the process list comes after.

### Step 4 — `.gitignore`

Add the campaign's local files to the project's `.gitignore` **before creating any of them** — the skill's own `.gitignore` does not apply to your
repo: `printf '\nqa.config.json\nqa.credentials.json\nqa-shots/\n' >> .gitignore`. The first `\n` matters: a file that
doesn't end in a newline would glue `qa.config.json` to its last line and stop ignoring both. Check it:
`git check-ignore qa.config.json qa.credentials.json qa-shots/x` prints all three.

### Step 5 — `qa.config.json`: devices, app, credentials

Copy `qa.config.example.json` to `qa.config.json`. The scripts read `android.*`, `devices`, `managedDevices` and `campaign`;
the rest (`server`, `session`, `fixtures`, `app`) documents the plan. **Secrets never go in it**:
the adapter reads a separate `qa.credentials.json` (its shape: `adapters/README.md`).

**Pick devices before creating any.** List what exists — `ui.py avds` shows every AVD with its
Android version and whether it is **already running**, read from the computer's processes
without touching any emulator; `emulator -list-avds` and `adb devices` alone don't say which AVD
is behind which running serial (measured: a campaign proposed an AVD as free that was another
campaign's running emulator) — and **ask before creating or deleting a device**. Test first at the product's **target** OS
version, and at its minimum only as a later, separate pass. **No image for the target installed?**
Use the nearest installed one, write the difference down, and ask before downloading the right one
(R2, stop 3). One resizable emulator can cover
phone and tablet layouts. Any physical device attached that is not explicitly the test device is
**off-limits** — list the test devices in `devices` and pass `--device` on every command. Once
`devices` lists anything, the scripts **refuse any device that is not on the list**, so nothing
lands on someone's personal or work phone by accident — **but that guard is the harness's, not
adb's**.

#### The allow-list is the harness's, not adb's

Once `devices` lists anything the scripts refuse every other device — but that guard is theirs alone:
an `adb install`, an `adb reverse`, a `settings put` or a Gradle task typed straight into the shell
goes wherever adb decides. Carry the device on each of them —
`S="$(ui.py serial qa)" && ANDROID_SERIAL="$S" adb install app.apk`, same prefix for `installDebug` and
`connectedAndroidTest`, which honour it too. **Two steps joined by `&&`, on purpose**: inside one assignment a
failed lookup (the emulator is off) leaves the serial empty and the command runs all the same — and to Gradle an
empty serial means every attached device, the personal phone included. Per command: a shell variable
doesn't survive between calls.

#### Name an emulator by its AVD, not by its serial

List it as
`"qa": "avd:Resizable_Experimental"` — not by its serial: `emulator-5554` is only *whichever
emulator booted first*, so the same serial can name another campaign's emulator tomorrow
(measured). Start emulators with `-port <even number>` so their serial can be found from the
process list. A project-side script that talks to the device (a store reader, an injector) gets
the serial from `ui.py serial <alias>` — `avd:…` is not a serial.

#### More than one app in the repo

The devices question asks **which one** first: the module,
the flavor and the build type, and the `applicationId` read from that module's build file. A
monorepo with dozens of application modules has dozens of ids, and `android.package` holds exactly
one — picked wrong, every command drives another app that looks just like it (audit). Record the
answer next to the device in `CAMPAIGN.md`; `installed --apk` then ties the device to that build.

#### Credentials: say what the file is for in the same message

"The agent never types a password" next to "put the password in this file" reads as a contradiction —
measured twice, in two projects. One sentence settles it: *the scripts read it to
sign in through the API, check the server and inject the session into the app; I never see the
password and never type it into the login screen — the one typed login is yours.*


#### The project already keeps test credentials somewhere

`e2e.properties`, `.env.test`, a copied CI secrets file. When the
project's own scripts — an adapter, an injection test — already read it, **use it as it is** and
name it as the source in `CAMPAIGN.md`: a second copy that nothing reads is one more place for the
passwords to leak from (measured). Only for scripts written now, and never by asking the human to
copy them: generate `qa.credentials.json` from that file with a short script that writes
the values without printing them and reports only the keys it filled. Leave the original where it
is — whatever reads it still does — and record it as the source in `CAMPAIGN.md`, so a changed
password is regenerated rather than debugged.


#### No credentials anywhere

Create the file for the human to fill in: add it to `.gitignore`
first (step 4), then write it with mode `600` and **empty values**, in the shape this server signs
in with, for the accounts agreed at setup — `{"accounts": {"A": {"username": "", "password":
""}}}`. Give its path and say what goes in each field. When the human says it is filled in, check
that no value is empty, naming keys only.

### Step 6 — The adapter, and the server as the device sees it

Write the **API adapter** for the test server agreed in the round of questions (see `adapters/README.md`). This
is the only part the skill cannot give you: it's how the campaign asks the server what is true.
**Put the build under test on the device**, if it isn't there: look at whose install that is (R11), build, install
with the device named (step 5), `ui.py installed --apk <file>`. A server on this computer also needs
`adb reverse tcp:<port> tcp:<port>`.

Then check that **the app on the device reaches that same server** — `net.sh reach` (§3) — before
setup closes: the computer reaching it says nothing about the device. Measured: setup closed with
"the harness drives the app" while the app could not resolve the server's name, and it surfaced a
gate later as "deleted notes that don't disappear".

### Step 7 — The absence sweeps

Once, for the whole product, each finding filed under its module, **before writing any catalogue**
(`sweeps.md`). The candidates that need a signed-in app wait for step 8.

### Step 8 — What every process stands on

**Before setup closes, build what every process stands on.** The rules are in §1; this is where
they are executed, and each is a line in the setup report (`00-setup.md`):
- **the session** (R11) — build the injection and name it in `session.injectCommand`; **cold-start once** and check
  the app is still signed in; put the one real, typed login in the first queue round;
- **one fixture, end to end** (R10) — create it, read it back through the API, and check the
  `QA_` marker survived in the field the clean-up will search;
- **the friction log** (R12) — create `SKILL-FRICTION.md` in the campaign's docs folder now, so a
  line can be written when it happens, not reconstructed at the end;
- **the sweep candidates that need a signed-in app** (step 7) are driven now, not before: a
  candidate nobody could drive is `unproven`, not discarded.
- **the release build launches once**, on the agreed device and after looking at whose install is there: it says
  today whether the last process is possible at all.
