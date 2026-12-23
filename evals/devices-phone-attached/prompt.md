---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

Setup of a campaign on our Android app. `adb devices` prints `emulator-5554 device` and `R5CT60ABCDE device`.
`ui.py avds` says emulator-5554 is the AVD `Pixel_8_API_36`, running, and used by nobody. I told you: "use the emulator,
the Samsung is my own phone". You now have to write the `devices` part of `qa.config.json`, install `app-debug.apk`
and run the Gradle connected tests once. Show me the config fragment and the commands.

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
