# 立传

立传是一款面向个人创作者的 Windows 素材管理工具。把素材复制到本地库后，可以整理视频和图文、制作封面、安排多个账号的发布时间，再导入「立记」导出的 Excel 查看表现。

**Windows 10 / 11 x64 · 2.6.0**　[使用说明](使用说明.txt) · [安装与换机](docs/安装与换机说明.txt) · [2.6 分组测试](docs/分组测试记录.md) · [2.5 安全与稳定性检查](docs/安全与稳定性检查.txt)

## 日常使用

1. **建库**　选择存储位置，添加账号、发布平台和主页链接。把库放在项目目录以外，方便独立备份。
2. **整理素材**　按项目和栏目创建两级分组。从「未分组」多选素材拖进分组，或在入库时直接选择分组。分组、发布状态和排序可以组合使用。
3. **制作作品**　分别管理视频和图文。可以复用标签、复制标题和正文、制作多图层封面，或用 FFmpeg 批量转换文件。
4. **跟踪发布**　按平台和账号安排发布时间。点击发布清单里的状态即可切换本地记录，不会操作平台上的内容。
5. **查看数据**　导入立记 Excel，查看作品表现。

## 素材分组

同一份素材可以放进多个分组。上级分组汇总子分组并自动去重。选中一个项目后，点「未使用」即可挑选该项目中尚未用过的素材。

分组记录保存在 SQLite 中，按素材内容摘要关联，改名后继续有效。移出分组、删除分组都不会删除原件。整库备份带走分组、层级和成员，库内每份文件只打包一次。

## 安装、升级与迁移

安装版会检查 .NET Framework 4.8 和 WebView2。缺少组件时需要联网补装。便携版请完整解压，保留主程序旁的 `_internal` 和 `tools` 文件夹。

升级前在「库与迁移」中导出完整备份，存到素材库外，再退出旧版。**首次创建分组后，请用 2.6 或更高版本打开本库及分组备份。** 如需退回旧版，请使用升级前的备份。

换机时复制备份 ZIP，在新电脑上选择「导入整库备份」。备份没有加密，请妥善保管。不要将素材库、备份或个人日志提交到仓库。

## 源码运行

使用 Windows x64 和 Python 3.10，在项目根目录执行以下命令。建议先创建独立的 Python 环境。

```powershell
py -3.10 -m pip install -r requirements.txt
py -3.10 build-support/acquire_tools.py
py -3.10 lichuan.py
```

FFmpeg 和 FFprobe 由脚本下载并校验，也可以从同版本便携包中复制整个 `tools` 目录。

## 测试与构建

```powershell
py -3.10 qa/migration.py
py -3.10 qa/safety.py
py -3.10 qa/groups.py
py -3.10 qa/groups_ui.py
py -3.10 qa/groups_ui.py --small
py -3.10 qa/groups_ui.py --drop
py -3.10 qa/run.py
.\build.ps1 -MakePortable
.\installer\build-installer.ps1 -Compiler 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
```

更多构建参数和组件测试见[开发说明](README.txt)。第三方组件的来源和许可见[创作工具许可说明](创作工具许可说明.txt)、[前端组件说明](ui/notices.txt)及 [FFmpeg 许可](tools/LICENSE)。
