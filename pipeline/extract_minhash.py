"""Stage 1 for RQ3: MinHash signature and LSH band keys for every distinct SKILL.md.

Output: data/derived/minhash.parquet (file_sha, n_shingles, signature bytes,
band keys) and data/derived/normhash.parquet (file_sha, hash of the content
after lower-casing and collapsing white space).
"""

from __future__ import annotations

import hashlib
import re
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data, minhash as mh  # noqa: E402

SCHEMA = pa.schema([
    ("file_sha", pa.string()), ("norm_hash", pa.string()), ("tokens", pa.int64()),
    ("sig", pa.binary()), ("bands", pa.list_(pa.int64())),
])
_WS = re.compile(r"\s+")


def work(item):
    sha, content = item
    content = content or ""
    norm = hashlib.sha1(_WS.sub(" ", content.lower()).strip().encode("utf-8")).hexdigest()
    sig = mh.signature(content)
    ntok = len(mh.tokens(content))
    if sig is None:
        return sha, norm, ntok, None, None
    return sha, norm, ntok, sig.tobytes(), mh.band_keys(sig)


def main() -> None:
    out = data.DERIVED / "minhash.parquet"
    writer = pq.ParquetWriter(out, SCHEMA, compression="zstd")
    t0, n = time.time(), 0
    with Pool(4) as pool:
        for b in data.iter_representatives(["file_sha", "content"], batch_size=4000):
            res = pool.map(work, zip(b["file_sha"], b["content"]), chunksize=200)
            cols = list(zip(*res))
            writer.write_table(pa.table({k: list(v) for k, v in zip(SCHEMA.names, cols)}, schema=SCHEMA))
            n += len(res)
            if n % 200000 < 4000:
                print(f"{n:,} representatives, {time.time() - t0:.0f}s", flush=True)
    writer.close()
    print(f"done: {n:,} in {time.time() - t0:.0f}s -> {out}")


if __name__ == "__main__":
    main()
