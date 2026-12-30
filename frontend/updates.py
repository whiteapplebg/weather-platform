"""One background download per map service. Only publish fully checked data."""
import json
import logging
from pathlib import Path
from threading import Lock, Thread, Timer
from shutil import disk_usage
from zipfile import BadZipFile
from frontend.paths import OFFLINE, AUTO_UPDATE, DATA


def download(product, progress):
    if OFFLINE and not AUTO_UPDATE.is_file():
        raise RuntimeError("已关闭联网更新")
    if product == "satellite":
        from scripts.update_satellite import update
        return update(progress, prune=False)["frames"][-1]["time"]

    from scripts import batch
    from scripts.gfs_downloader import GFSDataDownloader

    manifest = batch.DATA / "manifest.json"
    active = {}
    if manifest.exists():
        current = json.loads(manifest.read_bytes())
        if not current.get("sample"):
            active = current.get("latest_cycle") or {}
    # An automatic check must not regenerate all decoded grids every hour.
    key = active.get("key") if OFFLINE else None
    files = GFSDataDownloader().download_all_forecasts(progress=progress, fail_fast=True, active=key)
    if files == [] and key:
        return active["init_utc"]
    if not files:
        raise ValueError("Incomplete GFS download")
    cycle = "_".join(Path(files[0]).stem.split("_")[-3:-1])
    if active.get("key", "") > cycle:
        raise ValueError("Refusing to replace a newer local forecast")
    if OFFLINE and not AUTO_UPDATE.is_file():
        raise RuntimeError("已关闭联网更新")
    progress("校验预报时次并准备地图")
    batch.activate(cycle)
    return json.loads(manifest.read_bytes())["latest_cycle"]["init_utc"]


class UpdateJob:
    def __init__(self):
        self.lock = Lock()
        self.timer = None
        self.state = {"id": 0, "status": "idle"}

    def _schedule(self, delay):
        if self.timer:
            self.timer.cancel()
        self.timer = Timer(delay, self.resume)
        self.timer.daemon = True
        self.timer.start()

    def _queue_auto(self):
        if not OFFLINE or not AUTO_UPDATE.is_file():
            return
        if self.state["status"] == "running":
            if self.state["product"] != "auto":
                self._schedule(60)
            return
        self.state = {"id": self.state["id"] + 1, "product": "auto", "status": "running",
                      "message": "正在检查最新预报和卫星"}
        Thread(target=self._run, args=("auto",), daemon=True).start()

    def resume(self):
        with self.lock:
            self._queue_auto()

    def automatic(self, enabled):
        if not OFFLINE or type(enabled) is not bool:
            raise ValueError("无效的更新设置")
        with self.lock:
            if enabled:
                if self.state["status"] == "running" and self.state["product"] != "auto":
                    raise ValueError("请等待正在进行的导入完成。")
                AUTO_UPDATE.touch()
                self._queue_auto()
            else:
                AUTO_UPDATE.unlink(missing_ok=True)
                if self.timer:
                    self.timer.cancel()
        return self.snapshot()

    def _refresh(self):
        stamps = {}
        errors = []
        for product, title in (("forecast", "预报"), ("satellite", "卫星")):
            if not AUTO_UPDATE.is_file():
                return {"status":"failed", "message":"自动更新已关闭。", "times":stamps}
            if disk_usage(DATA).free < 4 * 1024**3:
                errors.append("可用空间不足 4 GB")
                break
            self._progress("正在检查" + title)
            try:
                stamps[product] = download(product, self._progress)
            except Exception:
                logging.exception("Automatic update failed for %s", product)
                errors.append(title + "更新失败")
        message = "、".join(errors)
        if errors:
            message += "。请检查网络、磁盘和 offline-data/service.log，稍后自动重试。"
        return {"status": "failed" if errors else "ready", "times":stamps, "message":message}

    def snapshot(self):
        with self.lock:
            return {**self.state, "automatic": OFFLINE and AUTO_UPDATE.is_file()}

    def start(self, product, upload=None):
        with self.lock:
            if (OFFLINE or upload) and self.state["status"] == "running":
                raise ValueError("请等待上一个任务完成。")
            if self.state["status"] != "running":
                self.state = {"id": self.state["id"] + 1, "product": product,
                              "status": "running", "message": "正在读取内网数据包" if OFFLINE else "正在查询最新可用数据"}
                Thread(target=self._run, args=(product,upload), daemon=True).start()
            return self.state.copy()

    def _progress(self, message, done=0, total=0):
        with self.lock:
            self.state.update(message=message, done=done, total=total)

    def _run(self, product, upload=None):
        try:
            if OFFLINE and product == "auto":
                result = self._refresh()
            elif OFFLINE and product == "history":
                from frontend import history_package, forecast
                frames = history_package.load_uploaded(forecast.DATA, upload, self._progress)
                result = {"status":"ready", "frames":frames}
            elif OFFLINE:
                from scripts.transfer import import_inbox
                stamp = import_inbox(product, self._progress, upload)
                result = {"status":"ready", "time":stamp}
            else:
                stamp = download(product, self._progress)
                result = {"status":"ready", "time":stamp}
        except ImportError:
            result = {"status": "failed", "message": "请检查内网运行依赖。" if OFFLINE else "缺少下载组件，请安装 requirements.txt 中的依赖。"}
        except Exception as error:
            logging.exception("Cannot update %s", product)
            message = "更新未完成，请检查网络、数据源及磁盘空间后重试。"
            if OFFLINE and product != "auto":
                name = {"satellite":"satellite.zip","forecast":"gfs-batch.zip","history":"history.zip"}[product]
                message = "导入失败，请检查 offline-data/service.log。"
                if isinstance(error, FileNotFoundError) and Path(error.filename or "").name == name:
                    message = f"未找到 {name}。请在联网版导出，复制到内网服务器的 offline-data/inbox/ 后重试，无需解压。"
                elif isinstance(error, BadZipFile):
                    message = f"{name} 无法读取或损坏。请等复制完成后重试，或重新导出。"
                elif isinstance(error, PermissionError):
                    message = "读写被拒绝，请检查 offline-data 目录的权限和文件占用情况。"
            result = {"status": "failed", "message": message}
        finally:
            if upload:
                try:
                    upload.unlink(missing_ok=True)
                except OSError:
                    logging.warning("无法清理临时导入包")
        with self.lock:
            self.state.update(result)
            if product == "auto" and OFFLINE and AUTO_UPDATE.is_file():
                self._schedule(3600 if result["status"] == "ready" else 900)
