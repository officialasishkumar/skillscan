"""Paths and out-of-core access to the GitSkills Parquet release."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Iterator

import duckdb
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parent.parent
RAW = Path(os.environ.get("GITSKILLS_DIR", ROOT / "data" / "raw" / "gitskills" / "data"))
DERIVED = ROOT / "data" / "derived"
RESULTS = ROOT / "results"
TABLES = RESULTS / "tables"
FIGURES = RESULTS / "figures"
VALIDATION = RESULTS / "validation"

ARTIFACTS = RAW / "artifacts"
SIBLINGS = RAW / "artifact_siblings"
REPOS = RAW / "repos"

for d in (DERIVED, TABLES, FIGURES, VALIDATION):
    d.mkdir(parents=True, exist_ok=True)


def glob(table: Path) -> str:
    return str(table / "*.parquet")


def connect(memory_limit: str = "4GB", threads: int = 4) -> duckdb.DuckDBPyConnection:
    """A DuckDB connection that spills to disk instead of exhausting RAM."""
    con = duckdb.connect()
    con.execute(f"SET memory_limit='{memory_limit}'")
    con.execute(f"SET threads={threads}")
    tmp = DERIVED / "duckdb_tmp"
    tmp.mkdir(exist_ok=True)
    con.execute(f"SET temp_directory='{tmp}'")
    con.execute("SET preserve_insertion_order=false")
    for name, path in (("artifacts", ARTIFACTS), ("siblings", SIBLINGS), ("repos", REPOS)):
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{glob(path)}')")
    return con


def iter_representatives(columns: list[str], batch_size: int = 2000) -> Iterator[dict]:
    """Stream representative rows (one per distinct content) batch by batch."""
    dataset = ds.dataset(str(ARTIFACTS), format="parquet")
    scanner = dataset.scanner(
        columns=columns,
        filter=(ds.field("dedup_primary") == 1),
        batch_size=batch_size,
    )
    for batch in scanner.to_batches():
        yield batch.to_pydict()
