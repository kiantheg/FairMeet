"""Public street-level reference points for the Manhattan 6 corridor."""

from midtown_walks import JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE
from mta_landmarks import (
    ASTOR_UPTOWN, LUIS_START, MAYA_START, PARK, PARK_DOWNTOWN, PARK_UPTOWN,
    STAIRS_33_DOWNTOWN, STAIRS_33_UPTOWN,
)


Point = tuple[float, float]  # latitude, longitude
HOUSTON_LIFT = "North-side elevator, E Houston St between Lafayette and Crosby St"
UNION_15_STAIRS = "Zeckendorf Towers subway stairs, E 15th St and Union Square East"
PARK_28_LIFT = "SW corner elevator, E 28th St and Park Ave South"
LEX_42_LIFT = "NW corner elevator entrance, E 42nd St and Lexington Ave"
LEX_59_WEST = "West-side subway stairs, E 59th St and Lexington Ave"
LEX_59_EAST = "East-side subway entrance, E 59th St and Lexington Ave"
HUNTER_LIFT = "NE corner elevator, E 68th St and Lexington Ave"
PUBLIC_PINS: dict[str, Point] = {
    MAYA_START: (40.7290839, -73.9919536),
    LUIS_START: (40.7493307, -73.9816961),
    JO_START: (40.75750, -73.97348),
    ASTOR_UPTOWN: (40.7301227, -73.9908230),
    STAIRS_33_DOWNTOWN: (40.7466574, -73.9818752),
    STAIRS_33_UPTOWN: (40.7465891, -73.9815176),
    LEX_DOWNTOWN: (40.7573205, -73.9721689),
    LEX_ELEVATOR: (40.7577676, -73.9711456),
    PARK_DOWNTOWN: (40.7403755, -73.9865450),
    PARK_UPTOWN: (40.7401896, -73.9860916),
    PARK.meeting_point: (40.7412676, -73.9881053),  # path beside the monument
    TERMINAL_ENTRANCE: (40.7522481, -73.9775815),
    HOUSTON_LIFT: (40.7253157, -73.9954983),  # MTA entrances inventory, D21 elevator
    UNION_15_STAIRS: (40.7351896, -73.9897744),  # MTA entrances inventory, 635
    PARK_28_LIFT: (40.7433, -73.98439),      # MTA EL279X
    LEX_42_LIFT: (40.7517214, -73.9760012),  # OSM street doorway, node 7581084589
    LEX_59_WEST: (40.7624269, -73.9683854),  # MTA entrances inventory, 629
    LEX_59_EAST: (40.7620725, -73.9680276),  # MTA entrances inventory, 629
    HUNTER_LIFT: (40.767822, -73.96379),     # MTA EL286
}
# A surface waypoint when a route to the terminal first travels through it.
LEXINGTON_AT_42ND: Point = (40.7515817, -73.9760860)


def coordinates(point: Point) -> dict[str, float]:
    return {"lat": point[0], "lon": point[1]}
