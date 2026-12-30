"""Serve the bundled historical weather sample on localhost."""
import json

from frontend import forecast
from frontend.proxy_server import ProxyHandler, WeatherServer


def main():
    forecast.DATA = forecast.ROOT / "examples" / "recorded"
    info = json.loads((forecast.DATA / "manifest.json").read_bytes())
    forecast.prepare(info["latest_cycle"]["key"], info["available_hours"])
    with WeatherServer(("127.0.0.1", 8890), ProxyHandler) as server:
        print("离线样例 http://127.0.0.1:8890/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
