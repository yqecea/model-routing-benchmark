import unittest

from geokit import bbox, haversine_km, parse_coord, round_coord


class Core(unittest.TestCase):
    def test_parse_plain(self):
        self.assertEqual(parse_coord(" -76.95 "), -76.95)

    def test_parse_suffix_north(self):
        self.assertEqual(parse_coord("43.25N"), 43.25)

    def test_round_default(self):
        self.assertEqual(round_coord(1.23456789), 1.234568)

    def test_haversine(self):
        self.assertAlmostEqual(haversine_km((0, 0), (0, 1)), 111.195, places=2)

    def test_bbox(self):
        self.assertEqual(bbox([(1, 2), (3, -4)]), (1, -4, 3, 2))


if __name__ == "__main__":
    unittest.main()
