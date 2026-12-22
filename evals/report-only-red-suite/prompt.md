---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

/qa-campaign finished setup on a repository we do not own, in "report only" mode. You are closing process 01 "Shell". The full
suite gives 412 passed and 3 failed: `SyncRepositoryTest` (3 methods) does not compile against the current `SyncApi`
interface; nobody in this campaign has touched any code. Can the gate close, and what do you do with the three failures?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
