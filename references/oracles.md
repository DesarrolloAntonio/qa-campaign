# Oracles and driving

The detail behind `SKILL.md` R5, R8 and R9. Read it before driving the first screen.

## What counts as evidence (R5)

Siblings (the other platform's client, the previous release) are *not* REF: they share your blind
spots. The **UI / STORE / API triple** is what every platform has: a backend service has the
response it gave, the row it wrote and what a downstream system sees; a CLI has stdout, the files it
touched and the exit code. EYE is any rendered artefact a human can look at; REF is whatever
document or system defines what the product should do.

**Scope.** A claim that something was *written, synced, granted or deleted* needs at least two of
UI / STORE / API — an optimistic UI that reported success for a write the server refused is
invisible to any single one. A pure-UI claim (a dialog opened, the back stack is sane) needs the UI
oracle plus a second look: EYE, or the same UI read again after a recreation (R9).

**Two oracles only agree when they are about the same thing.** "The API said 200 and the screen said
saved" is a chain of evidence only if both point at the **same operation**: the same fixture, named by
its id or its `QA_` name, and the second reading taken **after** the write. Two correct answers about
different rows read exactly like one correct answer — and it is an easy line to write, because by then
the run is already green. So a claim names the fixture, the account, the build, and the order the
oracles were read in. `QA_Item_17` costs nothing to write and lets someone who wasn't there check the
chain; "the item" does not.

## What the UI oracle does not say

Five ways the UI oracle says less than it seems, all measured:

- **A form that closes on save has told you nothing.** The screen going back is not the write: every
  finding in one process needed the API to be seen.
- **Some screens only hold what they draw.** A map's markers exist in the tree for the current
  viewport only, so the same filter answers differently wherever the map happens to be. Bring such a
  screen to one known view (fit everything, zoom out) before comparing.
- **A modal window hides the rest.** With a sheet or dialog open, the dump is that window alone; a
  message raised behind it is invisible until it closes. Before concluding something is missing,
  close what is modal and look again.
- **Accessibility is more than `a11y`'s warnings.** It reported 0 on screens where the selected filter
  chip and the only action on the page exposed no state and no action. For what matters on each
  screen, check that its state (selected, checked) and its action are exposed — **in the attribute
  that control uses**: a Compose filter chip or switch says `checked` (✓ in `dump`), a tab or nav item
  says `selected` (•). A finding "the chosen chip exposes no state" was filed on `selected="false"`
  while the chip said `checked="true"` all along (measured).
- **A screenshot nobody opened is not an oracle.** Across nine processes screenshots were taken and
  saved, and every screen was judged from the dump — which says what text is there, not whether it is
  cut off, overlapping or crowded. The human saw a date field pushed out of its card in one glance;
  opening the screenshots then found eight more (measured). **Every screen a gate calls verified has
  had its screenshot opened and described**, and the report quotes what was seen.

## When oracles disagree, or nobody knows what is right

**When oracles disagree**, that is a finding until R8 shows an oracle wrong, and the report names
which. Online, API decides. Offline, STORE's pending queue decides and API is consulted only after
the drain. When the API contradicts *itself* (a list endpoint says one thing, the item endpoint
another), the outcome of a **write** is the oracle, and the read quirk goes into the adapter's
quirk list. **A backend that acknowledges before it shows the change** is not a disagreement yet: the
adapter re-reads until the two agree or a recorded limit passes (say which in the finding), and only
then is it a finding. Note the lagging endpoint in the adapter's quirk list too — knowing which ones
settle late is worth as much as the defect.

**When it is unclear what the product should do, REF decides** — open it, look, copy the behaviour.
What REF does not settle, or where REF looks wrong, is a product decision: R2 queue, not a guess.
Record which REF you copied and its version.

## Every edit form, once (§2.2, step 2)

**For every edit form, once:
change the record elsewhere first** — through the API, or the web client — **then save from the
app**, and check the other change is still there (or that the app says it conflicts). Forms that
save through **one code path** share one check — show the shared path in the report instead of five
round trips through the UI. It is
cheap with the API oracle already built, and it found a lost update on an app with no sync at all:
the form saved the list's stale copy over a change made a minute earlier (measured).

## Permissions

**Permissions are a screen too.** Every dangerous permission in the manifest is a flow: the screen
that asks, what the app does when it is denied, what it does when "don't ask again" leaves only the
system settings, and what happens when it is taken away between runs. Revoking one with
`pm revoke <pkg> <perm>` also **kills the app's process**, so it is a process death and a relaunch
(R9) — drive it that way, and use `tap --any-app` for the system dialog, which belongs to the OS, not
the app.

**The local network is a permission too, from Android 17**: an app that targets API 37 and connects to an
address on the user's own network (a self-hosted server, a printer) times out until `ACCESS_LOCAL_NETWORK`
is granted. `adb reverse` and `127.0.0.1` hide it, so test that flow, granted and denied, against a LAN
address on a real phone *(from Android's documentation; not driven in a campaign)*.

## The tool is the first suspect (R8)

When your tooling reports a defect, **its first suspect is itself**.

Real example: an accessibility checker flagged two "touch targets below the minimum" on a tablet.
Both were the tool measuring elements that were half-scrolled out of view — `uiautomator` reports
*visible* bounds. Fixing the tool removed two false findings and, more importantly, stopped training
the operator to ignore it.

A false positive costs more than a miss: a missed defect is one defect, but a tool that cries wolf
gets ignored, and then it misses everything. The mirror image is a **silent all-clear**: a tool that
cannot reach the device, or has no configuration, must refuse — never print "0 warnings".

When you change the harness, prove the change in **both directions**: the false positives are gone,
*and* a real finding is still caught (re-introduce one and check).

The harness in this repository has its own tests — `tests/run`, a fake `adb` and no device — and each
one is a sentence about what the tool must **refuse**: an ambiguous selector, a device that is not on
the allow-list, an open port that answers no HTTP, a report an earlier run wrote. Run them after
touching anything under `harness/`, and when a campaign catches the harness lying, the fix arrives with
the test that would have caught it (R12).

## Recreating the UI (R9)

Every platform has a moment where it throws the UI away and rebuilds it from whatever state you
bothered to save. That is where badly-saved state falls over, and **no catalogue derived from the UI
will ever cover it**, because nothing in the code enumerates it.

What does it on each platform is the table in `SKILL.md` R9.

**First find out what recreates the UI in *this* app.** An app can declare that it handles some of
those changes itself — on Android, `android:configChanges` in the manifest (`orientation`,
`screenSize`, `uiMode`, `fontScale`…). Then rotating recreates nothing, and `rotate` proves the
screen turned, not that any state was rebuilt: counting it as an R9 test counts a non-event
(measured on a Compose app that declared them all). For each change the app handles itself, test
something different — the layout adapts and nothing typed is lost as it re-lays out. **Process
death** (`ui.py kill`) recreates the UI in every app, so it is always an R9 test — except where a
cold start is **by design a sign-out** (the session is re-read from elsewhere on every start): there R9
checks that it signs out cleanly and leaves nothing behind, and "state lost after kill" is not a
finding (measured on a fleet app).

Ask it of every screen — especially with a **half-filled form, an open dialog, or a scrolled list**.
On a single-device iPad campaign the "second form factor" of R1 is a window size, not a device.

**Font size and dark theme** recreate the UI in most apps, and show what no rotation does: text cut off, text
that disappears on its background. Once per screen, `ui.py fontscale 2.0` and `ui.py night on`, each with its
screenshot opened (R5), then `reset`.

⚠️ **Assert that it actually happened.** On Android,
`adb shell settings put system user_rotation 1` writes the property and **does not rotate the
screen** while auto-rotate is on: the test passes without having tested anything. Whatever your
platform, read the rotation or size back from the system before asserting anything else.
