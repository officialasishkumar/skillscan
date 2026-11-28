"""Read-only GitHub lookups that support the hand validation of RQ2 findings.

For each sampled missing reference, fetch the repository's current tree
(GET /repos/{repo}/git/trees/HEAD?recursive=1) and record whether the skill
folder still exists, whether the referenced file exists now at the
skill-relative path, at the repository root, or anywhere else by file name.
Results are cached in data/derived/gh_trees/ so reruns do not hit the API.

Usage: python pipeline/github_check.py results/validation/rq2_sample_dev.tsv
Needs the GitHub CLI (`gh`) with a logged-in account; only GET requests are made.
"""

from __future__ import annotations

import csv
import gzip
import json
import posixpath
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data  # noqa: E402

CACHE = data.DERIVED / "gh_trees"
CACHE.mkdir(parents=True, exist_ok=True)


def tree(repo: str) -> dict | None:
    f = CACHE / (repo.replace("/", "__") + ".json.gz")
    if f.exists():
        return json.loads(gzip.decompress(f.read_bytes()))
    p = subprocess.run(["gh", "api", "-X", "GET", f"repos/{repo}/git/trees/HEAD?recursive=1"],
                       capture_output=True, text=True)
    if p.returncode != 0:
        out = {"error": (p.stdout + p.stderr)[:200]}
    else:
        j = json.loads(p.stdout)
        out = {"truncated": j.get("truncated", False), "paths": [e["path"] for e in j.get("tree", [])]}
    f.write_bytes(gzip.compress(json.dumps(out).encode()))
    return out


def check(repo: str, skill_path: str, target: str) -> dict:
    t = tree(repo)
    if t is None or "error" in t:
        return {"gh": "repo-unavailable"}
    paths = set(t["paths"])
    skill_dir = posixpath.dirname(skill_path)
    rel = posixpath.normpath(posixpath.join(skill_dir, target.rstrip("/")))
    base = target.rstrip("/").rsplit("/", 1)[-1].lower()
    elsewhere = sorted(p for p in paths if p.rsplit("/", 1)[-1].lower() == base)
    return {
        "gh": "ok" + (" (tree truncated)" if t.get("truncated") else ""),
        "skill_still_there": skill_path in paths,
        "target_now_in_skill": rel in paths,
        "target_at_repo_root": target.rstrip("/") in paths,
        "same_name_elsewhere": len(elsewhere),
        "example_elsewhere": elsewhere[0] if elsewhere else "",
    }


def main(sample: str) -> None:
    src = Path(sample)
    rows = list(csv.DictReader(src.open(), delimiter="\t"))
    out = src.with_name(src.stem + "_github.tsv")
    fields = list(rows[0].keys()) + ["gh", "skill_still_there", "target_now_in_skill",
                                     "target_at_repo_root", "same_name_elsewhere", "example_elsewhere"]
    with out.open("w") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", lineterminator="\n")
        w.writeheader()
        for r in rows:
            r.update(check(r["repo"], r["path"], r["target"]))
            w.writerow(r)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
