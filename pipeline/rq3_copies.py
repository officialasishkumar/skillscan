"""RQ3: copy-and-paste propagation of skills, and what copying does to bundled files.

Needs data/derived/minhash.parquet (pipeline/extract_minhash.py) and, for the
link to RQ2, data/derived/refs_resolved.parquet (pipeline/rq2_refs.py).
Writes data/derived/families.parquet, results/rq3.json, results/tables/rq3_*.csv,
results/figures/rq3_*, results/validation/rq3_pairs_sample.tsv.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data, plots  # noqa: E402

THRESHOLD = 0.8  # estimated Jaccard similarity of word 5-gram shingles
MAX_BUCKET = 5000  # star-link at most this many members of one LSH bucket


class UnionFind:
    def __init__(self, n: int):
        self.p = np.arange(n, dtype=np.int64)

    def find(self, x: int) -> int:
        p = self.p
        root = x
        while p[root] != root:
            root = p[root]
        while p[x] != root:
            p[x], x = root, p[x]
        return int(root)

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.p[rb] = ra
            else:
                self.p[ra] = rb


def main() -> None:
    con = data.connect()
    mhp = data.DERIVED / "minhash.parquet"
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    res: dict = {}

    # --- exact families --------------------------------------------------------
    con.execute("""
        CREATE TEMP TABLE occ AS
        SELECT repo_full_name AS repo, split_part(repo_full_name, '/', 1) AS owner, path, file_sha
        FROM artifacts
    """)
    con.execute("""
        CREATE TEMP TABLE exact AS
        SELECT file_sha, count(*) AS copies, count(DISTINCT repo) AS repos, count(DISTINCT owner) AS owners
        FROM occ GROUP BY 1
    """)
    res["occurrences"] = q("SELECT count(*) FROM occ")[0][0]
    res["distinct"] = q("SELECT count(*) FROM exact")[0][0]
    res["occurrences_in_multi_copy_groups"] = q("SELECT sum(copies) FROM exact WHERE copies > 1")[0][0]
    res["redundant_occurrences"] = res["occurrences"] - res["distinct"]
    res["exact_groups_multi_repo"] = q("SELECT count(*) FROM exact WHERE repos > 1")[0][0]
    res["exact_groups_multi_owner"] = q("SELECT count(*) FROM exact WHERE owners > 1")[0][0]
    res["occurrences_in_multi_owner_groups"] = q("SELECT sum(copies) FROM exact WHERE owners > 1")[0][0]
    res["exact_top1pct_share_of_occurrences"] = q("""
        WITH r AS (SELECT copies, row_number() OVER (ORDER BY copies DESC) AS k FROM exact)
        SELECT sum(copies) FILTER (WHERE k <= (SELECT count(*) FROM exact) / 100) / sum(copies) FROM r""")[0][0]
    res["exact_max_repos"] = q("SELECT max(repos) FROM exact")[0][0]

    # --- near-duplicate families -------------------------------------------------
    con.execute(f"""
        CREATE TEMP TABLE ids AS
        SELECT row_number() OVER (ORDER BY file_sha) - 1 AS id, file_sha, norm_hash, tokens, sig, bands
        FROM read_parquet('{mhp}')
    """)
    n = q("SELECT count(*) FROM ids")[0][0]
    res["comparable"] = q("SELECT count(*) FROM ids WHERE sig IS NOT NULL")[0][0]
    con.execute("""
        CREATE TEMP TABLE buckets AS
        WITH b AS (SELECT id, unnest(bands) AS key, generate_subscripts(bands, 1) AS band FROM ids WHERE sig IS NOT NULL)
        SELECT band, key, min(id) AS head, list(id ORDER BY id) AS members, count(*) AS size
        FROM b GROUP BY band, key HAVING count(*) > 1
    """)
    res["lsh_buckets"] = q("SELECT count(*) FROM buckets")[0][0]
    res["lsh_buckets_capped"] = q(f"SELECT count(*) FROM buckets WHERE size > {MAX_BUCKET}")[0][0]
    con.execute(f"""
        CREATE TEMP TABLE cand AS
        SELECT DISTINCT head AS a, m AS b FROM (
          SELECT head, unnest(members[2:{MAX_BUCKET}]) AS m FROM buckets)
    """)
    # Also link contents that are identical after case and white-space normalisation.
    con.execute("""
        CREATE TEMP TABLE norm_edges AS
        SELECT min(id) OVER (PARTITION BY norm_hash) AS a, id AS b FROM ids
    """)
    res["candidate_pairs"] = q("SELECT count(*) FROM cand")[0][0]

    uf = UnionFind(n)
    for a, b in q("SELECT a, b FROM norm_edges WHERE a <> b"):
        uf.union(a, b)
    res["normalised_identical_merges"] = int((uf.p != np.arange(n)).sum())

    kept = 0
    edge_sims = []
    reader = con.execute("""
        SELECT c.a, c.b, x.sig AS sa, y.sig AS sb
        FROM cand c JOIN ids x ON x.id = c.a JOIN ids y ON y.id = c.b
    """).to_arrow_reader(200_000)
    for batch in reader:
        a = batch.column("a").to_numpy()
        b = batch.column("b").to_numpy()
        sa = np.frombuffer(b"".join(batch.column("sa").to_pylist()), dtype=np.uint64).reshape(-1, 64)
        sb = np.frombuffer(b"".join(batch.column("sb").to_pylist()), dtype=np.uint64).reshape(-1, 64)
        sim = (sa == sb).mean(axis=1)
        ok = sim >= THRESHOLD
        for x, y in zip(a[ok], b[ok]):
            uf.union(int(x), int(y))
        kept += int(ok.sum())
        edge_sims.append(np.stack([a[ok], b[ok], sim[ok]], axis=1))
    res["verified_pairs"] = kept
    roots = np.array([uf.find(i) for i in range(n)], dtype=np.int64)
    fam = pa.table({"id": np.arange(n, dtype=np.int64), "family": roots})
    pq.write_table(fam, data.DERIVED / "family_ids.parquet")
    edges = np.concatenate(edge_sims) if edge_sims else np.zeros((0, 3))
    pq.write_table(pa.table({"a": edges[:, 0].astype(np.int64), "b": edges[:, 1].astype(np.int64),
                             "sim": edges[:, 2]}), data.DERIVED / "near_edges.parquet")

    con.execute(f"""
        CREATE TEMP TABLE fam AS
        SELECT i.file_sha, f.family FROM ids i JOIN read_parquet('{data.DERIVED / 'family_ids.parquet'}') f USING (id)
    """)
    con.execute(f"COPY fam TO '{data.DERIVED / 'families.parquet'}' (FORMAT parquet)")
    con.execute("""
        CREATE TEMP TABLE near AS
        SELECT f.family, count(DISTINCT f.file_sha) AS variants, count(*) AS copies,
               count(DISTINCT o.repo) AS repos, count(DISTINCT o.owner) AS owners
        FROM fam f JOIN occ o USING (file_sha) GROUP BY 1
    """)
    res["near_families"] = q("SELECT count(*) FROM near")[0][0]
    res["near_families_multi_variant"] = q("SELECT count(*) FROM near WHERE variants > 1")[0][0]
    res["distinct_in_multi_variant_families"] = q("SELECT sum(variants) FROM near WHERE variants > 1")[0][0]
    res["near_families_multi_owner"] = q("SELECT count(*) FROM near WHERE owners > 1")[0][0]
    res["occurrences_in_multi_owner_near_families"] = q("SELECT sum(copies) FROM near WHERE owners > 1")[0][0]
    res["near_multi_owner_and_variant"] = q("SELECT count(*) FROM near WHERE owners > 1 AND variants > 1")[0][0]
    res["near_max_variants"] = q("SELECT max(variants) FROM near")[0][0]
    res["near_max_repos"] = q("SELECT max(repos) FROM near")[0][0]
    res["occurrences_in_families_ge_10_repos"] = q("SELECT sum(copies) FROM near WHERE repos >= 10")[0][0]
    res["families_ge_10_repos"] = q("SELECT count(*) FROM near WHERE repos >= 10")[0][0]
    res["families_ge_100_repos"] = q("SELECT count(*) FROM near WHERE repos >= 100")[0][0]

    con.execute(f"""COPY (
        WITH top AS (SELECT * FROM near ORDER BY repos DESC LIMIT 15),
        nm AS (SELECT f.family, mode(a.name) AS name FROM fam f
               JOIN artifacts a ON a.file_sha = f.file_sha AND a.dedup_primary = 1
               WHERE f.family IN (SELECT family FROM top) GROUP BY 1)
        SELECT nm.name, top.variants, top.copies, top.repos, top.owners
        FROM top JOIN nm USING (family) ORDER BY repos DESC
    ) TO '{data.TABLES / 'rq3_top_families.csv'}' (HEADER)""")
    con.execute(f"""COPY (
        SELECT 'exact' AS kind, count(*) AS families, sum(copies) AS copies,
               count(*) FILTER (WHERE repos > 1) AS multi_repo, count(*) FILTER (WHERE owners > 1) AS multi_owner,
               count(*) FILTER (WHERE repos >= 10) AS ge10_repos, max(repos) AS max_repos FROM exact
        UNION ALL
        SELECT 'near', count(*), sum(copies), count(*) FILTER (WHERE repos > 1), count(*) FILTER (WHERE owners > 1),
               count(*) FILTER (WHERE repos >= 10), max(repos) FROM near
    ) TO '{data.TABLES / 'rq3_family_summary.csv'}' (HEADER)""")

    plots.rq3_family_sizes([r[0] for r in q("SELECT repos FROM exact")],
                           [r[0] for r in q("SELECT repos FROM near")], data.FIGURES / "rq3_families")

    # --- link to RQ2: are missing files left behind by copying? -------------------
    rr = data.DERIVED / "refs_resolved.parquet"
    if rr.exists():
        con.execute(f"CREATE TEMP TABLE rr AS SELECT * FROM read_parquet('{rr}') WHERE counted")
        con.execute("""
            CREATE TEMP TABLE miss AS
            SELECT DISTINCT r.file_sha, r.target, f.family FROM rr r JOIN fam f USING (file_sha)
            WHERE r.status = 'missing'
        """)
        # Same reference, resolved, in another variant of the same family.
        # Hand validation showed that near-duplicate pairs within one owner are often
        # different skills generated from one skeleton, while pairs across owners are
        # copies of one skill; so a variant counts only if another owner holds it.
        con.execute("""
            CREATE TEMP TABLE rep_owner AS
            SELECT file_sha, split_part(repo_full_name, '/', 1) AS owner FROM artifacts WHERE dedup_primary = 1
        """)
        con.execute("""
            CREATE TEMP TABLE present_elsewhere AS
            SELECT DISTINCT m.file_sha, m.target
            FROM miss m JOIN fam f2 ON f2.family = m.family AND f2.file_sha <> m.file_sha
            JOIN rep_owner o1 ON o1.file_sha = m.file_sha
            JOIN rep_owner o2 ON o2.file_sha = f2.file_sha AND o2.owner <> o1.owner
            JOIN rr r2 ON r2.file_sha = f2.file_sha AND r2.target = m.target AND r2.status <> 'missing'
        """)
        res["missing_refs_distinct"] = q("SELECT count(*) FROM miss")[0][0]
        res["missing_refs_in_multi_variant_family"] = q("""
            SELECT count(*) FROM miss m JOIN near n USING (family) WHERE n.variants > 1""")[0][0]
        res["skills_missing_in_multi_owner_family"] = q("""
            SELECT count(DISTINCT m.file_sha) FROM miss m JOIN near n USING (family) WHERE n.owners > 1""")[0][0]
        res["skills_missing_link_present_in_other_variant"] = q("""
            SELECT count(DISTINCT p.file_sha) FROM present_elsewhere p
            JOIN rr r ON r.file_sha = p.file_sha AND r.target = p.target WHERE r.kind = 'link'""")[0][0]
        res["skills_missing_link"] = q("SELECT count(DISTINCT file_sha) FROM rr WHERE status = 'missing' AND kind = 'link'")[0][0]
        res["missing_refs_present_in_other_variant"] = q("SELECT count(*) FROM present_elsewhere")[0][0]
        res["skills_missing_present_in_other_variant"] = q("SELECT count(DISTINCT file_sha) FROM present_elsewhere")[0][0]
        res["skills_with_missing"] = q("SELECT count(DISTINCT file_sha) FROM miss")[0][0]
        # Family view: families with at least one complete and one incomplete variant.
        con.execute("""
            CREATE TEMP TABLE fam_ref AS
            SELECT f.family, r.target,
                   count(DISTINCT r.file_sha) FILTER (WHERE r.status = 'missing') AS broken_variants,
                   count(DISTINCT r.file_sha) FILTER (WHERE r.status <> 'missing') AS ok_variants
            FROM rr r JOIN fam f USING (file_sha) GROUP BY ALL
        """)
        res["family_refs_mixed"] = q("SELECT count(*) FROM fam_ref WHERE broken_variants > 0 AND ok_variants > 0")[0][0]
        res["family_refs_all_broken_multi"] = q("SELECT count(*) FROM fam_ref WHERE broken_variants > 1 AND ok_variants = 0")[0][0]
        # Copy rates: are skills with missing references more copied?
        con.execute(f"""COPY (
            WITH s AS (SELECT file_sha, bool_or(status = 'missing') AS broken FROM rr GROUP BY 1)
            SELECT broken, count(*) AS skills, avg(e.copies) AS mean_copies, avg(e.repos) AS mean_repos,
                   avg((e.owners > 1)::int) AS share_multi_owner
            FROM s JOIN exact e USING (file_sha) GROUP BY 1 ORDER BY 1
        ) TO '{data.TABLES / 'rq3_broken_vs_copies.csv'}' (HEADER)""")

    # --- validation sample of verified near-duplicate pairs (distinct contents) ----
    con.execute(f"""COPY (
        WITH e AS (SELECT * FROM read_parquet('{data.DERIVED / 'near_edges.parquet'}') WHERE sim < 1.0),
        s AS (SELECT * FROM e ORDER BY md5(a::varchar || '-' || b::varchar || 'pairs-2026') LIMIT 60)
        SELECT s.sim, x.file_sha AS sha_a, y.file_sha AS sha_b FROM s
        JOIN ids x ON x.id = s.a JOIN ids y ON y.id = s.b
    ) TO '{data.VALIDATION / 'rq3_pairs_sample.tsv'}' (HEADER, DELIMITER '\t')""")

    (data.RESULTS / "rq3.json").write_text(json.dumps(res, indent=2, default=float) + "\n")
    print(json.dumps(res, indent=2, default=float))


if __name__ == "__main__":
    main()
