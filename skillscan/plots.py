"""Figures for the paper: one column wide (3.4 in), grey-scale friendly."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

plt.rcParams.update({
    "font.size": 7.5, "axes.titlesize": 7.5, "axes.labelsize": 7.5,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 6.5,
    "font.family": "serif", "pdf.fonttype": 42, "ps.fonttype": 42,
    "axes.spines.top": False, "axes.spines.right": False,
})
BLUE, ORANGE, GREY = "#1f5fa8", "#d9822b", "#777777"


def _save(fig, stem: Path) -> None:
    fig.tight_layout(pad=0.3)
    fig.savefig(stem.with_suffix(".pdf"))
    fig.savefig(stem.with_suffix(".png"), dpi=200)
    plt.close(fig)


def _ecdf(vals):
    v = np.sort(np.asarray(vals, dtype=float))
    return v, np.arange(1, len(v) + 1) / len(v)


def rq1_cdf(meta, body, stem: Path) -> None:
    fig, ax = plt.subplots(figsize=(3.4, 1.7))
    for vals, label, color in ((meta, "metadata (name + description)", BLUE), (body, "body", ORANGE)):
        x, y = _ecdf(np.maximum(vals, 1))
        ax.plot(x, y, color=color, lw=1.2, label=label)
    for x, txt in ((100, "~100"), (5000, "5,000")):
        ax.axvline(x, color=GREY, lw=0.6, ls="--")
        ax.text(x * 1.08, 0.04, txt, color=GREY, fontsize=6)
    ax.set_xscale("log")
    ax.set_xlabel("tokens (o200k), log scale")
    ax.set_ylabel("share of skills")
    ax.legend(frameon=False, loc="upper left")
    _save(fig, stem)


def rq1_repos(rows, budgets: dict, stem: Path) -> None:
    n = np.array([r[0] for r in rows], dtype=float)
    t = np.array([r[1] for r in rows], dtype=float)
    fig, ax = plt.subplots(figsize=(3.4, 1.8))
    ax.scatter(n, t, s=2, alpha=0.25, color=BLUE, linewidths=0)
    for label, b in budgets.items():
        ax.axhline(b, color=GREY, lw=0.6, ls="--")
        ax.text(1.05, b * 1.15, f"1% of a {label} window", color="#333333", fontsize=6, bbox=dict(fc="white", ec="none", alpha=0.85, pad=0.6))
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("project skills in .claude/skills/ (per repository)")
    ax.set_ylabel("metadata tokens")
    _save(fig, stem)


def rq3_family_sizes(sizes_exact, sizes_near, stem: Path) -> None:
    fig, ax = plt.subplots(figsize=(3.4, 1.7))
    for vals, label, color in ((sizes_exact, "exact copies (same bytes)", BLUE),
                               (sizes_near, "near-duplicate family", ORANGE)):
        v = np.asarray(vals, dtype=float)
        x = np.sort(np.unique(v))
        ccdf = np.array([(v >= k).mean() for k in x])
        ax.step(x, ccdf, where="post", color=color, lw=1.2, label=label)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("repositories holding the family")
    ax.set_ylabel("share of families with $\\geq x$")
    ax.legend(frameon=False)
    _save(fig, stem)
