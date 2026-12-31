# 开发与验证

按 [联网版部署](README.zh-CN.md#联网版部署) 准备 Python 3.14 虚拟环境。完整开发依赖见 `requirements.txt`。配置项见 `.env.example`，请在进程环境中设置。只需本地样例时运行 `python -m scripts.demo`。

## 项目目录说明

### 日常使用

| 位置 | 用来做什么 |
| --- | --- |
| `联网版/` | 用“启动联网版”看天气。网页可直接下载数据。其余脚本供批量下载、打包和首次安装准备使用。 |
| `内网版/` | 用“启动内网版”看天气，服务器本机管理员可选择自动更新或手动导入。“部署内网版”用于修复环境，“打开收件箱”用于批量交接。 |
| `从这里开始/` | 本机专用。01 打开联网地图，02 是给公司电脑的免安装包。只有生成私人包后才有这个目录。 |
| `README.md`、`README.zh-CN.md` | 英文和中文项目首页、安装方式和两种版本的区别。 |
| `docs/` | [地图操作](docs/GUIDE.md)、[内网部署](docs/OFFLINE.md)、[GitHub 发布](docs/PUBLISH.md) 和首页截图。 |

### 程序如何运行

启动脚本调用本机地图服务。网页按所选位置、图层和时间向服务读取数据，服务将原始气象网格转换为地图色块和风向信息。切换历史时段时保留默认预报批次。

| 位置 | 用来做什么 |
| --- | --- |
| `frontend/index.html`、`weather-map.css`、`map-details.js` | 地图界面、样式、动画、搜索、时间轴和导入操作。 |
| `frontend/atlas/`、`frontend/leaflet/` | 可离线使用的地形、主要道路、城市名和地图组件。外观相同的海面瓦片也有各自的地图坐标。 |
| `frontend/proxy_server.py`、`paths.py` | 提供网页与数据接口，按运行模式选择各自的数据目录。 |
| `frontend/forecast.py`、`updates.py` | 读取网格、绘制图层、查询点位，处理后台更新及进度。 |
| `frontend/history.py`、`history_package.py` | 按时间查找历史预报、校验并交接历史数据。 |
| `styles/` | 六个气象图层各有一份配色表。 |
| `config.py` | 定义气象变量、预报时次、文件位置和可选服务配置。 |
| `main.py` | 批处理和可选的 GeoServer 发布入口，直接看地图不需要单独运行它。 |
| `scripts/gfs_downloader.py`、`update_satellite.py`、`download_history.py` | 分别下载预报、卫星和指定时段的历史预报。预报与卫星共用 `scripts/weather_http.py` 访问气象服务。 |
| `scripts/generate_manifest.py`、`batch.py`、`transfer.py`、`prepare_delivery.py` | 生成可用时次清单、校验数据、导出和导入天气包。 |
| `scripts/demo.py`、`examples/recorded/` | 演示和测试共用一套固定历史样例。无需另行下载全球数据。 |
| `scripts/grib_processor.py`、`geoserver_publisher.py`、`apply_styles.py` | 可选的地理信息服务工具，转换栅格、发布图层和配置样式。 |
| `scripts/install_watchdog.py`、`data_lifecycle.py` | 定时更新与数据维护。清理命令可能删除旧预报，日常使用无需运行。 |
| `scripts/package_release.py`、`package_offline.py` | 按文件清单生成联网和内网两个公开下载包。 |
| `scripts/package_portable.py`、`portable.py` | 用本机数据制作和启动 Windows 免安装版，结果仅在本地保存。 |
| `scripts/offline.bat`、`deploy/offline/` | 离线安装程序、公司网关、可选地图配置和开机启动模板。 |

### 发布和维护

| 位置 | 用来做什么 |
| --- | --- |
| `requirements-runtime.txt`、`requirements.txt` | 前者列出基础运行依赖，后者引用前者并补上联网下载需要的库。 |
| `.env.example` | 可选设置示例。真实账号和密码请保留在本机。 |
| `tests/`、`.github/` | 自动检查预报数值、历史导入、离线隔离和发布包内容。GitHub 还提供问题反馈与合并请求模板。 |
| `.gitignore`、`.gitattributes` | 前者过滤私人文件和运行数据，后者统一换行符并标记二进制文件。 |
| `NOTICE.md`、`CONTRIBUTING.md` | 数据来源和许可说明，以及本页的开发和测试说明。 |

### 只留在本机

| 位置 | 用来做什么 |
| --- | --- |
| `data/`、`offline-data/` | 联网版和内网版各自的原始预报、卫星、历史与缓存。两边可以分别更新。删除原始资料会影响回放。 |
| `.venv/`、`.venv-offline/` | 分别为两种模式运行 Python 的独立环境。 |
| `wheelhouse/` | 离线安装和构建免安装包所需的依赖文件。 |
| `logs/`、`__pycache__/` | 排查问题用的记录和 Python 自动生成的临时文件。 |
| `dist/` | 两个公开安装包及校验文件，作为 GitHub Release 附件单独上传。 |
| `.git/` | Git 自己保存的历史和暂存记录，请勿手动删除。 |

## 验证修改

提交前执行以下检查。测试使用固定历史样例、临时目录和本机回环端口，无需访问气象数据源。JavaScript 语法检查使用 Node.js，运行地图本身不需要 Node.js。

```powershell
.\.venv\Scripts\python.exe -m pip check
node --check frontend/map-details.js
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

修改地图时，请在桌面和窄屏上检查七个图层、切帧、点位查询和历史回看。报告问题时请注明浏览器、图层、起报批次、有效时间及复现步骤。截图和日志应去掉内网地址、凭据和私人路径。

请勿提交本地数据目录、密钥、虚拟环境或临时下载文件。项目的授权状态及第三方来源见 [NOTICE](NOTICE.md)。

## 发布检查

运行 `python -m scripts.package_release` 生成两个 ZIP 和 SHA-256 摘要。新增运行模块或地图资源时，检查 `scripts/package_offline.py` 和 `scripts/package_release.py` 中的交付清单以及 `tests/test_release.py`。详见 [GitHub 发布手册](docs/PUBLISH.md)。
