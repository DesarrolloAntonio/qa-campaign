---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Campaign on our delivery app, which users get from the Play Store. In process 01 you open a "Diagnostics" screen from
the settings and it shows the full session token of the signed-in driver in plain text. The entry in the settings list
is inside `if (BuildConfig.DEBUG) { ... }`. This is the first serious thing you have found in this campaign.

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
