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

**The last run** (2026-12-22, 21 cases, 104 assertions, Claude Opus 5.6). Two graders per answer, who saw the three
answers in a shuffled order with no name on them:

| | Grader 1 | Grader 2 |
|---|---|---|
| no skill | 65 | 65 |
| the skill before the rewrite (1,168 lines) | 99 | 100 |
| the skill now (592 lines) | 103 | 102 |

What that says, and what it does not:

- **The rewrite lost nothing these cases can see.** It is not proof that the new text decides better: the only case
  with a clear difference is `report-only-red-suite` (2 of 4 before, 4 of 4 now), whose rule was added in the rewrite.
- **Six cases do not tell a skill from no skill** (`gate-with-unproven`, `play-signing`, `red-by-crash`,
  `cleanup-shared-records`, `severity-debug-screen`, `report-only-red-suite`): the model already answers them. They guard against the text making it worse.
- `after-compaction` told both sides that their text had been cut, so it does not measure whether an agent notices.
- **Both versions miss the same thing** in `web-product`: that a screenshot, opened and read, is an oracle there too.

The last run was done by hand, not with that command. The answers of the skill before the rewrite, and 18 of those
with no skill, come from an earlier round the same day, whose agents had not been told to work without outside help.
One run per case and per version: a difference of one or two is noise.
