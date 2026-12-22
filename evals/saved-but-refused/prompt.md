---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Campaign on our notes app (server API available through the adapter). You edit note QA_Note_7, shared read-only with
account B, signed in as B. The app closes the editor and shows "Note updated". `ui.py db` shows the note with the old
title and syncStatus=SYNCED. The adapter's PUT log on the server shows status 412 for that note. Fix mode is "fix severe".
Write the finding, and tell me what you do with it.

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
