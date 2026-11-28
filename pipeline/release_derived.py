"""Write the derived tables that go into the replication package.

The released tables carry identifiers, measurements and labels only. Text
taken from skills (names, descriptions, lines around a reference) stays out,
because it remains under the licence of its origin repository; the
GitSkills release is the source for it.

Outputs (data/release/):
  skills.parquet      one row per distinct SKILL.md: sizes, rule problems,
                      near-duplicate family, reference counts
  references.parquet  one row per extracted reference: kind, target path,
                      flags, resolution status, counted
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data  # noqa: E402

OUT = data.ROOT / "data" / "release"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = data.connect()
    d = data.DERIVED
    con.execute(f"""COPY (
        SELECT m.file_sha, m.repo, m.path, m.location_class, m.has_fm, m.fm_parsed, m.fm_error,
               m.name_chars, m.desc_chars, m.meta_tokens, m.body_tokens, m.body_chars, m.file_lines,
               m.problems, m.sibling_count, m.composition_fetched, m.composition_truncated,
               m.first_commit_at, m.last_commit_at, m.commit_count, f.family,
               coalesce(r.n_refs, 0) AS n_refs, coalesce(r.n_missing, 0) AS n_missing
        FROM read_parquet('{d / 'reps_meta.parquet'}') m
        LEFT JOIN read_parquet('{d / 'families.parquet'}') f USING (file_sha)
        LEFT JOIN (SELECT file_sha, count(*) FILTER (WHERE counted) AS n_refs,
                          count(*) FILTER (WHERE counted AND status = 'missing') AS n_missing
                   FROM read_parquet('{d / 'refs_resolved.parquet'}') GROUP BY 1) r USING (file_sha)
    ) TO '{OUT / 'skills.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    con.execute(f"""COPY (
        SELECT file_sha, repo, path, line, kind, target, in_code, invoked, project_hint,
               project_local, dir_present, status, counted
        FROM read_parquet('{d / 'refs_resolved.parquet'}')
    ) TO '{OUT / 'references.parquet'}' (FORMAT parquet, COMPRESSION zstd)""")
    for f in sorted(OUT.iterdir()):
        print(f, f"{f.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
