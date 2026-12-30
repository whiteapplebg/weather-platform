"""
配置文件 - 气象可视化平台
请根据您的实际环境修改以下配置
"""

import os
from frontend.paths import DATA

# ============================================
# GeoServer 配置
# ============================================
GEOSERVER_URL = os.getenv("GEOSERVER_URL", "http://localhost:8080/geoserver")
GEOSERVER_USER = os.getenv("GEOSERVER_USER", "admin")
GEOSERVER_PASSWORD = os.getenv("GEOSERVER_PASSWORD", "")
GEOSERVER_WORKSPACE = os.getenv("GEOSERVER_WORKSPACE", "weather")

# ============================================
# 数据路径配置
# ============================================
# 项目根目录
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

# 数据存储目录
DATA_DIR = str(DATA)
RAW_DATA_DIR = os.path.join(DATA_DIR, "raw")      # 原始 GRIB 文件
PROCESSED_DATA_DIR = os.path.join(DATA_DIR, "processed")  # 处理后的 GeoTIFF

# 确保目录存在
os.makedirs(RAW_DATA_DIR, exist_ok=True)
os.makedirs(PROCESSED_DATA_DIR, exist_ok=True)

# ============================================
# 气象数据源配置 (NOAA GFS)
# ============================================
# GFS 数据服务器
GFS_BASE_URL = "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"

# 地理范围：全球覆盖（避开两极奇异点）
LAT_MIN = -85
LAT_MAX = 85
LON_MIN = -180
LON_MAX = 180

# 预报时效（小时）
# 0-24 小时每 1 小时一份；24-72 小时每 3 小时一份
# 与 NOAA GFS 0p25 实际可用的小时分辨率对齐
FORECAST_HOURS = (
    [f'{h:03d}' for h in range(0, 25)]
    + [f'{h:03d}' for h in range(27, 73, 3)]
)

# 气象变量
GFS_VARIABLES = {
    'temperature': {
        'short_name': 'TMP',
        'level': '2m',
        'filter_level': 'lev_2_m_above_ground',
        'description': '2米温度',
        'unit': 'K',
        'convert': lambda x: x - 273.15  # 转换为摄氏度
    },
    'wind_u': {
        'short_name': 'UGRD',
        'level': '10m',
        'filter_level': 'lev_10_m_above_ground',
        'description': '10米东向风',
        'unit': 'm/s'
    },
    'wind_v': {
        'short_name': 'VGRD',
        'level': '10m',
        'filter_level': 'lev_10_m_above_ground',
        'description': '10米北向风',
        'unit': 'm/s'
    },
    'pressure': {
        'short_name': 'PRES',
        'level': 'surface',
        'filter_level': 'lev_surface',
        'description': '地面气压',
        'unit': 'Pa',
        'convert': lambda x: x / 100  # 转换为 hPa
    },
    'humidity': {
        'short_name': 'RH',
        'level': '2m',
        'filter_level': 'lev_2_m_above_ground',
        'description': '2米相对湿度',
        'unit': '%'
    },
    'precipitation': {
        'short_name': 'APCP',
        'level': 'surface',
        'filter_level': 'lev_surface',
        'description': '降水量',
        'unit': 'mm'
    },
    'clouds': {
        'short_name': 'TCDC',
        'level': 'entire_atmosphere',
        'filter_level': 'lev_entire_atmosphere',
        'description': '总云量',
        'unit': '%'
    }
}

# ============================================
# 派生变量：基于已下载的原始栅格计算
# ============================================
DERIVED_VARIABLES = {
    'wind_speed': {
        'description': '10米风速',
        'unit': 'm/s',
        'sources': ['wind_u', 'wind_v'],
    }
}

# ============================================
# 时间配置
# ============================================
# 数据更新频率（小时）
UPDATE_INTERVAL_HOURS = 6

# 保留历史数据天数
DATA_RETENTION_DAYS = 7

# ============================================
# 日志配置
# ============================================
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FILE = os.path.join(LOG_DIR, "weather_platform.log")

# ============================================
# 前端配置
# ============================================
FRONTEND_DIR = os.path.join(PROJECT_ROOT, "frontend")

# 默认地图中心点（中国）
DEFAULT_CENTER = [35.0, 105.0]
DEFAULT_ZOOM = 4

# 图层透明度
DEFAULT_LAYER_OPACITY = 0.7
