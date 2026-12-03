import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from subway_feed import refresh_feed


class SubwayFeedTest(unittest.TestCase):
    def test_incomplete_download_preserves_the_working_schedule(self):
        archive = io.BytesIO()
        with ZipFile(archive, "w") as feed:
            feed.writestr("routes.txt", "")
        archive.seek(0)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "subway.zip"
            path.write_bytes(b"previous schedule")
            with patch("subway_feed.urlopen", return_value=archive), self.assertRaises(ValueError):
                refresh_feed(path)
            self.assertEqual(path.read_bytes(), b"previous schedule")
            self.assertEqual(list(path.parent.iterdir()), [path])
