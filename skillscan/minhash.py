"""MinHash signatures over word 5-gram shingles, with LSH banding.

Deterministic (no use of Python's salted ``hash``), vectorised with numpy.
"""

from __future__ import annotations

import re
import zlib

import numpy as np

NUM_PERM = 64
BANDS = 16
ROWS = NUM_PERM // BANDS
SHINGLE = 5
MIN_TOKENS = 20  # bodies shorter than this are not compared

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_MERSENNE = np.uint64((1 << 61) - 1)
_rng = np.random.default_rng(20261128)
_A = _rng.integers(1, (1 << 61) - 1, size=NUM_PERM, dtype=np.uint64)
_B = _rng.integers(0, (1 << 61) - 1, size=NUM_PERM, dtype=np.uint64)
_MULT = np.uint64(1099511628211)  # FNV prime, used to combine word hashes


def tokens(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def shingle_hashes(text: str) -> np.ndarray:
    toks = tokens(text)
    if len(toks) < MIN_TOKENS:
        return np.empty(0, dtype=np.uint64)
    w = np.fromiter((zlib.crc32(t.encode("utf-8")) for t in toks), dtype=np.uint64, count=len(toks))
    n = len(w) - SHINGLE + 1
    h = np.zeros(n, dtype=np.uint64)
    with np.errstate(over="ignore"):
        for k in range(SHINGLE):
            h = h * _MULT + w[k : k + n]
    return np.unique(h)


def signature(text: str) -> np.ndarray | None:
    """64 minimum hash values, or None if the text is too short."""
    h = shingle_hashes(text)
    if h.size == 0:
        return None
    h = (h % _MERSENNE)[None, :]
    with np.errstate(over="ignore"):
        # (a*h + b) mod p, computed in 64-bit with wrap-around then reduced;
        # an approximation of universal hashing that is good enough here.
        v = (_A[:, None] * h + _B[:, None]) % _MERSENNE
    return v.min(axis=1)


def band_keys(sig: np.ndarray) -> list[int]:
    """One signed 64-bit key per band (band index folded in)."""
    out = []
    for b in range(BANDS):
        chunk = sig[b * ROWS : (b + 1) * ROWS].tobytes()
        key = zlib.crc32(chunk, b) | (zlib.adler32(chunk, b + 1) << 32)
        out.append(int(np.int64(np.uint64(key))))
    return out


def similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Estimated Jaccard similarity of the two shingle sets."""
    return float(np.mean(a == b))


def jaccard(a: str, b: str) -> float:
    """Exact Jaccard similarity of the shingle sets (for validation)."""
    x, y = set(shingle_hashes(a).tolist()), set(shingle_hashes(b).tolist())
    if not x and not y:
        return 1.0
    return len(x & y) / len(x | y)
