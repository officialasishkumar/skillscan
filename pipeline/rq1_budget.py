"""RQ1: the context budget of skills.

Needs data/derived/reps_meta.parquet (pipeline/extract_meta.py).
Writes results/rq1.json, results/tables/rq1_*.csv, results/figures/rq1_*.pdf|png.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data, plots  # noqa: E402

# Claude Code's skill listing budget is 1% of the context window
# (code.claude.com/docs/en/skills, checked 28 Nov 2026).
BUDGETS = {"200k": 2000, "1M": 10000}


def main() -> None:
    con = data.connect()
    meta = data.DERIVED / "reps_meta.parquet"
    con.execute(f"CREATE VIEW m AS SELECT * FROM read_parquet('{meta}')")
    con.execute("""
        CREATE TEMP TABLE occ AS
        SELECT repo_full_name AS repo, path, filename, location_class, file_sha
        FROM artifacts
    """)
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    res: dict = {}

    # --- distinct contents ---------------------------------------------------
    res["distinct"] = q("SELECT count(*) FROM m")[0][0]
    res["distinct_with_content"] = q("SELECT count(*) FROM m WHERE has_content")[0][0]
    res["no_frontmatter"] = q("SELECT count(*) FROM m WHERE has_content AND NOT has_fm")[0][0]
    res["frontmatter_unparseable"] = q("SELECT count(*) FROM m WHERE has_fm AND NOT fm_parsed")[0][0]
    res["agree_with_dataset_validity"] = q("""
        SELECT avg(((fm_parsed AND name IS NOT NULL AND description IS NOT NULL)::int = ds_frontmatter_valid)::double)
        FROM m WHERE has_content""")[0][0]
    # Population for size statistics: parsed front matter with a description.
    con.execute("CREATE TEMP VIEW p AS SELECT * FROM m WHERE fm_parsed AND description IS NOT NULL")
    res["with_description"] = q("SELECT count(*) FROM p")[0][0]
    for col in ("meta_tokens", "desc_chars", "body_tokens", "file_lines"):
        r = q(f"""SELECT quantile_cont({col}, 0.5), quantile_cont({col}, 0.9),
                         quantile_cont({col}, 0.99), max({col}), avg({col}) FROM p""")[0]
        res[col] = dict(zip(("p50", "p90", "p99", "max", "mean"), [round(float(x), 1) for x in r]))
    res["desc_over_1024"] = q("SELECT count(*) FROM p WHERE desc_chars > 1024")[0][0]
    res["desc_over_1536"] = q("SELECT count(*) FROM p WHERE desc_chars > 1536")[0][0]
    res["meta_over_100_tokens"] = q("SELECT count(*) FROM p WHERE meta_tokens > 100")[0][0]
    res["meta_over_200_tokens"] = q("SELECT count(*) FROM p WHERE meta_tokens > 200")[0][0]
    res["body_over_5000_tokens"] = q("SELECT count(*) FROM p WHERE body_tokens > 5000")[0][0]
    res["file_over_500_lines"] = q("SELECT count(*) FROM p WHERE file_lines > 500")[0][0]
    res["body_over_5000_or_500_lines"] = q("SELECT count(*) FROM p WHERE body_tokens > 5000 OR file_lines > 500")[0][0]
    res["ratio_body_to_meta_p50"] = q("SELECT quantile_cont(body_tokens / greatest(meta_tokens, 1), 0.5) FROM p")[0][0]

    # Rule violations among SKILL.md files with parseable front matter.
    con.execute(f"""COPY (
        WITH x AS (SELECT file_sha, unnest(problems) AS problem FROM m WHERE has_content)
        SELECT problem, count(*) AS distinct_contents,
               round(100.0 * count(*) / (SELECT count(*) FROM m WHERE has_content), 2) AS pct
        FROM x GROUP BY 1 ORDER BY 2 DESC
    ) TO '{data.TABLES / 'rq1_rule_violations.csv'}' (HEADER)""")
    res["any_hard_violation"] = q("""
        SELECT count(*) FROM m WHERE has_content AND list_has_any(problems,
          ['frontmatter-invalid','name-missing','name-too-long','name-charset',
           'description-missing','description-too-long'])""")[0][0]
    res["any_hard_violation_strict_filename"] = q("""
        SELECT count(*) FROM m WHERE has_content AND path LIKE '%/SKILL.md' AND list_has_any(problems,
          ['frontmatter-invalid','name-missing','name-too-long','name-charset',
           'description-missing','description-too-long'])""")[0][0]
    res["strict_filename_distinct"] = q("SELECT count(*) FROM m WHERE has_content AND path LIKE '%/SKILL.md'")[0][0]

    # --- skills installed together: project skills Claude Code loads at start
    con.execute("""
        CREATE TEMP TABLE proj AS
        SELECT o.repo, o.file_sha, m.name, m.meta_tokens, m.desc_chars, m.body_tokens
        FROM occ o JOIN m USING (file_sha)
        WHERE regexp_matches(o.path, '^\\.claude/skills/[^/]+/SKILL\\.md$') AND m.fm_parsed
    """)
    con.execute("""
        CREATE TEMP TABLE per_repo AS
        SELECT repo, count(*) AS n_skills, sum(meta_tokens) AS meta_tokens,
               sum(body_tokens) AS body_tokens
        FROM proj GROUP BY repo
    """)
    res["proj_repos"] = q("SELECT count(*) FROM per_repo")[0][0]
    res["proj_skills"] = q("SELECT sum(n_skills) FROM per_repo")[0][0]
    r = q("""SELECT quantile_cont(n_skills, 0.5), quantile_cont(n_skills, 0.9), quantile_cont(n_skills, 0.99), max(n_skills),
                    quantile_cont(meta_tokens, 0.5), quantile_cont(meta_tokens, 0.9), quantile_cont(meta_tokens, 0.99), max(meta_tokens)
             FROM per_repo""")[0]
    res["proj_n_skills"] = dict(zip(("p50", "p90", "p99", "max"), r[:4]))
    res["proj_meta_tokens"] = dict(zip(("p50", "p90", "p99", "max"), [round(float(x)) for x in r[4:]]))
    for label, b in BUDGETS.items():
        res[f"proj_repos_over_{label}_budget"] = q(f"SELECT count(*) FROM per_repo WHERE meta_tokens > {b}")[0][0]
        res[f"proj_skills_in_repos_over_{label}_budget"] = q(f"SELECT sum(n_skills) FROM per_repo WHERE meta_tokens > {b}")[0][0]
    res["proj_repos_ge_20_skills"] = q("SELECT count(*) FROM per_repo WHERE n_skills >= 20")[0][0]
    res["proj_repos_ge_50_skills"] = q("SELECT count(*) FROM per_repo WHERE n_skills >= 50")[0][0]
    # Best case for a repository over budget: keep the shortest entries.
    con.execute("""
        CREATE TEMP TABLE kept AS
        SELECT repo, meta_tokens, sum(meta_tokens) OVER (PARTITION BY repo ORDER BY meta_tokens, file_sha
                                       ROWS UNBOUNDED PRECEDING) AS cum
        FROM proj
    """)
    for label, b in BUDGETS.items():
        res[f"proj_descriptions_dropped_best_case_{label}"] = q(f"""
            SELECT count(*) FROM kept WHERE cum > {b}""")[0][0]
    con.execute(f"""COPY (
        SELECT CASE WHEN n_skills = 1 THEN '1' WHEN n_skills <= 5 THEN '2-5' WHEN n_skills <= 10 THEN '6-10'
                    WHEN n_skills <= 20 THEN '11-20' WHEN n_skills <= 50 THEN '21-50' ELSE '>50' END AS skills,
               count(*) AS repos, round(median(meta_tokens)) AS median_meta_tokens,
               count(*) FILTER (WHERE meta_tokens > 2000) AS over_2000,
               count(*) FILTER (WHERE meta_tokens > 10000) AS over_10000
        FROM per_repo GROUP BY 1 ORDER BY min(n_skills)
    ) TO '{data.TABLES / 'rq1_per_repo.csv'}' (HEADER)""")

    # Trend: description length by month of first commit (representatives with history).
    con.execute(f"""COPY (
        SELECT substr(first_commit_at, 1, 7) AS month, count(*) AS skills,
               round(median(desc_chars)) AS median_desc_chars, round(median(body_tokens)) AS median_body_tokens,
               round(100.0 * avg((body_tokens > 5000)::int), 1) AS pct_body_over_5000
        FROM p WHERE first_commit_at >= '2025-10' GROUP BY 1 HAVING count(*) >= 200 ORDER BY 1
    ) TO '{data.TABLES / 'rq1_by_month.csv'}' (HEADER)""")

    # --- figures ---
    meta_vals = [r[0] for r in q("SELECT meta_tokens FROM p USING SAMPLE 200000 ROWS (reservoir, 7)")]
    body_vals = [r[0] for r in q("SELECT body_tokens FROM p USING SAMPLE 200000 ROWS (reservoir, 7)")]
    plots.rq1_cdf(meta_vals, body_vals, data.FIGURES / "rq1_sizes")
    pr = q("SELECT n_skills, meta_tokens FROM per_repo")
    plots.rq1_repos(pr, BUDGETS, data.FIGURES / "rq1_repos")

    (data.RESULTS / "rq1.json").write_text(json.dumps(res, indent=2, default=float) + "\n")
    print(json.dumps(res, indent=2, default=float))


if __name__ == "__main__":
    main()
