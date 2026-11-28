import unittest

from skillscan import frontmatter as fm


class SplitTest(unittest.TestCase):
    def test_basic(self):
        s = fm.split("---\nname: a\ndescription: b\n---\n# Title\nbody\n")
        self.assertTrue(s.has_frontmatter)
        self.assertEqual(s.frontmatter, "name: a\ndescription: b")
        self.assertEqual(s.body, "# Title\nbody\n")
        self.assertEqual(s.body_start_line, 5)

    def test_bom_crlf_and_leading_blank(self):
        s = fm.split("﻿\n---\r\nname: a\r\n---\r\nx")
        self.assertTrue(s.has_frontmatter)
        self.assertEqual(fm.parse(s.frontmatter).name, "a")

    def test_no_frontmatter(self):
        s = fm.split("# Just markdown\n---\n")
        self.assertFalse(s.has_frontmatter)
        self.assertEqual(s.body, "# Just markdown\n---\n")

    def test_unterminated(self):
        self.assertFalse(fm.split("---\nname: a\n").has_frontmatter)

    def test_dot_terminator(self):
        self.assertTrue(fm.split("---\nname: a\n...\nbody").has_frontmatter)


class ParseTest(unittest.TestCase):
    def test_folded_description(self):
        m = fm.parse("name: pdf\ndescription: >\n  Extract text.\n  Use for PDFs.\n")
        self.assertTrue(m.parsed)
        self.assertEqual(m.description, "Extract text. Use for PDFs.\n")

    def test_invalid_yaml(self):
        m = fm.parse("name: a\ndescription: Use when: x: y\n")
        self.assertFalse(m.parsed)

    def test_not_mapping(self):
        self.assertFalse(fm.parse("- a\n- b").parsed)

    def test_list_value_is_not_text(self):
        self.assertIsNone(fm.parse("name: [a, b]").name)


class RulesTest(unittest.TestCase):
    def test_valid_name(self):
        self.assertEqual(fm.name_problems("pdf-processing", "pdf-processing"), [])

    def test_name_rules(self):
        self.assertIn("name-charset", fm.name_problems("PDF-Processing", None))
        self.assertIn("name-charset", fm.name_problems("pdf--x", None))
        self.assertIn("name-charset", fm.name_problems("-pdf", None))
        self.assertIn("name-too-long", fm.name_problems("a" * 65, None))
        self.assertIn("name-reserved-word", fm.name_problems("claude-helper", None))
        self.assertIn("name-dir-mismatch", fm.name_problems("abc", "abd"))
        self.assertEqual(fm.name_problems(None, None), ["name-missing"])

    def test_description_rules(self):
        self.assertEqual(fm.description_problems("x" * 1024), [])
        self.assertEqual(fm.description_problems("x" * 1025), ["description-too-long"])
        self.assertEqual(fm.description_problems("  "), ["description-missing"])
        self.assertIn("description-xml-tag", fm.description_problems("Use <example>x</example>"))

    def test_parent_dir(self):
        self.assertEqual(fm.parent_dir(".claude/skills/pdf/SKILL.md"), "pdf")
        self.assertIsNone(fm.parent_dir("SKILL.md"))


if __name__ == "__main__":
    unittest.main()


class WilsonTest(unittest.TestCase):
    def test_interval(self):
        import importlib.util
        from pathlib import Path
        spec = importlib.util.spec_from_file_location(
            "precision", Path(__file__).resolve().parent.parent / "pipeline" / "precision.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        lo, hi = mod.wilson(83, 100)
        self.assertTrue(0.74 < lo < 0.76 and 0.89 < hi < 0.90)
        self.assertEqual(mod.wilson(0, 0), (0.0, 0.0))
