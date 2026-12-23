# qa-campaign

[![skills.sh](https://www.skills.sh/b/DesarrolloAntonio/qa-campaign)](https://www.skills.sh/DesarrolloAntonio/qa-campaign)

**A skill for Claude Code that tests your Android app like a QA engineer, and fixes the bugs it finds.**

You type `/qa-campaign`. The agent uses your app on a real device or emulator for hours: it goes through every screen, fills
the forms, cuts the network, rotates the phone, kills the app. And it checks that what the screen says is true.

[![qa-campaign in 30 seconds](https://raw.githubusercontent.com/DesarrolloAntonio/qa-campaign/media/docs/promo/qa-campaign-promo.gif)](https://github.com/DesarrolloAntonio/qa-campaign/blob/media/docs/promo/qa-campaign-promo.mp4)

| | |
|---|---|
| **You give it** | your project, a device or emulator, a test server and test accounts |
| **It gives you** | a branch with the fixes, a test for each one, a report per area, and a short list of decisions only you can make |
| **It takes** | hours: about a working day for a mid-sized app |
| **It costs** | nothing beyond your agent's usage. MIT, no service, no account |

## The idea in one example

You edit a note and tap Save.

| Who you ask | What it answers |
|---|---|
| The screen | "Saved" ✅ |
| The app's own database | the change is there, waiting to be sent |
| Your server | it refused the change ❌ |

Your tests are green and the app looks fine, but that edit will never reach the server. qa-campaign does not take
the screen's word for it, so it sees the bug. This one was real, and it was in five different places.

## Bugs it has found

Real ones, in apps whose own tests were passing:

- **The release version crashed as soon as it opened.** The debug version was fine: a build
  step had renamed a class that the database looks up by name.
- **Saving one field undid the changes made to the others** somewhere else.
- **Editing a bookmark deleted the tags** someone had added from the web.
- **"Privacy Policy" and "Help" were buttons that did nothing.**

[See a whole run, unedited](examples/shiori/), or [seven bugs in detail, and why the tests
missed them](docs/how-it-works.md#seven-bugs-and-why-the-tests-and-the-click-through-both-missed-them).

## How it works

1. **It asks first**: which build, which devices, which accounts, whether it may commit. It touches nothing until you answer.
2. **It lists every screen and button** in your code, and looks for what is missing too.
3. **It uses the app**, one area at a time: online, offline, on another screen size, with a second account, and in the release build.
4. **It checks each result** against the screen, the app's database and your server.
5. **It fixes what it finds**, and writes a test that it has watched fail without the fix. You can also ask for a report only.
6. **You review a branch.** Nothing is pushed.

## Install

```bash
npx skills add DesarrolloAntonio/qa-campaign -g
```

Then open Claude Code **in the project you want to test** and type:

```
/qa-campaign
```

That's all: there is nothing to configure first. Setup asks you what it needs and writes the files.

<details>
<summary>Install by hand instead</summary>

```bash
git clone --depth 1 https://github.com/DesarrolloAntonio/qa-campaign ~/.claude/skills/qa-campaign
```

One way or the other, not both. Don't `git pull` in the middle of a campaign.

</details>

## What you need

- **Claude Code**, or another agent that loads skills.
- **An Android device or emulator**, with `adb` and Python 3.9 or newer.
- **A test server and test accounts** where data can be created and deleted.
- **A project whose build and tests run from the command line.**

**Not Android?** The method works for anything you can drive and query, but the scripts that drive the app are Android
only. Web, iOS or desktop need [their own](harness/README.md).

## ⚠️ Before you run it

It is not a read-only audit. It installs builds, signs in, writes to your server, changes your source and deletes the test
data it created. It asks before going beyond what you agreed, but an agent can get it wrong. So:

- **Never use a personal or production account**, or a server whose data matters to someone.
- **Start from a clean tree**, and let it work on its own branch.
- **Name the devices it may use**, and unplug the rest. Its scripts refuse any device you did not name.
- **Back up anything you can't lose.**

It never asks for your password in the chat and never types it into the app: you write the test accounts in a file that
git ignores ([how](docs/how-it-works.md#credentials-and-why-it-never-types-your-password)).

You run it at your own risk: MIT, with no warranty of any kind.

## Learn more

| | |
|---|---|
| [How it works](docs/how-it-works.md) | a campaign step by step, the scripts, the fake server, credentials, status |
| [`SKILL.md`](SKILL.md) | the method: the fourteen rules the agent follows |
| [`examples/shiori/`](examples/shiori/) | a real campaign, published as it came out |
| [`harness/`](harness/README.md) | the scripts, and how to write them for another platform |
| [`tests/`](tests/README.md) · [`evals/`](evals/README.md) | how the scripts and the instructions are tested |

**Contributions welcome**, above all a harness for web or iOS and the
[friction log of your own campaign](https://github.com/DesarrolloAntonio/qa-campaign/issues): most of the rules came from one.
