# 首次上传和发布新版本

[返回项目首页](../README.zh-CN.md) · [贡献与测试](../CONTRIBUTING.md) · [数据与授权](../NOTICE.md)

**一次提交源码，另外发布两个下载包。** 仓库保存源文件、必要的基础地图、固定的历史样例、文档和测试。下载包与校验文件放在 GitHub Releases。以下示例适用于 Windows PowerShell，请在包含 `.github`、`scripts` 和 `README.md` 的源码根目录执行。

## 1. 检查公开范围

- 项目自有代码采用 [MIT License](../LICENSE)，发布包须包含根目录的 `LICENSE` 文件。公开发布前请核对 [NOTICE.md](../NOTICE.md) 中的第三方授权，确认样例数据、截图和地图资源可以按预期方式分发。
- 仅提交 `.env.example` 中的示例配置。真实凭据、公司内网配置、个人简历、运行数据、日志、虚拟环境、依赖目录和压缩包均应留在本地。
- 运行 `git config user.name` 和 `git config user.email` 核对提交署名。若希望隐藏个人邮箱，可从 [GitHub 邮箱设置](https://github.com/settings/emails) 复制自己的 noreply 地址，然后在当前目录运行 `git config user.email "复制的完整地址"`。参阅 [GitHub 邮箱说明](https://docs.github.com/zh/account-and-profile/concepts/email-addresses)。

## 2. 验证并打包

先完成 [联网版依赖安装](../README.zh-CN.md#联网版部署)。依次执行，遇到错误先停下排查。

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m scripts.package_release
Get-ChildItem .\dist
```

打包命令只使用 Python 标准库，不会下载最新气象资料、地图或搜索数据库。产物如下。

| 文件 | 供谁使用 |
| --- | --- |
| `dist\weather-platform.zip` | 联网用户、数据采集机 |
| `dist\weather-platform-offline.zip` | 内网服务器管理员 |
| `dist\SHA256SUMS.txt` | 核对两个 ZIP 的 SHA-256 摘要 |

用 `Get-FileHash .\dist\*.zip -Algorithm SHA256` 与摘要文件逐项核对。发布前在临时目录分别解压两个包，验证对应的启动入口。内网包还需要准备离线依赖，见 [部署手册](OFFLINE.md)。

**只把上表的三个文件作为 Release 附件。** 本机的 `从这里开始` 文件夹单独存放个人快捷入口和公司免安装包，后者含本地气象资料和 Python 运行环境，不公开发布。

## 3. 首次提交

如果目录尚未初始化，可执行 `git init -b main`。已存在 `.git` 的项目跳过初始化。确认当前分支为 `main`、没有意外的远程地址。

```powershell
git status --short --branch
git remote -v
git add --dry-run -- .
git add -- .
git diff --cached --check
git -c core.quotePath=false diff --cached --stat
```

请查看暂存列表。`examples/recorded` 中的少量样例和 `frontend/atlas` 中的基础地图属于项目。`从这里开始`、`data`、`offline-data`、`wheelhouse`、`logs`、`dist`、`.venv`、`.venv-offline`、`docs/RESUME.md`、`offline-settings.json` 和 `.env` 不应出现。请使用 Git 上传，网页拖入整个项目文件夹会绕过本机的忽略规则。

确认无误后创建本地提交。

```powershell
git commit -m "发布天气地图联网版和内网版"
```

## 4. 创建 GitHub 仓库并推送

1. 登录 [GitHub 新建仓库](https://github.com/new)，仓库名建议为 `weather-platform`。选择所有者和可见性。保持新仓库为空，不额外创建 README、.gitignore 或 LICENSE。
2. 在新仓库页面复制 HTTPS 地址，通常为 `https://github.com/用户名/weather-platform.git`。
3. 如果 `git remote -v` 没有输出，执行下方命令，在提示时粘贴复制的地址。

```powershell
$remote = Read-Host "粘贴 GitHub 仓库的 HTTPS 地址"
git remote add origin $remote
git remote -v
git push -u origin main
```

如果已存在正确的 `origin`，只需执行最后一行。如果地址不同，先核实目标仓库。首次推送按 Git 凭据管理器提示完成授权，仓库地址中不要包含密码或令牌。如果远端已有提交，请先核对双方历史，避免强制推送。详见 [GitHub 导入本地仓库](https://docs.github.com/zh/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github) 和 [Git 凭据管理](https://docs.github.com/zh/get-started/git-basics/caching-your-github-credentials-in-git?platform=windows)。

推送完成后在 GitHub 检查首页图片、文档链接和 **Actions** 的检查结果。推送代码不会自动创建 Release。

## 5. 给用户提供两个下载版本

1. 进入仓库的 **Releases → Draft a new release**，首次发布也可能显示 **Create a new release**。
2. 选择与测试通过的提交对应的目标。首次版本号可用 `v1.0.0`，仅在确定版本号后创建该标签。
3. 填写标题和发行说明，将第 2 步生成的两个 ZIP 和 `SHA256SUMS.txt` 一并拖到附件区域。可以先保存草稿，确认后再发布。
4. 打开该版本的 **Assets**，检查三个文件名和大小。GitHub 自动提供的 **Source code** 归档不含单独生成的内网包。完整操作见 [GitHub 发行版说明](https://docs.github.com/zh/repositories/releasing-projects-on-github/managing-releases-in-a-repository)。

以下内容可以用作首个版本的发行说明。

> **Weather Platform · 天气地图**
>
> - 个人电脑或联网采集机下载 `weather-platform.zip`，可以下载 NOAA GFS 预报和 EUMETSAT 卫星资料。
> - 隔离网络下载 `weather-platform-offline.zip`。请先阅读包内的 `docs/OFFLINE.md`，在联网准备机收集 Python 3.14 运行依赖。
> - 两个版本都提供基础地图和历史样例。离线详细街道和地址搜索需要另备区域数据，操作步骤见包内 `docs/OFFLINE.md` 开头的「离线街道地图快速上手」。最新气象数据需另行更新或导入。
> - `SHA256SUMS.txt` 提供下载校验值。

## 6. 后续维护

修改代码后重新执行测试和打包。确认新提交已推送并通过检查，再创建新版本并上传对应附件。保留旧标签和旧发行版供用户回退。已绑定正确上游分支后，正常更新可使用 `git push`。
