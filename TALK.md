# Talk: Left Behind

## Title (61 characters)

Left Behind: What 1.9M Agent Skills Lose When They Are Copied

## Abstract (about 900 characters)

Agent skills are folders of instructions and scripts that coding agents load on demand, and they spread by copy and paste. Asish Kumar mined 3.8 million SKILL.md files from 282,000 GitHub repositories and checked each against its own folder. One in ten skills that point at bundled files points at a file that is not there; for links in Markdown, 82% of such warnings hold up when checked by hand. Half of the flagged skills are a lone SKILL.md with nothing else in the folder, and for a fifth of those with a broken link, another owner's copy of the same skill still carries the file. The talk also measures the always-loaded part: a quarter of committed project skills live in repositories whose skill list overflows Claude Code's default listing budget. Asish shows the conservative checker behind the numbers, how it was validated, and what agent and installer builders can check at install time.

## Short abstract (about 280 characters)

Asish Kumar checked 1.9M agent skills against their own folders: one in ten that point at bundled files points at a file that is missing, often left behind when the skill was copied. A quarter of project skills overflow Claude Code's listing budget. What to check at install time.

## Key numbers

- 3,797,117 SKILL.md occurrences, 1,877,981 distinct, 282,200 repositories (GitSkills, July 2026).
- 50.5% of occurrences are byte-identical copies; 22,747 near-duplicate families reach 10+ repositories; `frontend-design` sits in 2,882 repositories.
- 318,829 skills reference bundled files; 59,366 (18.6%) mention at least one that is missing.
- Precision, hand-checked: 82% for relative Markdown links (70/85), 49% for bare path mentions (61/125). Estimate: 28k-38k skills (about 10%) with a truly missing file.
- 51.7% of flagged skills ship SKILL.md alone; for 21.7% of skills with a missing link target, another owner's copy still has the file.
- Metadata: median 50 tokens per skill; body median 1,256 tokens; 8.0% exceed the 5,000-token / 500-line guidance.
- 1,185 repositories (2.0%) overflow a 200k model's default skill listing (1% of the window); they hold 24% of all project skills.
- 2.4% of skills have front matter a strict YAML parser rejects, mostly an unquoted `: ` in the description.

Context from the speaker's earlier work: across 204 Claude Code runs, tool definitions were 71-74% of each request's input tokens (whittle); 35% of popular repositories with AGENTS.md/CLAUDE.md reference a path or script that no longer exists, with about 83% hand-checked precision (agentslint).

## Outline (25 minutes)

1. (3 min) What a skill is: SKILL.md, front matter, bundled scripts; progressive disclosure; no registry, so copying is the package manager.
2. (3 min) The dataset and the question: 3.8M files; check each skill against its own folder, not against the README.
3. (6 min) Missing files. The conservative checker: three kinds of reference, what it skips, why project skills are ambiguous. Dev sample at 37% precision, the two rules it led to, then a fresh test sample. Links 82%, path mentions 49%. Real examples: scripts at the plugin root, `reference/` vs `references/`, translated copies without their files, files fixed after collection.
4. (5 min) Copying. Exact and near-duplicate families; who the big sources are; why within-owner near-duplicates are templates, not copies. Left behind: a fifth of broken links have a complete copy elsewhere.
5. (4 min) Context cost. Metadata vs body; descriptions getting longer; the listing budget and the quarter of project skills that live past it; YAML colons that silently drop descriptions.
6. (3 min) What to build: an install-time link check, copy folders not files, `${CLAUDE_SKILL_DIR}` paths, budget warnings, quoting descriptions.
7. (1 min) Limits and the replication package.
