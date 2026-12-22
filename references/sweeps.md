# The absence sweeps

The detail behind `SKILL.md` R4: the commands, the discard lists and what to do with each result. Read it when
setup reaches the sweeps.

R3 is **structurally blind to missing features**: a feature that doesn't exist leaves nothing to
enumerate. So run five sweeps — **once, for the whole product, at setup** (`SKILL.md` §2.1 step 7; a candidate that
needs a signed-in app is driven at step 8), filing each finding under its module. *The whole product* is the app under test plus the shared modules it depends on —
in a repository of several standalone apps, not the whole repository (a sweep run repo-wide returned
391 hits, half of them another app's; audit). Before writing a module's catalogue, re-read that module's findings; re-run the
sweeps for it only if its code changed since. Each sweep is a **grep for candidates followed by a
fixed discard list** — reproducible, but not judgement-free, and the discard list is part of the
rule:

| # | Sweep | How | Discard | Catches |
|---|---|---|---|---|
| **S1** | Data held but never shown | For each field of your domain models / UI state, grep for references in the UI layer. Zero references = candidate. Also **values the screen computes and decides with but never states** — today's date on a calendar, the one-year window it asks the server for — which no grep of fields finds (measured). | fields that are ids, timestamps, or sync bookkeeping; credentials and session tokens (never shown by design) | A settings screen that never says which server or user you're connected to |
| **S2** | Dead control | `sweeps.py`: empty or TODO handlers, *including* empty lambdas passed down as arguments. Then routes, by hand: every `navigate(x)` has a matching destination. | previews and test sources (the script does it); showcase modules, read-only chips, disabled placeholders; an empty **default value** in a function's signature (`onClick: () -> Unit = {}`, listed apart) — for those, follow the callers: a candidate only if a real screen leaves it empty | "Privacy Policy" and "Help" buttons that do nothing (a store blocker) |
| **S3** | Expected absence | **Enumerate REF (R5), not your imagination**: walk the reference implementation's navigation, settings and menus and write down every feature name; grep your code for each term; zero files = absent. | features REF has that are out of scope *by written decision* — **while the code still agrees**. A written decision the code has since contradicted ("out of scope" in the README, built by a later commit) is not a discard: it goes to the queue as "which decision stands" | No quota, no licences, no changelog, no clear-cache |
| **S4** | Stuck when something fails | Controls that work when everything goes right and never recover when something goes wrong. `sweeps.py` lists where work starts — a flag set to true, a `Loading` state — and the error handlers that tell nobody. For each start, check that it is undone on the **failure** path too, not only on success. Drive each candidate with the network cut or the server stopped. | undone in a `finally`, or by one state that covers both outcomes; clean-up, close and stop handlers with no UI behind them | A spinner nothing ever clears after the server says no; a save button that stays disabled; "nothing here yet" shown for a server error |
| **S5** | Placeholder that ships | `sweeps.py`: lorem, TODO and test strings in resources and UI literals. Then, on the device, `ui.py dump` of each screen checked for the same words and for **raw resource keys** (`common.submit`, `@string/…`). | test and preview sources; debug-only screens absent from the build users get (`SKILL.md` §2.3) | A "TODO" label in a dialog, an untranslated key as a button's text |

```bash
python3 <the skill's folder>/harness/sweeps.py app/src shared/src        # the app under test and its shared modules
python3 <the skill's folder>/harness/sweeps.py app/src --only S4 --wide  # more, and mostly noise: when S4 comes back thin
python3 <the skill's folder>/harness/sweeps.py app/src --all             # the discarded ones too, to check the discard
```

It reads Kotlin, Java, Swift, TypeScript and JavaScript, across lines, and starts each sweep with the numbers
the report needs. It is a script because the commands that used to be printed here lied when pasted: read line
by line, S2 found 1 of 8 seeded dead controls, because formatted code puts the `// TODO` on its own line; S4 saw
the empty `catch` and not the common one — log it and `return emptyList()`, which the user sees as "nothing here
yet"; and without a path they counted `build/` twice (measured). **It still misses** a handler that calls an
empty function, and whatever shape your project's own helpers have: read one real handler of each kind in the
code, and grep for that one too. For another language, the shapes are in the script.

**A candidate you can't provoke** — a save racing the screen closing, a server refusing one item
among several — can't be driven by cutting the network or stopping the server. Don't file it as
clean, and don't guess. **First, change the campaign's own fixture on the server so that one call
fails** — moving a `QA_` bookmark's URL made the app's upload fail once while the refresh still
worked, and confirmed a P0 in minutes (measured). Only when the data can't do it: in a fix mode, add
a **debug-only fault switch** (a flag in the debug build
that makes that one call fail, with a test proving the release build ignores it) and drive it; in
report-only, or when the switch would touch too much, queue it as *"unproven — can't be driven"*,
with the code path as the evidence.

S4 exists because S2 only finds controls that are dead for everyone; the more common dead control works on the
happy path and dies when something fails — which is exactly when the user needs it.

**S3 needs an input you don't have in the repo — a REF.** Without one it degrades to a list you wrote yourself,
and that has the same blind spot as your code. So: queue "is there a reference?", and do only the **platform
half**, which somebody else wrote — on Android, Google's Core app quality list (`play-store.md`), each id driven,
not applicable or unproven. The endings below apply to it too: a missing recommendation is a candidate, not a
defect.

Comparing against a **sibling** — the other platform's client, the previous version — is a
*different* net: it catches what one has and the other lacks. It says nothing when **both** are
missing something. You need both nets, and R5 says which is which.

**A grep generates candidates; a candidate is not a finding.** Each sweep reports its numbers, and they
have to add up: `27 candidates · 19 discarded (previews, default values) · 8 driven · 3 confirmed · 1
unproven`. A sweep that reports only what survived hides the two ways it can be wrong — a discard list
applied too widely, and hits nobody drove. **Zero hits is not zero problems** either: say which grep
returned zero, because the next person needs to know whether the sweep ran or found nothing.

**An absence is not automatically a defect.** S3 and the sibling net both end in "the product does not
have X", and that sentence has six endings. Write which one, beside X:

| Ending | When |
|---|---|
| **defect** | something in the product already promises X — a menu, a setting, a label, a written plan. This is the only ending that is a finding |
| platform difference on purpose | another platform has it and this one is not meant to |
| the backend does not offer it | REF talks to a newer server, or to a different one |
| product decision | nobody has decided: it goes to the human queue with what you found, not into the report with a severity you chose |
| not applicable | X makes no sense here — a desktop idea on a phone |
| unknown | you could not tell. An honest answer, written down, plus a queue item; not a discard |

REF is the list of what the domain supports, not the list of what this product owes its users: a
feature REF has is a **candidate**, and the ending above is what turns it into a finding or a question.
