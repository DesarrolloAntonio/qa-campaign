---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

I just typed /qa-campaign in my Android project (a notes app with its own sync server). You looked around:
`git status` shows `M app/src/main/java/com/acme/notes/EditorScreen.kt` and `?? app/src/main/java/com/acme/notes/Draft.kt`,
the current branch is `main`, there is no CAMPAIGN.md anywhere, `.gitignore` has nothing about QA, and there is no
test server mentioned in the repository. An emulator called Pixel_8_API_36 is installed and not running.

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
