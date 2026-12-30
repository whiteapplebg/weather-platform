"""
扫描 data/raw/ 目录，统计每个 GFS 周期下的预报时次，生成 manifest.json。
供前端判断当前时间是否在数据有效范围内。
"""
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

RAW_DIR = Path(config.DATA_DIR) / 'raw'
OUTPUT = Path(config.DATA_DIR) / 'manifest.json'

# 匹配：gfs_<var>_<level-with-underscores>_<YYYYMMDD>_<HH>_f<NNN>.grib2
# 因为 level 可能含下划线（如 entire_atmosphere），用变量名锚定再截取
VARIABLE_NAMES = list(config.GFS_VARIABLES.keys())
CYCLE_RE = re.compile(r'_(\d{8})_(\d{2})_f(\d{3})\.grib2$')


def scan_raw():
    """扫描所有 GRIB 文件，返回 {cycle: {variable: set(forecast_hours)}}"""
    cycles = {}
    if not RAW_DIR.exists():
        return cycles
    for path in RAW_DIR.glob('*.grib2'):
        name = path.name
        # 先匹配 _YYYYMMDD_HH_fNNN.grib2 结尾
        m = CYCLE_RE.search(name)
        if not m:
            continue
        date, hour, fhour = m.groups()
        # 再从前面识别变量名
        var_name = None
        for vn in VARIABLE_NAMES:
            prefix = f'gfs_{vn}_'
            if name.startswith(prefix):
                var_name = vn
                break
        if not var_name:
            continue
        cycle = f'{date}_{hour}'
        cycles.setdefault(cycle, {}).setdefault(var_name, set()).add(int(fhour))
    return cycles


def find_latest_complete_cycle(cycles):
    """
    找到最新的 cycle（即最晚发布的）。

    注意：必须只看最新一个 cycle，不能跨 cycle 取交集，
    否则新数据下载时旧 cycle 也会污染 manifest。
    """
    if not cycles:
        return None, [], {}
    # 按 cycle 名称排序（YYYYMMDD_HH），取最后一个
    sorted_cycles = sorted(cycles.items(), key=lambda kv: kv[0])
    latest_cycle, vars_hours = sorted_cycles[-1]
    # 在最新 cycle 内取所有变量的交集
    if not all(name in vars_hours for name in VARIABLE_NAMES):
        return latest_cycle, [], vars_hours
    common_hours = set.intersection(*vars_hours.values())
    return latest_cycle, sorted(common_hours), vars_hours


def main(cycle=None):
    cycles = scan_raw()
    if cycle is not None:
        if cycle not in cycles:
            raise ValueError(f"找不到预报批次 {cycle}")
        cycles = {cycle: cycles[cycle]}
    latest_cycle, common_hours, vars_hours = find_latest_complete_cycle(cycles)

    manifest = {
        'generated_at': datetime.now(UTC).isoformat().replace('+00:00', 'Z'),
        'latest_cycle': None,
        'cycle_count': len(cycles),
        'all_cycles': sorted(cycles.keys()),
        'available_hours': common_hours,
        'min_hour': min(common_hours) if common_hours else None,
        'max_hour': max(common_hours) if common_hours else None,
        'variables': {},
    }

    if latest_cycle and common_hours:
        date_str, hour_str = latest_cycle.split('_')
        # cycle 起始时间（UTC）
        cycle_init_utc = datetime(
            int(date_str[0:4]), int(date_str[4:6]), int(date_str[6:8]),
            int(hour_str)
        )
        cycle_end_utc = cycle_init_utc + timedelta(hours=max(common_hours))
        manifest['latest_cycle'] = {
            'key': latest_cycle,
            'init_utc': cycle_init_utc.isoformat() + 'Z',
            'init_beijing': (cycle_init_utc + timedelta(hours=8)).isoformat(),
            'end_utc': cycle_end_utc.isoformat() + 'Z',
            'end_beijing': (cycle_end_utc + timedelta(hours=8)).isoformat(),
            'max_hour': max(common_hours),
            'available_hours': common_hours,
        }

    for var, hours_set in (vars_hours or {}).items():
        hours = sorted(hours_set)
        manifest['variables'][var] = {
            'min_hour': min(hours) if hours else None,
            'max_hour': max(hours) if hours else None,
            'hours': hours,
        }

    if not latest_cycle or not common_hours:
        raise ValueError("没有共同可用时次，保留活动清单")
    # In statistical PDTs GRIB_FORECAST_SECONDS identifies the beginning
    # of the interval; the valid time identifies its end.
    import rasterio
    intervals = {}
    for hour in common_hours:
        source = RAW_DIR / f"gfs_precipitation_surface_{latest_cycle}_f{hour:03}.grib2"
        with rasterio.open(source) as ds:
            tags = ds.tags(1)
        ref = int(tags["GRIB_REF_TIME"])
        start = ref + int(tags["GRIB_FORECAST_SECONDS"])
        end = int(tags["GRIB_VALID_TIME"])
        if (tags.get("GRIB_PDS_PDTN") == "8" and tags.get("GRIB_ELEMENT","").startswith("APCP")
                and ref <= start < end and end-ref == hour*3600):
            intervals[str(hour)] = [
                datetime.fromtimestamp(t, UTC).isoformat().replace('+00:00', 'Z')
                for t in (start, end)
            ]
    manifest["precipitation_intervals"] = intervals

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(mode='w', dir=OUTPUT.parent, delete=False, encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    os.replace(f.name, OUTPUT)

    print(f'写入清单: {OUTPUT}')
    if latest_cycle and common_hours:
        print(f'  最新周期: {latest_cycle}')
        print(f'  数据范围: f{min(common_hours):03d} ~ f{max(common_hours):03d} ({len(common_hours)} 个时次)')
        print(f'  cycle 起始: {cycle_init_utc.isoformat()}Z')
        print(f'  cycle 终止: {cycle_end_utc.isoformat()}Z')
    else:
        print('  无完整周期数据')


if __name__ == '__main__':
    main()
