"""按起报批次从 NOAA 下载 GFS 预报网格。"""

import os
from datetime import datetime, timedelta, timezone
import time
import sys
from urllib.parse import urlencode

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from scripts.weather_http import open_weather


class GFSDataDownloader:
    """GFS 数据下载器类 - 使用 filter 服务下载单一变量裁剪数据"""

    def __init__(self):
        # 使用 filter_gfs_0p25.pl 服务进行区域和变量裁剪
        self.filter_url = config.GFS_BASE_URL
        self.base_url = "https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod"
        self.output_dir = config.RAW_DATA_DIR
        self.lon_min = config.LON_MIN
        self.lon_max = config.LON_MAX
        self.lat_min = config.LAT_MIN
        self.lat_max = config.LAT_MAX

    def find_available_run(self, forecast_hour='000'):
        """Find the newest GFS cycle whose requested forecast file is ready."""
        now = datetime.now(timezone.utc)
        first_run = now.replace(
            hour=(now.hour // 6) * 6,
            minute=0,
            second=0,
            microsecond=0
        )
        candidates = [first_run - timedelta(hours=6 * offset) for offset in range(12)]
        for run_time in candidates:
            run_date = run_time.strftime('%Y%m%d')
            run_hour = run_time.hour
            params = {
                'dir': f'/gfs.{run_date}/{run_hour:02d}/atmos',
                'file': f'gfs.t{run_hour:02d}z.pgrb2.0p25.f{str(forecast_hour).zfill(3)}',
                'var_TMP': 'on',
                'lev_2_m_above_ground': 'on',
                'leftlon': self.lon_min,
                'rightlon': self.lon_max,
                'toplat': self.lat_max,
                'bottomlat': self.lat_min,
            }
            try:
                with open_weather(self.filter_url, params=params, timeout=30) as response:
                    data = response.read()
                if data.startswith(b'GRIB') and data.endswith(b'7777'):
                    print(f"可用 GFS 运行批次: gfs.{run_date}/{run_hour:02d}z")
                    return run_date, run_hour
            except OSError:
                continue

        print("未找到已完成的 GFS 运行批次")
        return None, None

    def build_download_url(self, forecast_hour, run_date, run_hour):
        """
        构建 GFS 下载 URL
        """
        # 格式化日期和时间
        fhour_str = str(forecast_hour).zfill(3)

        # 构建 URL - 直接指向 GRIB2 文件
        url = (
            f"{self.base_url}/gfs.{run_date}/{str(run_hour).zfill(2)}/atmos/"
            f"gfs.t{str(run_hour).zfill(2)}z.pgrb2.0p25.f{fhour_str}"
        )

        return url

    def download_file(self, url, output_path):
        temporary_path = output_path + '.part'
        for attempt in range(3):
            try:
                with open_weather(url, timeout=120) as response:
                    if 'text/html' in response.headers.get('Content-Type', '').lower():
                        raise ValueError("未返回预报文件")
                    with open(temporary_path, 'wb') as target:
                        while chunk := response.read(65536):
                            target.write(chunk)
                if not self.valid_grib(temporary_path):
                    raise ValueError("预报文件不完整")
                os.replace(temporary_path, output_path)
                return True
            except (OSError, ValueError) as exc:
                print(f"下载失败 {exc}")
                if attempt < 2:
                    time.sleep(3)
            finally:
                if os.path.isfile(temporary_path):
                    os.remove(temporary_path)
        return False

    def download_full_file(self, forecast_hour='000'):
        """
        下载完整的 GRIB2 文件（包含所有变量）
        适用于 GDAL 后续处理
        """
        latest_date, hour = self.find_available_run(forecast_hour)
        if not latest_date:
            return None

        # 构建文件名
        filename = f"gfs_{latest_date}_{str(hour).zfill(2)}_f{forecast_hour}.grib2"
        output_path = os.path.join(self.output_dir, filename)

        # 如果文件已存在，跳过下载
        if os.path.exists(output_path) and os.path.getsize(output_path) > 1000:
            print(f"File exists, skipping: {output_path}")
            return output_path

        # 构建 URL
        url = self.build_download_url(forecast_hour, latest_date, hour)

        if self.download_file(url, output_path):
            return output_path
        return None

    @staticmethod
    def valid_grib(path):
        if not os.path.isfile(path) or os.path.getsize(path) < 1024:
            return False
        with open(path, 'rb') as stream:
            header = stream.read(8)
            stream.seek(-4, os.SEEK_END)
            return header[:4] == b'GRIB' and header[7] == 2 and stream.read() == b'7777'

    def download_all_forecasts(self, progress=None, *, fail_fast=False, hours=None, active=None):
        """
        下载 config.FORECAST_HOURS 中列出的所有预报时次
        对每个变量与每个时次都发起一次过滤下载
        """
        hours = config.FORECAST_HOURS if hours is None else hours
        # The analysis file often appears before the rest of the forecast.
        latest_date, hour = self.find_available_run(max(hours, key=int))
        if not latest_date:
            print("无法获取最新数据日期")
            return None

        if active and f"{latest_date}_{hour:02d}" <= active:
            return []  # No newer complete forecast to fetch.

        print(f"\n数据来源: gfs.{latest_date}/{str(hour).zfill(2)}z")
        print(f"地理范围: {self.lon_min}-{self.lon_max}°E, {self.lat_min}-{self.lat_max}°N")

        downloaded_files = []
        missing = []

        total = len(hours) * len(config.GFS_VARIABLES) - int('000' in hours)
        if progress:
            progress("下载 GFS 预报", 0, total)
        for forecast_hour in hours:
            print(f"\n{'='*50}")
            print(f"下载预报时次 f{forecast_hour}")
            print(f"{'='*50}")

            hour_files = []
            for var_name, var_config in config.GFS_VARIABLES.items():
                if forecast_hour == '000' and var_name == 'precipitation':
                    continue  # 初始场没有累计降水
                filepath = self.download_variable(
                    var_name=var_name,
                    short_name=var_config['short_name'],
                    level=var_config['level'],
                    forecast_hour=forecast_hour,
                    run_date=latest_date,
                    run_hour=hour
                )
                if filepath:
                    hour_files.append(filepath)
                    if progress:
                        progress("下载 GFS 预报", len(downloaded_files)+len(hour_files), total)
                else:
                    missing.append(f"{var_name}_f{forecast_hour}")
                    if fail_fast:
                        return None
            downloaded_files.extend(hour_files)

        if missing:
            print("下载未完成，保留已下载文件供重试。缺少：" + ", ".join(missing))
            return None
        return downloaded_files

    def download_variable(self, var_name, short_name, level, forecast_hour, run_date, run_hour):
        """
        使用 filter 服务下载特定变量的裁剪数据
        """
        fhour_str = str(forecast_hour).zfill(3)

        # 构建 filter URL
        # filter_gfs_0p25.pl 允许我们指定变量、层级和地理范围
        variable = config.GFS_VARIABLES[var_name]
        params = {
            'dir': f'/gfs.{run_date}/{str(run_hour).zfill(2)}/atmos',
            'file': f'gfs.t{str(run_hour).zfill(2)}z.pgrb2.0p25.f{fhour_str}',
            f'var_{short_name}': 'on',
            variable['filter_level']: 'on',
            'leftlon': self.lon_min,
            'rightlon': self.lon_max,
            'toplat': self.lat_max,
            'bottomlat': self.lat_min,
        }
        url = f"{self.filter_url}?{urlencode(params)}"

        # 构建输出文件名
        filename = f"gfs_{var_name}_{level}_{run_date}_{str(run_hour).zfill(2)}_f{forecast_hour}.grib2"
        output_path = os.path.join(self.output_dir, filename)

        # 如果文件已存在，跳过下载
        if self.valid_grib(output_path):
            return output_path


        if self.download_file(url, output_path):
            return output_path
        return None


if __name__ == "__main__":
    # 直接运行脚本时只下载分析场，平台更新走完整时次。
    files = GFSDataDownloader().download_all_forecasts(hours=["000"])
    sys.exit(0 if files else 1)
