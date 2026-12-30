"""Cache and combine time-matched EUMETSAT Geo Ring imagery for offline playback."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time
import xml.etree.ElementTree as ET

import numpy as np
from PIL import Image
if not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frontend.paths import DATA, weather_access
from scripts.weather_http import open_weather

ROOT = DATA / "satellite"
SERVICE = "https://view.eumetsat.int/geoserver/mumi/ows"
LAYERS = ("wideareacoverage_rgb_natural", "worldcloudmap_ir108")
WIDTH, HEIGHT = 4096, 3176
BOUNDS = [[-80, -180], [80, 180]]


def atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def available_times():
    with open_weather(SERVICE, params=dict(service="WMS", request="GetCapabilities")) as response:
        catalog = ET.fromstring(response.read())
    catalogs = []
    for layer in catalog.findall(".//{*}Layer"):
        name = layer.findtext("{*}Name", "").split(":")[-1]
        if name not in LAYERS:
            continue
        times = set()
        dim = layer.find("{*}Dimension[@name='time']")
        for interval in dim.text.strip().split(","):
            parts = interval.split("/")
            start = datetime.fromisoformat(parts[0])
            if len(parts)==1:
                times.add(start)
            elif parts[-1]=="PT3H":
                end = datetime.fromisoformat(parts[1])
                times.update(t for i in range(7) if (t:=end-timedelta(hours=3*i)) >= start)
        catalogs.append(times)
    if len(catalogs)!=2:
        raise ValueError("Missing Geo Ring layer")
    stamps = sorted(set.intersection(*catalogs))[-7:]
    if len(stamps)<2:
        raise ValueError("Insufficient matched satellite frames")
    return stamps


def observe(layer, stamp):
    with open_weather(SERVICE, params=dict(service="WMS", request="GetMap", version="1.1.1",
        layers="mumi:"+layer, styles="", srs="EPSG:3857",bbox="-20037508.34,-15538711.10,20037508.34,15538711.10",
        width=WIDTH,height=HEIGHT,format="image/png",transparent="true",time=stamp.isoformat().replace("+00:00","Z")),timeout=120) as response:
        pixels = response.read()
    with Image.open(BytesIO(pixels)) as im:
        if im.size != (WIDTH,HEIGHT):
            raise ValueError("Unexpected satellite image size")
        rgba = np.asarray(im.convert("RGBA"))
        if rgba[:,:,3].max()==0 or rgba[:,:,0].min()==rgba[:,:,0].max():
            raise ValueError("Empty satellite observation")
        return rgba


def build(stamp):
    name = stamp.strftime("blue_%Y%m%dT%H%M%SZ.webp")
    if not (ROOT/name).is_file():
        rgb = observe(LAYERS[0],stamp)
        ir = observe(LAYERS[1],stamp)
        # Approximate solar elevation at each projected pixel for twilight blending.
        lat = np.arctan(np.sinh(np.linspace(1,-1,HEIGHT,endpoint=False)[:,None]*np.arcsinh(np.tan(np.deg2rad(80)))))
        decl = np.deg2rad(23.44)*np.sin(2*np.pi*(stamp.timetuple().tm_yday-81)/365.25)
        angle = np.deg2rad(np.arange(WIDTH)*360/WIDTH - 180 + 15*(stamp.hour-12))
        sun = np.sin(lat)*np.sin(decl) + np.cos(lat)*np.cos(decl)*np.cos(angle)
        day = np.clip((sun-0.02)/0.20,0,1).astype("float32")
        # Neutral bright features in the natural-colour composite are emphasised.
        visible = np.interp(rgb[:,:,:3].min(axis=2),[14,55,130,220,255],[0,15,110,240,255])
        infrared = np.interp(ir[:,:,0],[35,80,125,180,240,255],[0,8,65,163,249,255])
        wvis = day*(rgb[:,:,3]/255)
        wir = (1-wvis)*(ir[:,:,3]/255)
        alpha = np.clip(visible*wvis + infrared*wir,0,255).astype("uint8")
        image = Image.new("RGBA",(WIDTH,HEIGHT),(248,249,251,255))
        image.putalpha(Image.fromarray(alpha))
        buf=BytesIO()
        image.save(buf,format="WEBP",lossless=True,method=2)
        atomic(ROOT/name,buf.getvalue())
    return dict(time=stamp.isoformat().replace("+00:00","Z"),file=name)


def update(progress=None, *, prune=True):
    ROOT.mkdir(parents=True,exist_ok=True)
    times = available_times()
    frames = []
    with ThreadPoolExecutor(2) as pool:
        for frame in pool.map(build, times):
            frames.append(frame)
            if progress:
                progress("合成卫星影像", len(frames), len(times))
    catalog=dict(product="EUMETSAT_GeoRing_DayNight", bounds=BOUNDS,frames=frames)
    index = ROOT/"index.json"
    if index.exists():
        prior = json.loads(index.read_bytes())
        previous = prior.get("frames", [])
        if previous and not prior.get("sample") and previous[-1]["time"] > frames[-1]["time"]:
            raise ValueError("卫星资料早于本机已有观测")
    if not weather_access():
        raise RuntimeError("已关闭联网更新")
    atomic(index,json.dumps(catalog).encode())
    if not prune:
        return catalog
    keep={f["file"] for f in frames}
    for path in ROOT.glob("blue_*.webp"):
        if path.name not in keep and path.stat().st_mtime < time()-86400:
            path.unlink(missing_ok=True)
    print("EUMETSAT:",frames[0]["time"],"through",frames[-1]["time"])
    return catalog


if __name__=="__main__":
    update()
