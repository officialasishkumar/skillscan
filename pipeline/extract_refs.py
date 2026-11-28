"""Stage 1 for RQ2: extract bundled-file references from every distinct SKILL.md.

Output: data/derived/refs.parquet, one row per (distinct content, reference).
Only representatives whose folder listing was fetched are scanned, since a
reference cannot be checked without the listing.
"""

from __future__ import annotations

import sys
import time
from multiprocessing import Pool
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data, frontmatter as fm, refs  # noqa: E402

COLUMNS = ["repo_full_name", "path", "file_sha", "content", "composition_fetched"]
SCHEMA = pa.schema([
    ("file_sha", pa.string()), ("repo", pa.string()), ("path", pa.string()),
    ("line", pa.int64()), ("kind", pa.string()), ("raw", pa.string()),
    ("target", pa.string()), ("context", pa.string()),
    ("in_code", pa.bool_()), ("invoked", pa.bool_()), ("project_hint", pa.bool_()),
])


def work(item):
    sha, repo, path, content, fetched = item
    if not content or fetched != 1:
        return []
    sp = fm.split(content)
    lines = sp.body.split("\n")
    return [(sha, repo, path, r.line + sp.body_start_line - 1, r.kind, r.raw[:300], r.target,
             lines[r.line - 1][:400], r.in_code, r.invoked, r.project_hint)
            for r in refs.extract(sp.body)]


def main() -> None:
    out = data.DERIVED / "refs.parquet"
    writer = pq.ParquetWriter(out, SCHEMA, compression="zstd")
    t0, n, nrefs = time.time(), 0, 0
    pool = Pool(4)
    for b in data.iter_representatives(COLUMNS, batch_size=5000):
        items = zip(b["file_sha"], b["repo_full_name"], b["path"], b["content"], b["composition_fetched"])
        found = [row for rows in pool.imap(work, items, chunksize=50) for row in rows]
        n += len(b["file_sha"])
        cols = list(zip(*found)) if found else [[] for _ in SCHEMA.names]
        nrefs += len(found)
        writer.write_table(pa.table({k: list(v) for k, v in zip(SCHEMA.names, cols)}, schema=SCHEMA))
        if n % 200000 < 5000:
            print(f"{n:,} representatives, {nrefs:,} references, {time.time() - t0:.0f}s", flush=True)
    pool.close()
    writer.close()
    print(f"done: {n:,} representatives, {nrefs:,} references in {time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    main()
