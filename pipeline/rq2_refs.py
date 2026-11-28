"""RQ2: SKILL.md instructions that point at bundled files missing from the skill folder.

Needs data/derived/refs.parquet (pipeline/extract_refs.py).
Writes data/derived/refs_resolved.parquet, results/tables/rq2_*.csv,
results/rq2.json and the validation samples in results/validation/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data  # noqa: E402



def main() -> None:
    con = data.connect()
    refs = data.DERIVED / "refs.parquet"
    # Scope: exact file name SKILL.md, inside a folder (not the repository
    # root), folder listing fetched and complete.
    con.execute("""
        CREATE TEMP TABLE scope AS
        SELECT repo_full_name AS repo, path, file_sha, location_class, sibling_count,
               first_commit_at, last_commit_at, commit_count, history_fetched
        FROM artifacts
        WHERE dedup_primary = 1 AND filename = 'SKILL.md' AND path LIKE '%/%'
          AND composition_fetched = 1 AND composition_truncated = 0 AND content IS NOT NULL
    """)
    con.execute(f"""
        CREATE TEMP TABLE r AS
        SELECT x.* FROM read_parquet('{refs}') x JOIN scope s USING (file_sha)
    """)
    con.execute("""
        CREATE TEMP TABLE sib AS
        SELECT s.repo_full_name AS repo, s.artifact_path AS path, s.entry_name, s.entry_type
        FROM siblings s
        JOIN (SELECT DISTINCT repo, path FROM r) k
          ON s.repo_full_name = k.repo AND s.artifact_path = k.path
    """)
    con.execute("""
        CREATE TEMP TABLE resolved AS
        WITH t AS (SELECT *, rtrim(target, '/') AS t, lower(rtrim(target, '/')) AS lt FROM r),
        m AS (
          SELECT t.file_sha, t.target,
                 bool_or(sib.entry_name = t.t) AS exact,
                 bool_or(lower(sib.entry_name) = t.lt) AS ci,
                 bool_or(ends_with(lower(sib.entry_name), '/' || t.lt)
                         OR (position('/' IN t.t) = 0
                             AND lower(regexp_extract(sib.entry_name, '[^/]+$')) = t.lt)) AS tail,
                 bool_or(sib.entry_type = 'dir' AND position('/' IN t.t) > 0
                         AND sib.entry_name = split_part(t.t, '/', 1)) AS dir_present
          FROM t LEFT JOIN sib ON sib.repo = t.repo AND sib.path = t.path
          GROUP BY ALL
        ),
        c AS (
          SELECT t.* EXCLUDE (t, lt),
            CASE WHEN t.t = 'SKILL.md' OR coalesce(m.exact, false) THEN 'exact'
                 WHEN m.ci THEN 'case'
                 WHEN m.tail THEN 'tail'
                 ELSE 'missing' END AS status,
            coalesce(m.dir_present, false) AS dir_present,
            regexp_matches(t.path, '(^|/)\\.[^/]+/skills/') AS project_local
          FROM t JOIN m USING (file_sha, target)
        )
        SELECT *,
          -- Rules fixed on the development sample (results/validation/rq2_sample_dev_labelled.tsv):
          -- a project skill (under .claude/skills/, .agents/skills/, ...) may legitimately
          -- point at files of the project it lives in, so a conventional path there is
          -- counted only when the skill folder has that directory; paths in code blocks
          -- count only when a command on the line runs or opens them.
          CASE
            WHEN kind = 'skilldir' THEN true
            WHEN project_hint THEN false
            WHEN kind = 'link' THEN NOT project_local OR position('/' IN target) = 0
                 OR split_part(target, '/', 1) IN ('scripts', 'references', 'reference', 'assets', 'templates', 'examples')
            ELSE (NOT in_code OR invoked) AND (NOT project_local OR dir_present)
          END AS counted
        FROM c
    """)
    con.execute(f"COPY resolved TO '{data.DERIVED / 'refs_resolved.parquet'}' (FORMAT parquet, COMPRESSION zstd)")

    # Occurrence weights: how many copies of each distinct content exist.
    con.execute("""
        CREATE TEMP TABLE occ AS
        SELECT file_sha, count(*) AS copies, count(DISTINCT repo_full_name) AS repos,
               count(DISTINCT split_part(repo_full_name, '/', 1)) AS owners
        FROM artifacts GROUP BY file_sha
    """)
    con.execute("""
        CREATE TEMP TABLE per_skill AS
        SELECT s.file_sha, s.location_class, s.sibling_count,
               count(r.target) AS n_refs,
               count(r.target) FILTER (WHERE r.status = 'missing') AS n_missing,
               count(r.target) FILTER (WHERE r.status = 'case') AS n_case,
               o.copies, o.repos, o.owners
        FROM scope s LEFT JOIN (SELECT * FROM resolved WHERE counted) r USING (file_sha) JOIN occ o USING (file_sha)
        GROUP BY ALL
    """)
    res = {}
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    res["skills_in_scope"] = q("SELECT count(*) FROM scope")[0][0]
    res["skills_with_refs"] = q("SELECT count(*) FROM per_skill WHERE n_refs > 0")[0][0]
    res["skills_with_missing"] = q("SELECT count(*) FROM per_skill WHERE n_missing > 0")[0][0]
    res["candidate_refs"] = q("SELECT count(*) FROM resolved")[0][0]
    res["candidate_refs_missing"] = q("SELECT count(*) FROM resolved WHERE status = 'missing'")[0][0]
    res["candidate_skills_with_missing"] = q("SELECT count(DISTINCT file_sha) FROM resolved WHERE status = 'missing'")[0][0]
    res["refs_total"] = q("SELECT count(*) FROM resolved WHERE counted")[0][0]
    res["refs_missing"] = q("SELECT count(*) FROM resolved WHERE counted AND status = 'missing'")[0][0]
    res["refs_case_only"] = q("SELECT count(*) FROM resolved WHERE counted AND status = 'case'")[0][0]
    res["project_local_skills"] = q("SELECT count(*) FROM scope WHERE regexp_matches(path, '(^|/)\\.[^/]+/skills/')")[0][0]
    res["missing_refs_by_kind"] = dict(q("SELECT kind, count(*) FROM resolved WHERE counted AND status = 'missing' GROUP BY 1"))
    res["skills_with_case_only"] = q("SELECT count(*) FROM per_skill WHERE n_case > 0 AND n_missing = 0")[0][0]
    res["skills_with_refs_empty_folder"] = q("SELECT count(*) FROM per_skill WHERE n_refs > 0 AND sibling_count = 0")[0][0]
    res["skills_with_missing_empty_folder"] = q("SELECT count(*) FROM per_skill WHERE n_missing > 0 AND sibling_count = 0")[0][0]
    res["copies_of_skills_with_missing"] = q("SELECT sum(copies) FROM per_skill WHERE n_missing > 0")[0][0]
    res["copies_of_skills_with_refs"] = q("SELECT sum(copies) FROM per_skill WHERE n_refs > 0")[0][0]
    # Tiers by detector kind: Markdown links (tier 1) and path mentions (tier 2).
    con.execute("""
        CREATE TEMP TABLE tiers AS
        SELECT file_sha,
               bool_or(kind = 'link') AS has_link,
               bool_or(kind = 'link' AND status = 'missing') AS link_missing,
               bool_or(kind <> 'link' AND status = 'missing') AS path_missing
        FROM resolved WHERE counted GROUP BY 1
    """)
    res["skills_with_link_refs"] = q("SELECT count(*) FROM tiers WHERE has_link")[0][0]
    res["skills_with_missing_link"] = q("SELECT count(*) FROM tiers WHERE link_missing")[0][0]
    res["skills_with_missing_path_only"] = q("SELECT count(*) FROM tiers WHERE path_missing AND NOT link_missing")[0][0]
    res["refs_link_total"] = q("SELECT count(*) FROM resolved WHERE counted AND kind = 'link'")[0][0]
    res["refs_link_missing"] = q("SELECT count(*) FROM resolved WHERE counted AND kind = 'link' AND status = 'missing'")[0][0]
    res["copies_of_skills_with_missing_link"] = q("""
        SELECT sum(o.copies) FROM tiers t JOIN occ o USING (file_sha) WHERE t.link_missing""")[0][0]
    res["skills_with_missing_link_empty_folder"] = q("""
        SELECT count(*) FROM tiers t JOIN scope s USING (file_sha) WHERE t.link_missing AND s.sibling_count = 0""")[0][0]
    res["repos_with_missing_copy"] = q("""
        SELECT count(DISTINCT a.repo_full_name) FROM artifacts a
        JOIN per_skill p USING (file_sha) WHERE p.n_missing > 0""")[0][0]

    con.execute(f"""COPY (
        SELECT kind, counted, status, count(*) AS refs, count(DISTINCT file_sha) AS skills
        FROM resolved GROUP BY ALL ORDER BY kind, counted, status
    ) TO '{data.TABLES / 'rq2_by_kind_status.csv'}' (HEADER)""")
    con.execute(f"""COPY (
        SELECT location_class, count(*) AS skills,
               count(*) FILTER (WHERE n_refs > 0) AS with_refs,
               count(*) FILTER (WHERE n_missing > 0) AS with_missing,
               round(100.0 * count(*) FILTER (WHERE n_missing > 0) / nullif(count(*) FILTER (WHERE n_refs > 0), 0), 1) AS pct_missing_of_with_refs
        FROM per_skill GROUP BY 1 ORDER BY 1
    ) TO '{data.TABLES / 'rq2_by_location.csv'}' (HEADER)""")
    con.execute(f"""COPY (
        SELECT CASE WHEN position('/' IN target) > 0 THEN split_part(target, '/', 1) || '/' ELSE '(same folder)' END AS first_dir,
               count(*) AS refs, count(*) FILTER (WHERE status = 'missing') AS missing,
               round(100.0 * count(*) FILTER (WHERE status = 'missing') / count(*), 1) AS pct_missing
        FROM resolved WHERE counted GROUP BY 1 ORDER BY refs DESC LIMIT 15
    ) TO '{data.TABLES / 'rq2_by_first_dir.csv'}' (HEADER)""")
    con.execute(f"""COPY (
        SELECT target, count(DISTINCT file_sha) AS skills
        FROM resolved WHERE counted AND status = 'missing' GROUP BY 1 ORDER BY 2 DESC LIMIT 25
    ) TO '{data.TABLES / 'rq2_top_missing_targets.csv'}' (HEADER)""")
    # Missing references by how much of the folder is there.
    con.execute(f"""COPY (
        SELECT CASE WHEN sibling_count = 0 THEN '0 files' WHEN sibling_count <= 3 THEN '1-3 files'
                    WHEN sibling_count <= 10 THEN '4-10 files' ELSE '>10 files' END AS folder,
               count(*) FILTER (WHERE n_refs > 0) AS with_refs,
               count(*) FILTER (WHERE n_missing > 0) AS with_missing,
               round(100.0 * count(*) FILTER (WHERE n_missing > 0) / nullif(count(*) FILTER (WHERE n_refs > 0), 0), 1) AS pct
        FROM per_skill GROUP BY 1 ORDER BY 1
    ) TO '{data.TABLES / 'rq2_by_folder_size.csv'}' (HEADER)""")

    # Validation samples: one missing reference per skill, two disjoint draws.
    con.execute("""
        CREATE TEMP TABLE one_per_skill AS
        SELECT * FROM (
          SELECT *, row_number() OVER (PARTITION BY file_sha ORDER BY md5(target)) AS k
          FROM resolved WHERE status = 'missing' AND counted) WHERE k = 1
    """)
    # Deterministic draws: order by an MD5 of the content hash and a salt.
    dev = data.VALIDATION / "rq2_sample_dev.tsv"
    con.execute(f"CREATE TEMP TABLE sample_dev AS SELECT * FROM read_csv('{dev}', delim='\\t', header=true, all_varchar=true)")
    for name, n in (("test", 150),):
        con.execute(f"""
            CREATE TEMP TABLE sample_{name} AS
            SELECT o.repo, o.path, o.line, o.kind, o.target, o.context, o.file_sha,
                   (SELECT string_agg(entry_name, ' ' ORDER BY entry_name) FROM sib
                     WHERE sib.repo = o.repo AND sib.path = o.path AND sib.entry_type = 'file') AS folder_files
            FROM one_per_skill o
            {"WHERE o.file_sha NOT IN (SELECT file_sha FROM sample_dev)" if name == "test" else ""}
            ORDER BY md5(o.file_sha || '{name}-2026') LIMIT {n}
        """)
        con.execute(f"COPY sample_{name} TO '{data.VALIDATION / f'rq2_sample_{name}.tsv'}' (HEADER, DELIMITER '\t')")

    # Extra sample of Markdown-link findings only (tier 1), disjoint from both samples above.
    con.execute(f"""
        COPY (
          SELECT o.repo, o.path, o.line, o.kind, o.target, o.context, o.file_sha,
                 (SELECT string_agg(entry_name, ' ' ORDER BY entry_name) FROM sib
                   WHERE sib.repo = o.repo AND sib.path = o.path AND sib.entry_type = 'file') AS folder_files
          FROM (SELECT * FROM (
                  SELECT *, row_number() OVER (PARTITION BY file_sha ORDER BY md5(target)) AS k
                  FROM resolved WHERE status = 'missing' AND counted AND kind = 'link') WHERE k = 1) o
          WHERE o.file_sha NOT IN (SELECT file_sha FROM sample_dev)
            AND o.file_sha NOT IN (SELECT file_sha FROM sample_test)
          ORDER BY md5(o.file_sha || 'links-2026') LIMIT 60
        ) TO '{data.VALIDATION / 'rq2_sample_links.tsv'}' (HEADER, DELIMITER '\t')""")

    (data.RESULTS / "rq2.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))
    for row in con.execute("SELECT * FROM read_csv_auto(?)", [str(data.TABLES / 'rq2_by_kind_status.csv')]).fetchall():
        print(row)


if __name__ == "__main__":
    main()
