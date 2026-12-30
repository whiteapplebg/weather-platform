import hashlib
import os
import posixpath
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from zipfile import ZipFile

from scripts import package_release


class ReleaseTests(TestCase):
    @skipUnless(os.name == "nt", "Windows batch launchers")
    def test_offline_launchers_explain_missing_wheels(self):
        with TemporaryDirectory() as temp:
            dist = Path(temp)
            with ZipFile(package_release.package_offline.build(dist)) as archive:
                for path in archive.namelist():
                    if path.endswith(".bat"):
                        archive.extract(path, dist)
            for name in ("启动内网版.bat", "部署内网版.bat"):
                result = subprocess.run(
                    ["cmd.exe", "/d", "/c", name, "--install-only"],
                    cwd=dist / "weather-platform-offline" / "内网版", capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn("缺少 wheelhouse", result.stdout.decode("utf8"))
                self.assertIn("准备离线依赖", result.stdout.decode("utf8"))

    def test_release_contents_and_checksums(self):
        with TemporaryDirectory() as temp:
            dist = package_release.build(Path(temp))
            checksums = (dist / "SHA256SUMS.txt").read_text(encoding="ascii")
            expected = {name: digest for digest, name in
                        (line.split() for line in checksums.splitlines())}
            self.assertEqual(set(expected), {"weather-platform.zip", "weather-platform-offline.zip"})
            for name, digest in expected.items():
                with (dist / name).open("rb") as source:
                    self.assertEqual(hashlib.file_digest(source, "sha256").hexdigest(), digest)
                prefix = Path(name).stem + "/"
                offline = "offline" in name
                with ZipFile(dist / name) as archive:
                    self.assertTrue(all(path.startswith(prefix) for path in archive.namelist()))
                    files = {path.removeprefix(prefix) for path in archive.namelist()}
                    self.assertEqual(len(files), len(archive.namelist()))
                    self.assertEqual("OFFLINE_ONLY" in files, offline)
                    for module in ("gfs_downloader", "update_satellite", "weather_http"):
                        self.assertIn(f"scripts/{module}.py", files)
                    self.assertEqual("内网版/准备离线依赖.bat" in files, offline)
                    for path in ("联网版/启动联网版.bat", "联网版/下载数据.bat", "联网版/制作内网数据包.bat",
                                 "联网版/准备离线依赖.bat", "scripts/prepare_delivery.py"):
                        self.assertEqual(path in files, not offline, path)
                    for path in ("内网版/启动内网版.bat", "内网版/部署内网版.bat", "内网版/打开收件箱.bat",
                                 "scripts/offline.bat", "deploy/offline/register-task.ps1"):
                        self.assertEqual(path in files, offline, path)
                    self.assertFalse(any(path.startswith("联网版/" if offline else "内网版/") for path in files))
                    for path in ("docs/OFFLINE.md",
                                 "frontend/atlas/roads.sqlite", "frontend/leaflet/dist/leaflet.js",
                                 "examples/recorded/manifest.json", "requirements-runtime.txt"):
                        self.assertIn(path, files)
                    self.assertEqual(sum(path.endswith(".grib2") for path in files), 14)
                    self.assertEqual(sum(path.startswith("frontend/atlas/relief/") for path in files), 85)
                    self.assertIn("127.0.0.1:" + ("8891" if offline else "8888"),
                                  archive.read(prefix+"frontend/index.html").decode())
                    for path in files:
                        self.assertFalse(set(Path(path).parts) & {
                            "data", "offline-data", "wheelhouse", "logs", "forecast-cache", ".env",
                            "RESUME.md", "offline-settings.json", "__pycache__", ".venv", ".venv-offline"
                        }, path)
                        if path.endswith(".md"):
                            doc = archive.read(prefix+path).decode("utf8")
                            for link in re.findall(r"\]\(([^)]+)\)", doc):
                                target = link.split("#", 1)[0]
                                if target and "://" not in target:
                                    local = posixpath.normpath(posixpath.join(posixpath.dirname(path), target))
                                    self.assertIn(local, files, f"{path} links to {link}")
