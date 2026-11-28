# skillscan: missing bundled files, context cost and copying in agent skills

Research code, data and paper for an MSR 2027 Mining Challenge submission on
the GitSkills dataset (Destefanis et al., MSR 2027; July 2026 collection).

An agent skill is a folder with a `SKILL.md` (YAML front matter with `name`
and `description`, then Markdown instructions) and optional `scripts/`,
`references/` and `assets/`. Agents keep every installed skill's name and
description in context, load the body when the skill fires, and read bundled
files only when the body points at them. Nothing checks those pointers, and
skills spread by copying rather than through a registry.

## Research questions

- **RQ1 Context cost.** How large are skill metadata and bodies relative to
  the specification, and how often do the skills installed in one project
  exceed an agent's listing budget?
- **RQ2 Missing bundled files.** How often does a `SKILL.md` point at a file
  that is not in its folder, and how precise is a conservative detector?
- **RQ3 Copying.** How far do identical and near-identical skills spread, and
  does copying leave bundled files behind?

## Results (all numbers in `results/*.json`)

**RQ1.** Of 1,877,981 distinct `SKILL.md` contents, 8.9% have no front matter
and 2.4% have front matter a strict YAML loader rejects (29 of 40 sampled
failures: an unquoted `: ` inside the description). Among 1.65M skills with a
description, metadata costs a median 50 tokens (p90 118, p99 233; o200k
tokenizer); 0.5% exceed the 1,024-character description limit. Bodies cost a
median 1,256 tokens; 8.0% exceed 5,000 tokens or 500 lines. Median description
length grew from 169 characters (skills first committed Feb 2026) to 276 (Jul
2026). 58,412 repositories commit 291,621 project skills under
`.claude/skills/`; 1,185 of them (2.0%) exceed Claude Code's default listing
budget for a 200k window (1% of the window, about 2,000 tokens), and those
repositories hold 24% of all project skills.

**RQ2.** 318,829 of 1,581,074 skills with a complete folder listing reference
at least one bundled file; 59,366 (18.6%) reference at least one file the
folder does not have. Hand-validated precision:

| finding kind | precision | sample |
|---|---:|---:|
| relative Markdown link target | 82% (95% CI 73-89%) | 70/85 |
| path mention (`scripts/x.py`, `${CLAUDE_SKILL_DIR}/...`) | 49% (40-58%) | 61/125 |
| test sample, both kinds | 57% (49-64%) | 85/150 |
| development sample, before the rules | 37% (26-49%) | 22/60 |

Weighted by precision: about 33,500 skills (28,300-38,400), 10.5% of skills
that reference bundled files, point at a file they do not carry. 51.7% of
flagged skills ship `SKILL.md` alone. The main false positive is a path that
names a file of the project the skill works in (`scripts/build.sh` at the
repository root), which is why path mentions are a weak signal and links a
strong one.

**RQ3.** 50.5% of occurrences are byte-identical copies; 230,355 exact
families span two or more owners and hold 48.5% of occurrences. MinHash (64
permutations, word 5-grams, LSH 16x4, Jaccard >= 0.8) merges the distinct
contents into 1,446,894 families; 22,747 families reach 10+ repositories and
hold 37.6% of occurrences. Hand validation of 60 near-duplicate pairs: across
owners 40/41 are edited copies of one skill; within one owner 16/19 are
different skills generated from one template. For 2,927 of 13,471 skills with a
missing link target (21.7%), another owner's near-copy references the same path
and carries the file: it was left behind when the skill was copied.

## Method in brief

- Data: Hugging Face mirror `mvaccargiu/gitskills`, revision
  `ebab17454a7c236f8f26b183567f1a126f42e3f8` (same content as Zenodo
  10.5281/zenodo.21875637). 13.4 GB of Parquet, queried out of core with DuckDB
  (4 GB memory cap) and streamed with pyarrow.
- RQ1: front matter split and parsed with PyYAML's safe loader; rules from
  agentskills.io/specification and Anthropic's Agent Skills overview (checked 28
  Nov 2026); token counts with tiktoken `o200k_base`; listing budget from the
  Claude Code skills documentation (1% of the context window).
- RQ2: `skillscan/refs.py` extracts relative Markdown links, paths after a
  skill-folder variable, and paths under `scripts/`, `references/`, `assets/`;
  skips placeholders, directory-tree drawings, lines that say to create or
  write a file, and paths leaving the folder; resolves against the recursive
  folder listing (exact, case-insensitive, or as a path suffix). Rules fixed on
  a 60-item development sample: in project skills (`.<agent>/skills/`) a path
  mention counts only if the folder has that directory; in code blocks only if
  a command on the line runs it. Validation: 150-item test sample plus 60 link
  findings, each checked by hand and against the repository's current GitHub
  tree (GET requests only, `pipeline/github_check.py`).
- RQ3: exact families by blob hash; near-duplicate families by MinHash/LSH plus
  normalised-text hashing and connected components.

## Limits

- "Missing" means absent from the folder listing in July 2026. A path may
  legitimately name a project file, a plugin-root file or a file the user
  supplies; these count as false positives, so precision is conservative.
- One person labelled all samples; labels and notes are in
  `results/validation/` for checking. Each sampled finding is one reference per
  skill, so skill-level precision is a lower bound.
- GitHub checks ran in November 2026, four months after collection; 27 of 270
  repositories had disappeared and were judged from the line and listing.
- GitSkills covers default branches of public repositories found by code search
  and lists folders only for one representative per distinct content.
- Near-duplicate components use single linkage and can chain distinct skills,
  especially within one owner's generated collections.
- Token counts approximate the model's tokenizer; listing budgets are those of
  one agent (Claude Code) at one date.

## Repeat it

```sh
make setup      # .venv with pinned dependencies (requirements.txt)
make data       # download GitSkills (~13.4 GB) into data/raw/
make test       # unit tests
make rq1        # -> results/rq1.json, results/tables/rq1_*, results/figures/rq1_*
make rq2        # -> results/rq2.json, results/tables/rq2_*, results/validation/rq2_sample_*.tsv
make rq3        # -> results/rq3.json, results/tables/rq3_*, results/figures/rq3_*
make validate   # -> results/precision.json from the labelled samples
make paper      # -> paper/main.pdf (tectonic)
make package    # -> replication/build/skillscan-replication.zip (anonymised)
```

Each RQ target runs its extraction stage first if the derived file is missing
(about 22, 4 and 23 minutes on a 16 GB laptop). Disk: 13.4 GB raw data plus
about 2 GB derived.

## Layout

```
skillscan/        library (frontmatter.py, refs.py, minhash.py, data.py, plots.py)
pipeline/         extract_*.py (one pass over the data each), rq1/rq2/rq3 scripts,
                  github_check.py, sample_rq1.py, precision.py, release_derived.py
tests/            unit tests
results/          numbers (json), tables (csv), figures (pdf/png), validation samples
paper/            main.tex (IEEEtran, 4 + 1 pages, anonymised), references.bib, main.pdf
replication/      README for the anonymised package and build.sh
ABSTRACT.txt      abstract for the 18 Dec 2026 registration
TALK.md           talk title, abstracts, key numbers and outline
```

## Submission checklist (manual)

- [ ] 18 Dec 2026 AoE: register title and `ABSTRACT.txt` on
      https://msr2027-challenge.hotcrp.com/ and enter conflicts.
- [ ] Build `make package` and upload the zip to an anonymous host
      (anonymous.4open.science or a private Zenodo record with a reviewer
      link); put that URL into `\repl` in `paper/main.tex` and rebuild.
- [ ] 23 Dec 2026 AoE: submit `paper/main.pdf` (4 pages + 1 page of references,
      IEEE conference format, no author names).
- [ ] Keep this repository private until notification (19 Jan 2027): its
      commits, README and `TALK.md` name the author.
- [ ] After acceptance: publish the package on Zenodo with a DOI, de-anonymise
      the paper, cite the DOI.

## Licences

Code: MIT (`LICENSE`). Derived data, tables, figures and labels: CC BY 4.0
(`LICENSE-DATA`). Quoted lines of SKILL.md files in the validation samples stay
under their origin repository's licence.

Author: Asish Kumar, independent researcher, Hyderabad, India.
