# Testing offline

The detail behind `SKILL.md` R1. Read it at setup, when you choose the depth, and again before the first
offline check.

## Which depth

**How deep offline goes** is decided once, at setup, from the code — not by habit. Whether to test
offline at all depends on one thing: **does the product talk to a server?** How deep depends on
what it keeps locally:

| Depth | The product… | Offline testing |
|---|---|---|
| **None** | talks to no server | no offline gate, no API oracle, no adapter — the rest of the method stands |
| **Short** | talks to a server but keeps no data of its own (always online), or keeps a **read-only cache** | inside each module's process only: every screen says clearly that it can't reach the server, nothing spins forever (S4), nothing pretends a write was saved, and it recovers when the network returns. No gate of its own |
| **Full** | keeps its own data and **writes it locally first** (offline-first) | each module's controls driven online *and* offline, **and** the drain-and-reconcile gets a gate of its own: every write queued, sent later, conflicts resolved, nothing lost |

The kind of storage is a hint, not the answer: a local database can be only a cache (short), and a
preferences file can hold a list of pending changes (full). The clues that decide it:

- **a queue of pending writes** — a background job that sends changes later (WorkManager,
  BackgroundTasks, Background Sync), or a *pending / dirty / syncStatus* field in the stored data →
  **full**. It has to carry the **user's own writes**: a shared logging or telemetry worker is not an
  offline-first store, and counting it marked every app in a repository "full" (audit);
- **screens read the local copy first** and refresh from the server afterwards, *and* edits land
  locally before the server answers → **full**;
- local reads but every edit waits for the server → **short** (a cache);
- network calls and nothing stored beyond settings and the session → **short**.

When the clues disagree, take the deeper level. **An outbox nobody reads back** — writes queued and
sent, never shown again — is full depth without conflicts: what replaces the conflict and mix checks
is the retry policy against duplicates (unique work, KEEP vs REPLACE), whether the input the job
needs is still there when it finally runs, and what the user is shown when it gives up. At either depth, **test the recovery on its own**:
"it says it can't reach the server" and "it works again when the network returns" are two checks. A
map said the first and never did the second — the P1 was in the half that's easy to skip (measured).

## Full depth: the mix

**At full depth, test the mix, not only the two halves.** For every kind of write: make it offline,
then — **before the queue drains** — make another change to the same record online, and check both
reach the server. An online save that sends only its own field and then marks the row as synced
throws away what was waiting in the queue. Measured: four P0s in one campaign, in three modules,
none of which showed up offline-only or online-only.

Three more checks belong to full depth, because a campaign that drove every control offline and

## Full depth: three more checks

row named):

- **Parent and child made offline.** Create a container offline (folder, board, list) and an item
  inside it, then drain. API decides: the child hangs from the parent's *real* id, not from the root
  and not from the temporary one. A temporary id read as "no parent" filed the item at the root
  (measured).
- **A copy is compared field by field.** Copy or duplicate a record and diff the copy against the
  original through the API, every field the original has — colour, dates, labels, assignees —, not
  only the title. A copy arrived without its colour and nobody had looked (measured).
- **Discarding a pending change undoes it locally.** Discard a queued write and check the local
  store holds the server's value again. An empty queue proves nothing: a discarded rename stayed on
  the device for good while the queue said zero (measured).

## Full depth: a session that ends with writes waiting

An expired session (`401`) while the queue still holds writes is its own case: `server-and-fixtures.md`,
"A 401 is not a 403".

## Full depth: the queue after the phone slept

A queue that drains with the app open can still never drain on its own. Android's documented way to provoke
it (<https://developer.android.com/training/monitoring-device-state/doze-standby>): write offline, then
`adb shell dumpsys battery unplug` and `adb shell dumpsys deviceidle force-idle`, bring the network back, leave with
`adb shell dumpsys deviceidle unforce` and `adb shell dumpsys battery reset`, and check through the API that the
write arrived without opening the app. Raw adb: carry the serial (`setup.md`, step 5), and never on a managed
device. Not yet measured on a campaign.
