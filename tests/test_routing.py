import unittest

from routing import Arrival, Leg, route_via_junction


def mayas_journey(trip_id_at_609: str) -> Arrival:
    """All times are minutes after 6:00 p.m. on the same toy timetable."""
    return route_via_junction(
        leave_origin=0,
        walk_to_platform=4,
        incoming=Leg(trip_id="A1", departs=4, arrives=8),
        onward=[
            Leg(trip_id=trip_id_at_609, departs=9, arrives=20),
            Leg(trip_id="B2", departs=10, arrives=26),
        ],
        transfer_minutes=2,
        walk_to_meeting_point=4,
    )


class JunctionRoutingTest(unittest.TestCase):
    def test_new_train_requires_two_minutes_and_610_is_catchable(self):
        self.assertEqual(
            mayas_journey(trip_id_at_609="B1"),
            Arrival(final_trip_id="B2", at_meeting_point=30),
        )

    def test_same_train_can_continue_at_609(self):
        self.assertEqual(
            mayas_journey(trip_id_at_609="A1"),
            Arrival(final_trip_id="A1", at_meeting_point=24),
        )
