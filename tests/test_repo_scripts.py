"""Tests for scripts/validate.py, scripts/build_catalog.py and scripts/skilllib.py."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_catalog  # noqa: E402
import validate  # noqa: E402
from skilllib import Skill, parse_frontmatter  # noqa: E402

GOOD = """---
name: demo-skill
description: Does a demo thing for tests. Use when the user says "run the demo".
---

# Demo skill

Intro.

## Check first

- Version.

## Playbook

1. Step. See [notes](references/notes.md).

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| a | b | c |

## Done when

- [ ] Done.
""" + "\n".join(f"filler line {i}" for i in range(80)) + "\n"


def make_skill(text, folder_name="demo-skill", with_ref=True):
    tmp = Path(tempfile.mkdtemp())
    folder = tmp / "skills" / "systems" / folder_name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(text, encoding="utf-8")
    if with_ref:
        (folder / "references").mkdir()
        (folder / "references" / "notes.md").write_text("notes", encoding="utf-8")
    fm, body = parse_frontmatter(text)
    s = Skill(path=folder, group="systems", name=fm.get("name", ""), description=fm.get("description", ""),
              frontmatter=fm, body=body, lines=len(text.splitlines()))
    return s


class FrontmatterTests(unittest.TestCase):
    def test_parses_name_and_description(self):
        fm, body = parse_frontmatter(GOOD)
        self.assertEqual(fm["name"], "demo-skill")
        self.assertIn("Use when", fm["description"])
        self.assertTrue(body.startswith("# Demo skill"))

    def test_missing_frontmatter(self):
        fm, _ = parse_frontmatter("# no frontmatter\n")
        self.assertIsNone(fm)

    def test_summary_cuts_at_dash(self):
        s = Skill(path=ROOT, group="x", description="Builds cameras - follow, shake. Use when x.")
        self.assertEqual(s.summary, "Builds cameras")


class ValidateTests(unittest.TestCase):
    def test_good_skill_passes(self):
        self.assertEqual(validate.check_skill(make_skill(GOOD)), [])

    def test_name_must_match_folder(self):
        errs = validate.check_skill(make_skill(GOOD, folder_name="other-name"))
        self.assertTrue(any("does not match folder" in e for e in errs), errs)

    def test_missing_use_when(self):
        errs = validate.check_skill(make_skill(GOOD.replace("Use when", "Handy if")))
        self.assertTrue(any("Use when" in e for e in errs), errs)

    def test_missing_section(self):
        errs = validate.check_skill(make_skill(GOOD.replace("## Pitfalls", "## Gotchas")))
        self.assertTrue(any("Pitfalls" in e for e in errs), errs)

    def test_sections_out_of_order(self):
        text = GOOD.replace("## Check first", "## TEMP").replace("## Playbook", "## Check first").replace("## TEMP", "## Playbook")
        errs = validate.check_skill(make_skill(text))
        self.assertTrue(any("out of order" in e for e in errs), errs)

    def test_broken_link(self):
        errs = validate.check_skill(make_skill(GOOD, with_ref=False))
        self.assertTrue(any("broken relative link" in e for e in errs), errs)

    def test_too_short(self):
        short = GOOD.split("filler line 0")[0]
        errs = validate.check_skill(make_skill(short))
        self.assertTrue(any("lines" in e for e in errs), errs)

    def test_credit_line_rejected(self):
        errs = validate.check_skill(make_skill(GOOD.replace("Intro.", "Inspired by someone else.")))
        self.assertTrue(any("credit" in e for e in errs), errs)


class RepoTests(unittest.TestCase):
    def test_whole_repo_validates(self):
        self.assertEqual(validate.main([]), 0)

    def test_generated_files_up_to_date(self):
        self.assertEqual(build_catalog.main(["--check"]), 0)


if __name__ == "__main__":
    unittest.main()
