"""Run `python3 demo.py` for the three-friend meetup on an invented timetable."""

from planner import MeetingArea, Rider, plan_meetup
from routing import Connection, Timetable


def clock_time(service_minute: int) -> str:
    hour, minute = divmod(service_minute, 60)
    return f"{hour % 12 or 12}:{minute:02d} {'PM' if hour % 24 >= 12 else 'AM'}"


def main() -> None:
    six = 18 * 60
    meet_by = six + 30
    # Train IDs and stops are invented. All times refer to one NYC service day.
    timetable = Timetable([
        Connection("A1", "A", "Junction", six + 4, six + 8),
        Connection("B1", "Junction", "Union", six + 9, six + 20),
        Connection("B2", "Junction", "Union", six + 10, six + 26),
        Connection("A2", "A", "Essex", six + 2, six + 25),
        Connection("L1", "L", "Union", six + 5, six + 24),
        Connection("L2", "L", "Essex", six + 2, six + 26),
        Connection("J1", "J", "Union", six + 1, six + 25),
        Connection("J2", "J", "Essex", six - 3, six + 19),
    ])
    riders = [
        Rider("Maya", {"A": 4}),
        Rider("Luis", {"J": 1, "L": 3}),
        Rider("Jo", {"J": 5}, direct_walks={"Essex Market": 18}),
    ]
    areas = [
        MeetingArea("Essex Market", "Outside 88 Essex Street", {"Essex": 3}),
        MeetingArea("Union Square", "George Washington statue", {"Union": 4}),
    ]
    results = plan_meetup(timetable, riders, areas, meet_by=meet_by)

    print(f"Meet by {clock_time(meet_by)} NYC time | Scheduled estimate")
    print("Demo uses invented subway schedules and walking times.")
    if not results:
        print("No area has an on-time route for everyone.")
        return

    print("Keep areas within five minutes of the shortest worst trip. Rank them by the gap between friends.")
    first = results[0]
    baseline = {trip.name: trip.commitment_minutes for trip in first.trips}
    for index, result in enumerate(results):
        label = "First pick" if index == 0 else "Alternative"
        print(f"\n{label} | {result.area.name} | {result.area.meeting_point}")
        print("Friend  Leave    Arrive   Travel  Early  Commitment   Via")
        for trip in result.trips:
            journey = trip.journey
            via = " → ".join(leg.trip_id for leg in journey.legs) or "Walk"
            print(f"{trip.name:<7} {clock_time(journey.leave_at):<8} "
                  f"{clock_time(journey.arrive_at):<8} {trip.travel_minutes:>3} min "
                  f"{trip.early_minutes:>3} min {trip.commitment_minutes:>6} min   {via}")

        longest = max(result.trips, key=lambda trip: trip.commitment_minutes)
        print(f"{longest.name} has the longest commitment at {result.longest_commitment} min. "
              f"Longest–shortest gap is {result.gap_minutes} min.")
        if not result.meets_target:
            print("This option exceeds the 15-minute target gap.")
        if index:
            changes = ", ".join(
                f"{trip.name} {trip.commitment_minutes - baseline[trip.name]:+d} min"
                for trip in result.trips
            )
            print(f"Change from {first.area.name} | {changes}")


if __name__ == "__main__":
    main()
