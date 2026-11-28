import unittest

from skillscan import minhash as mh

BASE = " ".join(f"word{i} alpha beta gamma" for i in range(60))


class MinHashTest(unittest.TestCase):
    def test_deterministic(self):
        a, b = mh.signature(BASE), mh.signature(BASE)
        self.assertTrue((a == b).all())
        self.assertEqual(mh.band_keys(a), mh.band_keys(b))

    def test_short_text(self):
        self.assertIsNone(mh.signature("too short to compare"))

    def test_identical_similarity(self):
        self.assertEqual(mh.similarity(mh.signature(BASE), mh.signature(BASE)), 1.0)

    def test_near_duplicate_scores_high(self):
        edited = BASE.replace("word10 ", "changed10 ")
        s = mh.similarity(mh.signature(BASE), mh.signature(edited))
        self.assertGreater(s, 0.8)
        self.assertGreater(mh.jaccard(BASE, edited), 0.9)

    def test_unrelated_scores_low(self):
        other = " ".join(f"token{i} delta epsilon zeta eta" for i in range(60))
        self.assertLess(mh.similarity(mh.signature(BASE), mh.signature(other)), 0.1)

    def test_estimate_tracks_jaccard(self):
        half = " ".join(f"word{i} alpha beta gamma" for i in range(30)) + " " + \
               " ".join(f"other{i} q r s" for i in range(30))
        est = mh.similarity(mh.signature(BASE), mh.signature(half))
        self.assertAlmostEqual(est, mh.jaccard(BASE, half), delta=0.15)

    def test_band_keys_count(self):
        self.assertEqual(len(mh.band_keys(mh.signature(BASE))), mh.BANDS)


if __name__ == "__main__":
    unittest.main()
