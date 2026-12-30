"""Launcher for the standalone Windows intranet distribution."""
import argparse
from ipaddress import IPv4Address, IPv4Network
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import subprocess
import threading
import webbrowser
from contextlib import ExitStack

from frontend import proxy_server as server
from frontend.paths import DATA, OFFLINE, ROOT


NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def private_ip(value):
    try:
        address = IPv4Address(value)
    except ValueError:
        return False
    return any(address in network for network in NETWORKS)


class StaffServer(server.WeatherServer):
    def verify_request(self, request, client_address):
        return private_ip(client_address[0])


class StaffHandler(server.ProxyHandler):
    def local_console(self):
        return False


def choose_address():
    print("共享仅适用于获准使用的受信任内网。使用 HTTP，无登录认证。")
    print("允许访问的内网用户可以查看地图和查询数据，不能通过该入口导入。")
    exe = Path(os.environ["SystemRoot"]) / "System32" / "ipconfig.exe"
    output = subprocess.check_output([str(exe)]).decode("ascii", "ignore")
    addresses = sorted({ip for ip in re.findall(r"IPv4[^\r\n]*?:\s*([\d.]+)", output)
                        if private_ip(ip)})
    if len(addresses) == 1:
        return addresses[0]
    for i, address in enumerate(addresses, 1):
        print(f"  {i}    {address}")
    while True:
        choice = input("输入公司网卡编号或本机内网 IPv4 地址，直接回车取消共享  ").strip()
        if not choice:
            return None
        if choice in map(str, range(1, len(addresses) + 1)):
            return addresses[int(choice) - 1]
        if private_ip(choice):
            return choice
        print("请选择本机的 10.x、172.16–31.x 或 192.168.x 网卡。")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--share", action="store_true")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    if not OFFLINE or not (ROOT / "OFFLINE_ONLY").is_file():
        raise RuntimeError("缺少内网运行标记。请完整解压到新文件夹。")
    (DATA / "inbox").mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[RotatingFileHandler(DATA / "service.log", maxBytes=5000000,
                                                      backupCount=3, encoding="utf8")])
    server.offline_options = server.read_offline_options(ROOT / "offline-settings.json")
    port = int(os.getenv("WEATHER_OFFLINE_PORT", "8891"))
    if not 1 <= port <= 65535:
        raise ValueError("端口应为 1 到 65535。")
    url = f"http://127.0.0.1:{port}/"
    with ExitStack() as stack:
        local = stack.enter_context(server.WeatherServer(("127.0.0.1", port), server.ProxyHandler))
        address = choose_address() if args.share else None
        if address:
            staff = stack.enter_context(StaffServer((address, port), StaffHandler))
            threading.Thread(target=staff.serve_forever, daemon=True).start()
            stack.callback(staff.shutdown)
            print(f"同事访问地址    http://{address}:{port}/", flush=True)
        else:
            print("仅本机使用，未开启内网共享。")
        print(f"本机管理地址    {url}", flush=True)
        print("请保持此窗口开启。按 Ctrl+C 停止服务。", flush=True)
        server.update_job.resume()
        if not args.no_open:
            webbrowser.open(url)
        local.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, RuntimeError) as exc:
        print("启动失败", exc)
        print("请检查端口是否已被占用、所选网卡地址和目录写入权限。两个启动入口只需选一个。")
        raise SystemExit(1)
