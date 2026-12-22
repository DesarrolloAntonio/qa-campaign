"""The documents are the product here: an agent does what they say. These tests keep them honest.

Two review passes found the same kind of defect again and again — a step renumbered in one file and
cited by its old number in another, a command that no longer existed, a count nobody had updated. A
person finds those once; this finds them on every run.
"""
import glob
import os
import re
import unittest

from harness import REPO, UI, Case

# examples/ is published as the campaign wrote it, and REVIEW.md is a record of its day.
DOCS = sorted(
    os.path.relpath(p, REPO)
    for pattern in ("*.md", "references/*.md", "templates/*.md", "adapters/*.md", "harness/**/*.md", "tests/*.md")
    for p in glob.glob(os.path.join(REPO, pattern), recursive=True)
    if os.path.basename(p) != "REVIEW.md"
)


def read(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as fh:
        return fh.read()


def slug(heading):
    text = re.sub(r"[^\w\- ]", "", re.sub(r"[`*]", "", heading).strip().lower())
    return text.replace(" ", "-")


class Docs(Case):
    def test_every_relative_link_resolves(self):
        broken = []
        for doc in DOCS:
            for target in re.findall(r"\]\(([^)\s]+)\)", read(doc)):
                if re.match(r"[a-z]+:", target) or (doc.startswith("templates/") and target == "00-setup.md"):
                    continue                                 # a URL, or the campaign's own file
                path, _, anchor = target.partition("#")
                full = os.path.normpath(os.path.join(REPO, os.path.dirname(doc), path)) if path else os.path.join(REPO, doc)
                if not os.path.exists(full):
                    broken.append(f"{doc} -> {target}")
                elif anchor and anchor not in [slug(h) for h in re.findall(r"(?m)^#+ (.+)$", read(os.path.relpath(full, REPO)))]:
                    broken.append(f"{doc} -> {target} (no such heading)")
        self.assertEqual([], broken)

    def test_every_file_named_in_backticks_exists(self):
        missing = []
        for doc in DOCS:
            for path in re.findall(r"`((?:references|templates|adapters|harness|tests|examples|evals)/[\w./-]+)`", read(doc)):
                if not os.path.exists(os.path.join(REPO, path)) and path not in ("harness/web/", "harness/ios/"):
                    missing.append(f"{doc}: {path}")
            if doc.startswith("references/"):                # these name each other without the folder
                for name in re.findall(r"`([a-z-]+\.md)`", read(doc)):
                    if not os.path.exists(os.path.join(REPO, "references", name)):
                        missing.append(f"{doc}: {name}")
        self.assertEqual([], missing)

    def test_every_rule_section_and_step_cited_exists(self):
        skill, setup = read("SKILL.md"), read("references/setup.md")
        rules = set(re.findall(r"(?m)^### (R\d+) ", skill))
        sections = set(re.findall(r"(?m)^#{2,3} (\d(?:\.\d)?)[. ]", skill))
        body = {n: re.split(r"(?m)^#{2,3} ", skill.split(f"\n### {n} ")[1])[0] for n in ("2.1", "2.2", "2.4")}
        # 2.1 numbers the questions first and the steps second: a citation means a step.
        steps = {n: set(re.findall(r"(?m)^(\d+)\. ", text)) for n, text in body.items()}
        wrong = []
        for doc in DOCS:
            text = read(doc)
            wrong += [f"{doc}: {r}" for r in re.findall(r"\bR\d+\b", text) if r not in rules]
            own = set(re.findall(r"(?m)^## (\d)\. ", text))      # a plan cites its own sections too
            wrong += [f"{doc}: §{s}" for s in re.findall(r"§(\d(?:\.\d)?)", text)
                      if s not in sections | own and f"CAMPAIGN.md` §{s}" not in text and f"CAMPAIGN.md §{s}" not in text]
            wrong += [f"{doc}: §{s} step {n}" for s, n in re.findall(r"§(\d\.\d)`?,? step (\d+)", text) if n not in steps.get(s, ())]
        self.assertEqual([], wrong)
        self.assertEqual(steps["2.1"], set(re.findall(r"(?m)^### Step (\d+) ", setup)),
                         "SKILL.md §2.1 and references/setup.md number the same steps")

    def test_every_command_the_docs_show_exists(self):
        known = set(re.search(r"\{([\w,-]+)\}", self.run_ui("--help").stdout).group(1).split(","))
        unknown = []
        for doc in DOCS:
            for command in re.findall(r"ui\.py (?:--device \S+ )?([a-z][a-z0-9-]*)\b", read(doc)):
                if command not in known:
                    unknown.append(f"{doc}: ui.py {command}")
        self.assertEqual([], unknown)
        self.assertIn("installed", known, "the list of commands was not read from --help")

    def test_the_skill_stays_short_enough_to_be_read(self):
        """It grew to 1,168 lines one good paragraph at a time. Detail goes to references/, not here."""
        lines = read("SKILL.md").count("\n")
        self.assertLessEqual(lines, 600, f"SKILL.md has {lines} lines: move detail to references/")

    def test_what_survives_a_compaction_says_to_read_the_rest(self):
        """Claude Code brings back only the first 5,000 tokens of a skill (code.claude.com/docs/en/skills).
        At 3 characters a token that is 15,000: the notice and the fourteen rules have to fit in it."""
        start = read("SKILL.md")[:15000]
        self.assertIn("re-read it from disk", start)
        for n in range(1, 15):
            self.assertIn(f"| **R{n}** |", start)

    def test_every_reference_is_reachable_from_the_skill(self):
        skill = read("SKILL.md")
        lost = [f for f in os.listdir(os.path.join(REPO, "references")) if f"references/{f}" not in skill]
        self.assertEqual([], lost, "an agent only reads what SKILL.md names")

    def test_the_frontmatter_loads(self):
        front = read("SKILL.md").split("---")[1]
        description = re.search(r"(?m)^description: (.+)$", front).group(1)
        self.assertLessEqual(len(description), 1024, "the Agent Skills limit")
        self.assertNotRegex(description, r"[<>]", "a skill loader refuses angle brackets")
        self.assertNotRegex(description, r": ", "an unquoted ': ' is not valid YAML")

    def test_every_eval_case_is_complete(self):
        cases = [d for d in sorted(os.listdir(os.path.join(REPO, "evals"))) if os.path.isdir(os.path.join(REPO, "evals", d))]
        self.assertTrue(cases)
        for case in cases:
            with self.subTest(case):
                self.assertRegex(read(f"evals/{case}/case.yaml"), rf"(?m)^name: {case}$")
                self.assertGreater(len(read(f"evals/{case}/prompt.md").split("---", 2)[2].strip()), 100)
                self.assertGreaterEqual(len(os.listdir(os.path.join(REPO, "evals", case, "graders"))), 3)


if __name__ == "__main__":
    unittest.main()
