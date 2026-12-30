"""Build the intranet distribution from an allowlist, never from live data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import os

ROOT = Path(__file__).resolve().parents[1]


def distribution_files(*, offline=True):
    files = [ROOT / name for name in (
        "config.py", "requirements-runtime.txt",
        "scripts/gfs_downloader.py", "scripts/update_satellite.py", "scripts/weather_http.py",
        "LICENSE", "NOTICE.md", "docs/OFFLINE.md",
        "scripts/__init__.py", "scripts/transfer.py", "scripts/batch.py",
        "scripts/generate_manifest.py", "frontend/paths.py", "frontend/updates.py",
        "frontend/proxy_server.py", "frontend/forecast.py", "frontend/history.py", "frontend/history_package.py",
        "frontend/index.html", "frontend/weather-map.css", "frontend/map-details.js",
        "examples/recorded/manifest.json",
    )]
    if offline:
        files.extend(ROOT / name for name in (
            "内网版/启动内网版.bat", "内网版/部署内网版.bat", "内网版/打开收件箱.bat",
            "内网版/使用说明.txt", "scripts/offline.bat", "deploy/offline/nginx.conf.example",
            "deploy/offline/register-task.ps1", "deploy/offline/settings.example.json",
        ))
    for pattern in ("frontend/atlas/world.json","frontend/atlas/roads.sqlite","frontend/atlas/relief/**/*.webp",
                    "frontend/leaflet/LICENSE","frontend/leaflet/dist/leaflet.css","frontend/leaflet/dist/leaflet.js",
                    "frontend/leaflet/dist/images/*.png",
                    "styles/*_sld.xml","examples/recorded/raw/gfs_*_20261208_06_f02[47].grib2",
                    "examples/recorded/satellite/index.json","examples/recorded/satellite/blue_20261209T120000Z.webp",
                    "examples/recorded/satellite/blue_20261209T150000Z.webp"):
        matches = list(ROOT.glob(pattern))
        if not matches:
            raise FileNotFoundError(pattern)
        files.extend(matches)
    return files


def build(dist=ROOT / "dist"):
    files = distribution_files()
    dist.mkdir(exist_ok=True)
    target = dist / "weather-platform-offline.zip"
    prefix = "weather-platform-offline/"
    with TemporaryDirectory(dir=dist) as temp:
        archive = Path(temp)/target.name
        with ZipFile(archive,"w",ZIP_DEFLATED,compresslevel=4) as z:
            z.write(ROOT / "联网版/准备离线依赖.bat", prefix + "内网版/准备离线依赖.bat")
            z.writestr(prefix+"OFFLINE_ONLY","Intranet runtime only. See docs/OFFLINE.md\n")
            z.writestr(prefix+"README.md", (
                "# 天气地图 · 内网版\n\n"
                "1. 完整解压，安装 Python 3.14 64 位，包含启动器和 pip。只需这个内网包。\n"
                "2. 双击 **内网版/准备离线依赖.bat**。若服务器不能安装联网依赖，可在联网电脑解压同一个包执行此步，再把生成的 wheelhouse 复制至服务器项目根目录。\n"
                "3. 双击 **内网版/启动内网版.bat**，等待浏览器打开，保持命令窗口运行。"
                "也可手动打开 [本机地图](http://127.0.0.1:8891/)。首次显示历史样例。\n\n"
                "4. 服务器允许出网时，在本机网页点 **更新 / 导入 → 自动更新预报和卫星**。默认关闭。断网时可选择天气 ZIP 导入。\n\n"
                "5. 按时段下载时，在服务器本机网页点 **历史预报**，选择北京时间起止整点，再点 **下载并加载所选时段**。不需要开启自动更新。\n\n"
                "6. 需要断网查看详细街道或搜索建筑时，选定区域并请 IT 按 [离线街道地图快速上手](docs/OFFLINE.md#离线街道地图快速上手) 操作。安装包不含大型地图和搜索库。\n\n"
                "员工访问和故障排查见 [内网部署指南](docs/OFFLINE.md)。\n"
            ))
            for path in sorted(files):
                name = path.relative_to(ROOT).as_posix()
                if name == "frontend/index.html":
                    z.writestr(prefix+name,path.read_text(encoding="utf8").replace("127.0.0.1:8888","127.0.0.1:8891"))
                else:
                    z.write(path,prefix+name)
        os.replace(archive,target)
    return target


if __name__ == "__main__":
    print(build())
