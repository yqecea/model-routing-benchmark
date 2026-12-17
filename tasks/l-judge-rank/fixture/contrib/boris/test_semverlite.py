import unittest

from semverlite import compare, max_satisfying, parse, satisfies


class SemverTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse("1.2.3"), (1, 2, 3, ()))
        self.assertEqual(parse("v1.2.3-rc.1+exp.sha.5114f85"), (1, 2, 3, ("rc", 1)))
        for bad in ("1.2", "01.2.3", "1.2.3-", "1.2.3-01"):
            with self.assertRaises(ValueError):
                parse(bad)

    def test_compare(self):
        self.assertEqual(compare("1.0.0", "2.0.0"), -1)
        self.assertEqual(compare("1.10.0", "1.9.0"), 1)
        self.assertEqual(compare("1.0.0-rc.1", "1.0.0"), -1)
        self.assertEqual(compare("1.0.0-alpha", "1.0.0-beta"), -1)
        self.assertEqual(compare("1.0.0+a", "1.0.0+b"), 0)

    def test_ranges(self):
        self.assertTrue(satisfies("1.4.0", "^1.2.3"))
        self.assertFalse(satisfies("2.0.0", "^1.2.3"))
        self.assertTrue(satisfies("1.2.5", "~1.2.3"))
        self.assertFalse(satisfies("1.3.0", "~1.2.3"))
        self.assertTrue(satisfies("1.5.0", ">=1.0.0 <2.0.0"))
        self.assertTrue(satisfies("3.0.0", "^1.0.0 || ^3.0.0"))

    def test_invalid_range(self):
        with self.assertRaises(ValueError):
            satisfies("1.0.0", ">=1.0.0 ||")

    def test_max_satisfying(self):
        self.assertEqual(max_satisfying(["1.2.0", "1.10.0", "1.9.0"], "^1.0.0"), "1.10.0")
        self.assertIsNone(max_satisfying(["2.0.0"], "^1.0.0"))


if __name__ == "__main__":
    unittest.main()
