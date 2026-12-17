import unittest

from semverlite import compare, max_satisfying, parse, satisfies


class ParseTest(unittest.TestCase):
    def test_full(self):
        self.assertEqual(parse("v1.2.3-rc.1+build.5"), (1, 2, 3, ("rc", 1)))

    def test_invalid(self):
        for bad in ["1.2", "1.2.3-", "1.2.3-a..b", "1.2.3-01", "x.y.z", ""]:
            with self.assertRaises(ValueError, msg=bad):
                parse(bad)


class CompareTest(unittest.TestCase):
    def test_order(self):
        chain = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.2", "1.0.0-alpha.10",
                 "1.0.0-beta", "1.0.0-rc.1", "1.0.0", "1.0.1", "1.10.0"]
        for lo, hi in zip(chain, chain[1:]):
            self.assertEqual(compare(lo, hi), -1, (lo, hi))
            self.assertEqual(compare(hi, lo), 1, (lo, hi))

    def test_build_ignored(self):
        self.assertEqual(compare("1.0.0+a", "1.0.0+b"), 0)


class RangeTest(unittest.TestCase):
    def test_caret_and_tilde(self):
        self.assertTrue(satisfies("1.9.9", "^1.2.3"))
        self.assertFalse(satisfies("2.0.0", "^1.2.3"))
        self.assertFalse(satisfies("0.3.0", "^0.2.3"))
        self.assertFalse(satisfies("0.0.4", "^0.0.3"))
        self.assertTrue(satisfies("1.2.9", "~1.2.3"))
        self.assertFalse(satisfies("1.3.0", "~1.2.3"))

    def test_union_and_star(self):
        self.assertTrue(satisfies("3.1.0", "^1.0.0 || >=3.0.0 <4.0.0"))
        self.assertTrue(satisfies("0.1.0", "*"))

    def test_prerelease_rule(self):
        self.assertFalse(satisfies("1.3.0-beta", "^1.2.0"))
        self.assertTrue(satisfies("1.2.0-rc.2", ">=1.2.0-rc.1"))

    def test_max_satisfying(self):
        self.assertEqual(max_satisfying(["1.2.0", "1.10.0", "1.9.0", "2.0.0"], "^1.0.0"), "1.10.0")
        self.assertIsNone(max_satisfying(["2.0.0"], "^1.0.0"))
        with self.assertRaises(ValueError):
            max_satisfying(["1.0.0", "nope"], "*")


if __name__ == "__main__":
    unittest.main()
