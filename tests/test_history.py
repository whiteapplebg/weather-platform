from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from unittest import TestCase, mock

from frontend import forecast, history, history_package
from scripts.download_history import hours


class HistoryTests(TestCase):
    def test_transfer_nonstandard_lead_into_empty_intranet(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        sample = forecast.ROOT / "examples" / "recorded"
        archive = root / "history (1).zip"
        clock = self.enterContext(mock.patch.object(history, "datetime", wraps=datetime))
        clock.now.side_effect = lambda tz: datetime(2026,12,15,tzinfo=tz)
        clock = self.enterContext(mock.patch.object(history_package, "datetime", wraps=datetime))
        clock.now.side_effect = lambda tz: datetime(2026,12,15,tzinfo=tz)
        stamps = ["2026-12-09T06", "2026-12-09T09"]
        with mock.patch.object(history, "fetch") as download:
            history_package.write(archive, sample, stamps)
            frames = history_package.load_uploaded(root, archive, mock.Mock())
            self.assertEqual([frame["hour"] for frame in frames], [24, 27])
            self.assertEqual(history.frame(root, stamps[1], forecast.LEVELS, allow_download=False), frames[1])
            self.assertFalse((root / "manifest.json").exists())
            self.assertEqual(len(list(root.rglob("*.grib2"))), 14)
            download.assert_not_called()
        with ZipFile(archive) as src, ZipFile(root / "broken.zip","w") as dest:
            for name in src.namelist():
                dest.writestr(name,b"bad" if name.startswith("gfs_wind_u") else src.read(name))
        with self.assertRaises(ValueError):
            history_package.load_uploaded(root / "new", root / "broken.zip", mock.Mock())
        self.assertFalse(list((root / "new").rglob("*.grib2")))

    def test_inclusive_beijing_range(self):
        times = hours("2025-01-01 23:00", "2025-01-02 01:00")
        self.assertEqual([t.hour for t in times], [23, 0, 1])
        self.assertEqual(times[0].utcoffset().total_seconds(), 28800)
        self.assertEqual(len(hours("2025-01-01 01:00", "2025-01-01 01:00")), 1)

    def test_local_only_never_queries_the_archive(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        with mock.patch.object(history, "urlopen") as open_url:
            with self.assertRaises(history.MissingHour):
                history.frame(root, "2024-01-01T00", forecast.LEVELS, allow_download=False)
            with self.assertRaises(ValueError):
                history.fetch(root, "20231231_18", 6, forecast.LEVELS, allow_download=False)
            open_url.assert_not_called()

    def test_invalid_ranges(self):
        for start in ("2025-01-01 01:30", "2025-01-01 04:00"):
            with self.assertRaises(ValueError):
                hours(start, "2025-01-01 03:00")

    def test_local_history_without_download(self):
        with mock.patch.object(history, "fetch") as download, mock.patch.object(history, "datetime", wraps=datetime) as clock:
            clock.now.side_effect = lambda tz: datetime(2026, 12, 10, tzinfo=tz)
            item = history.frame(forecast.ROOT / "examples/recorded", "2026-12-09T06", forecast.LEVELS)
            download.assert_not_called()
        self.assertEqual((item["cycle"], item["hour"]), ("20261208_06", 24))
