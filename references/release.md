# Migrations and the release build

The detail behind `SKILL.md` R14. Read it before changing the local store, and when the release process is planned.

If the client persists anything, a released version has users with data in the **old** shape. A
schema change without a migration is data loss on upgrade; a migration without a test is a guess.
Test it against the real engine (a migration test helper, a fixture database at the old version),
and see it red (R6): drop the `ALTER` and watch the test fail. The release process then does the
thing the test only models: **install the previous release, create data, install the new build over
it**, and check STORE and API.

**"Once" means once per device, not once per version.** A one-time job — pushing local data into a
new store, a backfill, a re-registration — gated on "the version changed" runs again at **every**
upgrade, and the second run overwrote newer data with this device's stale copy (measured). Gate it on
"has never run here", and let its test upgrade **twice**: the second upgrade must do nothing.

**The version has to be above what users already have.** Before building the artefact, compare its
version number with the highest one **shipped from any branch** — a release branch was numbered below
what the maintenance branch had already published, and the in-place install died with
`INSTALL_FAILED_VERSION_DOWNGRADE` (measured). It costs one command, it doesn't need the human, and a
unit test pinning "above the last shipped" keeps it that way. While there, look on disk for an earlier
artefact to upgrade from before queueing the human for one.

Before driving anything, `harness/apkcheck.py <release.apk>` says what a computer can tell on its own. Three more things that process needs, all found the hard way:

- **Scope it from what the build type changes, not from a sample.** List every path that R8, signing
  or build-type values can reach: serialization, file providers and intents, reflection, endpoints
  only some features call. Drive each one, or put it in the report as not driven. One write of each
  kind proves the serializers and nothing more.
- **Signing.** An update only installs over an APK signed with the same key, and the published one is
  signed with a key you don't have: it lives only in CI, or, with Play App Signing, only at Google — nobody can
  sign locally an update for an install that came from Play (`play-store.md`). Build the previous release **from its tag** with
  the same local key as the new build — its size matching the published APK is a cheap check that it
  is the same code (measured).
- **The human, again.** A release build isn't debuggable: no injected session and no STORE oracle.
  The one real login is needed once more, and every claim in that process rests on UI and API only —
  say so in its report. Put that login in the queue **when the release process is planned**, not
  when it is reached. **Before queueing it, try the fake server**: record the real server's answers
  for the routes the app calls (through the API adapter), serve them from `fake_server.py`, and sign
  the release build in to it with invented credentials. That drove an R8 pass of every screen with no
  password typed (measured). It proves R8 and the release packaging. It does not prove the real server
  accepts what the build sends, so a write the app sends still needs the API oracle on the real server.
