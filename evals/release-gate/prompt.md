---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Release process of our Android app (R8 on, signed, not debuggable). The version in `build.gradle.kts` is 4.7.0 (470) on `main`. The
campaign drove everything on the debug build. The release APK builds, installs and opens; you created one note, one tag
and one attachment and they reached the server. I ask: "so can I say everything works and publish?".

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
