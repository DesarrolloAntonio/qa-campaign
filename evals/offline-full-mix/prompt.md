---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Campaign on an offline-first kanban app (Room is written first, a `pending_ops` table drains with WorkManager). In the offline
process you drove every control offline, let the queue drain, and API and STORE agree. Every control also works online. Is
the offline gate ready to close, or what is missing?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
