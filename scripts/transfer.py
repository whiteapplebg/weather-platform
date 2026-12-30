"""Prepare or import local weather packages without network access."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image
from frontend.paths import DATA, ROOT, OFFLINE
from scripts import batch


def seed():
    """Only initialise a new offline instance, never overwrite an existing dataset."""
    if not OFFLINE:
        raise ValueError("需要 --offline")
    (DATA / "inbox").mkdir(parents=True, exist_ok=True)
    if (DATA / "manifest.json").exists() or any((DATA / "raw").glob("*.grib2")):
        return
    sample = ROOT / "examples" / "recorded"
    manifest = json.loads((sample / "manifest.json").read_bytes())
    manifest["sample"] = True
    for src in (sample / "raw").glob("*.grib2"):
        shutil.copyfile(src, DATA / "raw" / src.name)
    if not (DATA / "satellite").exists():
        # Sample frames are smaller than the source product, even at identical times.
        folder = DATA / "satellite"
        folder.mkdir()
        catalog = json.loads((sample / "satellite" / "index.json").read_bytes())
        catalog["sample"] = True
        for frame in catalog["frames"]:
            src = sample / "satellite" / frame["file"]
            frame["file"] = "sample_" + src.name
            shutil.copyfile(src, folder / frame["file"])
        (folder / "index.json").write_text(json.dumps(catalog),encoding="utf8")
    (DATA / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")


def image_names(catalog):
    frames = catalog["frames"]
    if (catalog["product"] != "EUMETSAT_GeoRing_DayNight" or
            catalog["bounds"] != [[-80,-180],[80,180]] or not 1 <= len(frames) <= 100):
        raise ValueError("卫星清单错误")
    names = []
    for frame in frames:
        stamp = datetime.strptime(frame["time"], "%Y-%m-%dT%H:%M:%SZ")
        name = stamp.strftime("blue_%Y%m%dT%H%M%SZ.webp")
        if frame["file"] != name or (names and name <= names[-1]):
            raise ValueError("卫星文件名与观测时次不匹配")
        names.append(name)
    return names


def export_satellite(target):
    folder = DATA / "satellite"
    index = (folder / "index.json").read_bytes()
    with TemporaryDirectory(dir=target.parent) as tmp:
        path = Path(tmp) / "satellite.zip"
        with ZipFile(path, "w") as bundle:
            hashes = {}
            for name in image_names(json.loads(index)):
                hashes[name] = batch.digest(folder / name)
                bundle.write(folder / name, name)
            bundle.writestr("index.json", index)
            bundle.writestr("sha256.json", json.dumps(hashes))
        os.replace(path, target)


def import_satellite(target, progress):
    folder = DATA / "satellite"
    folder.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp, ZipFile(target) as bundle:
        if any(bundle.getinfo(key).file_size > 1024*1024 for key in ("index.json","sha256.json")):
            raise ValueError("清单过大")
        index = bundle.read("index.json")
        catalog = json.loads(index)
        names = image_names(catalog)
        hashes = json.loads(bundle.read("sha256.json"))
        if sorted(bundle.namelist()) != sorted(names+["index.json","sha256.json"]) or sorted(hashes)!=names:
            raise ValueError("卫星数据包不完整")
        for i,name in enumerate(names,1):
            if bundle.getinfo(name).file_size > 64*1024*1024:
                raise ValueError("单帧过大")
            path = Path(tmp)/name
            path.write_bytes(bundle.read(name))
            if batch.digest(path)!=hashes[name]:
                raise ValueError("卫星文件校验失败")
            with Image.open(path, formats=["WEBP"]) as image:
                if image.width * image.height > 32_000_000:
                    raise ValueError("卫星影像尺寸过大")
                image.load()
            if (folder/name).exists() and batch.digest(folder/name)!=hashes[name]:
                raise ValueError("同一卫星时次文件冲突")
            progress("核验卫星影像", i, len(names))
        for name in names:
            if not (folder/name).exists():
                os.replace(Path(tmp)/name,folder/name)
        path = Path(tmp)/"index.json"
        path.write_bytes(index)
        os.replace(path,folder/"index.json")
        return catalog["frames"][-1]["time"]


def import_inbox(product, progress, source=None):
    if not OFFLINE:
        raise ValueError("需要 --offline")
    inbox = DATA / "inbox"
    if product=="satellite":
        return import_satellite(source or inbox / "satellite.zip", progress)
    batch.import_batch(source or inbox / "gfs-batch.zip", progress=progress)
    return json.loads((DATA / "manifest.json").read_bytes())["latest_cycle"]["init_utc"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline",action="store_true")
    parser.add_argument("action",choices=["seed","export-satellite","import-forecast","import-satellite"])
    args = parser.parse_args()
    if args.action=="seed":
        seed()
    elif args.action=="export-satellite":
        export_satellite(Path("satellite.zip"))
    else:
        print(import_inbox(args.action.removeprefix("import-"), print))
