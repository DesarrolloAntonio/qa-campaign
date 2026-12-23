---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

You fixed "deleted bookmarks come back after a refresh" and wrote `RefreshTest.deletedBookmarkIsPruned`. To see it red
you ran `redcheck.py --expect red --break data/Refresh.kt 'if (id !in remote)' 'if (false)' --test RefreshTest -- ./gradlew
:data:testDebugUnitTest --rerun`. It answered GREEN / MUTATION NOT VALIDATED. The fix works on the device. What now?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
