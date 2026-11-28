import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "rq3", Path(__file__).resolve().parent.parent / "pipeline" / "rq3_copies.py")
rq3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rq3)


class UnionFindTest(unittest.TestCase):
    def test_components(self):
        uf = rq3.UnionFind(6)
        uf.union(0, 1)
        uf.union(3, 4)
        uf.union(4, 1)
        roots = {uf.find(i) for i in (0, 1, 3, 4)}
        self.assertEqual(roots, {0})
        self.assertEqual(uf.find(2), 2)
        self.assertEqual(uf.find(5), 5)


if __name__ == "__main__":
    unittest.main()
