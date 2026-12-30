"""
气象可视化平台 - 主程序
一键运行：下载 -> 处理 -> 发布
"""

import os
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from scripts.gfs_downloader import GFSDataDownloader
from scripts.grib_processor import GRIBProcessor
from scripts.geoserver_publisher import GeoServerPublisher
from scripts.batch import activate
from scripts.data_lifecycle import (
    find_all_cycles, find_latest_cycle, cycle_age_hours,
    cleanup_keep_only_latest
)


def print_header(title):
    """打印标题"""
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def show_data_status():
    """显示当前数据状态"""
    cycles = find_all_cycles()
    print(f"当前所有 GFS cycle: {cycles}")
    if cycles:
        latest = cycles[-1]
        age = cycle_age_hours(latest)
        print(f"最新 cycle: {latest} (距今 {age:.1f} 小时)")
        if age > 12:
            print(f"⚠ 数据已超过 12 小时，建议重新下载")


def run_full_pipeline():
    """下载并更新网页预报，再转换和发布 GeoServer 图层。"""
    downloaded = GFSDataDownloader().download_all_forecasts()
    if not downloaded:
        print("下载未完成，保留当前地图。")
        return False

    cycle = "_".join(Path(downloaded[0]).stem.split("_")[-3:-1])
    # 网页直接从已校验的 GFS 栅格读取，独立于 WMS 的发布进度。
    activate(cycle)
    print(f"网页预报已更新至 {cycle}", flush=True)
    with TemporaryDirectory(prefix="forecast-", dir=config.DATA_DIR) as staging:
        processor = GRIBProcessor()
        processor.output_dir = staging
        results = processor.process_all_variables(cycle)
        if not results or not all(all(fields.values()) for fields in results.values()):
            print("网页数据已更新；GeoTIFF 转换失败。")
            return False
        files = sorted(Path(staging).glob("*.tiff"))
        if not GeoServerPublisher().publish_all_layers([str(path) for path in files]):
            print("网页数据已更新；GeoServer 图层未全部同步。")
            return False
        for path in files:
            os.replace(path, Path(config.PROCESSED_DATA_DIR) / path.name)
    print(f"已发布 GFS {cycle}")
    return True


def main():
    """主函数 - 执行完整流程"""
    print_header("气象可视化平台 - 自动化数据处理")

    print(f"\n配置信息:")
    print(f"  GeoServer: {config.GEOSERVER_URL}")
    print(f"  工作区: {config.GEOSERVER_WORKSPACE}")
    print(f"  数据目录: {config.DATA_DIR}")

    # 显示当前数据状态
    print("\n[数据状态]")
    show_data_status()

    while True:
        print_header("请选择操作")
        print("""
  1. 下载最新 GFS 数据（支持断点续传）
  2. 处理 GRIB 数据为 GeoTIFF
  3. 发布图层到 GeoServer
  4. 执行完整流程 (下载 -> 处理 -> 发布)
  5. 仅清理旧数据（保留最新 cycle）
  6. 测试 GeoServer 连接
  7. 查看当前数据状态
  0. 退出
        """)

        choice = input("请输入选项 (0-7): ").strip()

        if choice == '1':
            print_header("下载 GFS 数据（含自动清理）")
            downloader = GFSDataDownloader()
            downloader.download_all_forecasts()

        elif choice == '2':
            print_header("处理 GRIB 数据")
            processor = GRIBProcessor()
            processor.process_all_variables()

        elif choice == '3':
            print_header("发布到 GeoServer")
            publisher = GeoServerPublisher()
            publisher.publish_all_layers()

        elif choice == '4':
            run_full_pipeline()

        elif choice == '5':
            print_header("仅清理旧数据")
            print("清理前请确认最新原始批次已完整发布。")
            try:
                active = json.loads((Path(config.DATA_DIR) / "manifest.json").read_text(encoding="utf8"))
                if (active.get("latest_cycle") or {}).get("key") == find_latest_cycle():
                    cleanup_keep_only_latest()
                    from scripts.batch import prune_cache
                    prune_cache()
                else:
                    print("最新原始批次尚未发布，保留现有数据。")
            except (OSError, ValueError):
                print("无法确认活动批次，保留现有数据。")


        elif choice == '6':
            print_header("测试 GeoServer 连接")
            publisher = GeoServerPublisher()
            if publisher.check_connection():
                print("[OK] GeoServer 连接成功！")
            else:
                print("[FAIL] GeoServer 连接失败，请检查配置")

        elif choice == '7':
            show_data_status()

        elif choice == '0':
            print("\n感谢使用！再见。\n")
            break

        else:
            print("无效的选项，请重新输入")


def auto_mode():
    """非交互模式：自动执行完整流程（用于任务计划程序）"""
    print_header("自动模式：完整流程")
    return run_full_pipeline()


if __name__ == "__main__":
    if '--web-update' in sys.argv:
        from frontend.updates import download
        success = True
        for product in ("forecast", "satellite"):
            try:
                download(product, print)
            except Exception as error:
                print(f"更新失败 {product}，{error}", file=sys.stderr)
                success = False
        sys.exit(0 if success else 1)
    if '--auto' in sys.argv:
        sys.exit(0 if auto_mode() else 1)
    else:
        main()
