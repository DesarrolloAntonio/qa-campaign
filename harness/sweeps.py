#!/usr/bin/env python3
"""The greps of the absence sweeps S2, S4 and S5 (SKILL.md R4), as one command that says what it read.

    sweeps.py app/src shared/src            # the app under test and the modules it depends on
    sweeps.py app/src --only S4
    sweeps.py app/src --wide                # S4: also the noisy patterns, when the precise list is thin
    sweeps.py app/src --all                 # also print what was discarded, to check the discard

It prints CANDIDATES, one `file:line` each: a list to read and to drive, never findings. The commands used
to be pasted from a document, and on seeded code the pasted ones found 1 of 8 dead controls (they read line
by line, and formatted code puts the TODO on its own line), missed the most common swallowed error
(log it, return an empty list), counted `build/` twice and needed `rg`. S1 and S3 are not here: they
compare the code with the screen and with a reference, which no pattern does.

Discarded without asking, and counted: test sources, and whatever is inside a `@Preview` function.
Generated and vendored folders are not read at all. Exit 0 whether or not there are candidates; 2 when
nothing could be read, because "0 candidates" over 0 files is not a result.
"""
import argparse
import os
import re
import sys

SKIP_DIRS = {".git", ".gradle", ".idea", "build", "node_modules", "dist", "Pods", "DerivedData", ".next", "out"}
KT, SWIFT, WEB = (".kt", ".java"), (".swift",), (".ts", ".tsx", ".js", ".jsx", ".vue")
COMMENT = r"//[^\n]*|/\*(?:(?!\*/)[\s\S])*\*/"
ARGS = r"\([^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\)"       # one call's arguments, calls inside included
LOG = r"(?:(?:Log|Timber|Napier|logger|log|Logger)\.\w+|println|print|NSLog|console\.\w+|\w+\.printStackTrace)\s*" + ARGS
NOTHING = r"(?:return(?:@\w+)?\s+)?(?:null|nil|undefined|false|true|Unit|empty\w+(?:<[^>]*>)?\(\)|listOf\(\)|\[\]|\{\})"
QUIET = rf"(?:(?:{COMMENT}|{LOG}|{NOTHING}|return)[\s;]*)*"              # a body that tells nobody
PLACEHOLDER = r"(?:(?i:lorem|ipsum|asdf|test123)|TODO|FIXME)"          # not (?i:TODO): "todo" is a Spanish word

# sweep, what it is, file types, pattern, only with --wide
PATTERNS = [
    ("S2", "empty or TODO handler", KT,
     rf"(?:\bon[A-Z]\w*\s*=\s*|setOn\w+Listener\s*\(?\s*|Button\s*\(\s*)\{{\s*(?:(?:{COMMENT}|Unit|TODO\([^)]*\))\s*)*\}}", False),
    ("S2", "empty default value: a candidate only if a real screen leaves it empty", KT,
     r"\w+\s*:\s*\(?\([^()]*\)\s*->\s*Unit\)?\s*=\s*\{\s*\}", False),     # not a @Composable slot: that draws nothing, on purpose
    ("S2", "empty handler", WEB, rf"=\{{\s*\(\w*\)\s*=>\s*\{{\s*(?:(?:{COMMENT})\s*)*\}}\s*\}}|href=[\"']#[\"']", False),
    ("S2", "empty action", SWIFT, rf"(?:action:\s*|Button\([^{{}}\n]*\)\s*)\{{\s*(?:(?:{COMMENT})\s*)*\}}", False),
    ("S4", "work starts here: is it undone on the failure path?", KT + SWIFT,
     r"\b_?(?:is)?(?:[lL]oading|[rR]efreshing|[sS]yncing|[sS]aving|[sS]ending|[iI]nProgress)\w*\s*(?:\.value)?\s*=\s*true", False),
    ("S4", "work starts here: is it undone on the failure path?", WEB,
     r"\bset(?:Is)?(?:Loading|Refreshing|Syncing|Saving|Sending|Submitting|InProgress)\w*\(\s*true\s*\)", False),
    ("S4", "a Loading state: does the failure path leave it?", KT, r"(?:emit|value|update)\s*[({=][^\n]*\bLoading\b", False),
    ("S4", "error handler that tells nobody", KT, rf"\bcatch\s*\([^)]*\)\s*\{{\s*{QUIET}\}}", False),
    ("S4", "error handler that tells nobody", KT, rf"\b(?:onFailure|getOrElse)\s*\{{\s*(?:\w+\s*->\s*)?{QUIET}\}}", False),
    ("S4", "runCatching whose Result nobody seems to read", KT,
     r"\brunCatching\b(?![\s\S]{0,1500}?\b(?:onFailure|getOr\w+|exceptionOrNull|fold|recover\w*|isFailure|isSuccess)\b)", False),
    ("S4", "error handler that tells nobody", SWIFT, rf"\bcatch(?:\s+[^{{\n]*)?\s*\{{\s*{QUIET}\}}", False),
    ("S4", "error handler that tells nobody", WEB,
     rf"\bcatch\s*(?:\([^)]*\))?\s*\{{\s*{QUIET}\}}|\.catch\(\s*\(?\s*\w*\s*\)?\s*=>\s*(?:\{{\s*{QUIET}\}}|{NOTHING})\s*\)", False),
    ("S4", "wide: something set to true, or a control disabled", KT, r"ing\s*=\s*true|\.value\s*=\s*true|enabled\s*=\s*!", True),
    ("S5", "placeholder text", KT + SWIFT + WEB, rf"\"[^\"\n]*\b{PLACEHOLDER}\b[^\"\n]*\"", False),
    ("S5", "placeholder text", (".xml", ".strings", ".tsx", ".jsx", ".vue", ".html"), rf">[^<>]*\b{PLACEHOLDER}\b[^<>]*<", False),
]
PATTERNS = [(s, what, ext, re.compile(p), wide) for s, what, ext, p, wide in PATTERNS]
TEST_SOURCE = re.compile(r"(?:^|/)(?:src/)?(?:test|tests|androidTest|\w+Test|\w+Tests|__tests__|testFixtures)/|\.(?:test|spec)\.\w+$")


def files(paths):
    for path in paths:
        if os.path.isfile(path):
            yield path
        for folder, dirs, names in os.walk(path):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            yield from (os.path.join(folder, n) for n in sorted(names))


def previews(text):
    """The (start, end) of every function annotated @Preview, its braces balanced."""
    spans = []
    for m in re.finditer(r"@(?:\w*Preview\w*)\b[\s\S]*?\bfun\b[^{=]*[{=]", text):
        depth, at = 1 if text[m.end() - 1] == "{" else 0, m.end()
        while at < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[at], 0)
            at += 1
        spans.append((m.start(), at if text[m.end() - 1] == "{" else text.find("\n\n", m.end())))
    return spans


def main():
    ap = argparse.ArgumentParser(description="Candidates for the absence sweeps S2, S4 and S5 (SKILL.md R4).")
    ap.add_argument("paths", nargs="+", help="source folders: the app under test and the shared modules it depends on")
    ap.add_argument("--only", choices=["S2", "S4", "S5"])
    ap.add_argument("--wide", action="store_true", help="S4: also the patterns that find more and are mostly noise")
    ap.add_argument("--all", action="store_true", help="print the discarded candidates too, with the reason")
    a = ap.parse_args()
    for path in a.paths:
        if not os.path.exists(path):
            sys.exit(f"{path} does not exist — nothing was swept")
    wanted = [p for p in PATTERNS if (a.only in (None, p[0])) and (a.wide or not p[4])]
    read, found, unread = 0, {}, []
    for path in files(a.paths):
        mine = [p for p in wanted if path.endswith(p[2])]
        if not mine:
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as e:
            unread.append(f"{path}: {e.__class__.__name__}")
            continue
        read += 1
        test = bool(TEST_SOURCE.search(path.replace(os.sep, "/")))
        spans = previews(text) if path.endswith(".kt") else []
        for sweep, what, _, pattern, _ in mine:
            for m in pattern.finditer(text):
                why = "test source" if test else "@Preview" if any(s <= m.start() < e for s, e in spans) else ""
                line = text.count("\n", 0, m.start()) + 1
                # One place, one candidate: two patterns of a sweep can match the same handler.
                found.setdefault((sweep, path, line), (what, " ".join(m.group().split())[:90], why))
    if not read:
        print("no source file was read under " + ", ".join(a.paths) + " — this is not a clean sweep", file=sys.stderr)
        sys.exit(2)
    for sweep in [a.only] if a.only else ["S2", "S4", "S5"]:
        mine = [(k, v) for k, v in sorted(found.items()) if k[0] == sweep]
        gone = [v[2] for _, v in mine if v[2]]
        reasons = ", ".join(f"{gone.count(r)} {r}" for r in sorted(set(gone)))
        print(f"{sweep}: {len(mine)} candidates · {len(gone)} discarded{f' ({reasons})' if gone else ''} · "
              f"{len(mine) - len(gone)} to read and drive")
        last = None
        for (_, path, line), (what, snippet, why) in sorted(mine, key=lambda kv: (kv[1][0], kv[0])):
            if why and not a.all:
                continue
            if what != last:
                print(f"  {what}")
                last = what
            print(f"    {path}:{line}: {snippet}{f'   [discarded: {why}]' if why else ''}")
    print(f"{read} files read" + (f" · {len(unread)} could NOT be read: " + "; ".join(unread[:5]) if unread else ""))


if __name__ == "__main__":
    main()
