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

    def test_use_last_complete_copy_if_source_unavailable(self):
        from subway_feed import ensure_schedule
        from os import utime
        with TemporaryDirectory() as directory:
            path = Path(directory) / "subway.zip"
            with patch("subway_feed.refresh_feed", side_effect=OSError("offline")) as refresh:
                with self.assertRaisesRegex(ValueError, "downloaded"):
                    ensure_schedule(path)
                path.write_bytes(b"last complete copy")
                self.assertTrue(ensure_schedule(path))
                utime(path, (0, 0))
                self.assertFalse(ensure_schedule(path))
                self.assertEqual(refresh.call_count, 2)
