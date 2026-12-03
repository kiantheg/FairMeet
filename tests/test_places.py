import unittest

from places import PLACES


class PlaceCatalogTest(unittest.TestCase):
    def test_catalog_contains_distinct_public_spots_in_every_borough(self):
        self.assertEqual({p.borough for p in PLACES}, {"Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"})
        self.assertEqual(len({p.area for p in PLACES}), len(PLACES))
        self.assertEqual(len({p.point for p in PLACES}), len(PLACES))
        for place in PLACES:
            with self.subTest(area=place.area):
                self.assertTrue(place.landmark and place.approach and place.nearby)
                self.assertTrue(place.source.startswith("https://"))
                lat, lon = place.point
                self.assertTrue(40.47 <= lat <= 40.93 and -74.27 <= lon <= -73.69)
