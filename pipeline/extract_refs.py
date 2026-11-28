"""Stage 1 for RQ2: extract bundled-file references from every distinct SKILL.md.

Output: data/derived/refs.parquet, one row per (distinct content, reference).
Only representatives whose folder listing was fetched are scanned, since a
reference cannot be checked without the listing.
"""

from __future__ import annotations

import sys
import time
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
])


def main() -> None:
    out = data.DERIVED / "refs.parquet"
    writer = pq.ParquetWriter(out, SCHEMA, compression="zstd")
    t0, n, nrefs = time.time(), 0, 0
    for b in data.iter_representatives(COLUMNS, batch_size=5000):
        rec = {k: [] for k in SCHEMA.names}
        for i in range(len(b["file_sha"])):
            n += 1
            content = b["content"][i]
            if not content or b["composition_fetched"][i] != 1:
                continue
            sp = fm.split(content)
            lines = sp.body.split("\n")
            for r in refs.extract(sp.body):
                for k, v in (("file_sha", b["file_sha"][i]), ("repo", b["repo_full_name"][i]),
                             ("path", b["path"][i]), ("line", r.line + sp.body_start_line - 1),
                             ("kind", r.kind), ("raw", r.raw[:300]), ("target", r.target),
                             ("context", lines[r.line - 1][:400])):
                    rec[k].append(v)
        nrefs += len(rec["file_sha"])
        writer.write_table(pa.table(rec, schema=SCHEMA))
        if n % 200000 < 5000:
            print(f"{n:,} representatives, {nrefs:,} references, {time.time() - t0:.0f}s", flush=True)
    writer.close()
    print(f"done: {n:,} representatives, {nrefs:,} references in {time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    main()
