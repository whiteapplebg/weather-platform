"""Render the existing weather layers from their original GFS grids."""
from datetime import datetime, timezone
from functools import lru_cache
from io import BytesIO
from threading import RLock
import json
import os
from tempfile import NamedTemporaryFile
import re
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
import rasterio

from frontend.paths import ROOT, DATA
LEVELS = dict(temperature="2m", wind_u="10m", wind_v="10m", pressure="surface",
              precipitation="surface", humidity="2m", clouds="entire_atmosphere")
FIELDS = ("temperature", "wind_speed", "pressure", "humidity", "precipitation", "clouds")
lock = RLock()


@lru_cache(maxsize=2)
def manifest(stamp):
    return json.loads((DATA / "manifest.json").read_text(encoding="utf8"))


def check_frame(cycle, hour):
    path = DATA / "manifest.json"
    info = manifest(path.stat().st_mtime_ns) if path.exists() else {}
    active = info.get("latest_cycle") or {}
    if not re.fullmatch(r"[0-9]{8}_(00|06|12|18)", cycle) or not 0 < hour <= 384:
        raise ValueError("无效起报时次")
    if active.get("key") == cycle and hour in active.get("available_hours", []):
        return
    if not all(source(cycle,hour,field)[0].is_file() for field in LEVELS):
        raise ValueError("预报时次不可用")


def source(cycle, hour, name):
    path = DATA / "raw" / f"gfs_{name}_{LEVELS[name]}_{cycle}_f{hour:03}.grib2"
    if (DATA / "history" / cycle / str(hour)).is_dir():
        path = DATA / "history" / cycle / str(hour) / path.name
    return path, path.stat().st_mtime_ns


@lru_cache(maxsize=24)
def grid(file, cycle, hour):
    cache = DATA / "forecast-cache" / (file[0].stem + ".npz")
    if cache.is_file():
        with np.load(cache, allow_pickle=False) as data:
            if int(data["stamp"]) == file[1]:
                return data["values"], rasterio.Affine(*data["transform"])
    with rasterio.open(file[0]) as ds:
        tags = ds.tags(1)
        init = int(datetime.strptime(cycle, "%Y%m%d_%H").replace(tzinfo=timezone.utc).timestamp())
        if int(tags["GRIB_REF_TIME"]) != init or int(tags["GRIB_VALID_TIME"]) != init + hour * 3600:
            raise ValueError("文件预报时间与清单不符")
        values = ds.read(1, masked=True).astype("float32").filled(np.nan)
        if tags.get("GRIB_UNIT") == "[Pa]":
            values /= 100
        elif tags.get("GRIB_UNIT") == "[K]":
            values -= 273.15
        transform = ds.transform
    cache.parent.mkdir(exist_ok=True)
    with NamedTemporaryFile(dir=cache.parent, delete=False) as tmp:
        np.savez(tmp, values=values, transform=tuple(transform)[:6], stamp=file[1])
    os.replace(tmp.name, cache)
    return values, transform


def prepare(cycle, hours):
    for hour in hours:
        for name in LEVELS:
            if name == "precipitation" and hour == 0:
                continue
            grid(source(cycle, hour, name), cycle, hour)



def files_for(cycle, hour, field):
    names = ("wind_u", "wind_v") if field == "wind_speed" else (field,)
    return tuple(source(cycle, hour, name) for name in names)


def sample(files, cycle, hour, lon, lat, *, interpolate=False):
    parts = []
    for file in files:
        with lock:
            values, transform = grid(file, cycle, hour)
        x = (lon - transform.c) / transform.a
        y = (lat - transform.f) / transform.e
        h, w = values.shape
        wraps = np.isclose(w * transform.a, 360)
        valid = (y >= 0) & (y < h) & (np.abs(lat) <= 85)
        if not wraps:
            valid = valid & (x >= 0) & (x < w)
        if interpolate:
            # Grid values are at pixel centres; interpolate in source coordinates
            # before computing vector magnitude or mapping values to colours.
            x = x - 0.5
            y = np.clip(y - 0.5, 0, h - 1)
            if not wraps:
                x = np.clip(x, 0, w - 1)
            left, top = np.floor(x).astype(int), np.floor(y).astype(int)
            dx, dy = x - left, y - top
            right = (left + 1) % w if wraps else np.minimum(left + 1, w - 1)
            left = left % w if wraps else left
            bottom = np.minimum(top + 1, h - 1)
            upper = values[top, left] * (1-dx) + values[top, right] * dx
            lower = values[bottom, left] * (1-dx) + values[bottom, right] * dx
            part = upper * (1-dy) + lower * dy
        else:
            col = np.floor(x).astype(int)
            col = col % w if wraps else col.clip(0, w - 1)
            part = values[np.floor(y).astype(int).clip(0, h - 1), col]
        parts.append(np.where(valid, part, np.nan))
    return np.hypot(*parts) if len(parts) == 2 else parts[0]


@lru_cache(maxsize=12)
def palette(path, stamp):
    root = ET.parse(path)
    entries = sorted(root.findall(".//{*}ColorMapEntry"), key=lambda e: float(e.attrib["quantity"]))
    stops, rgba = [], []
    opacity = float(root.findtext(".//{*}Opacity", "1"))
    for e in entries:
        stops.append(float(e.attrib["quantity"]))
        rgb = bytes.fromhex(e.attrib["color"].lstrip("#"))
        rgba.append([*rgb, 255 * opacity * float(e.get("opacity", "1"))])
    return stops, np.asarray(rgba).T


@lru_cache(maxsize=1024)
def tile(files, cycle, hour, style, z, x, y):
    axis = (np.arange(256) + 0.5) / 256
    lon = ((x + axis) / 2**z * 360 - 180)[None, :]
    lat = np.degrees(np.arctan(np.sinh(np.pi * (1 - 2*(y + axis)/2**z))))[:, None]
    values = sample(files, cycle, hour, lon, lat, interpolate=True)
    stops, channels = palette(*style)
    rgba = np.stack([np.interp(np.nan_to_num(values), stops, c) for c in channels], axis=-1).astype("uint8")
    rgba[..., 3][~np.isfinite(values)] = 0
    buffer = BytesIO()
    Image.fromarray(rgba).save(buffer, format="PNG", compress_level=1)
    return buffer.getvalue()


def response(route, params):
    cycle, hour = params["cycle"][0], int(params["hour"][0])
    check_frame(cycle, hour)
    if route == "/forecast-tile":
        field = params["field"][0]
        z, x, y = (int(params[k][0]) for k in ("z", "x", "y"))
        if field not in FIELDS or not 0 <= z <= 11 or not (0 <= x < 2**z and 0 <= y < 2**z):
            raise ValueError("无效瓦片")
        style = ROOT / "styles" / (("wind" if field == "wind_speed" else field) + "_sld.xml")
        return "image/png", tile(files_for(cycle, hour, field), cycle, hour, (style, style.stat().st_mtime_ns), z, x, y)
    if route == "/city-temperatures":
        points = np.asarray(json.loads(params["points"][0]),dtype=float)
        if points.ndim!=2 or points.shape[1]!=2 or not 0<len(points)<=512 or not np.isfinite(points).all() or np.any(np.abs(points)>[180,85]):
            raise ValueError("Invalid city coordinates")
        values=sample(files_for(cycle,hour,"temperature"),cycle,hour,points[:,0],points[:,1])
        result=[round(float(v),1) if np.isfinite(v) else None for v in values]
    elif route == "/forecast-wind":
        west, south, east, north = (float(params.get(k, [v])[0]) for k, v in
                                    zip(("west", "south", "east", "north"), (-180, -85, 180, 85)))
        if not (-180 <= west < east <= 180 and -85 <= south < north <= 85):
            raise ValueError("风场范围无效")
        width = max(2, min(160, int(np.ceil((east-west) / 0.25))))
        height = max(2, min(96, int(np.ceil((north-south) / 0.25))))
        lon = (west + (np.arange(width)+0.5)*(east-west)/width)[None, :]
        lat = (north - (np.arange(height)+0.5)*(north-south)/height)[:, None]
        result = dict(available=True, width=width, height=height,
                      west=west, east=east, north=north, south=south)
        for key in ("u", "v"):
            values = sample(files_for(cycle, hour, "wind_"+key), cycle, hour, lon, lat, interpolate=True)
            result[key] = np.where(np.isfinite(values), values.round(3), None).tolist()
    else:
        lon, lat = (np.asarray(float(params[k][0])) for k in ("lon", "lat"))
        if not (-180 <= lon <= 180 and -85 <= lat <= 85):
            raise ValueError("坐标超出范围")
        result = {}
        for name in FIELDS:
            value = sample(files_for(cycle, hour, name), cycle, hour, lon, lat)
            result[name] = float(value) if np.isfinite(value) else None
    return "application/json", json.dumps(result, allow_nan=False).encode()
