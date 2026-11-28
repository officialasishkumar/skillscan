"""Summarise the hand-labelled validation samples into precision figures.

Reads results/validation/*.tsv (column `label`, filled in by hand) and writes
results/precision.json. Precision intervals are 95% Wilson score intervals.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skillscan import data  # noqa: E402


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


def summarise(path: Path, positive: set[str], where=None) -> dict:
    rows = list(csv.DictReader(path.open(), delimiter="\t"))
    if where is not None:
        rows = [r for r in rows if where(r)]
    labels = Counter(r["label"].strip() for r in rows if r.get("label", "").strip())
    n = sum(labels.values())
    k = sum(v for l, v in labels.items() if l in positive)
    return {"n": n, "true_positive": k, "precision": round(k / n, 3) if n else None,
            "ci95": wilson(k, n), "labels": dict(labels.most_common())}


def main() -> None:
    v = data.VALIDATION
    out = {}
    specs = {
        "rq2_dev": (v / "rq2_sample_dev_labelled.tsv", {"TP-absent", "TP-elsewhere", "TP-moved"}),
        "rq2_test": (v / "rq2_sample_test_labelled.tsv", {"TP-absent", "TP-elsewhere", "TP-moved"}),
        "rq3_pairs": (v / "rq3_pairs_labelled.tsv", {"same-skill"}),
        "rq1_yaml": (v / "rq1_yaml_sample.tsv", {"colon-in-unquoted-value", "broken-quoting-or-block-indicator",
                                                  "list-or-flow-syntax", "markdown-inside-frontmatter"}),
    }
    for name, (path, pos) in specs.items():
        if path.exists():
            out[name] = summarise(path, pos)
    tp2 = {"TP-absent", "TP-elsewhere", "TP-moved"}
    test = v / "rq2_sample_test_labelled.tsv"
    links = v / "rq2_sample_links_labelled.tsv"
    if test.exists():
        out["rq2_test_link"] = summarise(test, tp2, lambda r: r["kind"] == "link")
        out["rq2_test_path"] = summarise(test, tp2, lambda r: r["kind"] != "link")
    pairs = v / "rq3_pairs_labelled.tsv"
    if pairs.exists():
        out["rq3_pairs_cross_owner"] = summarise(pairs, {"same-skill"}, lambda r: r["same_owner"] == "False")
        out["rq3_pairs_same_owner"] = summarise(pairs, {"same-skill"}, lambda r: r["same_owner"] == "True")
    if links.exists():
        out["rq2_links_extra"] = summarise(links, tp2)
    if test.exists() and links.exists():
        a, b = out["rq2_test_link"], out["rq2_links_extra"]
        k, n = a["true_positive"] + b["true_positive"], a["n"] + b["n"]
        out["rq2_link_pooled"] = {"n": n, "true_positive": k, "precision": round(k / n, 3), "ci95": wilson(k, n)}
    rq2 = data.RESULTS / "rq2.json"
    if rq2.exists() and "rq2_link_pooled" in out:
        r = json.loads(rq2.read_text())
        pl, pp = out["rq2_link_pooled"], out["rq2_test_path"]
        est = r["skills_with_missing_link"] * pl["precision"] + r["skills_with_missing_path_only"] * pp["precision"]
        lo = r["skills_with_missing_link"] * pl["ci95"][0] + r["skills_with_missing_path_only"] * pp["ci95"][0]
        hi = r["skills_with_missing_link"] * pl["ci95"][1] + r["skills_with_missing_path_only"] * pp["ci95"][1]
        out["rq2_estimate_skills_truly_missing"] = {
            "point": round(est), "low": round(lo), "high": round(hi),
            "share_of_skills_with_refs": round(est / r["skills_with_refs"], 3),
            "note": "skills with a missing link target x pooled link precision + skills with only missing path mentions x path precision"}
    (data.RESULTS / "precision.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
