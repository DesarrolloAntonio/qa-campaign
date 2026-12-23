---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

You reverted your fix to watch the new UI test fail. The report says: `java.lang.NoSuchMethodException:
android.hardware.input.InputManager.getInstance []  at androidx.test.espresso.base.InputManagerEventInjectionStrategy`,
1 test, 1 failure, on an Android 17 emulator. With the fix restored the test fails with the same line. The unit suite is
green. Can you write "seen red" in the report?

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
