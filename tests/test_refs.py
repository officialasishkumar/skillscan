import unittest

from skillscan.refs import extract, resolve


def targets(body):
    return [(r.kind, r.target) for r in extract(body)]


class ExtractTest(unittest.TestCase):
    def test_markdown_link(self):
        self.assertEqual(targets("See [the guide](references/REFERENCE.md#top)."),
                         [("link", "references/REFERENCE.md")])

    def test_link_relative_normalised(self):
        self.assertEqual(targets("[x](./forms.md)"), [("link", "forms.md")])

    def test_link_leaving_skill_is_skipped(self):
        self.assertEqual(targets("[x](../other/README.md)"), [])

    def test_external_and_anchor_links_skipped(self):
        self.assertEqual(targets("[a](https://x.io/a.md) [b](#usage) [c](mailto:a@b.c)"), [])

    def test_link_without_extension_skipped(self):
        self.assertEqual(targets("[docs](docs)"), [])

    def test_link_in_code_block_is_not_a_link(self):
        body = "```md\n[x](references/a.md)\n```\n"
        self.assertEqual(targets(body), [("conventional", "references/a.md")])

    def test_inline_code_link_not_a_link(self):
        self.assertEqual(targets("`[x](a.md)`"), [])

    def test_skill_dir_variable(self):
        body = "Run `python3 ${CLAUDE_SKILL_DIR}/scripts/render.py data.csv`"
        self.assertEqual(targets(body), [("skilldir", "scripts/render.py")])

    def test_base_dir_variable(self):
        self.assertEqual(targets("node {baseDir}/tools/run.js"), [("skilldir", "tools/run.js")])

    def test_conventional_path(self):
        self.assertEqual(targets("Run `python scripts/extract.py in.pdf`"),
                         [("conventional", "scripts/extract.py")])

    def test_conventional_dot_slash(self):
        self.assertEqual(targets("bash ./scripts/setup.sh"), [("conventional", "scripts/setup.sh")])

    def test_conventional_needs_extension(self):
        self.assertEqual(targets("Look in scripts/ and references/"), [])

    def test_conventional_inside_longer_path_skipped(self):
        self.assertEqual(targets("see src/scripts/build.py"), [])

    def test_placeholders_skipped(self):
        self.assertEqual(targets("Run scripts/<name>.py or scripts/your-script.py or scripts/*.py"), [])

    def test_write_lines_skipped(self):
        self.assertEqual(targets("Create `references/notes.md` with your findings"), [])
        self.assertEqual(targets("python a.py > assets/out.json"), [])

    def test_tree_drawing_skipped(self):
        self.assertEqual(targets("├── scripts/rotate_pdf.py\n└── references/api.md"), [])

    def test_dedup_within_kind(self):
        self.assertEqual(len(extract("scripts/a.py\nscripts/a.py")), 1)

    def test_line_numbers(self):
        r = extract("intro\n\nsee [f](forms.md)")
        self.assertEqual(r[0].line, 3)


class ResolveTest(unittest.TestCase):
    files = {"SKILL.md", "scripts/extract.py", "references/API.md", "forms.md"}
    dirs = {"scripts", "references"}

    def test_exact(self):
        self.assertEqual(resolve("scripts/extract.py", self.files, self.dirs), "exact")
        self.assertEqual(resolve("scripts/", self.files, self.dirs), "exact")

    def test_case(self):
        self.assertEqual(resolve("references/api.md", self.files, self.dirs), "case")

    def test_tail(self):
        self.assertEqual(resolve("extract.py", self.files, self.dirs), "tail")

    def test_missing(self):
        self.assertEqual(resolve("scripts/missing.py", self.files, self.dirs), "missing")
        self.assertEqual(resolve("assets/", self.files, self.dirs), "missing")


if __name__ == "__main__":
    unittest.main()


class RefinementTest(unittest.TestCase):
    def test_multi_dot_names_kept_whole(self):
        self.assertEqual(targets("[r](references/latest-2.10.1.golangci.yml)"),
                         [("link", "references/latest-2.10.1.golangci.yml")])
        self.assertEqual(targets("See `assets/jaeger-config.yaml.template`."),
                         [("conventional", "assets/jaeger-config.yaml.template")])
        self.assertEqual(targets("Use references/profile.template.md."),
                         [("conventional", "references/profile.template.md")])

    def test_flags(self):
        r = extract("```bash\npython3 scripts/run.py --x\n```\n")[0]
        self.assertTrue(r.in_code and r.invoked)
        r = extract("```js\n// scripts/estimate-costs.ts\n```\n")[0]
        self.assertTrue(r.in_code and not r.invoked)
        r = extract("Run `./scripts/setup.sh` first")[0]
        self.assertTrue(r.invoked and not r.in_code)
        r = extract("The project root has scripts/build.mjs")[0]
        self.assertTrue(r.project_hint)
