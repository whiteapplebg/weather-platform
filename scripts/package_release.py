"""Build the two GitHub release assets and their checksums with the standard library."""
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
import os

from scripts import package_offline

ROOT = package_offline.ROOT


def build_online(dist):
    files = package_offline.distribution_files(offline=False)
    files.extend(ROOT / name for name in (
        "README.md", "README.zh-CN.md", "CONTRIBUTING.md", ".env.example", ".gitignore", ".gitattributes",
        "requirements.txt", "main.py", "联网版/启动联网版.bat", "联网版/下载数据.bat",
        "联网版/准备离线依赖.bat", "联网版/制作内网数据包.bat", "联网版/使用说明.txt",
        "docs/GUIDE.md", "docs/PUBLISH.md", "docs/forecast.jpg", "docs/history.jpg", "docs/satellite.jpg",
        "scripts/apply_styles.py", "scripts/data_lifecycle.py", "scripts/demo.py",
        "scripts/download_history.py", "scripts/geoserver_publisher.py",
        "scripts/grib_processor.py", "scripts/install_watchdog.py", "scripts/prepare_delivery.py",
    ))
    target = dist / "weather-platform.zip"
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=4) as archive:
        for path in sorted(files):
            archive.write(path, "weather-platform/" + path.relative_to(ROOT).as_posix())
    return target


def build(dist=ROOT / "dist"):
    dist.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dist) as tmp:
        staging = Path(tmp)
        packages = [build_online(staging), package_offline.build(staging)]
        sums = []
        for path in packages:
            with ZipFile(path) as archive:
                corrupt = archive.testzip()
                if corrupt:
                    raise ValueError(f"Corrupt entry in {path.name}: {corrupt}")
            with path.open("rb") as source:
                sums.append(f"{file_digest(source, 'sha256').hexdigest()}  {path.name}\n")
        checksums = staging / "SHA256SUMS.txt"
        checksums.write_text("".join(sums), encoding="ascii", newline="\n")
        for path in [*packages, checksums]:
            os.replace(path, dist / path.name)
    return dist


if __name__ == "__main__":
    print(build())
