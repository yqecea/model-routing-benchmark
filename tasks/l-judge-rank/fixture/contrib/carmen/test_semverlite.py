import unittest

import semverlite


class T(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(semverlite.parse("1.2.3-beta.2+b7"), (1, 2, 3, ("beta", 2)))
        self.assertRaises(ValueError, semverlite.parse, "1.02.3")
        self.assertRaises(ValueError, semverlite.parse, "1.2.3-")

    def test_compare(self):
        self.assertEqual(semverlite.compare("1.0.0-alpha.2", "1.0.0-alpha.10"), -1)
        self.assertEqual(semverlite.compare("1.0.0-alpha", "1.0.0-alpha.1"), -1)
        self.assertEqual(semverlite.compare("1.0.0-rc.1", "1.0.0"), -1)

    def test_caret(self):
        self.assertTrue(semverlite.satisfies("0.2.9", "^0.2.3"))
        self.assertFalse(semverlite.satisfies("0.3.0", "^0.2.3"))

    def test_prerelease(self):
        self.assertFalse(semverlite.satisfies("1.3.0-beta", "^1.2.0"))

    def test_max(self):
        self.assertEqual(semverlite.max_satisfying(["1.0.0", "1.5.0", "2.0.0"], "^1.0.0"), "1.5.0")


if __name__ == "__main__":
    unittest.main()
