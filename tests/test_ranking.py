import unittest

from ranking import rank_areas


class GroupRankingTest(unittest.TestCase):
    def test_one_friend_sees_three_nearest_reachable_choices(self):
        times = {"Cafe": (4,), "Market": (12,), "Plaza": (17,), "Park": (15,)}
        self.assertEqual(rank_areas(times), ["Cafe", "Market", "Park"])

    def setUp(self):
        # Invented commitment times in minutes, in order: Maya, Luis, Jo.
        self.commitments = {
            "Third area": (50, 50, 50),
            "Essex Market": (32, 31, 18),
            "Union Square": (30, 28, 34),
        }

    def test_union_square_first_with_essex_as_an_alternative(self):
        self.assertEqual(rank_areas(self.commitments), ["Union Square", "Essex Market"])

    def test_essex_first_when_it_has_the_smaller_gap(self):
        self.commitments["Essex Market"] = (32, 31, 30)
        self.assertEqual(rank_areas(self.commitments), ["Essex Market", "Union Square"])

    def test_five_minute_window_includes_37_and_excludes_38(self):
        commitments = {
            "Benchmark": (30, 31, 32),
            "At cutoff": (35, 36, 37),
            "Past cutoff": (36, 37, 38),
        }
        self.assertCountEqual(rank_areas(commitments), ["Benchmark", "At cutoff"])

    def test_show_one_area_when_every_gap_exceeds_the_target(self):
        # Same order as above: Maya, Luis, Jo.
        commitments = {
            "Essex Market": (14, 31, 36),
            "Union Square": (18, 28, 35),
        }
        self.assertEqual(rank_areas(commitments), ["Union Square"])

    def test_gap_equal_to_target_qualifies(self):
        commitments = {
            "Union Square": (20, 28, 35),
            "Essex Market": (19, 31, 34),
        }
        self.assertCountEqual(rank_areas(commitments), commitments.keys())

    def test_equal_gaps_favor_the_shorter_longest_commitment(self):
        commitments = {"Longer": (30, 32, 34), "Shorter": (27, 29, 31)}
        self.assertEqual(rank_areas(commitments), ["Shorter", "Longer"])

    def test_show_the_best_three_across_the_whole_catalog(self):
        commitments = {f"Area {i}": (18, 25, 36) for i in range(25)}
        commitments.update({
            "Essex Market": (32, 31, 18),
            "Jackson Heights": (25, 30, 35),
            "Union Square": (30, 28, 34),
            "Fort Greene": (29, 30, 32),
        })
        self.assertEqual(
            rank_areas(commitments),
            ["Fort Greene", "Union Square", "Jackson Heights"],
        )

    def test_ratings_and_review_counts_break_close_calls_after_route_fairness(self):
        times = {"average": (20, 22), "favorite": (20, 23), "few reviews": (20, 23),
                 "much less balanced": (17, 24), "too far": (29, 30)}
        ratings = {"average": (4.2, 400), "favorite": (4.8, 500), "few reviews": (4.8, 4),
                   "much less balanced": (5, 1200), "too far": (5, 1000)}
        self.assertEqual(rank_areas(times, ratings=ratings), ["favorite", "few reviews", "average"])
        self.assertEqual(rank_areas(times)[0], "average")
        self.assertEqual(rank_areas({"close": (21,), "rated": (22,), "far": (30,)},
                                    ratings={"rated": (4.5, 30), "far": (5, 100)})[0], "rated")
