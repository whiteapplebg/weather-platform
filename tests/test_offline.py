import json
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase, mock

from frontend import forecast, history, updates, proxy_server as server
from scripts import transfer


class OfflineTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_import_reports_missing_or_corrupt_package(self):
        self.enterContext(mock.patch.object(transfer, "OFFLINE", True))
        self.enterContext(mock.patch.object(transfer, "DATA", self.root))
        self.enterContext(mock.patch.object(transfer.batch, "DATA", self.root))
        self.enterContext(mock.patch.object(updates, "OFFLINE", True))
        inbox = self.root / "inbox"
        inbox.mkdir()
        for product, name in (("forecast", "gfs-batch.zip"), ("satellite", "satellite.zip")):
            job = updates.UpdateJob()
            with self.assertLogs():
                job._run(product)
            self.assertEqual(job.snapshot()["status"], "failed")
            self.assertIn("未找到 " + name, job.snapshot()["message"])
            self.assertIn("offline-data/inbox/", job.snapshot()["message"])
            (inbox / name).write_bytes(b"incomplete")
            with self.assertLogs():
                job._run(product)
            self.assertIn(name + " 无法读取", job.snapshot()["message"])

    def test_settings_only_accept_gateway_paths(self):
        path = self.root / "settings.json"
        self.assertEqual(server.read_offline_options(path)["street_tiles"], "")
        sample = forecast.ROOT / "deploy/offline/settings.example.json"
        self.assertEqual(server.read_offline_options(sample)["search_url"], "/geocode/")
        for value in ({"street_tiles": "https://example.org/{z}/{x}/{y}"},
                      {"search_url": "//example.org/"}, {"search_url": "/geocode/../update"}):
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                server.read_offline_options(path)

    def test_history_download_setting_is_boolean(self):
        settings = self.root / "offline-settings.json"
        settings.write_text('{"allow_history_download":false}')
        self.assertFalse(server.read_offline_options(settings)["allow_history_download"])
        settings.write_text('{"allow_history_download":"false"}')
        with self.assertRaises(ValueError):
            server.read_offline_options(settings)

    def test_no_public_fallback_and_local_administration(self):
        self.enterContext(mock.patch.object(server, "OFFLINE", True))
        self.enterContext(mock.patch.object(forecast, "DATA", self.root))
        self.enterContext(mock.patch.dict("os.environ", {"WEATHER_ONLINE_POINTS":"1",
                                              "WEATHER_STREET_TILES":"https://example.org/"}))
        fetch = self.enterContext(mock.patch.object(history, "fetch"))
        start = self.enterContext(mock.patch.object(server.update_job, "start", return_value={}))
        with server.WeatherServer(("127.0.0.1",0),server.ProxyHandler) as httpd:
            host = "127.0.0.1:" + str(httpd.server_port)
            def request(path, payload=None, **headers):
                conn = HTTPConnection(host, timeout=5)
                try:
                    headers.update({"Origin":"http://"+host,"Content-Type":"application/json"})
                    conn.request("POST" if payload else "GET", path,
                                 json.dumps(payload) if payload else None, headers)
                    result = conn.getresponse()
                    body = result.read()
                    self.assertIn("connect-src 'self'",result.getheader("Content-Security-Policy"))
                    return result.status, body
                finally:
                    conn.close()
            worker = Thread(target=httpd.serve_forever,daemon=True)
            worker.start()
            try:
                info = json.loads(request("/runtime.json")[1])
                self.assertEqual(info["mode"],"offline")
                self.assertFalse(info["online_points"])
                self.assertFalse(info.get("street_tiles"))
                self.assertEqual(request("/timeline-weather")[0],404)
                self.assertEqual(request("/history-frame", {"time":"2024-01-01T00"})[0],422)
                fetch.assert_not_called()
                forecast_job = {"product":"forecast"}
                self.assertEqual(request("/update", forecast_job)[0],404)
                forwarded = {"X-Forwarded-For":"10.0.0.1"}
                self.assertTrue(info["allow_history_download"])
                staff = json.loads(request("/runtime.json", **forwarded)[1])
                self.assertIsNone(staff["update"])
                self.assertFalse(staff["allow_history_download"])
                selection = {"time":"2024-01-01T00","download":True}
                self.assertEqual(request("/history-frame",selection,**forwarded)[0],403)
                with mock.patch.dict(server.offline_options, {"allow_history_download":False}):
                    self.assertEqual(request("/history-frame",selection)[0],403)
                self.assertEqual(request("/history-frame",dict(selection,download="true"))[0],400)
                fetch.assert_not_called()
                fetch.side_effect = TimeoutError()
                status, failure = request("/history-frame",selection)
                self.assertEqual(status,422)
                self.assertIn("NOAA",json.loads(failure)["error"])
                fetch.assert_called_once_with(self.root,"20231231_18",6,forecast.LEVELS,allow_download=True)
                self.assertEqual(request("/import",forecast_job,**forwarded)[0],403)
                with mock.patch.object(server.update_job, "automatic", return_value={}) as change:
                    self.assertEqual(request("/import", {"automatic":True}, **forwarded)[0],403)
                    change.assert_not_called()
                    self.assertEqual(request("/import", {"automatic":True})[0],202)
                    change.assert_called_once_with(True)
                self.assertEqual(request("/import-file",forecast_job,**forwarded)[0],403)
                self.assertEqual(request("/history.zip",**forwarded)[0],403)
                self.assertEqual(request("/import",{"product":"forecast","path":"other"})[0],400)
                start.assert_not_called()
                self.assertEqual(request("/import",forecast_job)[0],202)
                start.assert_called_once_with("forecast")
            finally:
                httpd.shutdown()
                worker.join()

    def test_satellite_import_and_rejected_package(self):
        sample = forecast.ROOT / "examples/recorded"
        package = self.root / "satellite.zip"
        with mock.patch.object(transfer,"DATA",sample):
            transfer.export_satellite(package)
        with mock.patch.object(transfer,"DATA",self.root):
            transfer.import_satellite(package,mock.Mock())
            index = self.root / "satellite/index.json"
            self.assertEqual(index.read_bytes(),(sample/"satellite/index.json").read_bytes())
            catalog = json.loads(index.read_bytes())
            catalog["frames"][0]["file"] = "../outside.webp"
            with self.assertRaises(ValueError):
                transfer.image_names(catalog)
            (self.root/"satellite"/catalog["frames"][1]["file"]).write_bytes(b"conflict")
            with self.assertRaises(ValueError):
                transfer.import_satellite(package,mock.Mock())
            self.assertEqual(index.read_bytes(),(sample/"satellite/index.json").read_bytes())
