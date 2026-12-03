"""Download the MTA's supplemented subway timetable for local citywide planning."""

from http.client import HTTPException
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory
from time import time
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile


SUBWAY_FEED = Path(__file__).parent / "data" / "subway.zip"
FEED_URL = "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_supplemented.zip"


def refresh_feed(destination: Path = SUBWAY_FEED) -> None:
    """Replace the local schedule only after the download and ZIP checks succeed."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = Request(FEED_URL, headers={"User-Agent": "FairMeet/0.1"})
    with TemporaryDirectory(dir=destination.parent) as directory:
        temporary = Path(directory) / "subway.zip"
        with urlopen(request, timeout=60) as source, temporary.open("wb") as out:
            copyfileobj(source, out)
        with ZipFile(temporary) as archive:
            tables = set(archive.namelist())
            required = {"trips.txt", "stop_times.txt", "stops.txt", "routes.txt", "transfers.txt"}
            if required - tables or not {"calendar.txt", "calendar_dates.txt"} & tables or archive.testzip():
                raise ValueError("The download is missing valid subway schedule data.")
        temporary.replace(destination)


def ensure_schedule(destination: Path) -> bool:
    """Refresh the shared schedule hourly. Use the last complete copy during an outage."""
    if destination.is_file() and time() - destination.stat().st_mtime < 3600:
        return True
    try:
        refresh_feed(destination)
    except (OSError, HTTPException, ValueError, BadZipFile):
        if destination.is_file():
            return False
        raise ValueError("The MTA schedule could not be downloaded. Please try again shortly.") from None
    return True


if __name__ == "__main__":
    try:
        refresh_feed()
    except (OSError, HTTPException, ValueError, BadZipFile) as error:
        raise SystemExit(f"Could not refresh the MTA schedule: {error}") from None
    print(f"Downloaded the MTA subway schedule to {SUBWAY_FEED}.")
