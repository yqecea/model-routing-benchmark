import unittest

from semverlite import max_satisfying, satisfies


class T(unittest.TestCase):
    def test_caret(self):
        self.assertTrue(satisfies("1.5.0", "^1.2.0"))

    def test_max(self):
        self.assertEqual(max_satisfying(["1.1.0", "1.2.0"], "^1.0.0"), "1.2.0")


if __name__ == "__main__":
    unittest.main()
