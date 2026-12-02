import java.util.Comparator;
import java.util.List;

// All times are minutes after 6:00 p.m. on one invented service day.
// Run from the project directory with: java tests/FirstRoutingTest.java
public class FirstRoutingTest {
    record Leg(String tripId, int departs, int arrives) {}
    record Arrival(String finalTripId, int atMeetingPoint) {}

    // One incoming leg to Junction, then a choice of legs to the same exit.
    // A trip ID identifies a particular train run.
    static Arrival viaJunction(int leaveOrigin, int walkToPlatform, Leg incoming,
                               List<Leg> onward, int changeTrains, int walkFromExit) {
        if (leaveOrigin + walkToPlatform > incoming.departs()) {
            throw new IllegalArgumentException("The rider missed the incoming train");
        }

        Leg best = onward.stream()
            .filter(next -> {
                boolean stayingAboard = incoming.tripId().equals(next.tripId());
                int readyToBoard = incoming.arrives() + (stayingAboard ? 0 : changeTrains);
                return readyToBoard <= next.departs();
            })
            .min(Comparator.comparingInt(Leg::arrives))
            .orElseThrow(() -> new IllegalArgumentException("No feasible onward train"));

        return new Arrival(best.tripId(), best.arrives() + walkFromExit);
    }

    static void checkJourney(String scenario, String tripAt609, Arrival expected) {
        Leg toJunction = new Leg("A1", 4, 8);
        List<Leg> fromJunction = List.of(
            new Leg(tripAt609, 9, 20),
            new Leg("B2", 10, 26)
        );
        Arrival actual = viaJunction(0, 4, toJunction, fromJunction, 2, 4);
        if (!expected.equals(actual)) {
            throw new AssertionError(scenario + " expected " + expected + ", got " + actual);
        }
        System.out.printf("PASS  %s -> %s, at the meeting point at 6:%02d p.m.%n",
                          scenario, actual.finalTripId(), actual.atMeetingPoint());
    }

    public static void main(String[] args) {
        checkJourney("Change trains at Junction", "B1", new Arrival("B2", 30));
        checkJourney("Stay on the arriving train", "A1", new Arrival("A1", 24));
    }
}
