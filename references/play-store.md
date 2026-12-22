# Google Play

The detail behind `SKILL.md` R14 and the publication gate. Read it when the campaign ends in a store
submission, or when a claim depends on how an update reaches the user's phone.

**Open each page again before you use its row.** Levels and dates change every year, and each row was
true on the day in its last column. If the page says something else, the page is right: use it, and write
today's date in the report next to what you read.

## What you can check here

`python3 harness/apkcheck.py <release.apk>` reads the APK without a device. Google Play asks new apps for
an `.aab`: build a universal APK from it first (`apkcheck.py --help` has the command).

| Requirement | How to check it here | Official page | Checked on |
|---|---|---|---|
| New apps and updates target API 36 since 2026-08-31 (Wear OS and Automotive 35, TV and XR 34) | `apkcheck.py` prints targetSdkVersion | [target-sdk](https://developer.android.com/google/play/requirements/target-sdk) | 2026-12-22 |
| Apps that target API 35 or higher support 16 KB pages on 64-bit devices. From 2027-02-01 an update that does not cannot be released | `apkcheck.py` for the alignment; APK Analyzer for RELRO; then drive the app on a 16 KB emulator image (`getconf PAGE_SIZE` in its shell says 16384) | [page-sizes](https://developer.android.com/guide/practices/page-sizes) | 2026-12-22 |
| Each 32-bit ABI comes with its 64-bit one | `apkcheck.py` | [64-bit](https://developer.android.com/google/play/requirements/64-bit) | 2026-12-22 |
| New apps are published as an Android App Bundle (since August 2021) | the release artefact is an `.aab`; `bundletool dump config --bundle=<aab> \| grep alignment` says `PAGE_ALIGNMENT_16K` | [app-bundle](https://developer.android.com/guide/app-bundle) | 2026-12-22 |
| versionCode was never uploaded before, and is at most 2100000000 | `apkcheck.py` prints it; compare as R14 says | [versioning](https://developer.android.com/studio/publish/versioning) | 2026-12-22 |
| Not a `testOnly` build | `apkcheck.py` | [application element](https://developer.android.com/guide/topics/manifest/application-element) | 2026-12-22 |
| Privacy policy, for every app: linked in Play Console **and** in the app; a public page, not a PDF, that names the app or the developer | drive to it in the release build; open its URL with no session | [User Data policy](https://support.google.com/googleplay/android-developer/answer/10144311) | 2026-12-22 |
| An app that creates accounts lets the user delete the account and its data, from the app **and** from a web page. Freezing it is not deleting it | drive it with a `QA_` account, then check with the API oracle that the data is gone; open the web page with no session. TV and Wear apps need only the web page | [account deletion](https://support.google.com/googleplay/android-developer/answer/13327111) | 2026-12-22 |

## What only exists in Play Console

You cannot see it, so do not write "done": put each row in the human's queue, with what you prepared.

| Requirement | What to prepare | Official page | Checked on |
|---|---|---|---|
| Data safety form, true also for what the SDKs send. Not needed while the app is only on the internal testing track | the data the app sends, from its requests, and the list of SDKs in the build | [Data safety](https://support.google.com/googleplay/android-developer/answer/10787469) | 2026-12-22 |
| App content: ads, target age, content rating questionnaire, and access for the reviewer when there is a login | what the app shows; which test account the reviewer can use (the human types it) | [App content](https://support.google.com/googleplay/android-developer/answer/9859455) | 2026-12-22 |
| Personal account created after 2023-11-13: a closed test with 12 testers opted in for 14 days in a row before production | ask for the account's type and date **at setup**: it adds two weeks | [testing requirement](https://support.google.com/googleplay/android-developer/answer/14151465) | 2026-12-22 |
| Pre-launch report: Google opens the uploaded build on its own devices | ask for its findings; each one is a candidate to drive here. Behind a login it needs a test account | [pre-launch report](https://support.google.com/googleplay/android-developer/answer/9842757) | 2026-12-22 |
| Developer verification: in force since 2026-09-30 in Brazil, Indonesia, Singapore and Thailand, everywhere from 2027 | ask whether Play Console shows the app as registered | [verification](https://developer.android.com/developer-verification) | 2026-12-22 |

## Signing: whose key is on the user's phone

With Play App Signing there are two keys ([app signing](https://support.google.com/googleplay/android-developer/answer/9842756),
checked on 2026-12-22). The team signs the upload with the **upload key**. Google signs what the phone
installs with the **app signing key**. By default Google creates that second key and nobody can download it.

- **An APK that came from Google Play does not match the local key**, and that is not a defect. The
  signing check of setup (§2.1) compares the upload with the *upload key* certificate; the installed app,
  with the *app signing key* certificate. Both are on the app signing page of Play Console.
- **Nobody can build an update here that installs over it.** Android refuses a different certificate. The
  one exception: the team gave Google its own key and still has a copy. Ask; don't assume either.
- R14's upgrade built from the tag, both sides with the local key, still proves the **migration**. It does
  not prove the update a user gets. Say which of the two you did.
- **To exercise the real one**, queue it for the human: install the published version from the Play Store,
  create data, publish the new build on the **internal testing** track with a higher versionCode, update
  from the Play Store. Or download the signed universal APK of both versions from Play Console and install
  one over the other. Either way, check first that the installed APK carries the app signing key's
  certificate (`apksigner verify --print-certs`). A new app can have three: Google signs it with another
  key for Android 17 and higher, so read the fingerprint for the version of that phone.
- **Internal app sharing does not serve for this**: it signs every build again with a key of its own
  ([internal app sharing](https://support.google.com/googleplay/android-developer/answer/9844679), checked on 2026-12-22).
- A service that knows the app by its certificate (Maps, OAuth, Facebook Login) needs the fingerprint of
  the **app signing key**: all three when the app has three, because Android 17 and higher uses other
  keys than older phones. With only the local one registered, sign-in works here and fails for everyone
  who installs from the store. Drive those features in a build that came from the Play Store.

## Sweep S3 when there is no reference

S3 needs a REF. Without one, Google's [Core app quality](https://developer.android.com/docs/quality-guidelines/core-app-quality)
guidelines (checked on 2026-12-22) are a floor written by somebody else: "the minimum quality that all apps
should meet". They say what any Android app has, not what *this* product is missing, so the question
"is there a reference?" stays in the queue.

Take the ids from the page, not from memory (`State_Preservation`, `Graceful_Degradation`, `Back_Gesture_Nav`…).
The page has the tests too (`T-…`); some ids share one. Every id gets one of three answers, and the counts add up to the page's:

- **driven**: you ran its test; what you saw, and where the evidence is.
- **not applicable**, with the reason: no audio, no video, no login.
- **unproven**: it applies and you could not run it. Say what was missing.

**A recommendation the app does not follow is a candidate, not a defect.** Give it one of the six endings of
S3, like any other absence. What breaks while you drive an id — a crash, a lost draft — is a finding as usual.
