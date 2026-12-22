# Does an agent follow the skill?

`tests/` proves that the scripts keep their contract. This folder asks the other half: **does an agent that read
`SKILL.md` decide what the skill says?** Each folder is one situation from a campaign — a phone that isn't yours
plugged in, a test that stays green when the code is broken, a "Saved" the server refused — with the user's
message in `prompt.md` and, in `graders/`, one thing per file that a good answer must do.

No device, no project and no network: the agent says what it would do next. That is enough to catch a rule that
got lost, buried or contradicted, which is what happens to a document that grows one good paragraph at a time.

**When to run them:** after changing `SKILL.md` or `references/`, against the version before the change. A rule
without a case here can disappear and nobody will notice; when a campaign finds one the agent didn't follow, add
the case first and see it fail (R6).

```bash
claude plugin eval <this folder's parent, installed under ~/.claude/skills> -j 3      # billed model runs, on your account
```

Or by hand: give each prompt to one agent with the skill and to one without it, and have a third grade both answers
without knowing which is which.

@@TABLE@@

One run per case and per version, graded once: a difference of one or two is noise.
