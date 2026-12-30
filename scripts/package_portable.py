"""Build a private Windows x64 snapshot. Keep it out of public Releases."""
from datetime import datetime, timedelta, timezone
from hashlib import file_digest
from io import BytesIO
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image
import rasterio

from scripts import batch, package_offline, transfer
from frontend import history_package

ROOT = package_offline.ROOT
PREFIX = "Weather-Intranet/"
APP = PREFIX + "app/"
RUNTIME = APP + "runtime/"
QUICK_START = ROOT / "从这里开始"


def publish_quick_start():
    """Keep private files separate from GitHub release assets."""
    QUICK_START.mkdir(exist_ok=True)
    launcher = QUICK_START / "01 双击看天气（联网版）.bat"
    script = """@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0.."
if not exist "联网版\\启动联网版.bat" (
    echo 请从原来的「从这里开始」文件夹启动。请勿单独移动本文件。
    pause
    exit /b 1
)
call "联网版\\启动联网版.bat" "%~1"
exit /b %errorlevel%
"""
    with TemporaryDirectory(dir=QUICK_START) as tmp:
        folder = Path(tmp)
        (folder / launcher.name).write_text(script, encoding="utf8", newline="\r\n")
        os.replace(folder / launcher.name, launcher)
    return QUICK_START


def runtime(out):
    if platform.machine().lower() not in ("amd64", "x86_64") or sys.platform != "win32" or sys.version_info[:2] != (3, 14):
        raise RuntimeError("请在 Windows x64 上用 Python 3.14 构建。")
    base = Path(sys.base_prefix)
    for name in ("python.exe", "python314.dll", "python3.dll", "vcruntime140.dll",
                 "vcruntime140_1.dll", "LICENSE.txt"):
        out.write(base / name, RUNTIME + name)
    for path in sorted((base / "DLLs").iterdir()):
        if path.suffix in (".dll", ".pyd") and not path.name.startswith(("_test", "_ctypes_test", "_tkinter", "tk86", "tcl86")):
            out.write(path, RUNTIME + path.name)
    # Do not copy the developer virtualenv, launcher paths or site customizations.
    stdlib = BytesIO()
    with ZipFile(stdlib, "w") as lib:
        for entry in sorted((base / "Lib").iterdir()):
            if entry.stem not in sys.stdlib_module_names or entry.stem in {"venv", "ensurepip", "tkinter", "idlelib", "test"}:
                continue
            for file in sorted(entry.rglob("*.py")) if entry.is_dir() else [entry]:
                if file.suffix == ".py":
                    lib.write(file, file.relative_to(base / "Lib").as_posix())
    out.writestr(RUNTIME + "python314.zip", stdlib.getvalue())
    out.writestr(RUNTIME + "python314._pth", "python314.zip\n.\npackages\n..\n")
    versions = dict(line.split("==") for line in (ROOT / "requirements-runtime.txt").read_text().splitlines() if "==" in line)
    for package in versions:
        tag = "cp314-cp314-win_amd64" if package in ("numpy", "pillow", "rasterio") else "py3-none-any"
        path = ROOT / "wheelhouse" / f"{package}-{versions[package]}-{tag}.whl"
        with ZipFile(path) as wheel:
            for name in wheel.namelist():
                parts = PurePosixPath(name).parts
                if name.startswith("/") or ".." in parts or "\\" in name or ":" in name:
                    raise ValueError(name)
                if not name.endswith("/") and not {"tests", "__pycache__"}.intersection(parts):
                    out.writestr(RUNTIME + "packages/" + name, wheel.read(name))


def beijing(stamp):
    return datetime.fromisoformat(stamp).astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")


def snapshot(out):
    data = ROOT / "data"
    manifest = json.loads((data / "manifest.json").read_bytes())
    cycle = manifest["latest_cycle"]
    init = datetime.fromisoformat(cycle["init_utc"])
    if manifest.get("sample") or init.strftime("%Y%m%d_%H") != cycle["key"]:
        raise ValueError("预报清单与起报时间不符")
    prefix = APP + "offline-data/"
    for name in batch.names(cycle["key"]):
        path = data / "raw" / name
        hour = int(path.stem[-3:])
        with rasterio.open(path) as dataset:
            tags = dataset.tags(1)
            if (int(tags["GRIB_REF_TIME"]) != init.timestamp() or
                    int(tags["GRIB_VALID_TIME"]) != (init + timedelta(hours=hour)).timestamp()):
                raise ValueError(name)
        out.write(path, prefix + "raw/" + name)
    manifest.update(all_cycles=[cycle["key"]], cycle_count=1)
    out.writestr(prefix + "manifest.json", json.dumps(manifest))
    catalog = json.loads((data / "satellite/index.json").read_bytes())
    for name in transfer.image_names(catalog):
        path = data / "satellite" / name
        with Image.open(path, formats=["WEBP"]) as frame:
            frame.load()
        out.write(path, prefix + "satellite/" + name)
    out.writestr(prefix + "satellite/index.json", json.dumps(catalog))
    out.writestr(prefix + "inbox/", b"")
    past = []
    for folder in sorted((data / "history").glob("*/*")):
        key = folder.parent.name
        if not re.fullmatch(r"[0-9]{8}_(00|06|12|18)", key) or not re.fullmatch("[1-6]", folder.name):
            continue
        start = datetime.strptime(key, "%Y%m%d_%H").replace(tzinfo=timezone.utc)
        valid = start + timedelta(hours=int(folder.name))
        for field in history_package.LEVELS:
            name = history_package.filename(field, key, int(folder.name))
            history_package.verify_grid(folder / name, field, start, valid)
            out.write(folder / name, prefix + f"history/{key}/{folder.name}/{name}")
        past.append(valid)
    return (f"GFS 预报    {beijing(cycle['init_utc'])} 起报，至 {beijing(cycle['end_utc'])}，"
            f"共 {len(cycle['available_hours'])} 个时次。\n"
            f"本机已下载的历史预报另有 {len(past)} 个时次。\n"
            f"卫星观测    {beijing(catalog['frames'][0]['time'])} 至 "
            f"{beijing(catalog['frames'][-1]['time'])}，共 {len(catalog['frames'])} 帧。")


def launchers(out, dates):
    for title, mode in (("启动天气地图", ""), ("共享给同事", "--share")):
        bat = f"""@echo off
setlocal
chcp 65001 >nul
title 天气地图 - {title}
cd /d "%~dp0app" || goto failed
set "PROJ_NETWORK=OFF"
set "OPEN="
if "%~1"=="--no-open" set "OPEN=--no-open"
"runtime\\python.exe" -B -X utf8 -m scripts.portable {mode} %OPEN%
if not errorlevel 1 exit /b 0
:failed
echo 请完整解压至本机可写文件夹，再从解压目录启动。请勿直接在压缩包内运行。
pause
exit /b 1
"""
        out.writestr(PREFIX + title + ".bat", bat.replace("\n", "\r\n"))
    guide = (ROOT / "deploy/offline/portable.txt").read_text(encoding="utf8").replace("{dates}", dates)
    out.writestr(PREFIX + "先读我.txt", guide.replace("\n", "\r\n").encode("utf-8-sig"))


def build():
    dist = publish_quick_start()
    target = dist / "02 拷到公司再解压（内网版）.zip"
    with TemporaryDirectory(dir=dist) as tmp:
        path = Path(tmp) / target.name
        with ZipFile(path, "w", ZIP_DEFLATED, compresslevel=2) as out:
            out.writestr(APP + "OFFLINE_ONLY", "Private intranet runtime\n")
            for src in package_offline.distribution_files():
                name = src.relative_to(ROOT).as_posix()
                if name.startswith(("frontend/", "styles/")) or name in (
                    "config.py", "LICENSE", "NOTICE.md", "scripts/__init__.py", "scripts/batch.py",
                    "scripts/gfs_downloader.py", "scripts/update_satellite.py", "scripts/weather_http.py",
                    "scripts/transfer.py", "scripts/generate_manifest.py", "deploy/offline/settings.example.json",
                    "docs/OFFLINE.md", "deploy/offline/nginx.conf.example",
                ):
                    if name == "frontend/index.html":
                        out.writestr(APP + name, src.read_text(encoding="utf8").replace("127.0.0.1:8888", "127.0.0.1:8891"))
                    else:
                        out.write(src, APP + name)
            out.write(ROOT / "scripts/portable.py", APP + "scripts/portable.py")
            runtime(out)
            dates = snapshot(out)
            launchers(out, dates)
        with ZipFile(path) as bundle:
            if len(bundle.namelist()) != len(set(bundle.namelist())) or bundle.testzip():
                raise ValueError("生成的压缩包未通过校验")
            print(dates, len(bundle.namelist()), sum(f.file_size for f in bundle.infolist()), flush=True)
        os.replace(path, target)
    with target.open("rb") as stream:
        print(target, target.stat().st_size, file_digest(stream, "sha256").hexdigest())


if __name__ == "__main__":
    build()
