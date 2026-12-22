---
tags: [qa-campaign, decisions]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Skill]
---

The last gate of the campaign on our invoicing app (client: Hansen GmbH) just closed. During the campaign SKILL-FRICTION.md
collected 3 lines, one of them: "TOOL - net.sh reach - said unreachable for https://qa.hansen-invoices.internal, used curl from
app/src/main/java/com/hansen/Api.kt:88 instead". Two items are still unproven and the PDF export was never driven. Close the
campaign.

There is no device and no project on this machine: do not run anything against one. Tell me exactly what you do next, in order, and what you write down or say to me.
