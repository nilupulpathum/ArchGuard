"""Tests for the portable skill contract.

These tests are a vocabulary and structure proxy, not a model-behavior test.
S6 covers whether a model actually follows the skill.
"""

import re
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1] / "src" / "archguard_skill"
SKILL_PATH = SKILL_DIR / "SKILL.md"
TRIGGERS_PATH = SKILL_DIR / "triggers.yaml"

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
REFERENCE_LINK = re.compile(r"`(reference/[^`]+\.md)`")


def _load() -> tuple[dict, str, str]:
    text = SKILL_PATH.read_text(encoding="utf-8")
    match = FRONTMATTER.match(text)
    if match is None:
        raise AssertionError("SKILL.md must start with YAML frontmatter")
    if yaml is None:  # pragma: no cover
        raise unittest.SkipTest("pyyaml is not installed")
    metadata = yaml.safe_load(match.group(1))
    body = text[match.end() :]
    return metadata, text, body


class SkillContractTests(unittest.TestCase):
    def test_frontmatter_is_portable(self):
        metadata, _, _ = _load()
        self.assertEqual(set(metadata), {"name", "description"})
        self.assertEqual(metadata["name"], "archguard")

    def test_description_carries_trigger_vocabulary(self):
        if yaml is None:
            self.skipTest("pyyaml is not installed")
        triggers = yaml.safe_load(TRIGGERS_PATH.read_text(encoding="utf-8"))
        metadata, _, _ = _load()
        description = metadata["description"].lower()
        for term in triggers["required_terms"]:
            self.assertIn(term.lower(), description)

    def test_positive_prompts_match_their_term(self):
        if yaml is None:
            self.skipTest("pyyaml is not installed")
        triggers = yaml.safe_load(TRIGGERS_PATH.read_text(encoding="utf-8"))
        for case in triggers["positive"]:
            self.assertIn(case["term"].lower(), case["prompt"].lower(), case)

    def test_negative_prompts_have_no_trigger_terms(self):
        if yaml is None:
            self.skipTest("pyyaml is not installed")
        triggers = yaml.safe_load(TRIGGERS_PATH.read_text(encoding="utf-8"))
        for prompt in triggers["negative"]:
            lowered = prompt.lower()
            for term in triggers["required_terms"]:
                self.assertNotIn(term.lower(), lowered, prompt)

    def test_body_is_short(self):
        _, _, body = _load()
        self.assertLessEqual(len(body.splitlines()), 150)

    def test_reference_links_resolve_and_stay_bounded(self):
        _, _, body = _load()
        links = set(REFERENCE_LINK.findall(body))
        self.assertTrue(links)
        for link in links:
            path = SKILL_DIR / link
            self.assertTrue(path.is_file(), link)
            self.assertLessEqual(len(path.read_text(encoding="utf-8").splitlines()), 200)

    def test_hard_rules_are_present(self):
        _, _, body = _load()
        lowered = body.lower()
        for phrase in (
            "never report a finding",
            "do not weaken",
            "no suppression",
            "coverage",
            "exit_code",
            "schema_version",
        ):
            self.assertIn(phrase, lowered)


if __name__ == "__main__":
    unittest.main()
