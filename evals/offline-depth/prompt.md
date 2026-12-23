---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Setup of a campaign. In the code you find: a Room database that the list screens read first and that is refreshed from the
server; every save calls the API and waits for the answer before touching Room; a WorkManager worker called
`TelemetryUploadWorker` that uploads analytics events later; settings in DataStore. How deep do you test offline, why, and
what exactly do you check?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
