"""Preload an inclusive range of past GFS valid hours, in Beijing time."""
import argparse
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError

from frontend import forecast, history

BEIJING = timezone(timedelta(hours=8))


def hours(start, end):
    first, last = (datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=BEIJING)
                   for s in (start, end))
    if first.minute or last.minute or first > last or last > datetime.now(BEIJING):
        raise ValueError("请按先后顺序输入已经过去的北京时间整点")
    return [first + timedelta(hours=i) for i in range((last-first)//timedelta(hours=1)+1)]


def main():
    parser = argparse.ArgumentParser(description="按北京时间下载历史预报，含起止整点")
    parser.add_argument("--start", required=True, help="YYYY-MM-DD HH:00")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD HH:00")
    parser.add_argument("--output", type=Path, default=forecast.DATA,
                        help="可指定一个空目录，单独准备待转移的 history 文件夹")
    args = parser.parse_args()
    try:
        times = hours(args.start, args.end)
    except ValueError as exc:
        parser.error(str(exc))
    for i, time in enumerate(times, 1):
        print(f"[{i}/{len(times)}] 北京时间 {time:%Y-%m-%d %H:%M}", flush=True)
        stamp = time.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")
        try:
            item = history.frame(args.output, stamp, forecast.LEVELS)
        except HTTPError as exc:
            parser.exit(1, f"NOAA 归档返回 HTTP {exc.code}，请检查时段和网络。已完成的时次可复用。\n")
        except (OSError, ValueError, KeyError) as exc:
            parser.exit(1, f"读取失败，已完成的时次可复用。{exc}\n")
        print(f"  {item['cycle']} UTC  f{item['hour']:03} 已就绪")


if __name__ == "__main__":
    main()
