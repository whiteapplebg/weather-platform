"""Create one intranet handoff package on the connected machine."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from zipfile import ZipFile

from frontend import history_package, updates
from frontend.paths import DATA, OFFLINE, ROOT
from scripts import batch, transfer

OPTIONS = {
    "1": ("forecast", True, "下载最新预报并打包（风场、温度等六层）"),
    "2": ("satellite", True, "下载最新卫星影像并打包"),
    "3": ("forecast", False, "只打包联网版已有的预报"),
    "4": ("satellite", False, "只打包联网版已有的卫星影像"),
}


def destination(root):
    if (root / "内网版" / "启动内网版.bat").is_file():
        return root / "offline-data" / "inbox"
    return root / "联网版" / "导出包"


def progress(message, done=0, total=0):
    print(f"{message} {done}/{total}" if total else message, flush=True)


def prepare(product, refresh, directory):
    if OFFLINE:
        raise RuntimeError("只能在联网版制作数据包。")
    if refresh:
        updates.download(product, progress)
    directory.mkdir(parents=True, exist_ok=True)
    if product == "forecast":
        target = directory / "gfs-batch.zip"
        batch.export_batch(target)
        with ZipFile(target) as bundle:
            cycle = json.loads(bundle.read("batch.json"))["cycle"]
        stamp = datetime.strptime(cycle, "%Y%m%d_%H").replace(tzinfo=timezone.utc)
    else:
        target = directory / "satellite.zip"
        transfer.export_satellite(target)
        with ZipFile(target) as bundle:
            stamp = datetime.fromisoformat(json.loads(bundle.read("index.json"))["frames"][-1]["time"])
    return target, stamp.astimezone(timezone(timedelta(hours=8)))


def prepare_requested(folder):
    if OFFLINE:
        raise RuntimeError("请在联网电脑运行。")
    source = Path(input("将 history-request.json 拖到窗口并按回车  ").strip().strip('"'))
    if source.suffix.lower() != ".json" or source.stat().st_size > 1024*1024:
        raise ValueError("请选择内网页面导出的 JSON 清单。")
    stamps = json.loads(source.read_bytes())["utc"]
    if not isinstance(stamps, list) or not stamps or stamps != sorted(set(stamps)):
        raise ValueError("请重新导出缺失时次清单。")
    for stamp in stamps:
        if list(history_package.stamps_between(stamp,stamp)) != [stamp]:
            raise ValueError("清单含无效时次。")
    print(f"共 {len(stamps)} 个时次，UTC {stamps[0]} 至 {stamps[-1]}。已有资料将直接复用。")
    if input("输入 Y 确认获取资料并替换同名 history.zip  ").strip().lower() != "y":
        return
    def selected():
        for i, stamp in enumerate(stamps,1):
            print(f"[{i}/{len(stamps)}] {stamp} UTC", flush=True)
            yield stamp
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "history.zip"
    history_package.write(target, DATA, selected(), download=True)
    print("历史包已生成", target)
    print("将 history.zip 原样放入目标机收件箱，在本机管理页重新加载原时段。")


def main():
    folder = destination(ROOT)
    print("请勿与网页更新或其他下载任务同时运行。")
    print("输出目录", folder)
    for key, (_, _, title) in OPTIONS.items():
        print(key, title)
    print("5 按内网网页下载的缺失时次清单制作 history.zip")
    answer = input("输入数字并按回车，直接回车退出  ").strip()
    if answer == "5":
        try:
            prepare_requested(folder)
            return 0
        except Exception as error:
            print("未生成新历史包，已下载的时次可复用。请检查清单和 NOAA 归档。",error)
            return 1
    if not answer:
        return 0
    if answer not in OPTIONS:
        print("未选择有效操作，没有生成数据包。")
        return 1
    product, refresh, _ = OPTIONS[answer]
    forecast = product == "forecast"
    path = folder / ("gfs-batch.zip" if forecast else "satellite.zip")
    if path.exists() and input(f"{path.name} 已存在。成功后替换旧包？输入 Y 确认  ").strip().lower() != "y":
        print("已取消，保留旧包。")
        return 0
    try:
        print("正在处理，请等待完成提示…")
        target, stamp = prepare(product, refresh, folder)
    except Exception as error:
        print("未生成新包，请勿把旧包当作新资料。", error)
        print("检查联网版的数据是否齐全。已有资料不完整时，请用选项 1 或 2 重新下载。")
        return 1
    print("完成", target)
    print("预报起报时间" if forecast else "最新观测时间", stamp.strftime("%Y-%m-%d %H:%M 北京时间"))
    if folder == ROOT / "offline-data" / "inbox":
        print("本机内网版收件箱已就绪。")
    print("分机使用时，将上面的 ZIP 原样复制到目标电脑「内网版 → 打开收件箱」。")
    print("打开内网地图，点击「导入 → 选择 ZIP 并加载」。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
