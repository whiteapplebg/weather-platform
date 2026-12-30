#!/usr/bin/env python3
"""Local HTTP service for forecast grids, satellite imagery and map assets."""

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import urllib.request
import urllib.parse
import json
import os
import hashlib
import gzip
import re
import socket
import sqlite3
import sys
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import zlib
from contextlib import closing
from datetime import datetime, timedelta, timezone
from tempfile import TemporaryDirectory, NamedTemporaryFile
from zipfile import BadZipFile, ZipFile
import shutil


from functools import lru_cache
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frontend import forecast, history, history_package, updates
from frontend.paths import OFFLINE

update_job = updates.UpdateJob()
offline_options = {}


def read_offline_options(path):
    options = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    # Only paths routed by the company's same-origin gateway are accepted.
    tiles = options.get("street_tiles", "")
    search = options.get("search_url", "")
    if tiles and (not re.fullmatch(r"/tiles/[A-Za-z0-9_./{}-]+", tiles)
                  or ".." in tiles or not all(k in tiles for k in ("{z}","{x}","{y}"))):
        raise ValueError("street_tiles 必须是 /tiles/ 下包含 {z}/{x}/{y} 的内网路径")
    if search and (not re.fullmatch(r"/geocode/[A-Za-z0-9_/-]*", search)):
        raise ValueError("search_url 必须是 /geocode/ 下的内网路径")
    history_download = options.get("allow_history_download", True)
    if type(history_download) is not bool:
        raise ValueError("allow_history_download 必须为 true 或 false")
    return {"street_tiles":tiles, "search_url":search, "allow_history_download":history_download}


class WeatherServer(ThreadingHTTPServer):
    # Panning and scrubbing can replace many tile connections in one burst.
    request_queue_size = 128

    def server_bind(self):
        if os.name == "nt":
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def service_identity():
    # Distinguish the running backend, checkout, and dataset without exposing paths.
    return {"service":"weather-platform", "build":BACKEND_BUILD,
            "instance":hashlib.sha256(os.fsencode(forecast.DATA.resolve())).hexdigest()[:16],
            "mode":"offline" if OFFLINE else ("local" if forecast.DATA == forecast.ROOT / "data" else "demo")}


BACKEND_BUILD = hashlib.sha256(b"".join(
    (forecast.ROOT / "frontend" / name).read_bytes()
    for name in ("proxy_server.py","history.py","history_package.py","forecast.py","updates.py","paths.py")
)).hexdigest()[:16]


@lru_cache(maxsize=12)
def static_body(path, stamp, compressed):
    with open(path, "rb") as stream:
        raw = stream.read()
    return gzip.compress(raw, compresslevel=1) if compressed else raw


def send_static_file(self, path, content_type, cache_control="public, max-age=86400"):
    compressed = content_type == "application/json" and "gzip" in self.headers.get("Accept-Encoding", "").lower()
    try:
        raw = static_body(path, os.stat(path).st_mtime_ns, compressed)
    except FileNotFoundError:
        body = json.dumps({'error': os.path.basename(path) + ' not found'}).encode('utf-8')
        self.send_response(404)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)
        return
    self.send_response(200)
    self.send_header("Vary", "Accept-Encoding")
    if compressed:
        self.send_header("Content-Encoding", "gzip")
    self.send_header('Content-Type', content_type)
    self.send_header('Access-Control-Allow-Origin', '*')
    self.send_header('Cache-Control', cache_control)
    self.send_header('Content-Length', len(raw))
    self.end_headers()
    self.wfile.write(raw)


class ProxyHandler(SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(os.path.abspath(__file__)), **kwargs)

    def local_console(self):
        return (self.client_address[0] == "127.0.0.1" and
                bool(re.fullmatch(r"(127\.0\.0\.1|localhost)(:\d+)?", self.headers.get("Host","")))
                and not any(self.headers.get(k) for k in ("Forwarded","X-Forwarded-For","X-Real-IP")))

    def can_download_history(self):
        return self.local_console() and offline_options.get("allow_history_download", True)

    def log_message(self, fmt, *args):
        if OFFLINE:
            logging.info("%s %s %s", self.command, getattr(self,"path","").split("?")[0], args[1] if len(args)>1 else "-")
        else:
            super().log_message(fmt,*args)

    def json_reply(self, value, status=200):
        body=json.dumps(value,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if OFFLINE and self.path == "/import-file":
            return self.receive_package()
        action = "/import" if OFFLINE else "/update"
        if self.path not in ("/history-frame", action):
            return self.send_error(404)
        if self.headers.get("Origin") and urllib.parse.urlsplit(self.headers["Origin"]).netloc!=self.headers.get("Host"):
            return self.send_error(403)
        try:
            size=int(self.headers.get("Content-Length",0))
            if not 0<size<=256 or self.headers.get_content_type()!="application/json":
                return self.send_error(400)
            payload=json.loads(self.rfile.read(size))
            if self.path == action:
                host = self.headers.get("Host", "")
                if (service_identity()["mode"] == "demo" or not self.local_console() or
                        self.headers.get("Origin") != "http://" + host):
                    return self.json_reply({"error":"仅服务器本机允许管理数据。"},403)
                if OFFLINE and isinstance(payload, dict) and set(payload) == {"automatic"}:
                    return self.json_reply(update_job.automatic(payload["automatic"]), 202)
                if payload not in ({"product":"forecast"}, {"product":"satellite"}):
                    return self.json_reply({"error":"不支持的更新类型。"},400)
                return self.json_reply(update_job.start(payload["product"]),202)
            stamp=payload["time"]
            requested = payload.get("download", False)
            if type(requested) is not bool:
                return self.json_reply({"error":"无效的下载选项。"},400)
            if OFFLINE and requested and (not self.can_download_history() or
                    self.headers.get("Origin") != "http://" + self.headers.get("Host", "")):
                return self.json_reply({"error":"只有获准联网的服务器本机管理页可以下载历史预报。"},403)
            try:
                allow = not OFFLINE or requested
                frame=history.frame(forecast.DATA,stamp,forecast.LEVELS,allow_download=allow)
            except history.MissingHour:
                if not (OFFLINE and payload.get("inbox") is True and self.local_console()
                        and self.headers.get("Origin") == "http://" + self.headers.get("Host", "")):
                    raise
                history_package.receive(forecast.DATA,stamp)
                frame=history.frame(forecast.DATA,stamp,forecast.LEVELS,allow_download=False)
        except history.MissingHour as exc:
            return self.json_reply({"missing":True, "error":str(exc)},422)
        except (BadZipFile, AttributeError):
            return self.json_reply({"error":"请检查收件箱内的 history.zip 文件。"},422)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            return self.json_reply({"error":str(exc)},422)
        self.json_reply(frame)

    def receive_package(self):
        if (not self.local_console() or self.headers.get("Origin") != "http://" + self.headers.get("Host", "")):
            return self.send_error(403)
        tmp = None
        try:
            size = int(self.headers.get("Content-Length", 0))
            if (self.headers.get_content_type() != "application/zip" or self.headers.get("Transfer-Encoding")
                    or not 0 < size <= 4 * 1024**3):
                raise ValueError("请选择不超过 4 GB 的天气 ZIP 包。")
            if update_job.snapshot()["status"] == "running":
                raise ValueError("请等待上一个导入任务完成。")
            with NamedTemporaryFile(dir=forecast.DATA, suffix=".part", delete=False) as stream:
                tmp = Path(stream.name)
                while size:
                    chunk = self.rfile.read(min(size, 1024**2))
                    if not chunk:
                        raise ValueError("数据包传输不完整。")
                    stream.write(chunk)
                    size -= len(chunk)
            with ZipFile(tmp) as archive:
                markers = {"history.json":"history","batch.json":"forecast","index.json":"satellite"}
                products = [markers[n] for n in archive.namelist() if n in markers]
                if len(products) != 1:
                    raise ValueError("请选择联网版生成的预报、卫星或历史 ZIP。")
            job = update_job.start(products[0], tmp)
            tmp = None  # The worker now owns the temporary file.
            return self.json_reply(job, 202)
        except ValueError as exc:
            return self.json_reply({"error":str(exc)},422)
        except (OSError, BadZipFile):
            return self.json_reply({"error":"无法读取 ZIP。请检查文件完整性和可用磁盘空间。"},422)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    def do_GET(self):
        if self.path.startswith('/frontend/'):
            self.path = self.path[len('/frontend'):]
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path in ("/history.zip", "/gfs-batch.zip", "/satellite.zip"):
            if (not self.local_console() or service_identity()["mode"] == "demo"
                    or (OFFLINE and parsed.path != "/history.zip")):
                return self.send_error(403)
            params = urllib.parse.parse_qs(parsed.query)
            with TemporaryDirectory(dir=forecast.DATA) as folder:
                path = Path(folder) / parsed.path[1:]
                try:
                    if parsed.path == "/history.zip":
                        stamps = history_package.stamps_between(params["start"][0], params["end"][0])
                        history_package.write(path, forecast.DATA, stamps)
                    else:
                        from scripts import batch, transfer
                        if parsed.path == "/gfs-batch.zip":
                            batch.export_batch(path)
                        else:
                            transfer.export_satellite(path)
                except (KeyError, ValueError, OSError):
                    return self.json_reply({"error":"请先加载完整时段并检查磁盘空间。"},422)
                self.send_response(200)
                self.send_header("Content-Type","application/zip")
                self.send_header("Content-Disposition",f'attachment; filename="{path.name}"')
                self.send_header("Content-Length",str(path.stat().st_size))
                self.send_header("Cache-Control","no-store")
                self.end_headers()
                with path.open("rb") as stream:
                    shutil.copyfileobj(stream,self.wfile)
            return
        if parsed.path == ("/import" if OFFLINE else "/update"):
            if OFFLINE and not self.local_console():
                return self.send_error(403)
            return self.json_reply(update_job.snapshot())
        if parsed.path=="/roads":
            try:
                q=urllib.parse.parse_qs(parsed.query)
                w,s,e,n=(float(q[k][0]) for k in ("west","south","east","north"))
                zoom=int(q["zoom"][0])
                if not (-180<=w<e<=180 and -90<=s<n<=90 and 5<=zoom<=19):
                    raise ValueError("Invalid bounds")
                with closing(sqlite3.connect((forecast.ROOT/"frontend/atlas/roads.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
                    rows=db.execute("SELECT major,geom FROM bounds JOIN roads USING(id) WHERE east>=? AND west<=? AND north>=? AND south<=? AND zoom<=?",(w,e,s,n,zoom))
                    lines=[[major,json.loads(zlib.decompress(blob))] for major,blob in rows]
                return self.json_reply(lines)
            except (ValueError,KeyError,sqlite3.Error) as exc:
                return self.json_reply({"error":str(exc)},400)
        if parsed.path in ("/city-temperatures", "/forecast-tile", "/forecast-point", "/forecast-wind"):
            try:
                mime, body = forecast.response(parsed.path, urllib.parse.parse_qs(parsed.query))
            except (ValueError, KeyError, OSError) as error:
                self.json_reply({"error":str(error)},404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", len(body))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/runtime.json":
            if OFFLINE:
                return self.json_reply({**service_identity(), **offline_options, "online_points":False,
                                        "allow_history_download":self.can_download_history(),
                                        "update":update_job.snapshot() if self.local_console() else None})
            body = json.dumps({**service_identity(), "update": update_job.snapshot(), "street_tiles":os.getenv("WEATHER_STREET_TILES",""), "online_points": os.environ.get("WEATHER_ONLINE_POINTS") == "1"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", len(body))
            self.end_headers()
            self.wfile.write(body)
            return
        if re.fullmatch(r"/satellite/(index\.json|(?:(?:cpc|blue|sample_blue)_)?[0-9]{8}T[0-9]{6}Z\.webp)", parsed.path):
            path = forecast.DATA / parsed.path.lstrip("/")
            if not path.is_file():
                self.send_error(404)
                return
            send_static_file(self, path, "application/json" if path.suffix==".json" else "image/webp",
                             "no-store" if path.suffix==".json" else "public, max-age=86400")
            return
        if parsed.path == "/timeline-weather":
            if not OFFLINE and os.environ.get("WEATHER_ONLINE_POINTS") == "1":
                self.send_timeline_weather()
            else:
                self.send_error(404)
            return
        if self.path.startswith('/manifest.json'):
            self.send_manifest()
            return
        self.serve_asset()

    def do_HEAD(self):
        self.serve_asset(head=True)

    def serve_asset(self, head=False):
        path = urllib.parse.urlsplit(self.path).path
        if (path not in ("/","/index.html","/weather-map.css","/map-details.js")
                and not re.fullmatch(r"/(?:atlas|leaflet)/[A-Za-z0-9_./-]+\.(?:json|css|js|png|webp)",path)):
            self.send_error(404)
            return
        if ".." in path.split("/"):
            self.send_error(404)
            return
        if path in ("/","/index.html","/weather-map.css","/map-details.js","/atlas/world.json"):
            # Do not reuse a stale page or atlas across launches.
            del self.headers["If-Modified-Since"]
            self._fresh_asset=True
        if head:
            super().do_HEAD()
        else:
            super().do_GET()

    def end_headers(self):
        if OFFLINE:
            self.send_header("Content-Security-Policy", "default-src 'self'; connect-src 'self'; img-src 'self' data: blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")
            self.send_header("X-DNS-Prefetch-Control","off")
        if getattr(self,"_fresh_asset",False):
            self.send_header("Cache-Control","no-store")
            self._fresh_asset=False
        super().end_headers()

    def send_timeline_weather(self):
        """Return hourly historical/current/forecast values for a map point."""
        try:
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            latitude = float(query.get('lat', ['35'])[0])
            longitude = float(query.get('lon', ['105'])[0])
            requested_time = datetime.fromisoformat(query.get('time', [''])[0].replace('Z', '+00:00'))
            if requested_time.tzinfo is None:
                requested_time = requested_time.replace(tzinfo=timezone.utc)
            now = datetime.now(timezone.utc)
            variables = 'temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,surface_pressure'

            if requested_time < now - timedelta(hours=2):
                endpoint = 'https://archive-api.open-meteo.com/v1/archive'
                params = {
                    'latitude': latitude,
                    'longitude': longitude,
                    'start_date': requested_time.date().isoformat(),
                    'end_date': requested_time.date().isoformat(),
                    'hourly': variables,
                    'wind_speed_unit': 'ms',
                    'timezone': 'UTC',
                }
                source = '历史观测'
            else:
                endpoint = 'https://api.open-meteo.com/v1/forecast'
                params = {
                    'latitude': latitude,
                    'longitude': longitude,
                    'hourly': variables,
                    'wind_speed_unit': 'ms',
                    'past_days': 2,
                    'forecast_days': 5,
                    'timezone': 'UTC',
                }
                source = '实时/预报'

            url = f'{endpoint}?{urllib.parse.urlencode(params)}'
            with urllib.request.urlopen(url, timeout=20) as response:
                payload = json.loads(response.read().decode('utf-8'))

            hourly = payload.get('hourly', {})
            times = hourly.get('time', [])
            if not times:
                raise ValueError('hourly data is empty')
            target = requested_time.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:00')
            index = times.index(target)
            current = {
                'time': times[index],
                'temperature_2m': hourly.get('temperature_2m', [None])[index],
                'relative_humidity_2m': hourly.get('relative_humidity_2m', [None])[index],
                'precipitation': hourly.get('precipitation', [None])[index],
                'wind_speed_10m': hourly.get('wind_speed_10m', [None])[index],
                'surface_pressure': hourly.get('surface_pressure', [None])[index],
            }
            data = json.dumps({'source': source, 'current': current}).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Content-Length', len(data))
            self.end_headers()
            self.wfile.write(data)
        except Exception as error:
            data = json.dumps({'error': str(error)}).encode('utf-8')
            self.send_response(502)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Content-Length', len(data))
            self.end_headers()
            self.wfile.write(data)
    def send_manifest(self):
        """Serve the data manifest describing available forecast hours."""
        path = forecast.DATA / "manifest.json"
        if path.is_file():
            send_static_file(self, path, 'application/json', cache_control='no-store')
            return
        empty = json.dumps({
            'gfs_cycle': None,
            'min_hour': None,
            'max_hour': None,
            'available_hours': [],
            'variables': {}
        }).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', len(empty))
        self.end_headers()
        self.wfile.write(empty)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', '*')
        self.end_headers()

if __name__ == '__main__':
    if OFFLINE:
        offline_options = read_offline_options(forecast.ROOT / "offline-settings.json")
        (forecast.DATA/"inbox").mkdir(parents=True,exist_ok=True)
        logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s",
                            handlers=[RotatingFileHandler(forecast.DATA/"service.log", maxBytes=5_000_000,
                                                          backupCount=3,encoding="utf8")])
    PORT = int(os.getenv("WEATHER_OFFLINE_PORT","8891") if OFFLINE else os.getenv("WEATHER_PORT","8888"))
    import webbrowser
    url=f"http://127.0.0.1:{PORT}/"
    launch="--open" in sys.argv
    try:
        server=WeatherServer(("127.0.0.1",PORT),ProxyHandler)
    except OSError:
        if launch:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url+"runtime.json",timeout=3) as r:
                remote=json.load(r)
                if all(remote.get(k)==v for k,v in service_identity().items()):
                    webbrowser.open(url)
                    sys.exit(0)
                sys.exit(f"{url} 已被其他版本或其他项目占用，请关闭原启动窗口后重试。")
        raise
    print(f"天气地图 {url}",flush=True)
    if OFFLINE:
        logging.info("内网服务已启动 %s",url)
        update_job.resume()
    if launch:
        webbrowser.open(url)
    server.serve_forever()
