# 数据与许可说明

- 自有代码目前保留权利，尚未授予通用开源许可。公开展示与许可他人复制、修改、再分发是不同决定。
- 预报来自 NOAA/NCEP GFS 0.25°。数据说明与分发入口：[NOMADS](https://nomads.ncep.noaa.gov/)。截图中的数值为模型预报，不构成实况观测。
- 当前昼夜显示根据 [EUMETSAT EUMETView](https://view.eumetsat.int/) 发布的 Geo Ring Natural Colour RGB 和 Geo Ring IR10.8 μm 影像加工；海陆底色为地图配色。
- 历史样例的多星合成亮温来自 [NOAA CPC 全球红外观测目录](https://ftp.cpc.ncep.noaa.gov/precip/global_full_res_IR/)。蓝白配色由本项目按亮温映射。
- 早期离线样例卫星观测由日本气象厅 Himawari 系列提供，经 NASA EOSDIS GIBS 发布。产品 Himawari_AHI_Band13_Clean_Infrared；底图覆盖区域之外不补造影像。来源：[NASA Worldview 产品页](https://worldview.earthdata.nasa.gov/?l=Himawari_AHI_Band13_Clean_Infrared) · [GIBS 接入说明](https://nasa-gibs.github.io/gibs-api-docs/access-basics/)。
- 世界地形、海岸线、边界和主要地名来自公共领域 [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/)，本地资源经过转换和投影。公开版本仅保留来源可追溯的地名。
- Leaflet 1.9.4 按 BSD-2-Clause 分发，原文见 [frontend/leaflet/LICENSE](frontend/leaflet/LICENSE)。可选在线点位来源为 [Open-Meteo](https://open-meteo.com/)，公司使用该可选服务应核对适用条款。
- 本项目独立实现天气地图、风粒子和交互，不隶属于 Windy，也未引入 Windy 的专有瓦片或 SDK。

- 离线道路来自 Natural Earth ne_10m_roads；按视口查询本地 SQLite 空间索引。可选联网街道层来源和署名见 [OpenStreetMap](https://www.openstreetmap.org/copyright)。
- 历史 GFS 数据来自 [NOAA GFS on AWS](https://registry.opendata.aws/noaa-gfs-bdp-pds/)。
- 联网版详细地名检索使用 [komoot Photon](https://github.com/komoot/photon) 公共服务。内网版可对接自建 Photon 与瓦片服务，未随包分发详细地图或地址数据库。地名及地址数据 © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)，按 ODbL 提供。
