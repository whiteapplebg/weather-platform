"""
数据生命周期管理：
- 扫描 data/raw/ 找出所有 GFS cycle
- 只保留最新的一个 cycle，删除其它
- 同时清理 data/processed/ 中的所有 GeoTIFF
- 调用 GeoServer REST API 清理已发布图层（可选）

设计原则：**永远只保留一个 active cycle**，避免数据混淆。
"""
import os
import re
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

RAW_DIR = Path(config.DATA_DIR) / 'raw'
PROCESSED_DIR = Path(config.PROCESSED_DATA_DIR)
GRIB_PATTERN = re.compile(r'gfs_\w+_.+_(\d{8})_(\d{2})_f\d{3}\.grib2$')


def find_all_cycles():
    """扫描 data/raw，返回所有 cycle 列表（按时间排序）。"""
    if not RAW_DIR.exists():
        return []
    cycles = set()
    for f in RAW_DIR.glob('*.grib2'):
        m = GRIB_PATTERN.match(f.name)
        if m:
            cycles.add(f'{m.group(1)}_{m.group(2)}')
    return sorted(cycles, key=lambda c: (c[:8], c[9:]))


def find_latest_cycle():
    cycles = find_all_cycles()
    return cycles[-1] if cycles else None


def cycle_age_hours(cycle_key):
    """返回 cycle 距今多少小时。"""
    if not cycle_key:
        return None
    date_str, hour_str = cycle_key.split('_')
    cycle_utc = datetime(
        int(date_str[0:4]), int(date_str[4:6]), int(date_str[6:8]),
        int(hour_str)
    )
    delta = datetime.utcnow() - cycle_utc
    return delta.total_seconds() / 3600


def remove_cycle_files(cycle_key):
    """删除指定 cycle 的所有 GRIB 文件。"""
    if not cycle_key:
        return 0
    prefix_pattern = re.compile(rf'gfs_\w+_.+_{cycle_key}_f\d{{3}}\.grib2$')
    count = 0
    for f in RAW_DIR.glob('*.grib2'):
        if prefix_pattern.match(f.name):
            f.unlink()
            count += 1
    return count


def cleanup_keep_only_latest(dry_run=False, verbose=True):
    """
    删除所有旧 cycle 的数据，仅保留最新一个。
    返回 (kept_cycle, removed_count, freed_bytes)。
    """
    cycles = find_all_cycles()
    if len(cycles) <= 1:
        if verbose:
            print(f'只有 {len(cycles)} 个 cycle，无需清理')
        return cycles[-1] if cycles else None, 0, 0

    latest = cycles[-1]
    removed = 0
    freed = 0
    for cycle in cycles[:-1]:
        prefix_pattern = re.compile(rf'gfs_\w+_.+_{cycle}_f\d{{3}}\.grib2$')
        for f in RAW_DIR.glob('*.grib2'):
            if prefix_pattern.match(f.name):
                freed += f.stat().st_size
                if not dry_run:
                    f.unlink()
                removed += 1
        if verbose:
            print(f'  [{cycle}] 已清理')

    if verbose:
        age = cycle_age_hours(latest)
        age_str = f'{age:.1f}h' if age is not None else '?'
        print(f'保留最新 cycle: {latest} (距今 {age_str})')
        print(f'共删除 {removed} 个文件, 释放 {freed/1024/1024:.1f} MB')

    return latest, removed, freed


def cleanup_processed(dry_run=False, verbose=True):
    """清空 data/processed/ 目录。"""
    if not PROCESSED_DIR.exists():
        return 0
    count = 0
    for f in PROCESSED_DIR.glob('*.tiff'):
        if not dry_run:
            f.unlink()
        count += 1
    if verbose and count:
        print(f'清理 processed: 删除 {count} 个 .tiff')
    return count


def cleanup_old_processed(verbose=True):
    """仅删除早于当前 latest cycle 的 processed 文件。

    由于 processed 文件名是 <var>_f<NNN>.tiff 不含 cycle，
    只能全清后由新数据生成。直接全部删除。
    """
    return cleanup_processed(verbose=verbose)


def cleanup_geoserver_layers(verbose=True):
    """删除 GeoServer 中所有 weather:* 图层。"""
    try:
        import requests
        from requests.auth import HTTPBasicAuth
        auth = HTTPBasicAuth(config.GEOSERVER_USER, config.GEOSERVER_PASSWORD)
        # 列出所有图层
        url = f'{config.GEOSERVER_URL}/rest/workspaces/{config.GEOSERVER_WORKSPACE}/coveragestores.json'
        r = requests.get(url, auth=auth, timeout=10)
        if r.status_code != 200:
            if verbose:
                print(f'无法连接 GeoServer: {r.status_code}')
            return 0
        stores = [s['name'] for s in r.json().get('coverageStores', {}).get('coverageStore', [])]
        deleted = 0
        for store in stores:
            del_url = f'{config.GEOSERVER_URL}/rest/workspaces/{config.GEOSERVER_WORKSPACE}/coveragestores/{store}?recurse=true'
            r = requests.delete(del_url, auth=auth, timeout=10)
            if r.status_code in (200, 204):
                deleted += 1
        if verbose:
            print(f'清理 GeoServer: 删除 {deleted}/{len(stores)} 个图层')
        return deleted
    except Exception as e:
        if verbose:
            print(f'清理 GeoServer 失败: {e}')
        return 0


def main():
    print('=' * 50)
    print('数据生命周期清理')
    print('=' * 50)
    print()

    cycles = find_all_cycles()
    print(f'当前 cycles: {cycles}')
    print(f'最新 cycle: {cycles[-1] if cycles else "无"}')
    print()

    print('1. 清理 GRIB 原始数据...')
    cleanup_keep_only_latest()
    print()

    print('2. 清理 GeoTIFF 处理后数据...')
    cleanup_old_processed()
    print()

    print('3. 清理 GeoServer 已发布图层...')
    cleanup_geoserver_layers()
    print()

    print('完成！现在可以运行 main.py 下载最新数据')


if __name__ == '__main__':
    main()