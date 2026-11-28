# Replication package: Left Behind — Missing Bundled Files, Context Cost, and Copying in 1.9 Million Agent Skills

This package reproduces every number, table and figure of the MSR 2027 Mining
Challenge paper from the public GitSkills release (July 2026 collection).

## Contents

| path | what |
|---|---|
| `skillscan/` | library: front matter parsing and rules, bundled-reference detector, MinHash, plots |
| `pipeline/` | one script per stage and research question (see below) |
| `tests/` | unit tests (`python -m pytest -q tests`) |
| `scripts/download_gitskills.sh` | downloads the GitSkills Parquet mirror (about 13.4 GB) |
| `results/rq1.json`, `rq2.json`, `rq3.json` | all numbers quoted in the paper |
| `results/precision.json` | precision of every hand-validated classification, with 95% Wilson intervals |
| `results/tables/` | CSV tables behind the paper's statements |
| `results/figures/` | figures (PDF and PNG) |
| `results/validation/` | every hand-labelled sample: the finding, the folder listing, the read-only GitHub check, the label and a note |
| `data/release/skills.parquet` | one row per distinct SKILL.md: sizes, rule problems, near-duplicate family, reference counts |
| `data/release/references.parquet` | one row per extracted reference: kind, target, flags, resolution, whether counted |
| `paper/` | LaTeX source of the paper |

## Reproduce

Requirements: Python 3.12+ (tested with 3.14), about 15 GB of free disk for the
dataset and 2 GB for intermediate files, 8 GB of RAM (DuckDB spills to disk;
queries are capped at 4 GB).

```sh
make setup        # virtualenv with pinned duckdb, pyarrow, matplotlib, PyYAML, tiktoken, numpy, pytest
make data         # download GitSkills (Hugging Face mvaccargiu/gitskills, revision ebab174)
make test
make rq1          # context cost            -> results/rq1.json, tables/rq1_*, figures/rq1_*
make rq2          # missing bundled files   -> results/rq2.json, tables/rq2_*, validation samples
make rq3          # copying                 -> results/rq3.json, tables/rq3_*, figures/rq3_*
make validate     # precision from the labelled samples -> results/precision.json
```

Stage times on the machine used (Apple laptop, 16 GB RAM): metadata extraction 22 min, reference extraction
4 min, MinHash 23 min, each RQ script under 5 min. The `o200k_base` tokenizer
file is downloaded by `tiktoken` on first use.

The validation samples are drawn deterministically (MD5 order over content
hashes), so `make rq2` regenerates the same samples that were labelled. The
GitHub checks in `*_github.tsv` were made with `pipeline/github_check.py`
(GET requests only) in November 2026; repository state changes over time, so
re-running them will not give identical results.

## Labels

RQ2 (`rq2_sample_*_labelled.tsv`): a finding is a true positive (`TP-absent`,
`TP-elsewhere`, `TP-moved`) if the referenced file is absent from the skill
folder and the reference does not resolve from the project root either.
False positives: `FP-project` (a file of the project or plugin the skill
works in), `FP-example`, `FP-output` (a file the skill tells the agent to
write), `FP-other-skill`, `FP-extraction`, `FP-symlink`, `FP-fixture`,
`FP-ambiguous` (not decidable from the evidence; counted as false).
The development sample was labelled before the counting rules were fixed;
the test and link samples after.

RQ3 (`rq3_pairs_labelled.tsv`): `same-skill` (one is an edited copy of the
other) or `template` (different skills generated from one skeleton).

RQ1 (`rq1_yaml_sample.tsv`): cause of the YAML parse failure.

## Licences

Code: MIT (`LICENSE`). Derived data, tables, figures and labels: CC BY 4.0
(`LICENSE-DATA`). The validation samples quote single lines of SKILL.md files
so that labels can be checked; those excerpts remain under the licence of
their origin repository (see the GitSkills `repos.license` field). The
GitSkills dataset itself is CC BY 4.0 for its metadata; cite it as
Destefanis et al., MSR 2027.
