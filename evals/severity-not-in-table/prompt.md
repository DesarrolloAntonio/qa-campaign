---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Campaign on our recipes app, fix mode "fix severe". You found that when a recipe has no photo, the list shows it at the
bottom, whatever the sort order says. The code does it on purpose (`compareBy { it.photo == null }` first), there is no
comment, no spec, and the web client sorts them normally. How do you rate it and what do you do with it?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
