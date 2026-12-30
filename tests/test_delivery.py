import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from zipfile import ZipFile

from scripts import batch, prepare_delivery, transfer
from frontend import forecast
from frontend.forecast import ROOT, response


class TransferTests(TestCase):
    def test_package_destinations_and_existing_data(self):
        import config
        root = Path(self.enterContext(TemporaryDirectory()))
        self.assertEqual(prepare_delivery.destination(root), root / "联网版" / "导出包")
        (root / "内网版").mkdir()
        (root / "内网版" / "启动内网版.bat").touch()
        folder = prepare_delivery.destination(root)
        self.assertEqual(folder, root / "offline-data" / "inbox")
        sample = ROOT / "examples" / "recorded"
        self.enterContext(mock.patch.object(batch, "DATA", sample))
        self.enterContext(mock.patch.object(transfer, "DATA", sample))
        self.enterContext(mock.patch.object(config, "FORECAST_HOURS", ["024", "027"]))
        download = self.enterContext(mock.patch.object(prepare_delivery.updates, "download"))
        for product, name in (("forecast", "gfs-batch.zip"), ("satellite", "satellite.zip")):
            path, stamp = prepare_delivery.prepare(product, False, folder)
            self.assertEqual(path, folder / name)
            self.assertEqual(stamp.utcoffset().total_seconds(), 28800)
            with ZipFile(path) as archive:
                self.assertIsNone(archive.testzip())
        download.assert_not_called()
        previous = (folder / "gfs-batch.zip").read_bytes()
        download.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            prepare_delivery.prepare("forecast", True, folder)
        self.assertEqual(previous, (folder / "gfs-batch.zip").read_bytes())

    def test_incomplete_archive_preserves_active_manifest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            active = root / "manifest.json"
            active.write_bytes(b"previous")
            archive = root / "partial.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("batch.json", json.dumps({"cycle":"20261208_06","sha256":{}}))
            with mock.patch.object(batch, "DATA", root), self.assertRaises(ValueError):
                batch.import_batch(archive)
            self.assertEqual(active.read_bytes(), b"previous")

    def test_initial_field_has_no_accumulated_rain(self):
        names = batch.names("20261208_06")
        self.assertEqual(len(names),286)
        self.assertNotIn("gfs_precipitation_surface_20261208_06_f000.grib2",names)

    def test_active_rain_and_source_values(self):
        import rasterio
        sample = ROOT / "examples" / "recorded"
        self.enterContext(mock.patch.object(forecast, "DATA", sample))
        path = sample / "manifest.json"
        m = json.loads(path.read_bytes())
        cycle = m["latest_cycle"]["key"]
        hour = 27
        src = sample/"raw"/f"gfs_precipitation_surface_{cycle}_f027.grib2"
        with rasterio.open(src) as ds:
            expected = float(next(ds.sample([(116.4,39.9)]))[0])
            tags = ds.tags(1)
        from datetime import datetime
        start,end = [datetime.fromisoformat(t).timestamp() for t in m["precipitation_intervals"][str(hour)]]
        self.assertEqual(end,int(tags["GRIB_VALID_TIME"]))
        self.assertEqual(start,int(tags["GRIB_REF_TIME"])+int(tags["GRIB_FORECAST_SECONDS"]))
        _,body = response("/forecast-point",dict(cycle=[cycle],hour=[hour],lon=[116.4],lat=[39.9]))
        self.assertAlmostEqual(json.loads(body)["precipitation"],expected,places=5)

    def test_recorded_satellite_sequence(self):
        from PIL import Image, ImageChops
        folder = ROOT / "examples" / "recorded" / "satellite"
        frames = json.loads((folder / "index.json").read_bytes())["frames"]
        self.assertEqual(len(frames), 2)
        self.assertLess(frames[0]["time"], frames[1]["time"])
        with Image.open(folder / frames[0]["file"]) as first, Image.open(folder / frames[1]["file"]) as last:
            self.assertEqual(first.size, (2048, 1588))
            self.assertEqual(first.size, last.size)
            self.assertIsNotNone(ImageChops.difference(first.getchannel("A"), last.getchannel("A")).getbbox())

    def test_wind_components_at_pixel_center_and_dateline(self):
        import numpy as np
        import rasterio
        base = ROOT / "examples/recorded"
        self.enterContext(mock.patch.object(forecast, "DATA", base))
        cycle, hour = "20261208_06", 27
        _, body = response("/forecast-wind", dict(cycle=[cycle], hour=[hour],
            west=[116.25], east=[117.25], south=[39.25], north=[40.25]))
        field = json.loads(body)
        for component in ("u","v"):
            files = forecast.files_for(cycle,hour,"wind_"+component)
            with rasterio.open(files[0][0]) as ds:
                a = ds.read(1)
                # First output sample is halfway between four source centres.
                row,col = ds.index(116.25,40.0)
                expected = np.mean(a[row-1:row+1,col:col+2])
                self.assertAlmostEqual(field[component][0][0],float(expected),places=3)
                row,col=ds.index(-180,40)
                self.assertEqual(float(a[row,col]),float(forecast.sample(files,cycle,hour,180.,40.)))
                self.assertEqual(float(forecast.sample(files,cycle,hour,-180.,40.)),
                                 float(forecast.sample(files,cycle,hour,180.,40.)))
                self.assertTrue(np.isnan(forecast.sample(files,cycle,hour,0.,89.)))

    def test_missing_grid_cell_and_city_temperature(self):
        import numpy as np
        from rasterio.transform import from_origin
        with mock.patch.object(forecast,"grid",return_value=(np.array([[np.nan,2.],[3.,4.]]),from_origin(0,2,1,1))):
            self.assertTrue(np.isnan(forecast.sample([("sample",1)],"cycle",1,0.5,1.5)))
        base=ROOT/"examples/recorded"
        self.enterContext(mock.patch.object(forecast,"DATA",base))
        params=dict(cycle=["20261208_06"],hour=[27])
        _,labels=response("/city-temperatures",dict(params,points=["[[116.4,39.9]]"]))
        _,point=response("/forecast-point",dict(params,lon=[116.4],lat=[39.9]))
        self.assertEqual(json.loads(labels)[0],round(json.loads(point)["temperature"],1))

    def test_day_night_composite_against_source_pixels(self):
        import math
        import numpy as np
        from PIL import Image
        # Independent EUMETView WMS GetMap samples at 2026-12-09 12:00 UTC.
        # Native 4096 x 3176 pixels are reduced 2:1 in the bundled demo.
        samples = [
            (2048,1450,[74,69,70,72],[14,55,130,220,255],[0,15,110,240,255]),
            (3640,1162,[107,109,108,114],[35,80,125,180,240,255],[0,8,65,163,249,255]),
        ]
        path=ROOT/"examples/recorded/satellite/blue_20261209T120000Z.webp"
        with Image.open(path) as image:
            for x,y,source,levels,opacity in samples:
                expected=float(np.mean(np.interp(source,levels,opacity)))
                self.assertAlmostEqual(image.getpixel((x//2,y//2))[3],expected,delta=10)
        extent=math.asinh(math.tan(math.radians(80)))
        self.assertAlmostEqual(math.degrees(math.atan(math.sinh((1-2*1450/3176)*extent))),12,delta=.2)
        self.assertAlmostEqual(3640/4096*360-180,140,delta=.2)
