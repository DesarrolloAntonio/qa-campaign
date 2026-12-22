# The server and the fixtures

The detail behind `SKILL.md` R10. Read it before creating the first fixture, and again before provoking a
server error.

**First choice: a server nobody else uses.** When the backend is something you can run yourself —
open source, self-hosted, a container — a disposable copy started for the campaign takes real data
out of the picture entirely: every account and every row on it is the campaign's. Propose it at
setup when there is no test server yet (`setup.md`, "Server, accounts and data"); don't just start one — the
human may already have a test server, and starting one is a stop (R2). On a disposable server,
record how it is started and thrown away, and which version of the server it runs.

Otherwise — a shared test server, or the real one — error paths and destructive flows get tested
only against fixtures **the campaign created**, with a recognisable prefix (`QA_`). Clean them up at
the gate and verify the cleanup through the API.

**A fixture you did not choose the id of is not yours yet.** Sample data that ships with the project —
a seeding script, a demo record in the code — can carry the **same id** as a live record: injecting one
overwrote a real record on the server (measured). Before injecting any fixture, ask the server whether
that id is already taken, and give the campaign's copies ids of their own.

**A stored flag has other readers.** Flipping something in the app's own store to reach a screen — a
licence bit, a feature flag, a role — is not a read-only act: one flipped to open a screen also changed
which records the app's own clean-up deleted, and it deleted a record that was not the campaign's
(measured). Grep who reads a flag before changing it, and say in the report that it was changed.

**On the real server**, five more things:

- **Test accounts, never a personal one.** The human creates them — A, and B and C if R7 needs them
  — and the campaign never creates or deletes an account itself (R2, stop 3).
- **Server errors come from somewhere else than the real server.** Cut the network, point the app at
  an address that doesn't answer, or run a **fake server** on the computer that answers with the
  errors you need (a 500, a 412, an HTML page instead of JSON) — `harness/fake_server.py` does that
  and prints what the app sent. From an emulator, reach it through `adb reverse` and `127.0.0.1`:
  the device's shell reached `10.0.2.2`, the app didn't (measured). Never break the real one to see an error. Ending **the campaign's own** session — signing it out, revoking its token through the API —
  is a fine way to get a "session ended" error: it touches nothing but the campaign. Another
  account's session, never.
- **A 401 is not a 403.** Code often sends "the session expired" down the same branch as "you may
  not do this", and a rejection handler written for the second then discards or locks what the user
  wrote. With a write waiting in the queue, answer **401** from the fake server, and check that the
  write survives, nothing turns read-only, and it goes up after signing in again. Measured: an expired
  session made notes read-only for good and threw away the text. Provoke 401s on the fake server
  only: repeated failed sign-ins against a real server trip its brute-force protection, and the
  computer's address got 429s (measured).
- **Side effects the clean-up can't undo.** Sharing or inviting can send an email or a push
  notification to a real person, create a public link, fire a webhook or cost money. List them in
  `CAMPAIGN.md` §4 before the first test that could trigger one; if one would reach someone outside
  the campaign, use addresses the human controls, or queue it.
- **The ones that need no action at all.** Before the first launch, grep every outbound channel the
  app has — chat and messaging APIs, webhooks, push, crash reporting, third-party SDKs — and ask what
  fires **on start**, on an error, or on a health check. A test device is not a real one, and what it
  is *missing* can be the trigger: an app that alerts a real chat when a companion app is absent did
  it on every cold start on the emulator (measured). Agree an off switch with the human before driving
  anything.

A backend nobody can query directly (a vendor sync service) changes the API oracle, not these rules:
`adapters/README.md`, "A backend you don't own".

**Put the marker where the server keeps it.** Servers rewrite what you send: a title replaced by the
page's own title, a name trimmed or lowercased — and the app may have no field for the title at all.
Create one fixture, read it back through the API, and check the prefix survived; if it didn't, move
it to a field the server stores as sent (a URL, a tag, a description). Record that field in
`CAMPAIGN.md` §4, because the clean-up searches it.

**The server also makes records of its own.** A `QA_` place with coordinates and a visit marked a
whole region "visited" for the account, and deleting the place didn't undo it (measured). A clean-up
that searches for `QA_` can't see that. Before each process, **note the account's counts** —
statistics, visited or derived lists — and compare them after the clean-up.

Know which of your product's destructive actions are **irreversible** — no trash, no undo, no
server-side copy — and say so in the plan; those are tested last, and only on fixtures.
