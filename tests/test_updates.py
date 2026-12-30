import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import config
from frontend import forecast, updates
from scripts import batch, generate_manifest, update_satellite
from scripts.gfs_downloader import GFSDataDownloader


class UpdateTests(TestCase):
    @mock.patch("scripts.gfs_downloader.open_weather")
    def test_probe_skips_unfinished_cycle(self, http):
        http.side_effect = [
            BytesIO(b"GRIB..."),
            BytesIO(b"GRIB...7777"),
        ]
        with mock.patch("builtins.print"):
            date, hour = GFSDataDownloader().find_available_run("072")
        self.assertEqual(http.call_count, 2)
        for call in http.call_args_list:
            self.assertEqual(call.args[0], config.GFS_BASE_URL)
            self.assertTrue(call.kwargs["params"]["file"].endswith(".f072"))
        self.assertEqual(http.call_args.kwargs["params"]["dir"], f"/gfs.{date}/{hour:02d}/atmos")

    def test_download_and_activate_recorded_grids(self):
        # Replay a completed NOAA response without contacting the network.
        root = Path(self.enterContext(TemporaryDirectory()))
        raw = root / "raw"
        raw.mkdir()
        sample = forecast.ROOT / "examples" / "recorded" / "raw"
        for module, key, value in (
            (config, "FORECAST_HOURS", ["024", "027"]),
            (config, "RAW_DATA_DIR", str(raw)),
            (forecast, "DATA", root), (batch, "DATA", root),
            (generate_manifest, "RAW_DIR", raw),
            (generate_manifest, "OUTPUT", root / "manifest.json"),
        ):
            self.enterContext(mock.patch.object(module, key, value))
        probe = self.enterContext(mock.patch.object(
            GFSDataDownloader, "find_available_run", return_value=("20261208", 6)))
        http = self.enterContext(mock.patch("scripts.gfs_downloader.open_weather"))
        self.enterContext(mock.patch("builtins.print"))
        progress = mock.Mock()

        def reply(url, **kwargs):
            field = next(name for name, var in config.GFS_VARIABLES.items()
                         if 'var_' + var['short_name'] + '=' in url)
            hour = next(h for h in config.FORECAST_HOURS if '.f' + h in url)
            data = next(sample.glob(f"gfs_{field}_*_f{hour}.grib2")).read_bytes()
            response = BytesIO(data)
            response.headers = {}
            return response

        http.side_effect = reply
        self.assertEqual(updates.download("forecast", progress), "2026-12-08T06:00:00Z")
        probe.assert_called_once_with("027")
        self.assertEqual(http.call_count, 14)
        self.assertIn(mock.call("下载 GFS 预报", 14, 14), progress.call_args_list)
        active = root / "manifest.json"
        before = active.read_bytes()
        self.assertEqual(json.loads(before)["latest_cycle"]["available_hours"], [24, 27])

        # A corrupt cached file and a failed retry must not publish a new manifest.
        next(raw.glob("*.grib2")).write_bytes(b"x" * 2048)
        def corrupt(*args, **kwargs):
            response = BytesIO(b"x" * 2048)
            response.headers = {}
            return response
        http.side_effect = corrupt
        self.enterContext(mock.patch("scripts.gfs_downloader.time.sleep"))
        with self.assertRaises(ValueError):
            updates.download("forecast", progress)
        self.assertEqual(before, active.read_bytes())

    def test_satellite_preserves_catalog_if_images_are_older(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(mock.patch.object(update_satellite, "ROOT", root))
        times = ["2026-12-08T03:00:00Z", "2026-12-08T06:00:00Z"]
        self.enterContext(mock.patch.object(update_satellite, "available_times", return_value=times))
        self.enterContext(mock.patch.object(update_satellite, "build",
                          side_effect=lambda stamp: {"time": stamp, "file": "sample.webp"}))
        progress = mock.Mock()
        self.assertEqual(updates.download("satellite", progress), times[-1])
        progress.assert_called_with("合成卫星影像", 2, 2)
        index = root / "index.json"
        previous = index.read_bytes()
        times.pop()
        with self.assertRaises(ValueError):
            updates.download("satellite", progress)
        self.assertEqual(index.read_bytes(), previous)

    def test_single_job_retries_after_failure(self):
        job = updates.UpdateJob()
        with mock.patch.object(updates, "Thread") as worker:
            first = job.start("forecast")
            self.assertEqual(job.start("satellite"), first)
            worker.assert_called_once()
            with mock.patch.object(updates, "download", side_effect=OSError), self.assertLogs():
                job._run("forecast")
            self.assertEqual(job.snapshot()["status"], "failed")
            self.assertNotEqual(job.start("satellite")["id"], first["id"])
            with mock.patch.object(updates, "download", return_value="2026-12-08T06:00:00Z"):
                job._run("satellite")
            self.assertEqual(job.snapshot()["status"], "ready")

class AutomaticTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.flag = root / "auto-update.enabled"
        for key, value in (("OFFLINE", True), ("AUTO_UPDATE", self.flag), ("DATA", root)):
            self.enterContext(mock.patch.object(updates, key, value))
        self.thread = self.enterContext(mock.patch.object(updates, "Thread"))
        self.timer = self.enterContext(mock.patch.object(updates, "Timer"))
        self.disk = self.enterContext(mock.patch.object(updates, "disk_usage"))
        self.disk.return_value.free = 8 * 1024**3

    def test_opt_in_resume_and_stop(self):
        job = updates.UpdateJob()
        job.resume()
        self.thread.assert_not_called()
        with self.assertRaises(RuntimeError):
            updates.download("forecast", mock.Mock())
        with self.assertRaises(ValueError):
            job.automatic("yes")
        self.assertTrue(job.automatic(True)["automatic"])
        job.resume()
        self.thread.assert_called_once()
        with mock.patch.object(updates, "download", side_effect=["GFS", "IR"]) as download:
            job._run("auto")
        self.assertEqual([c.args[0] for c in download.call_args_list], ["forecast", "satellite"])
        self.assertEqual(job.snapshot()["times"], {"forecast":"GFS", "satellite":"IR"})
        self.assertEqual(self.timer.call_args.args[0], 3600)
        self.assertTrue(self.flag.exists())
        job = updates.UpdateJob()
        job.resume()
        self.assertEqual(self.thread.call_count, 2)
        self.assertFalse(job.automatic(False)["automatic"])
        job._run("auto")
        self.assertFalse(self.flag.exists())
        job.resume()
        self.assertEqual(self.thread.call_count, 2)

    def test_retry_one_source_and_disk_limit(self):
        job = updates.UpdateJob()
        job.automatic(True)
        with self.assertLogs(), mock.patch.object(updates, "download", side_effect=[OSError(), "IR"]):
            job._run("auto")
        self.assertEqual(job.snapshot()["times"], {"satellite":"IR"})
        self.assertEqual(self.timer.call_args.args[0], 900)
        self.disk.return_value.free = 1
        with mock.patch.object(updates, "download") as download:
            job.resume()
            job._run("auto")
            download.assert_not_called()
        self.assertIn("4 GB", job.snapshot()["message"])
        job.automatic(False)
        self.timer.return_value.cancel.assert_called()

    def test_skip_current_cycle(self):
        with mock.patch.object(GFSDataDownloader, "find_available_run", return_value=("20261208", 6)), \
                mock.patch.object(GFSDataDownloader, "download_variable") as fetch:
            self.assertEqual(GFSDataDownloader().download_all_forecasts(active="20261208_06"), [])
            fetch.assert_not_called()
