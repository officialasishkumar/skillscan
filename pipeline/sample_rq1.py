"""Draw the RQ1 validation sample: SKILL.md files whose front matter a strict
YAML loader rejects, to classify the causes by hand.

Writes results/validation/rq1_yaml_sample.tsv (labels are added by hand in
the `label` column, then summarised by pipeline/precision.py).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data, frontmatter as fm  # noqa: E402


def main(n: int = 40) -> None:
    con = data.connect()
    meta = data.DERIVED / "reps_meta.parquet"
    rows = con.execute(f"""
        SELECT m.file_sha, m.repo, m.path, m.fm_error, a.content
        FROM read_parquet('{meta}') m JOIN artifacts a ON a.file_sha = m.file_sha AND a.dedup_primary = 1
        WHERE m.has_fm AND NOT m.fm_parsed
        ORDER BY md5(m.file_sha || 'yaml-2026') LIMIT {n}
    """).fetchall()
    out = data.VALIDATION / "rq1_yaml_sample.tsv"
    with out.open("w") as f:
        f.write("file_sha\trepo\tpath\terror\tfrontmatter\tlabel\n")
        for sha, repo, path, err, content in rows:
            front = fm.split(content).frontmatter.replace("\t", " ").replace("\n", " ⏎ ")[:600]
            f.write(f"{sha}\t{repo}\t{path}\t{err}\t{front}\t\n")
    print(out)


if __name__ == "__main__":
    main()
