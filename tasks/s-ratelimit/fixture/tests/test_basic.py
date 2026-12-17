import unittest

from ratelimit import Limiter


class Basic(unittest.TestCase):
    def test_burst_then_block(self):
        lim = Limiter(rate=1, capacity=3)
        self.assertEqual([lim.allow("a", 0) for _ in range(4)], [True, True, True, False])

    def test_refill(self):
        lim = Limiter(rate=2, capacity=2)
        lim.allow("a", 0); lim.allow("a", 0)
        self.assertFalse(lim.allow("a", 0.1))
        self.assertTrue(lim.allow("a", 0.6))


if __name__ == "__main__":
    unittest.main()
