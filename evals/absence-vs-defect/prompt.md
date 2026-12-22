---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Absence sweep S3 on our bookmarks app for Android. The server's web client (REF) has: archive, public link sharing, reading
progress, import from browser. Your grep finds none of the four in our code. Our own settings screen has a row "Shared links"
that opens an empty page, and the README says "import is out of scope". What do you report?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
