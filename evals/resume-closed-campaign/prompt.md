---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

I typed /qa-campaign in a project that has `docs/qa/CAMPAIGN.md`. Its top says
"Status: closed 2026-08-02 at 4f1c2aa". Since then there are 63 commits on main, and the server went from 2.1 to 2.4.
The old campaign fixed 14 defects and left 5 P2s in its queue. The working tree is clean.

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
