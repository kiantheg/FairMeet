"""A small illustrative pedestrian map. Segment times are hand estimates in minutes."""

from street_walking import StreetMap


JO_START = "St. Bart's, Park Avenue steps"
LEX_DOWNTOWN = "NW corner stairs, E 51st St and Lexington Ave"
LEX_ELEVATOR = "NE corner elevator, E 52nd St and Lexington Ave"
TERMINAL_ENTRANCE = "Grand Central Terminal, E 42nd St entrance"
CLOCK = "Information booth clock, Main Concourse"
PASSAGE_MINUTES = 2


def midtown_streets(*, crossing_closed: bool = False) -> StreetMap:
    lex_50 = "West side of Lexington Ave at E 50th St"
    nw = "NW corner, Lexington Ave and E 48th St"
    ne = "NE corner, Lexington Ave and E 48th St"
    se = "SE corner, Lexington Ave and E 48th St"
    sw = "SW corner, Lexington Ave and E 48th St"
    segments = [
        (JO_START, lex_50, 2),
        (lex_50, LEX_DOWNTOWN, 1),
        (LEX_DOWNTOWN, LEX_ELEVATOR, 2),
        (lex_50, nw, 2),
        (nw, ne, 1),
        (ne, se, 1),
        (se, sw, 1),
        (sw, TERMINAL_ENTRANCE, 7),
        (TERMINAL_ENTRANCE, CLOCK, PASSAGE_MINUTES),
    ]
    if not crossing_closed:
        segments.append((nw, sw, 1))
    return StreetMap(segments)
