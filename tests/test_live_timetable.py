import unittest

from citywide_transit import SubwayNetwork
from live_planning import apply_updates, revise_run
from realtime import StopChange, TripChange
from routing import Connection, Timetable


class LiveTimetableTest(unittest.TestCase):
    legs = (Connection("run", "A", "B", 100, 105), Connection("run", "B", "C", 106, 111),
            Connection("run", "C", "D", 112, 117, can_alight=False))

    def test_propagate_delay_over_skipped_stop_until_no_data(self):
        revised = revise_run(self.legs, TripChange(delay=1, stops={
            "B": StopChange(skipped=True), "D": StopChange(no_data=True),
        }))
        self.assertEqual([(r.departs, r.arrives) for r in revised], [(101, 106), (107, 112), (113, 117)])
        self.assertFalse(revised[0].can_alight)
        self.assertFalse(revised[1].can_board)
        self.assertFalse(revised[2].can_alight)
        train = Timetable(revised)
        journey = train.arrive_by(meet_by=113, access_walks={"A": 0}, exit_walks={"C": 0})
        self.assertEqual(journey.legs, tuple(revised[:2]))

    def test_arrival_adjusts_next_departure_and_later_predictions_override(self):
        revised = revise_run(self.legs, TripChange(stops={
            "B": StopChange(arrival=107), "C": StopChange(departure_delay=1),
        }))
        self.assertEqual([(r.departs, r.arrives) for r in revised], [(100, 107), (108, 113), (113, 118)])

    def test_inconsistent_timing_keeps_confirmed_skips_and_cancelled_alternative(self):
        scheduled = SubwayNetwork(stations={}, platforms={}, stop_names={}, station_routes={}, route_names={},
                                  trip_routes={}, trip_headsigns={}, transfer_walks={},
                                  timetable=Timetable([*self.legs, Connection("backup", "A", "B", 98, 103)]))
        changes = {
            "run": TripChange(stops={"B": StopChange(skipped=True), "C": StopChange(arrival=103)}),
            "backup": TripChange(cancelled=True),
        }
        view = apply_updates(scheduled, changes)
        self.assertEqual(view.ignored_timing, {"run"})
        opts = {"meet_by": 106, "access_walks": {"A": 0}, "exit_walks": {"B": 0}}
        self.assertIsNone(view.network.timetable.arrive_by(**opts))
        self.assertEqual(scheduled.timetable.arrive_by(**opts).leave_at, 100)
        through = view.network.timetable.arrive_by(meet_by=111, access_walks={"A": 0}, exit_walks={"C": 0})
        self.assertEqual((through.leave_at, through.arrive_at), (100, 111))

    def test_live_floor_applies_to_access_and_direct_walks(self):
        timetable = Timetable(self.legs).with_updates({}, not_before=100)
        self.assertIsNone(timetable.arrive_by(meet_by=105, access_walks={"A": 1}, exit_walks={"B": 0},
                                              direct_walk_minutes=6))
        self.assertEqual(timetable.arrive_by(meet_by=105, access_walks={"A": 0}, exit_walks={"B": 0}).leave_at, 100)

    def test_final_arrival_report_removes_a_train_that_finished_early(self):
        network = SubwayNetwork({}, {}, {}, {}, {"6": "6"}, {"run": "6"}, {}, {}, Timetable(self.legs[:2]))
        trip = {"meet_by": 112, "access_walks": {"B": 0}, "exit_walks": {"C": 0}}
        scheduled = network.timetable.arrive_by(**trip)
        self.assertEqual(scheduled.leave_at, 106)
        for calls in ({"C": StopChange(arrival=103)}, {"C": StopChange(arrival_delay=-8)},
                      {"B": StopChange(arrival=100, departure=101), "C": StopChange(arrival=103)}):
            with self.subTest(calls=calls):
                view = apply_updates(network, {"run": TripChange(stops=calls)}, not_before=104)
                self.assertIsNone(view.network.timetable.arrive_by(**trip))
                self.assertIn("reached its final stop", view.describe(scheduled)[0])

        # A report that places a previous departure after the terminal arrival
        # cannot establish that the train completed its run.
        conflicting = TripChange(stops={"B": StopChange(departure=107), "C": StopChange(arrival=103)})
        view = apply_updates(network, {"run": conflicting}, not_before=104)
        self.assertEqual(view.network.timetable.arrive_by(**trip), scheduled)

    def test_a_report_at_a_loop_origin_does_not_imply_the_train_finished(self):
        timetable = Timetable([self.legs[0], Connection("run", "B", "A", 106, 111)])
        network = SubwayNetwork({}, {}, {}, {}, {}, {}, {}, {}, timetable)
        change = TripChange(stops={"A": StopChange(arrival=100)})
        view = apply_updates(network, {"run": change}, not_before=104)
        ride = view.network.timetable.arrive_by(meet_by=112, access_walks={"B": 0}, exit_walks={"A": 0})
        self.assertEqual(ride.arrive_at, 111)
