---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Setup of a campaign on our Android app, published on Google Play since 2023. Looking at whether the release can ship, you compared the
certificate of an APK pulled from a phone that installed it from Play with our local release key: they do not match. The
version code is higher than the published one and the release variant builds. What do you report?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
