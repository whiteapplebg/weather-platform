# 天气地图 · 内网部署手册

## 离线街道地图快速上手

**只看天气、主要道路和城市，启动内网版即可。** 需要在断网时看详细街道、搜小区或建筑，再按下面四步操作。安装包不含大型区域地图和地址库。

1. **你选范围。** 先选公司所在城市或省份，给 IT 一条熟悉的路和一个建筑名，用来验收。只看街道可跳过地址搜索服务。
2. **IT 准备资料。** 有公司地图服务就直接接入。否则在联网电脑按第 6.1 节下载所需地区的地图和搜索索引，按第 6.2 节制作地图包。把地图包、搜索索引、配套软件和运行环境一起带进内网。
3. **IT 接通服务。** 在内网启动 TileServer GL 提供道路图片，按需启动 Photon 提供地址搜索。按第 5 节和第 6.4 节把天气、地图和搜索接到同一个公司网址，保存配置并重启。请 IT 把这个网址发给你。
4. **你断网验收。** 保持连接公司内网，断开公网。用另一台电脑打开 IT 给的网址，点「搜索」定位城市，打开「街道底图」，放大到能看见选好的路。再输入建筑名，点「内网查街道、小区和建筑」，确认能定位。

**遇到问题先看网址。** 本机管理页和「共享给同事」提供的端口直连地址都会绕过地图网关。若按钮灰色，检查配置文件和服务重启情况。能看到街道却搜不到建筑时，单独检查 Photon 服务与索引覆盖范围。

**交给 IT 的文件**　公开内网包从解压后的项目根目录找，02 免安装包从 `app` 目录找。使用 `deploy/offline/nginx.conf.example` 配置公司网关，用 `deploy/offline/settings.example.json` 配置天气服务。02 选「启动天气地图.bat」配合网关即可。已部署的服务请保留原有配置。

地图和天气分开维护。更新天气无需重新复制地图。公司要求完全断网时，关闭自动更新，在 `offline-settings.json` 中将 `allow_history_download` 设为 `false`，按第 4 节导入天气 ZIP。

## 已有 Windows 免安装包

只需完整解压 `02 拷到公司再解压（内网版）.zip`，双击 **启动天气地图.bat**。允许在可信内网提供无登录 HTTP 服务时，可改用 **共享给同事.bat**，只在指定私有地址提供查询和回放，导入由本机管理员操作。只选一个入口。需要认证时使用本机模式与第 5 节的公司网关。免安装包的资料和日志在 `app/offline-data`，运行程序为 `app/runtime/python.exe`。不需要下方的手工安装和虚拟环境步骤。

## 自动更新（服务器可出网）

只需部署内网版，默认关闭自动更新。请先确认公司批准访问相应数据源。

允许服务器联网时，在服务器本机打开 http://127.0.0.1:8891/ ，点「更新 / 导入」，勾选「自动更新预报和卫星」。只需开启一次。

服务启动时立即检查，此后每小时检查一次。失败后 15 分钟重试。可点「立即检查更新」。关闭网页不影响更新，需保持服务运行。

公司放行 HTTPS 443 的目标为 nomads.ncep.noaa.gov（预报）和 view.eumetsat.int（卫星）。

按时段下载无需开启自动更新。请先确认公司允许服务器访问 noaa-gfs-bdp-pds.s3.amazonaws.com（HTTPS 443）。
在服务器本机点「历史预报」，按北京时间选择过去的开始和结束整点，点「下载并加载所选时段」。已有资料直接复用，缺少的时次会保存到内网，完成后自动进入回放时间轴。再次查看点「加载本地预报」，退出点「返回内网最新」。

员工网页只读。关闭自动更新会停止后续定时检查。资料会占用磁盘，请定期查看剩余空间。低于 4 GB 时暂停自动下载。

开启状态保存在服务器的 `offline-data/auto-update.enabled`。关闭开关会移除此文件，已发出的请求可能仍会结束。两个数据源分别校验，失败的产品保留上次可用数据。预报批次未变时不重复下载整批。地图与地名搜索仍按内网设置运行。首次使用先核对网页显示的起报与观测时间。故障记录在 `offline-data/service.log`。

升级现有免安装版时先停旧服务并备份旧目录。将新包解压到另一个位置，若需沿用原资料，将新目录的 `app/offline-data` 改名留存，再将旧目录的整个同名文件夹复制过来。若曾配置 `app/offline-settings.json` 也请一并复制。启动新目录内的程序，确认数据正常后再开启自动更新。

**限制历史下载权限**　只有服务器本机管理页能发起历史预报下载。员工通过共享地址或网关只读取已缓存资料。如需禁用手动下载，在服务目录（免安装版为 `app`）下的 `offline-settings.json` 中设置 `"allow_history_download": false` 并重启。完全断网时也请关闭自动更新。历史下载只包括 GFS 预报，不含卫星影像。中断后可重选相同时段，程序会复用已完成的时次。

## 断网时手动交接

**更新资料**　在联网网页点 **更新 → 一键下载内网预报包** 或 **一键下载内网卫星包**。选时间段时使用 **历史预报 → 下载所选时段数据包 ZIP**。把 ZIP 带到服务器本机，在网页点 **更新 / 导入 → 选择 ZIP 并加载**。可直接选 U 盘里的包，保持介质连接直至加载完成。历史 ZIP 从时间轴回放，保留当前预报批次。单包导入上限 4 GB，超长时段可分段下载。

**按缺失时次补数**　内网历史查询缺时次时，可下载缺失清单，在联网电脑运行「制作内网数据包」选 5 交接清单，完成后直接在内网网页选择生成的 ZIP。全程无需让内网程序访问公网。

## 在自己电脑上试用

1. 同机使用请解压完整源码，保留联网版和内网版两个入口目录，电脑已安装 Python 3.14 64 位。若文件夹里还没有装好依赖的 `wheelhouse`，先在联网电脑双击 **联网版/准备离线依赖.bat**，看到“依赖已保存”后关闭准备窗口。此步骤只下载 Python 依赖。
2. 双击 **内网版/启动内网版.bat**，等待自动安装并打开地图。以后也用这个入口。**保留服务窗口**，若浏览器没有自动打开，访问 [本机内网版](http://127.0.0.1:8891/)。关闭服务窗口即可停止。
3. 看到“内网 · 样例”就可以试用。旧日期属于随包的历史资料，换成自己的预报和卫星数据见第 4 节。原来的 **联网版/启动联网版.bat** 仍用于联网版。

**启动失败时**，按窗口提示处理后按 **R** 重试，按 **X** 退出。旧版出现 `Missing wheelhouse` 后按任意键退出，说明还缺第 1 步的依赖包。内网机无需联网，直接复制准备好的整个文件夹即可。安装过程出错可查看 `logs\offline-setup.log`，启动服务后查看 `offline-data\service.log`。

## 公司内网部署

适用对象为 Windows x64 内网服务器的管理员。命令从解压后的项目根目录用 PowerShell 执行，另标 Bash 的段落在 Linux 上执行。气象服务和浏览器均可断开互联网。完全断网时，新预报、卫星观测、历史资料由联网采集机准备，经公司批准的通道交接。

| 位置 | 用途 | 数据和程序 |
| --- | --- | --- |
| 联网采集机 | 下载气象资料、制作交换包 | 原项目，`联网版/启动联网版.bat`，8888，`.venv`、`data` |
| 内网天气服务器 | 地图、预报、卫星回放、历史查询 | `内网版/启动内网版.bat`，8891，`.venv-offline`、`offline-data` |
| 内网地图主机（可选） | 详细道路与地址查询 | TileServer GL、Photon 或公司已有兼容服务 |
| 员工电脑 | 打开公司内网 HTTPS 网址 | 只需浏览器 |

**先完成第 1～3 节即可验收基础版。** 六个气象图层、粒子、时间轴、点位查询、城市与坐标搜索、地形和主要道路均可使用。真实历史样例用于验证安装。第 4 节说明怎样换成公司需要的气象资料。仅希望查看基础地图时，可跳过第 6 节的大型数据库。

## 1. 准备安装介质

在与目标机同架构的联网准备机上操作，保留原电脑的联网版。发布包名为 `weather-platform-offline.zip`，含运行代码、本地底图、样例、部署脚本和本手册，不含 Python、依赖安装包、详细街道或搜索索引。源码用户可在项目根目录运行 `py -3.14 -m scripts.package_offline` 生成同一目录结构。请保留包内的 `OFFLINE_ONLY` 文件。

1. 从 [Python 官方 Windows 下载页](https://www.python.org/downloads/windows/) 选择 Python 3.14 的 Windows installer (64-bit)，在准备机和服务器使用相同版本，安装 Python Launcher、pip 与 venv。提前在断网环境验证公司批准的安装介质。依赖包来自 [PyPI](https://pypi.org/) 或公司镜像。
2. 解压同一个内网发布包，双击 **内网版/准备离线依赖.bat**。源码版的同一脚本位于 **联网版/**。也可以手动执行下面的命令。准备机有 Python 即可，不需要装项目的联网依赖。

```powershell
py -3.14 --version
py -3.14 -m pip download --only-binary=:all: -r requirements-runtime.txt -d wheelhouse
Get-ChildItem .\wheelhouse -File | Get-FileHash -Algorithm SHA256
```

3. 将 Python 安装程序、内网 ZIP 和整个 `wheelhouse` 目录交给内网管理员。通过可信渠道传递文件摘要并核对。无需携带联网版的 `.venv`、账号信息、日志或运行缓存。基础地图不依赖 Docker、Java、GeoServer 或外部数据库。
4. 如果 pip 报某个版本没有匹配的 wheel，先确认 Python 版本、架构和镜像同步情况。不要把 Linux 的 wheel 复制给 Windows。

## 2. 内网安装与首次启动

示例安装目录为 `C:\Weather\weather-platform-offline`。安装 Python 后，将 `wheelhouse` 放到解压后的项目根目录，与 `scripts` 文件夹同级，双击 **内网版/启动内网版.bat**。首次运行会自动使用 `--no-index` 从本地依赖包创建独立环境，之后直接启动。**内网版/部署内网版.bat** 用于重新检查并安装依赖，成功后也会打开地图。仅安装时可在 PowerShell 执行 `.\内网版/部署内网版.bat --install-only`。

```text
weather-platform-offline\
├─ 内网版/启动内网版.bat
├─ 内网版/部署内网版.bat
├─ wheelhouse\
│  └─ 多个 .whl 文件
└─ 其余解压出的文件和目录
```

管理员也可以手动执行以下步骤。

```powershell
Set-Location C:\Weather\weather-platform-offline
py -3.14 -m venv .venv-offline
.\.venv-offline\Scripts\python.exe -m pip --isolated --disable-pip-version-check install --no-index --only-binary=:all: --find-links=wheelhouse -r requirements-runtime.txt
.\.venv-offline\Scripts\python.exe -m pip check
.\.venv-offline\Scripts\python.exe -m scripts.transfer --offline seed
.\.venv-offline\Scripts\python.exe frontend\proxy_server.py --offline --open
```

打开 [服务器本机控制台](http://127.0.0.1:8891/)。首次初始化会将包内两帧 GFS、两帧卫星样例复制到独立目录。已存在的活动批次不会被样例替换。界面标明“内网 · 样例”，过期提示会保留。请勿将样例作为当前实况。将服务端系统时间校准，页面用北京时间，清单和文件名使用 UTC。

要换端口，在启动前设置 `$env:WEATHER_OFFLINE_PORT='8892'`，同步修改代理和监控地址。原联网版的 `WEATHER_PORT`、`WEATHER_ONLINE_POINTS`、`WEATHER_STREET_TILES` 不控制内网版。只使用服务器地址访问网页，不直接双击 HTML 文件。

## 3. 断网自检

保持服务窗口打开，在另一个 PowerShell 窗口运行以下命令。

```powershell
$base = 'http://127.0.0.1:8891'
Invoke-RestMethod "$base/runtime.json"
(Invoke-RestMethod "$base/manifest.json").latest_cycle
(Invoke-RestMethod "$base/satellite/index.json").frames
```

- `mode` 应为 `offline`，`online_points` 为 `false`。若看到 `local` 或 `demo`，检查启动入口和访问端口。
- 断开外网，切换风场、温度、降水、气压、湿度、云量，播放时间轴并点击地图。样例时间为北京时间 2026-12-09 14:00 与 17:00，只有这两个预报时次。回看时可将起止时间都填为其中一个已过去的整点。
- 进入卫星图检查两帧均可播放。尝试检索城市和坐标。未接入街道服务时，详细街道开关置灰，基础道路仍在。未接入 Photon 时，只提供本地检索。
- 在浏览器开发者工具 Network 中检查图层、搜索、卫星和历史查询。请求应仅指向当前站点。自动更新关闭时，内网缺失时次会提示补充资料，不会向 NOAA 发起下载。内网网关及服务器仍应按公司策略限制出网。

## 4. 更新气象资料

### 4.1 联网机制作预报包和卫星包

如需批处理，可双击 **联网版/制作内网数据包.bat**，选择一个数字并按回车。若已有同名包，请先保存需要保留的旧包，再输入 Y 确认替换。请勿与网页更新同时运行。

| 数据 | 下载并打包 | 只打包已有资料 | 输出文件 |
| --- | --- | --- | --- |
| GFS 六个预报图层 | 1 | 3 | `gfs-batch.zip` |
| 卫星观测 | 2 | 4 | `satellite.zip` |

制作完成后核对窗口中的时间。独立联网版输出到 `联网版/导出包`。同一源码目录内有两个版本时，会直接写入本机内网收件箱，可以跳过复制，只需在内网网页导入。软件发布包、Python 依赖和气象数据包各有用途，请勿将软件 ZIP 放入收件箱。

**手动导出方式**　使用原联网项目，先在网页的预报图层和卫星图层分别执行“更新”，或直接运行 `联网版/下载数据.bat`。确认起报时间和观测时间后，在联网版项目根目录执行以下命令。导出只读取已发布的资料。

```powershell
.\.venv\Scripts\python.exe -m scripts.batch export gfs-batch.zip
.\.venv\Scripts\python.exe -m scripts.transfer export-satellite
Get-FileHash -Algorithm SHA256 -Path .\gfs-batch.zip,.\satellite.zip
```

GFS 包包含原始网格和逐文件摘要，默认配置共 286 个 GRIB2 文件。卫星包包含当前 EUMETSAT 昼夜合成清单、WebP 影像和逐帧摘要。可单独交接任一种包。旧的 AHI 或 CPC 产品不能直接套用该卫星导入器。摘要可检查内容完整性，发布来源需通过公司可信渠道确认。

### 4.2 内网服务器导入

**使用手动命令时**，第 4.1 节命令默认把 ZIP 存在项目根目录，内网页面只检查 `offline-data\inbox`。可在项目根目录用下面的命令直接生成预报包，省去手动复制。若收件目录已有同名文件，请先备份，导出会替换它。

```powershell
.\.venv\Scripts\python.exe -m scripts.batch export .\offline-data\inbox\gfs-batch.zip
```

看到“未找到”提示时，检查收件目录里是否直接放有对应的 ZIP，避免多套一层文件夹、解压或重命名成 `gfs-batch (1).zip`。重复点击导入只会读取同一个包，不会从公网获取新时次。

1. 双击 **内网版/打开收件箱.bat**，在 `offline-data\inbox` 目录先用临时文件名接收，例如 `gfs-batch.zip.part`。核对传输摘要，保存上一版包用于回滚。完成复制后改回 `gfs-batch.zip` 或 `satellite.zip`。收件目录仅应允许管理员写入。
2. 在**服务器本机**打开 `http://127.0.0.1:8891/`，选择预报图层，点 **更新 / 导入 → 从收件箱加载预报**。卫星页点 **更新 / 导入 → 从收件箱加载卫星**。也可直接点 **选择 ZIP 并加载**。员工浏览器不能上传文件或指定服务器路径。
3. 也可在内网项目目录使用命令行。网页和命令行选一种方式，同一时间只运行一个导入过程。

```powershell
.\.venv-offline\Scripts\python.exe -m scripts.transfer --offline import-forecast
.\.venv-offline\Scripts\python.exe -m scripts.transfer --offline import-satellite
```

导入程序校验后替换活动清单。缺件、摘要错误或同名冲突会中止导入。员工页面每 15 秒检查清单。正在回看历史时，可点 **返回内网最新**。若显示仍旧，核对起报、预报有效时间、观测时间和 `offline-data\service.log`。GFS 为模式预报，卫星为观测，网络隔离期间无法自行获得新资料。

可安排联网采集机每 6 小时检查预报、每小时检查卫星，数据交换频率由公司决定。手动交接时等到收到完整新包再导入。先确保磁盘能容纳接收包、解压暂存、原始文件、解码缓存、回滚资料。缓存会随批次增加，当前内网版不会自动清除历史批次。

### 4.3 指定历史时段

已有完整旧预报包时，在内网导入为归档，保持当前默认批次不变。

```powershell
.\.venv-offline\Scripts\python.exe -m scripts.batch --offline archive D:\Exchange\older-gfs.zip
```

也可以在联网项目选择**新的空目录**，下载指定的北京整点范围，含两端。

```powershell
.\.venv\Scripts\python.exe -m scripts.download_history --start "2026-12-01 09:00" --end "2026-12-01 12:00" --output D:\Exchange\dec01
```

将生成的 `D:\Exchange\dec01\history` 整体交接。核对文件摘要后，在内网合并到 `offline-data\history`，保留“批次/小时/文件”的相对路径，例如 `offline-data\history\20261201_00\1\`。不要覆盖有冲突的文件或复制半个时次。建议在维护窗口内完成。使用“历史预报”选择相同时段。此流程不含历史卫星影像。

### 4.4 回滚

只使用仍保留完整原始资料的批次。先查历史包中的 `batch.json` 批次号，将下方示例替换成实际值。样例的两个时次不能用作完整批次回滚。

```powershell
.\.venv-offline\Scripts\python.exe -m scripts.batch --offline activate 20261221_18
```

也可重新导入保存的预报或卫星包。若同名内容冲突，先检查来源和日志并备份现场，不自动覆盖。

## 5. 让员工从公司内网访问

天气服务只监听服务器回环地址。员工电脑输入自己的 `127.0.0.1` 无法访问服务器。在天气服务器同机的公司网关上，将专用内网域名根路径反向代理到 `http://127.0.0.1:8891`。不要只代理 HTML，API、瓦片和脚本也走相同域名。使用内网证书和公司现有的登录认证，员工只需要浏览器。

内网包提供了 Nginx 路由示例 `deploy/offline/nginx.conf.example`，可从 [Nginx 官网](https://nginx.org/en/download.html) 获取程序，也可以交由运维在已有网关或 IIS 上实现相同路由。

1. 在已有的 HTTPS 站点 `server` 块中引入示例。该文件仅包含路由，不包含证书和用户认证。若暂时不装详细地图和搜索，删去两个可选代理段，或将它们改为 `return 404;`。保留 `/import` 和 `/update` 拦截。
2. 转发原始 Host 和 X-Forwarded-For，确保员工端不会被识别为本机管理员。仅开通员工到网关的 HTTPS 访问。天气端口无需对外开放。网关应禁止缓存 `/runtime.json`、`/manifest.json`、`/satellite/index.json` 和动态气象接口。
3. 运行 `nginx -t` 检查后按公司流程重载。在第二台电脑访问如 `https://weather.intra.example/`，检查六个图层、点选、回放和搜索。员工端应隐藏“导入”，`/runtime.json` 中 `update` 为 null。公网出口断开时再验收一次。

### Windows 开机自启（可选）

安装成功后先关闭前台启动窗口。在管理员 PowerShell 中检查内网包中的注册脚本 `deploy/offline/register-task.ps1`。它使用 LOCAL SERVICE，不自动改权限或替换同名任务。将项目放到该账户可读取的独立目录，授予项目和 Python 运行时读取、执行权限，授予 `offline-data` 修改权限。建议使用所有用户可用的 Python 安装，避免依赖个人用户目录。

```powershell
.\deploy\offline\register-task.ps1
Start-ScheduledTask -TaskName WeatherPlatform-Offline
Get-ScheduledTaskInfo -TaskName WeatherPlatform-Offline
```

检查 `http://127.0.0.1:8891/runtime.json` 和 `offline-data\service.log`。日志按约 5 MB 轮转，保留 3 个备份。手动维护前可用 `Stop-ScheduledTask -TaskName WeatherPlatform-Offline` 停止任务。重启后验证自动恢复。任务使用系统级环境变量；如果自定义端口，应确保任务与网关一致。多人长期使用前请做并发、磁盘、进程恢复与备份验收。随包 Python HTTP 服务未做企业负载保证。

## 6. 详细街道和小区搜索（按需部署）

**无需下载全球地图或全球搜索库。** 推荐先选一个业务区域。两项服务相互独立，可复用公司已有服务。基础版只需天气服务器。下面以天气网关和一台内网 Linux 地图主机 `10.0.0.21` 为例，命令中的地址、目录、样式名称和版本请换成实际值。详细图层与搜索覆盖取决于所选区域和上游数据，无法保证所有小区或门牌均有记录。

### 6.1 下载入口和格式

| 用途 | 官方或项目指定的下载页 | 需要带入内网的内容 |
| --- | --- | --- |
| 区域 OSM 原始数据 | [Geofabrik 中国及分区](https://download.geofabrik.de/asia/china.html) · [全球分区](https://download.geofabrik.de/) | 选定区域的 `.osm.pbf` 可在联网准备机完成转换 |
| 制作矢量地图包 | [tilemaker 项目](https://github.com/systemed/tilemaker) · [发布包](https://github.com/systemed/tilemaker/releases) | 生成 OpenMapTiles 兼容 `.mbtiles`，或使用公司已有兼容包 |
| 详细地图渲染 | [TileServer GL 官方部署示例](https://github.com/maptiler/tileserver-gl) · [瓦片接口](https://tileserver.readthedocs.io/en/latest/endpoints.html) | 完整版镜像和渲染资源，使用栅格 PNG 接口 |
| 容器工具 | [Docker Engine 安装](https://docs.docker.com/engine/install/) · [导出](https://docs.docker.com/reference/cli/docker/image/save/) · [导入](https://docs.docker.com/reference/cli/docker/image/load/) | 与目标 Linux 版本、架构匹配的容器环境 |
| 地址搜索程序 | [Photon 官方发布](https://github.com/komoot/photon/releases) · [运行参数](https://github.com/komoot/photon/blob/master/docs/usage.md) | 使用支持 `serve` 的 1.x JAR 和相匹配的数据 |
| 地址搜索索引 | [Photon 项目指定的 GraphHopper 下载站](https://download1.graphhopper.com/public/) | 选 Asia → CN 或自己的区域，核对数据库与 JAR 兼容版本 |
| Java | [Eclipse Temurin JDK 21](https://adoptium.net/temurin/releases/?version=21) | 目标系统的 Java 21 或 [Photon 要求](https://github.com/komoot/photon) 的更高版本 |

请保留地图、地名与样式资源的来源及署名，参阅 [OpenStreetMap 版权说明](https://www.openstreetmap.org/copyright) 和 [项目 NOTICE](../NOTICE.md)。项目不会批量抓取公共地图瓦片。以下下载和制作命令由需要详细地图的部署方另行执行，启动天气地图不会执行它们。

### 6.2 配置街道地图

如公司已有内网 XYZ 栅格瓦片，直接将 `/tiles/{z}/{x}/{y}.png` 代理到公司服务。要求 Web Mercator、XYZ 编号和 256 像素 PNG。应用从缩放级别 8 开始请求，到 18 级。矢量 PBF 和 MBTiles 数据库文件不能直接作为浏览器图片使用。

如从零准备，在联网 Linux 制图机上准备 Docker，把指定区域的 OSM 文件改名为 `region.osm.pbf`，在该文件所在目录执行。提前预留磁盘和内存，先用一个小区划验证。示例使用项目公开镜像，交付时记录实际镜像 ID 并固定已验收的版本。

```bash
docker pull ghcr.io/systemed/tilemaker:master
docker run --rm -v "$PWD:/data" ghcr.io/systemed/tilemaker:master /data/region.osm.pbf --output /data/region.mbtiles
docker pull maptiler/tileserver-gl:latest
docker image inspect --format '{{.Id}}' maptiler/tileserver-gl:latest
docker image save -o tileserver-gl.tar maptiler/tileserver-gl:latest
sha256sum region.mbtiles tileserver-gl.tar
```

按 [tilemaker 运行说明](https://github.com/systemed/tilemaker/blob/master/docs/RUNNING.md) 检查生成结果。若所用版本需要额外的海岸线、字体或样式文件，请一并在外网准备并断网试渲染。也可以从 [MapTiler Data](https://data.maptiler.com/) 获取适用的预制地图，先核对账号及授权条件。

内网地图主机先离线安装好 Docker，将镜像包和地图放进 `/srv/weather/tiles`。可将镜像归档放在挂载目录之外以节省目录扫描开销。以下使用 Bash。

```bash
cd /srv/weather/tiles
docker image load -i tileserver-gl.tar
docker run -d --name weather-tiles --restart unless-stopped --pull never \
  -p 10.0.0.21:8080:8080 -v "$PWD:/data" maptiler/tileserver-gl:latest --file region.mbtiles
curl -fsS http://10.0.0.21:8080/styles.json
```

从返回列表或服务首页找实际样式 ID。将网关模板中的 `basic-preview` 替换为该 ID。测试 `/styles/实际ID/256/级别/X/Y.png` 在覆盖范围内能返回图片，确认道路、中文标注和海岸线显示正常。缺字时为地图服务器配置含中文的本地字体和匹配的样式。只在内网允许天气网关访问 8080。

### 6.3 配置详细地名搜索

在联网准备机下载 Photon 的可运行 JAR、匹配的区域索引及 Java 运行环境。按 [Photon 项目说明](https://github.com/komoot/photon) 选择 dump，注意不同数据库主版本不可混用。若无目标区域的预制库，可按其导入文档自行生成索引，或只保留本地城市与坐标检索。地图用的 `.osm.pbf` 无法直接替代 Photon 的搜索索引。

将所选 JAR 在内网主机上命名为 `photon.jar`，索引压缩包命名为 `region.tar.bz2`，放入 `/srv/weather/photon`。使用具备该目录写权限的普通账户运行，准备好 tar 与 bzip2。示例命令针对 Photon 1.x 的内嵌数据库。

```bash
cd /srv/weather/photon
java -version
tar -xjf region.tar.bz2
test -d photon_data
java -jar photon.jar serve -h
java -jar photon.jar serve -listen-ip 10.0.0.21 -listen-port 2322
```

确保 `photon_data` 是当前工作目录的直接子目录。启动后从另一终端查询索引中存在的地点。

```bash
curl -fsSG 'http://10.0.0.21:2322/api/' --data-urlencode 'q=北京 天安门' --data 'limit=3'
```

检查结果中是否含 GeoJSON 的 `features`、经纬度和名称。验收后将相同命令和工作目录交给公司进程管理服务，限制 2322 仅供网关访问。员工端无需安装 Java。若使用公司自有搜索系统，请在网关将接口适配为 Photon 的查询和返回格式。

### 6.4 在天气平台启用

网关调通后，在天气服务器项目根目录执行下方命令。02 免安装包请先进入 `app` 目录。已有配置时只修改对应字段，保留原有下载权限设置。

```powershell
if (-not (Test-Path -LiteralPath .\offline-settings.json)) {
    Copy-Item -LiteralPath .\deploy\offline\settings.example.json -Destination .\offline-settings.json
}
notepad.exe .\offline-settings.json
```

下面是完全断网的配置示例。只用地图时将 `search_url` 设为 `""`。只用搜索时将 `street_tiles` 设为 `""`。未创建文件时两项均关闭。仅允许站点下的相对路径。修改后重启内网服务和网关。

```json
{
  "allow_history_download": false,
  "street_tiles": "/tiles/{z}/{x}/{y}.png",
  "search_url": "/geocode/"
}
```

**请通过公司域名验收详细地图。** 直接打开 8891 端口会绕过代理，此端口只负责天气程序和管理员导入。用员工电脑从公司域名进入，放大至 8 级以上查看街道，输入已知建筑并点击“内网查街道、小区和建筑”。检查请求仅访问本站 `/tiles/` 和 `/geocode/`。未安装服务、区域外无数据或代理路径错误时，应用不会自动切到公网。

## 7. 常见问题

| 现象 | 排查方法 |
| --- | --- |
| 只显示历史样例 | 分别导入真实 GFS 和卫星包；两者有独立时间轴。 |
| 员工没有导入按钮 | 属于正常行为。管理员在天气服务器本机操作，或使用命令行。 |
| 关闭了公网仍出现下载提示 | 核对 `/runtime.json` 的模式、启动端口和代理缓存，确认没有打开联网版。 |
| 内网历史预报缺少某小时 | 完整批次后段为三小时间隔，需按指定整点补齐归档。 |
| 街道或详细搜索返回 404 | 先检查公司域名是否经过网关、瓦片样式名、地区覆盖和配置文件名。 |
| 启动时报端口占用 | 检查定时任务和前台启动窗口。不要强行结束其他项目进程。 |
| 导入失败 | 核对两个 ZIP 的固定文件名、传输摘要、剩余空间、服务账号权限和最近的日志。 |
