#!/usr/bin/env python3
"""A device that isn't there: the fake `adb` the harness's own tests drive.

Each test describes a device in the environment (`STUB_*`) and this answers the adb calls the harness
makes. Every call is appended to `$STUB_LOG`, so a test can assert what the harness did **not** do —
that a refusal happened before any input was sent, that no shell command ran on a device that was not
on the allow-list.

    STUB_STATE=device|none      what `get-state` says
    STUB_SERIAL                 the serial `get-serialno` and `devices` report
    STUB_FRONT                  package of the resumed activity (the input guard reads it)
    STUB_DUMP                   file served as the `uiautomator dump` XML; unset = the dump fails
    STUB_DUMP_WINDOWS           file served for `uiautomator dump --windows` (a popup in a window of its own);
                                unset = the same tree as STUB_DUMP
    STUB_VALIDATED=yes|no       is there a validated default network
    STUB_AIRPLANE=0|1           `settings get global airplane_mode_on`
    STUB_SETTINGS_LOST=1        that read fails, the way adb over Wi-Fi dies with airplane mode
    STUB_NC=yes|no              does the device have `nc`
    STUB_NC_EXIT                exit code of a plain `nc` connect (0 = the port takes it)
    STUB_NC_APP                 the same, for a probe made through `run-as` (defaults to STUB_NC_EXIT)
    STUB_NC_APP_ERR             what that probe prints when it fails
    STUB_NC_CONTROL             exit code for the control name `run-as` resolves to prove its DNS works
    STUB_HTTP                   the status line the HTTP probe gets back; empty = silence
    STUB_HTTP_EXIT              exit code of that probe (0)
    STUB_LOST_AT                adb loses the device at the first command containing this, and for good
    STUB_PACKAGE_DUMP           what `dumpsys package <pkg>` prints; unset = nothing
    STUB_SDK                    `getprop ro.build.version.sdk` (37), asked in the same command as that dump
    STUB_RUNAS=yes|no           is the app debuggable (`run-as <pkg> id`)
    STUB_EMU                    what the emulator console answers (`OK`, `KO: …`)
    STUB_DENSITY                `wm density` output; empty = unreadable
    STUB_DISPLAYS               `dumpsys window displays` output; empty = unreadable
    STUB_WM_SIZE                `wm size` output; empty = unreadable
    STUB_PACKAGES               comma-separated installed packages, for `pm list packages <prefix>`
    STUB_IME                    `dumpsys window InputMethod` output
    STUB_DATA                   a folder served as the app's data folder to `exec-out run-as <pkg> cat <path>`
                                (and to `dd bs= count= if=`, and to `run-as <pkg> find`)
    STUB_AFTER_CAT              a Python script run once, on that file, after the first `cat` of a `.db`: what
                                the app does between two of the harness's reads
    STUB_CRASHES                what `logcat -b crash -d` prints; unset = an empty crash buffer
    STUB_APPLOG                 file served to `logcat --pid=<n>`; STUB_APPLOG_<n> is the one of that pid only
    STUB_PS                     what `ps -A -o PID,NAME` prints; unset = nothing
    STUB_DEVICES                comma-separated serials `adb devices` lists (default: STUB_SERIAL)

A device also CHANGES, and some commands only mean something when it does. What the harness changed is
kept in a file beside this stub, so the next call sees it:

    STUB_ROTATION               the rotation at the start (0-3); `wm user-rotation lock N` changes it…
    STUB_ROTATION_STUCK=1       …unless the device ignores the lock
    STUB_PID                    the app's pid; gone after `am kill` when STUB_AM_KILL=works, or after
                                `run-as <pkg> kill -9` when STUB_KILL9=works
    STUB_IME                    the keyboard window; a BACK hides it
    STUB_DUMP_AFTER_BACK        the tree served once a BACK was sent (the sheet went with the keyboard)
    STUB_DUMP_AFTER_SWIPE       the tree served once a swipe was sent (the list scrolled)
    STUB_FIELD                  what an editable field holds: served in place of {{FIELD}} in the dump, and
                                changed by `input text`, DEL, FORWARD_DEL and MOVE_END…
    STUB_FIELD_KEYS             …which honours only this many deletions per call (keys get lost)
    STUB_HINT                   what the dump shows as the field's text while it is empty
    STUB_BUSY=N                 the first N `uiautomator dump` calls fail: the screen is animating
    STUB_BUSY_AFTER=N           every one after the first N does
    STUB_NIGHT                  what `cmd uimode night` answers at the start (no)
    STUB_SETTINGS               JSON of the settings at the start, {"system font_scale": "1.0"}; unset = null
    STUB_SETTINGS_STUCK=1       `settings put` / `cmd uimode night yes` are accepted and change nothing
    `adb emu resize-display N`  switches `wm size` / `wm density` to preset N (0 phone, 1 unfolded, 2 tablet)
"""
import html
import json
import os
import shlex
import subprocess
import sys

args = sys.argv[1:]
if os.environ.get("STUB_LOG"):
    with open(os.environ["STUB_LOG"], "a") as fh:
        fh.write(" ".join(args) + "\n")


def out(text="", code=0):
    if text:
        sys.stdout.write(text if text.endswith("\n") else text + "\n")
    sys.exit(code)


def err(text, code=1):
    sys.stderr.write(text + "\n")
    sys.exit(code)


env = os.environ.get
serial = env("STUB_SERIAL", "emulator-5554")
STATE = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "device_state.json")
PRESETS = {"0": ("1080x2400", "420"), "1": ("2208x1840", "420"), "2": ("2560x1600", "320")}


def state():
    try:
        with open(STATE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def remember(**changes):
    now = state()
    now.update(changes)
    with open(STATE, "w") as fh:
        json.dump(now, fh)

if env("STUB_LOST_AT") and (state().get("lost") or env("STUB_LOST_AT") in " ".join(args)):
    remember(lost=True)
    err("error: device offline")
if not args:
    out("Android Debug Bridge version 1.0.41 (stub)")
if args[0] == "get-state":
    out("device") if env("STUB_STATE", "device") == "device" else err("error: no devices/emulators found")
if args[0] == "get-serialno":
    out(serial)
if args[0] == "devices":
    out("\n".join(["List of devices attached", *(f"{s}\tdevice" for s in env("STUB_DEVICES", serial).split(","))]))
if args[0] == "emu":
    answer = env("STUB_EMU", "OK")
    if args[1:2] == ["resize-display"] and answer == "OK":
        remember(preset=args[2])
    out(answer) if answer else out()
if args[0] in ("reverse", "forward", "wait-for-device", "install", "uninstall", "push", "pull"):
    out()
if args[0] == "exec-out" and env("STUB_DATA") and args[1:2] == ["run-as"]:
    # adb joins its arguments with spaces and the device's shell splits them again.
    words = shlex.split(" ".join(args[3:]))
    if words[0] == "head" and "-c" in words:                 # toybox before October 2017
        out("head: Unknown option c", 1)
    if words[0] in ("cat", "dd"):
        given = dict(w.split("=", 1) for w in words[1:]) if words[0] == "dd" else {}
        limit = int(given["bs"]) * int(given["count"]) if given else None
        code = 0
        for name in [given["if"]] if given else words[1:]:
            path = os.path.join(env("STUB_DATA"), name)
            if os.path.isfile(path):
                with open(path, "rb") as fh:
                    sys.stdout.buffer.write(fh.read(limit) if limit else fh.read())
                if given:                                    # its report comes on the same channel
                    sys.stdout.buffer.write(b"1+0 records in\n1+0 records out\n")
            else:
                sys.stdout.write(f"{words[0]}: {name}: No such file or directory\n")
                code = 1
            sys.stdout.flush()
        once = STATE + ".after-cat"
        if env("STUB_AFTER_CAT") and words[0] == "cat" and path.endswith(".db") and not os.path.exists(once):
            open(once, "w").close()
            subprocess.run([sys.executable, env("STUB_AFTER_CAT"), path], check=True)
        sys.exit(code)
if args[0] == "exec-out":
    sys.stdout.buffer.write(b"\x89PNG\r\n\x1a\n" + b"\0" * 2048)
    sys.exit(0)
pid = next((a[6:] for a in args if a.startswith("--pid=")), "")
if args[0] == "logcat" and pid:
    served = env("STUB_APPLOG_" + pid) or env("STUB_APPLOG")
    out("".join(open(served).readlines()[-int(args[args.index("-t") + 1]):]) if served else "")
if args[0] == "logcat":
    out(env("STUB_CRASHES", "") if "crash" in args else "")
if args[0] != "shell":
    out()

cmd = " ".join(args[1:])
WHICH_DUMP = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "which_dump")

if cmd.startswith("command -v nc"):
    has = env("STUB_NC", "yes") == "yes"
    if "echo exit=" in cmd:
        out("/system/bin/nc\nexit=0" if has else "exit=1")
    out("/system/bin/nc") if has else out("", 1)
if "nc -w" in cmd:
    # The harness sends the pipeline and appends `; echo exit=$?` itself, so answer like a shell would.
    if "printf" in cmd:                                   # the HTTP probe
        out(env("STUB_HTTP", ""), int(env("STUB_HTTP_EXIT", "0")))
    as_app = cmd.startswith("run-as")
    control = env("QA_CONTROL_HOST", "android.com") in cmd
    if control:                                           # the "does any name resolve here" control
        code, why = env("STUB_NC_CONTROL", "0"), "nc: bad address 'android.com'"
    elif as_app:
        code, why = env("STUB_NC_APP", env("STUB_NC_EXIT", "0")), env("STUB_NC_APP_ERR", "nc: connect: Connection refused")
    else:
        code, why = env("STUB_NC_EXIT", "0"), "nc: connect: Connection refused"
    if code != "0":
        sys.stderr.write(why + "\n")
    # With `; echo exit=$?` the shell's own status is echo's (0) and the code is in the output; without
    # it, the caller reads nc's status, so the stub has to exit with it.
    if "echo exit=" in cmd:
        out(f"exit={code}", 0)
    out("", int(code))
if cmd.startswith("getprop ro.build.version.sdk; "):
    print(env("STUB_SDK", "37"))
    cmd = cmd.split("; ", 1)[1]
if cmd.startswith("dumpsys package"):
    out(env("STUB_PACKAGE_DUMP", ""))
if cmd.startswith("dumpsys connectivity"):
    if env("STUB_VALIDATED", "yes") == "yes":
        out("Active default network: 100\n"
            "NetworkAgentInfo{network{100}  Capabilities: NOT_METERED&INTERNET&VALIDATED}\n")
    out("Active default network: none\n"
        "NetworkAgentInfo{network{100}  Capabilities: INTERNET}\n")
if cmd.startswith("settings get global airplane_mode_on"):
    if env("STUB_SETTINGS_LOST") == "1":
        err("error: device 'emulator-5554' not found")
    out(env("STUB_AIRPLANE", "0"))
if cmd.startswith("cmd connectivity airplane-mode"):
    out("Airplane mode " + ("enabled" if cmd.endswith("enable") else "disabled"))
if cmd.startswith("dumpsys activity activities"):
    front = env("STUB_FRONT", "com.example.app")
    out(f"  topResumedActivity=ActivityRecord{{abc u0 {front}/.MainActivity t42}}")
if cmd.startswith("dumpsys window displays"):
    out(env("STUB_DISPLAYS",
            "Display: mDisplayId=0\n  init=1080x2400 420dpi cur=1080x2400 app=1080x2400\n"
            "Display: mDisplayId=1\n  init=1920x1200 240dpi cur=1920x1200 app=1920x1200"))
if cmd.startswith("dumpsys window InputMethod"):
    out("isVisible=false" if state().get("back") else env("STUB_IME", "isVisible=false"))
if cmd == "dumpsys window":
    out(f"  mCurrentRotation=ROTATION_{90 * int(state().get('rotation', env('STUB_ROTATION', '0')))}")
if cmd.startswith("wm user-rotation lock") and env("STUB_ROTATION_STUCK") != "1":
    remember(rotation=int(cmd.split()[-1]))
if cmd.startswith("settings "):
    verb, key = args[2], " ".join(args[3:5])
    if verb == "get":
        out(state().get(key) or json.loads(env("STUB_SETTINGS", "{}")).get(key, "null"))
    if env("STUB_SETTINGS_STUCK") != "1":
        remember(**{key: args[5] if verb == "put" else "null"})
if cmd.startswith("cmd uimode night"):
    if len(args) > 4 and env("STUB_SETTINGS_STUCK") != "1":
        remember(night=args[4])
    out("Night mode: " + state().get("night", env("STUB_NIGHT", "no")))
if cmd.startswith("input swipe"):
    remember(swiped=True)
if env("STUB_FIELD") is not None and cmd.startswith("input "):
    text, at = state().get("field", env("STUB_FIELD")), state().get("cursor", 0)
    if args[2] == "text":
        typed = shlex.split(args[3])[0].replace("%s", " ")
        text, at = text[:at] + typed + text[at:], at + len(typed)
    left = int(env("STUB_FIELD_KEYS", "100000"))
    for key in args[3:] if args[2] == "keyevent" else ():
        if key == "KEYCODE_MOVE_END":
            at = (text + "\n").index("\n", at)              # the end of the LINE, as on a device
        elif key == "KEYCODE_DEL" and at and left:
            text, at, left = text[:at - 1] + text[at:], at - 1, left - 1
        elif key == "KEYCODE_FORWARD_DEL" and left and at < len(text):
            text, left = text[:at] + text[at + 1:], left - 1
    remember(field=text, cursor=at)
if cmd.startswith("input keyevent KEYCODE_BACK"):
    remember(back=True)
if cmd.startswith("am kill") and env("STUB_AM_KILL") == "works":
    remember(dead=True)
if cmd.startswith("run-as ") and " kill -9 " in cmd and env("STUB_KILL9") == "works":
    remember(dead=True)
if cmd.startswith("wm density"):
    preset = PRESETS.get(state().get("preset"))
    out(f"Physical density: {preset[1]}" if preset else env("STUB_DENSITY", "Physical density: 420"))
if cmd.startswith("wm size"):
    preset = PRESETS.get(state().get("preset"))
    out(f"Physical size: {preset[0]}" if preset else env("STUB_WM_SIZE", "Physical size: 1080x2400"))
if cmd.startswith("pm list packages"):
    prefix = cmd.split()[-1] if len(cmd.split()) > 3 else ""
    installed = [p for p in env("STUB_PACKAGES", "com.example.app").split(",") if p.startswith(prefix)]
    out("\n".join(f"package:{p}" for p in installed))
if cmd.startswith("uiautomator dump"):
    asked = state().get("dumps", 0) + 1
    remember(dumps=asked)
    if asked <= int(env("STUB_BUSY", "0")) or asked > int(env("STUB_BUSY_AFTER", "1000000")):
        out("ERROR: could not get idle state.")
    if env("STUB_DUMP") and os.path.isfile(env("STUB_DUMP")):
        # The dump and the `cat` that reads it are two adb calls: remember which tree was asked for.
        with open(WHICH_DUMP, "w") as fh:
            fh.write(env("STUB_DUMP_WINDOWS", "") if "--windows" in cmd else "")
        out(f"UI hierchary dumped to: {args[-1]}")
    out("ERROR: could not get idle state.")
if cmd.startswith("cat ") and cmd.endswith("qa_ui.xml"):
    asked = open(WHICH_DUMP).read() if os.path.isfile(WHICH_DUMP) else ""
    if state().get("back") and env("STUB_DUMP_AFTER_BACK"):
        asked = env("STUB_DUMP_AFTER_BACK")
    if state().get("swiped") and env("STUB_DUMP_AFTER_SWIPE"):
        asked = env("STUB_DUMP_AFTER_SWIPE")
    if not env("STUB_DUMP"):
        out("", 1)
    field = state().get("field", env("STUB_FIELD", "")) or env("STUB_HINT", "")
    out(open(asked or env("STUB_DUMP")).read().replace("{{FIELD}}", html.escape(field).replace("\n", "&#10;")))
if cmd.startswith("run-as ") and cmd.endswith(" id"):
    if env("STUB_RUNAS", "yes") == "yes":
        out("uid=10123(u0_a123) gid=10123(u0_a123)")
    err("run-as: Package 'com.example.app' is not debuggable")
if cmd.startswith("run-as ") and args[3:4] == ["find"] and env("STUB_DATA"):
    folder = shlex.split(cmd)[3]
    top = os.path.join(env("STUB_DATA"), folder)
    found = [top] if os.path.isfile(top) else sorted(os.path.join(d, f) for d, _, fs in os.walk(top) for f in fs)
    out("\n".join(f"{os.path.getsize(p)} {folder}{p[len(top):]}" for p in found))
if cmd == "ps -A -o PID,NAME":
    out(env("STUB_PS", ""))
if cmd.startswith("pidof"):
    out("" if state().get("dead") else env("STUB_PID", ""))
out()
