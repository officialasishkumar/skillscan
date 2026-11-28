"""Stage 1 for RQ1: parse every distinct SKILL.md once and record its sizes.

Output: data/derived/reps_meta.parquet, one row per distinct content.
Token counts use the o200k_base tokenizer, an estimate of the model's own
count (the same choice as the whittle measurements).
"""

from __future__ import annotations

import sys
import time

import pyarrow as pa
import pyarrow.parquet as pq
import tiktoken

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
from skillscan import data, frontmatter as fm  # noqa: E402

COLUMNS = [
    "repo_full_name", "path", "location_class", "file_sha", "content",
    "frontmatter_valid", "name", "description", "body_chars",
    "composition_fetched", "composition_truncated", "sibling_count", "sibling_bytes",
    "has_scripts", "has_references", "history_fetched", "first_commit_at",
    "last_commit_at", "commit_count", "first_commit_author_type", "last_commit_author_type",
]

SCHEMA = pa.schema([
    ("file_sha", pa.string()), ("repo", pa.string()), ("path", pa.string()),
    ("location_class", pa.string()), ("has_content", pa.bool_()),
    ("has_fm", pa.bool_()), ("fm_parsed", pa.bool_()), ("fm_error", pa.string()),
    ("ds_frontmatter_valid", pa.int64()), ("ds_name", pa.string()),
    ("name", pa.string()), ("description", pa.string()),
    ("name_chars", pa.int64()), ("desc_chars", pa.int64()),
    ("meta_tokens", pa.int64()), ("body_tokens", pa.int64()), ("body_chars", pa.int64()),
    ("file_chars", pa.int64()), ("file_lines", pa.int64()), ("fm_keys", pa.list_(pa.string())),
    ("problems", pa.list_(pa.string())),
    ("composition_fetched", pa.int64()), ("composition_truncated", pa.int64()),
    ("sibling_count", pa.int64()), ("sibling_bytes", pa.int64()),
    ("has_scripts", pa.int64()), ("has_references", pa.int64()),
    ("history_fetched", pa.int64()), ("first_commit_at", pa.string()),
    ("last_commit_at", pa.string()), ("commit_count", pa.int64()),
    ("first_commit_author_type", pa.string()), ("last_commit_author_type", pa.string()),
])


def main() -> None:
    enc = tiktoken.get_encoding("o200k_base")
    out = data.DERIVED / "reps_meta.parquet"
    writer = pq.ParquetWriter(out, SCHEMA, compression="zstd")
    t0, n = time.time(), 0
    for b in data.iter_representatives(COLUMNS, batch_size=5000):
        rows = len(b["file_sha"])
        bodies, metas = [], []
        rec = {k: [] for k in SCHEMA.names}
        for i in range(rows):
            content = b["content"][i]
            has_content = content is not None
            content = content or ""
            sp = fm.split(content)
            md = fm.parse(sp.frontmatter) if sp.has_frontmatter else fm.Metadata(False, error="no-frontmatter")
            name, desc = md.name, md.description
            if sp.has_frontmatter and md.parsed:
                probs = fm.name_problems(name, fm.parent_dir(b["path"][i])) + fm.description_problems(desc)
            else:
                probs = ["frontmatter-invalid"]
            bodies.append(sp.body)
            metas.append(f"{name or ''}: {desc or ''}")
            for k, v in (
                ("file_sha", b["file_sha"][i]), ("repo", b["repo_full_name"][i]), ("path", b["path"][i]),
                ("location_class", b["location_class"][i]), ("has_content", has_content),
                ("has_fm", sp.has_frontmatter), ("fm_parsed", md.parsed), ("fm_error", md.error),
                ("ds_frontmatter_valid", b["frontmatter_valid"][i]), ("ds_name", b["name"][i]),
                ("name", name), ("description", desc),
                ("name_chars", len(name) if name else 0), ("desc_chars", len(desc) if desc else 0),
                ("body_chars", len(sp.body)), ("file_chars", len(content)),
                ("file_lines", content.count("\n") + (0 if content.endswith("\n") or not content else 1)),
                ("fm_keys", md.keys), ("problems", probs),
            ):
                rec[k].append(v)
            for k in ("composition_fetched", "composition_truncated", "sibling_count", "sibling_bytes",
                      "has_scripts", "has_references", "history_fetched", "first_commit_at",
                      "last_commit_at", "commit_count", "first_commit_author_type", "last_commit_author_type"):
                rec[k].append(b[k][i])
        rec["body_tokens"] = [len(t) for t in enc.encode_ordinary_batch(bodies, num_threads=4)]
        rec["meta_tokens"] = [len(t) for t in enc.encode_ordinary_batch(metas, num_threads=4)]
        writer.write_table(pa.table(rec, schema=SCHEMA))
        n += rows
        if n % 100000 < rows:
            print(f"{n:,} representatives, {time.time() - t0:.0f}s", flush=True)
    writer.close()
    print(f"done: {n:,} representatives in {time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    main()
