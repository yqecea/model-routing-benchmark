import unittest

from ratelimit import Limiter


class Hidden(unittest.TestCase):
    def test_keys_independent(self):
        lim = Limiter(1, 1)
        self.assertTrue(lim.allow("a", 0)); self.assertTrue(lim.allow("b", 0)); self.assertFalse(lim.allow("a", 0))

    def test_cap(self):
        lim = Limiter(10, 2)
        lim.allow("a", 0)
        self.assertEqual([lim.allow("a", 100) for _ in range(3)], [True, True, False])

    def test_fractional_refill(self):
        lim = Limiter(0.5, 1)
        lim.allow("a", 0)
        self.assertFalse(lim.allow("a", 1.0))
        self.assertTrue(lim.allow("a", 2.0))

    def test_failed_allow_consumes_nothing(self):
        lim = Limiter(1, 3)
        lim.allow("a", 0, cost=2)
        self.assertFalse(lim.allow("a", 0, cost=2))
        self.assertTrue(lim.allow("a", 0, cost=1))

    def test_bad_cost(self):
        lim = Limiter(1, 3)
        for bad in (0, -1, 4):
            with self.assertRaises(ValueError):
                lim.allow("a", 0, cost=bad)

    def test_bad_ctor(self):
        for args in ((0, 1), (-1, 1), (1, 0)):
            with self.assertRaises(ValueError):
                Limiter(*args)

    def test_clock_backwards(self):
        lim = Limiter(1, 1)
        self.assertTrue(lim.allow("a", 10))
        self.assertFalse(lim.allow("a", 5))
        self.assertFalse(lim.allow("a", 10.5))
        self.assertTrue(lim.allow("a", 11))

    def test_retry_after(self):
        lim = Limiter(2, 2)
        self.assertEqual(lim.retry_after("a", 0), 0.0)
        lim.allow("a", 0); lim.allow("a", 0)
        self.assertAlmostEqual(lim.retry_after("a", 0), 0.5, places=6)
        self.assertAlmostEqual(lim.retry_after("a", 0, cost=2), 1.0, places=6)
        self.assertAlmostEqual(lim.retry_after("a", 0.25), 0.25, places=6)
        self.assertFalse(lim.allow("a", 0.25))  # retry_after consumed nothing, still empty-ish

    def test_retry_after_consumes_nothing(self):
        lim = Limiter(1, 1)
        lim.retry_after("a", 0)
        self.assertTrue(lim.allow("a", 0))

    def test_prune(self):
        lim = Limiter(1, 2)
        lim.allow("a", 0); lim.allow("b", 0, cost=2); lim.allow("c", 9)
        self.assertEqual(lim.prune(1.5), 1)   # only "a" is full again at 1.5
        self.assertEqual(lim.prune(100), 2)
        self.assertEqual(lim.prune(100), 0)
        self.assertTrue(lim.allow("b", 100, cost=2))

    def test_prune_keeps_partial(self):
        lim = Limiter(1, 5)
        lim.allow("a", 0, cost=5)
        self.assertEqual(lim.prune(2), 0)
        self.assertFalse(lim.allow("a", 2, cost=3))


if __name__ == "__main__":
    unittest.main()
