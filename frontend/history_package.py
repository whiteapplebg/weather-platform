"""Transfer only the selected GFS valid hours, without activating a new cycle."""
from datetime import datetime, timedelta, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import rasterio

from frontend import history
from frontend.forecast import LEVELS


def stamps_between(start, end):
    first, last = (datetime.strptime(s, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
                   for s in (start, end))
    if first > last or last > datetime.now(timezone.utc):
        raise ValueError("只支持已过去的整点。")
    for i in range((last-first)//timedelta(hours=1)+1):
        yield (first+timedelta(hours=i)).strftime("%Y-%m-%dT%H")


def filename(field, cycle, hour):
    return f"gfs_{field}_{LEVELS[field]}_{cycle}_f{hour:03}.grib2"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def write(target, data, stamps, *, download=False):
    with TemporaryDirectory(dir=target.parent) as tmp:
        package = Path(tmp) / "history.zip"
        catalog = {}
        with ZipFile(package, "w") as out:
            for stamp in stamps:
                cycle, hour, folder = history.locate(data, stamp, LEVELS, allow_download=download)
                hashes = {}
                for field in LEVELS:
                    name = filename(field, cycle, hour)
                    hashes[name] = digest(folder / name)
                    out.write(folder / name, name)
                catalog[stamp] = {"cycle":cycle, "hour":hour, "sha256":hashes}
            if not catalog:
                raise ValueError("没有可打包的时次。")
            out.writestr("history.json", json.dumps(catalog))
        os.replace(package, target)


def verify_grid(path, field, init, valid):
    with rasterio.open(path) as ds:
        tags = ds.tags(1)
        expected = history.FIELDS[field][0]
        level = {"2m":"2-HTGL", "10m":"10-HTGL", "surface":"0-SFC", "entire_atmosphere":"0-EATM"}
        if (not tags["GRIB_ELEMENT"].startswith(expected)
                or tags["GRIB_SHORT_NAME"] != level[LEVELS[field]]
                or int(tags["GRIB_REF_TIME"]) != init.timestamp()
                or int(tags["GRIB_VALID_TIME"]) != valid.timestamp()):
            raise ValueError("历史网格的变量、层次或时间不匹配。")


def receive(data, stamp, source=None):
    """Read one requested hour from the fixed inbox, never trust archive paths."""
    source = source or data / "inbox" / "history.zip"
    with history.download_lock:
        if not source.is_file():
            raise history.MissingHour("收件箱中没有 history.zip。")
        with ZipFile(source) as bundle:
            if bundle.getinfo("history.json").file_size > 16 * 1024**2:
                raise ValueError("历史清单过大。")
            record = json.loads(bundle.read("history.json")).get(stamp)
            if record is None:
                raise history.MissingHour("历史包未包含该时次。")
            cycle, hour = record["cycle"], record["hour"]
            if not re.fullmatch(r"[0-9]{8}_(00|06|12|18)", cycle) or type(hour) is not int or not 1 <= hour <= 384:
                raise ValueError("历史起报批次或时效无效。")
            init = datetime.strptime(cycle,"%Y%m%d_%H").replace(tzinfo=timezone.utc)
            valid = init + timedelta(hours=hour)
            if valid.strftime("%Y-%m-%dT%H") != stamp or valid > datetime.now(timezone.utc):
                raise ValueError("历史包有效时间不匹配。")
            target = data / "history" / cycle / str(hour)
            target.parent.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=target.parent) as tmp:
                stage = Path(tmp) / "frame"
                stage.mkdir()
                for field in LEVELS:
                    name = filename(field, cycle, hour)
                    if not 0 < bundle.getinfo(name).file_size <= 64 * 1024**2:
                        raise ValueError("历史文件大小异常。")
                    with bundle.open(name) as src, (stage/name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
                    if digest(stage/name) != record["sha256"][name]:
                        raise ValueError("历史资料校验失败。")
                    verify_grid(stage/name, field, init, valid)
                if not target.exists():
                    os.replace(stage, target)


def load_uploaded(data, path, progress):
    with ZipFile(path) as package:
        if package.getinfo("history.json").file_size > 16 * 1024**2:
            raise ValueError("历史清单过大。")
        stamps = sorted(json.loads(package.read("history.json")))
    if not stamps:
        raise ValueError("历史包为空。")
    frames = []
    for i, stamp in enumerate(stamps, 1):
        try:
            history.locate(data, stamp, LEVELS)
        except history.MissingHour:
            receive(data, stamp, path)
        frames.append(history.frame(data, stamp, LEVELS, allow_download=False))
        progress("载入历史预报", i, len(stamps))
    return frames
