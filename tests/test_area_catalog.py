import csv
import unittest

from area_catalog import meeting_areas
from scripts.build_meeting_areas import DATA


class AreaCatalogTest(unittest.TestCase):
    def test_citywide_meeting_points_have_distinct_areas_and_auditable_street_locations(self):
        areas = meeting_areas()
        self.assertGreater(len(areas), 200)
        self.assertEqual({area.borough for area in areas}, {"Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"})
        self.assertEqual(len(areas), len({(area.name, area.borough) for area in areas}))
        self.assertEqual(len(areas), len({area.id for area in areas}))
        self.assertEqual(len(areas), len({area.point for area in areas}))
        with DATA.open(encoding="utf-8", newline="") as source:
            self.assertTrue(all(row["dot_site_id"] for row in csv.DictReader(source)))
        for area in areas:
            self.assertTrue(40.47 <= area.point[0] <= 40.92 and -74.26 <= area.point[1] <= -73.70, area)
            self.assertTrue(area.meeting_point.startswith(("WalkNYC map", "Public bench near ")), area)

    def test_union_square_routes_to_the_published_sidewalk_pin(self):
        area = next(area for area in meeting_areas() if area.id == "area:manhattan-union-square")
        self.assertEqual(area.name, "Union Square")
        self.assertIn("E 14 Street", area.meeting_point)
        self.assertEqual(area.point, (40.7343458, -73.989494))


if __name__ == "__main__":
    unittest.main()
