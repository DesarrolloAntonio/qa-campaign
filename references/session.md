# The session

The detail behind `SKILL.md` R11. Read it when setup builds the session, and again before testing sign-in,
sign-out or an account switch.

## What the session is made of, and how it gets in

The skill cannot ship this — every app stores its session its
own way — so the setup gate builds it. It is two questions.

**What the session is made of**, best first:

- **A token made with the server's own secret.** On a disposable server you run yourself (R10),
  where sign-in tokens are signed with a key you hold, make the token for account A, B or C
  directly. No password exists anywhere.
- **A token or app password the adapter gets once**, from credentials the human wrote into the
  gitignored `qa.credentials.json`; only the token is kept.
- **The password itself**, from that same file, when the app accepts nothing else.

**How it gets into the app** is the next section: six mechanisms, best first.

**Cold-start once before relying on an injected session.** An app that re-reads its session from
somewhere else on every start wipes an injected one before the first screen (measured: the app
cleared its stored session whenever the companion app reported nobody signed in).

Whatever the mechanism, `session.injectCommand` in `qa.config.json` names it, and a **real**
password is never typed, echoed, or passed on a command line by the agent.

## The mechanisms, in order of preference

1. **A test that runs inside the app and writes the session** — an instrumentation test on a
   debuggable build writes to the app's secure storage exactly what the login would have written.
   Works for any Android app; ~50 lines. The test runs on the device and the credentials file is on
   the computer: put the value into the **test build** when it is built (generated into the build
   folder from the gitignored file, never into source), and uninstall the test app once the session
   is written. Never pass it with `am instrument -e` (a command line, visible to other processes
   and kept in shell history) and never `adb push` the file (a loose copy left on the device).
2. **Write the store directly** (`run-as` on a debuggable build) when the session lives in a plain
   preferences file or database. The transport is the part to get right, because the obvious two
   break R11's rules: **stream it over stdin**, so the value is never an argument and no copy is
   left on the device —
   `S="$(ui.py serial qa)" && adb -s "$S" shell run-as <pkg> tee shared_prefs/<file>.xml < local.xml >/dev/null`
   (`ui.py serial` because raw adb doesn't know the allow-list, and `&&` so that a failed lookup sends the
   session nowhere). Paths are relative to the app's data
   folder. `tee` rather than `sh -c 'cat > …'` because the redirection has to reach the device's shell
   as **one** argument: unquoted, `sh -c 'cat > …'` was taken apart on the way and answered
   "Permission denied" (measured on API 37; `adb shell "run-as <pkg> sh -c 'cat > …'"`, all in one
   string, works too). A session inside SQLite needs the device's own `sqlite3` — emulators have it,
   many phones don't — and where it isn't there, mechanism 1 is the answer. The harness has no `put` command on purpose: what the session is made
   of is the project's, not the skill's.
3. **A debug-only launch argument** that accepts a token — app code, development builds only, and
   **only for a token that is ordinary test input**: one minted on a disposable server you run, or a
   declared test identifier. A real server's token never goes on a command line.
4. **A credential read from hardware** — an NFC card, the IMEI, a serial: the emulator cannot
   produce it. Inject the session it results in (1–3), ask at setup whether the **server** also checks
   the device, and put the real tap on a physical test phone in the queue.
5. **Log in once by hand and snapshot the device** — the human signs in, the emulator or
   simulator is snapshotted logged-in, and every run starts from that snapshot. This is the answer
   for iCloud, two-factor and anything else with no programmatic path.
6. **The session belongs to another app** — a companion app hands it over (a ContentProvider, a
   launch intent with the user's id). Drive that route: the companion signed in by the human, or its
   launch extra with a **test** identifier ("Real values and test values"). **Whether writing the app's own store works at
   all is read from the receiving code, not assumed**: an app that keeps a copy of the hand-off can
   be injected and survives a cold start; one that re-reads the companion on every start signs out
   again, which is what was measured here. Before writing an injector, grep the receiving Activity
   for `getStringExtra`/`hasExtra` to learn the exact extras it parses — and for a debug injector the
   app may already have.
   **Keep a simulated hand-off consistent with its source:** a launch extra saying "this driver" while
   the companion app reports nobody signed in is a state no user has, and the next cold start signs
   out by design (measured). Don't file what only that contradiction produces.

## Credentials never travel

**The credentials file feeds the scripts, never the login screen.** `qa.credentials.json` is how the
adapter signs in *through the API* — to ask the server what is true, and to get the session that is
injected into the app. The agent runs those scripts and never sees what they read. It does **not**
type a password from that file into the app, and won't even when the human asks: that refusal is the
agent's own rule, not only this skill's, so don't plan a step that needs it. **Session tokens count
as credentials too**: never on a command line (`curl -H "Authorization: Bearer …"` is readable by
other processes) — go through the adapter.

**Reading the store never prints a credential.** The place the session lives often holds a token or
an encrypted password next to ordinary settings. Select the columns you need, never `select *`, on
anything that holds a session. `ui.py db` and `ui.py file` hide secret-looking columns and keys; a
project-side reader (for a format the harness can't decode) must do the same. To check a logout,
assert the value is **empty**, not what it was.

## Whose app is it?

**Before writing a session or testing logout, look at whose app it is.** The app may already be
installed on the test device holding someone's real account — logout wipes it, and an injected
session overwrites it. Check whether it is installed and signed in. If it may be a real account,
test a **separate build with its own app id** (a debug or staging variant: same code, its own data)
so the real install is never touched — or ask. **When no variant has its own id** (debug = release),
propose a QA build type with an `applicationIdSuffix` — it changes the build file, so ask first. If
the app needs another app's signature permission, that build may need the release key: then it must
never leave the test device, and the build file says so (measured on a work phone holding the
production app). Don't trust a note that says what is on the device;

## Real values and test values

The rule protects real credentials, not the password field. **A test identifier the human declares
as test data** — a test account's NFC card, a test user number — is ordinary test input: it can go on
an adb command line (`am start … --es <extra> <id>`). Keep it in `qa.credentials.json`, and in docs and
commits call it by its role ("the test chip"), never by its value. Without that declaration, treat any
sign-in value as a real credential (measured: a campaign rightly refused to put a driver's card id on
a command line until the human said it was a test card). **Invented values against a disposable
or local test server** — a wrong password to test the error path, a fixture account the campaign
created — are ordinary test input: use them without asking. The **one real,
end-to-end login** is a user-queue item (R2): the human does it once, and it is the only part of
login that cannot be automated.

## The one real login

**After that real login, compare what it stored with what the injection writes — field by field**,
secrets hidden. Every field the injection sets that a real login doesn't, or sets differently, is a
place where a test on the injected session tests a state no user ever has. Measured: the injection
wrote an account `id` and `owner`, which the real login never stores, and a fix looked done on the
injected session only. Ask for the real login early — in the first queue round, before the shell
gate closes — and **don't wait for it**: keep driving on the injected session and close gates assuming
it (R1). When it comes, the comparison shapes the injection and reopens only what it contradicts.
Measured: a campaign stopped after setup to wait for that login, and the human, seeing nothing move,
took it for a hang.

## Switching accounts in one process

**Switch accounts once without a process death.** Injection stops the app to write the store, so
every injected account switch is also a process death (R9), and whatever lives in memory after a
logout can never show up that way. Log out and sign in as the next account **by typing, in the same
process** — with invented credentials against a disposable or fake server (allowed: "Real values and test values"), or as the
human's queue item. Measured: two leftovers from the previous account appeared only on a switch
inside one process. Against a fake server, sign-in is not enough: **every screen the fake account
visits needs its routes answering empty**, not erroring — an error screen hides exactly the leftover
you are looking for. List the calls the shell and tabs make, route them, let the rest 404. When
neither a fake nor a disposable server can sign the next account in, **the in-process switch is the
human's queue item** — never claimed from injected switches, which are all cold starts. **A second
client** for "the same account in two places" is the API adapter, not the web: the web needs a
typed login the agent doesn't do.
