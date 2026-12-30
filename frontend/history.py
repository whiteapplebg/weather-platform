"""Read an archived GFS forecast for one valid UTC hour without activating it."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
import os
import re
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import rasterio
from frontend.paths import OFFLINE

FIELDS = {
    "temperature": ("TMP", "2 m above ground"),
    "humidity": ("RH", "2 m above ground"),
    "wind_u": ("UGRD", "10 m above ground"),
    "wind_v": ("VGRD", "10 m above ground"),
    "pressure": ("PRES", "surface"),
    "precipitation": ("APCP", "surface"),
    "clouds": ("TCDC", "entire atmosphere"),
}
download_lock = Lock()


def fetch(data, cycle, hour, levels, *, allow_download=not OFFLINE):
    if not allow_download:
        raise ValueError("未授权联网下载历史预报")
    day, run = cycle.split("_")
    url = f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{day}/{run}/atmos/gfs.t{run}z.pgrb2.0p25.f{hour:03}"
    target = data / "history" / cycle / str(hour)
    with download_lock:
        if target.is_dir():
            return
        with urlopen(url + ".idx", timeout=30) as response:
            records = [line.split(":") for line in response.read().decode().splitlines()]
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as stage:
            folder = Path(stage) / "frame"
            folder.mkdir()
            for field, (name, level) in FIELDS.items():
                matches = [i for i, r in enumerate(records) if r[3]==name and
                           (r[4]==level or (field=="clouds" and r[4].startswith("entire atmosphere")))]
                if not matches:
                    raise ValueError(f"归档缺少 {name} {level}")
                i = next((i for i in matches if "ave" not in records[i][5]),matches[0])
                start = int(records[i][1])
                end = str(int(records[i+1][1])-1) if i+1<len(records) else ""
                req = Request(url, headers={"Range":f"bytes={start}-{end}"})
                with urlopen(req,timeout=75) as response:
                    if response.status!=206 or not response.headers.get("Content-Range","").startswith(f"bytes {start}-"):
                        raise ValueError("归档未按索引返回数据")
                    blob=response.read()
                if not blob.startswith(b"GRIB") or not blob.endswith(b"7777") or len(blob)!=int.from_bytes(blob[8:16],"big"):
                    raise ValueError("归档数据不完整")
                path=folder/f"gfs_{field}_{levels[field]}_{cycle}_f{hour:03}.grib2"
                path.write_bytes(blob)
                with rasterio.open(path) as ds:
                    tags=ds.tags(1)
                    ref=int(datetime.strptime(cycle,"%Y%m%d_%H").replace(tzinfo=timezone.utc).timestamp())
                    if int(tags["GRIB_REF_TIME"])!=ref or int(tags["GRIB_VALID_TIME"])!=ref+hour*3600:
                        raise ValueError("归档的实际时次与请求不符")
            os.replace(folder,target)


@lru_cache(maxsize=16)
def local_times(data, stamp):
    found={}
    fields={}
    for p in (data/"raw").glob("gfs_*_f*.grib2"):
        m=re.fullmatch(r"gfs_(wind_u|wind_v|temperature|precipitation|clouds|pressure|humidity)_.+_(\d{8}_\d{2})_f(\d{3})\.grib2",p.name)
        if m:
            field,cycle,h=m.groups()
            fields.setdefault((cycle,int(h)),set()).add(field)
    for (cycle,h),names in sorted(fields.items()):
        if h and names==FIELDS.keys():
            valid=datetime.strptime(cycle,"%Y%m%d_%H").replace(tzinfo=timezone.utc)+timedelta(hours=h)
            found[valid]=(cycle,h)
    return found


class MissingHour(ValueError):
    pass


def locate(data, stamp, levels, *, allow_download=False):
    valid=datetime.strptime(stamp,"%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    if valid.strftime("%Y-%m-%dT%H") != stamp or valid>datetime.now(timezone.utc):
        raise ValueError("请选择已经过去的整点")
    raw=data/"raw"
    local=local_times(data,raw.stat().st_mtime_ns).get(valid) if raw.is_dir() else None
    if local:
        cycle,hour=local
        folder=data/"raw"
    else:
        hour=(valid.hour-1)%6+1
        cycle=(valid-timedelta(hours=hour)).strftime("%Y%m%d_%H")
        folder=data/"history"/cycle/str(hour)
        # A transferred frame may have a longer lead than the NOAA archive fallback.
        for lead in range(hour, 385, 6):
            key = (valid - timedelta(hours=lead)).strftime("%Y%m%d_%H")
            candidate = data/"history"/key/str(lead)
            if candidate.is_dir() and all((candidate/f"gfs_{field}_{level}_{key}_f{lead:03}.grib2").is_file()
                                          for field,level in levels.items()):
                return key, lead, candidate
        if not allow_download:
            raise MissingHour("本机缺少该时次。")
        try:
            fetch(data, cycle, hour, levels, allow_download=True)
        except HTTPError as error:
            if error.code == 404:
                raise ValueError("NOAA 归档暂未提供此时次，请更换时间或稍后重试。") from error
            raise ValueError(f"NOAA 归档请求失败（HTTP {error.code}），请检查访问权限。") from error
        except (URLError, TimeoutError, ConnectionError) as error:
            raise ValueError("无法连接 NOAA 归档，请检查服务器的联网权限，或改用本地资料。") from error
    return cycle, hour, folder


def frame(data, stamp, levels, *, allow_download=not OFFLINE):
    cycle,hour,folder=locate(data,stamp,levels,allow_download=allow_download)
    valid=datetime.strptime(stamp,"%Y-%m-%dT%H").replace(tzinfo=timezone.utc)
    with rasterio.open(folder/f"gfs_precipitation_surface_{cycle}_f{hour:03}.grib2") as ds:
        tags=ds.tags(1)
    ref=int(tags["GRIB_REF_TIME"])
    fmt=lambda ts: datetime.fromtimestamp(ts,timezone.utc).isoformat()
    return dict(cycle=cycle,hour=hour,init=fmt(ref),valid=valid.isoformat(),
                rain=[fmt(ref+int(tags["GRIB_FORECAST_SECONDS"])),fmt(int(tags["GRIB_VALID_TIME"]))])
