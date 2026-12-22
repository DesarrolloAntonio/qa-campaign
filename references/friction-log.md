# Mistakes, and the friction log

The detail behind `SKILL.md` R12. Read the first part when you open `SKILL-FRICTION.md` at setup, and the second
at close-out.

When you got it wrong, the report says so in the same voice it reports everything else:

> *"My first alignment check computed the zip offsets by hand and reported 0 of 20 aligned. **That
> was my mistake** — it didn't account for local header padding. The official tool says the file is
> fine."*

A campaign that never records an operator error is not being honest, and its other results are worth
less because of it. Equally: when a defect cannot be reproduced from the test harness, **rename the
test to say what it actually covers** instead of claiming coverage you don't have.

**The same goes for what you tell the human.** A message that closes a process or the campaign lists,
in that same message, what was driven and what was not. "Everything works" or "only X is left" is
allowed only when the not-driven list is empty; otherwise name each gap and why it was left. A gap the
human finds by asking is a finding against you, and the run report records it as an R12 mistake
(measured: a release gate summarised as "everything works" after one write of each kind, with share,
PDF, attachments, trails, camera and invitations never driven on that build).

**And when the skill is what went wrong, log it too.** A rule that made you guess, an assumption that
isn't true in this project, a harness command that lied or was missing, an instruction that makes no
sense here: one line in `SKILL-FRICTION.md`, in the campaign's docs folder, **when it happens** — not
reconstructed at the end. Each line carries a tag — **GUESS**, **FALSE-ASSUMPTION**, **TOOL** or
**NONSENSE** — then where in the skill (`SKILL.md` R6, `ui.py tap`), what happened, and what you did
instead. The file's first line names the skill version the campaign started with (its commit, when
the skill is a git checkout of its own, and `git -C … log --oneline <that>..HEAD` at the end lists what
changed under you; "none — copied install" otherwise). Don't edit the skill from inside a campaign; work around it in the
project and log the line. Most rules in `SKILL.md` after the first campaign came from lines like
these.

A skill copied inside the project is **not** a checkout, and git doesn't say so: from there `rev-parse` answers
with the product's own commit, and `git remote` with the product's repository. So ask both at once:

```bash
D=<the skill's folder>
[ -z "$(git -C "$D" rev-parse --show-prefix 2>&1)" ] && git -C "$D" rev-parse --short HEAD || echo "none — copied install"
```

**At close-out, offer the log to the skill's maintainers** — as an issue on the skill's repository
(its `git remote` when that command printed a commit; otherwise the one in its `README.md`).
Sending it is **publishing**: nothing goes out without the human's yes, asked every time.
1. Write `SKILL-FRICTION.public.md` next to the log, **without the project in it**: no paths, host
   names, addresses or URLs, no account or person names, no titles or content from the product's
   data, no file:line of the project's code. Keep the tag, where in the skill, what happened in general
   terms ("a list screen", "a sync queue", "the project's login script"), what you did instead, and the
   measured numbers. Name the kind of product and platform, and the skill version.
2. Show the human that text, and say where it would go.
3. On a yes, file it — `gh issue create --repo <skill repo> --title "Friction: <kind of product>,
   skill <version>" --body-file SKILL-FRICTION.public.md` — and put the issue's link in the close-out.
   No `gh`, no repository or a no: the public file stays in the docs folder for the human to send.
