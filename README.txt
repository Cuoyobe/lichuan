立传 2.7.0  开发与安装包构建

Windows x64，Python 3.10，Inno Setup 6.7.3。应用使用 .NET Framework 4.8 或更高版本、WebView2 Runtime 和本地 FFmpeg / FFprobe。应用无需独立安装 Python。

从源码启动
py -3.10 -m pip install -r requirements.txt
py -3.10 build-support/acquire_tools.py
py -3.10 lichuan.py

可以从相同工具版本的便携包复制整个 tools 目录，替代下载步骤。build.ps1 会核对两个工具的哈希。

构建 Windows 程序和可选便携包
.\build.ps1 -MakePortable

构建安装程序
.\installer\build-installer.ps1 -Compiler 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'

两条命令均可指定相同的 -BuildRoot 参数以使用其他输出目录。请为每次打包选择新的构建目录。应用的 dist\立传 文件夹中应同时存在立传.exe、_internal 和 tools。不要仅复制主 EXE。

安装包构建脚本默认在 build\redist 获取微软官方的 ndp48-web.exe 和 MicrosoftEdgeWebview2Setup.exe，也可用 -Redist 指定包含两份微软安装程序的文件夹。脚本会检查微软 Authenticode 签名和文件说明，自动把文件的 SHA-256 写入安装程序供运行时核验。默认本地构建未签名。正式发布使用 cube 自签名证书，步骤见 docs/更新与签名.md。

应用启动入口为 lichuan.py。界面在 ui，转换策略在 converter.py，工具和封面读写在 studio.py，素材入库与校验在 vault.py，立记数据导入在 framelog.py。新安装版与便携版使用同一套用户设置。兼容导入 2.1 至 2.6 的库。磁盘变更和中断恢复在 fileops.py，本地日志在 diagnostics.py。不要同时编辑同一个库。

media_groups.py 和 ui/groups.js 负责两层虚拟分组。首个分组与两张索引表在同一事务中创建，库格式切换到 LiChuan_2.6。组名不用于构造文件路径。media_members 以素材 SHA 和分组编号为联合主键，按组建立反向索引。导入新素材时在同一事务中加入分组。删除分组或彻底删除素材时由外键清除对应联系。恢复整库时先校验层级和成员，再写入临时库，最后整体迁入新位置。

installer\setup.iss 负责安装位置、快捷方式、覆盖安装和标准卸载。按当前 Windows 用户安装，AppId 和 AppMutex 须跨版本保持不变。禁止用递归清空目录的方式卸载。installer\runtime.iss 负责两个微软组件的检查、异常处理和重启提示。升级前先关闭立传。
安装包在组件就绪时无需下载。缺少组件时将使用随附微软引导程序联网补装。启动 .NET Framework 安装程序可能需要用户同意管理员授权，取消或异常时立传会暂停安装。系统重启由用户决定。

独立回归测试
py -3.10 qa/migration.py
py -3.10 qa/safety.py
py -3.10 qa/updates.py
py -3.10 qa/groups.py
py -3.10 qa/groups_ui.py
py -3.10 qa/groups_ui.py --small
py -3.10 qa/groups_ui.py --drop
py -3.10 qa/run.py
py -3.10 qa/runtime_test.py "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"

迁移测试使用临时库并测试损坏备份。分组界面测试和转换测试需先准备 tools。分组界面测试在独立临时目录中启动隐藏的 WebView2 窗口，测试默认尺寸、小窗口和外部文件拖放。组件测试使用 Inno Setup 执行真实的检测阈值和异常分支，用模拟状态及无效载荷代替微软组件，不修改已经安装的系统环境。测试范围和限制见 docs/分组测试记录.md。

技术参考
Inno Setup  https://jrsoftware.org/
简体中文语言文件  https://github.com/jrsoftware/issrc/blob/main/Files/Languages/ChineseSimplified.isl
WebView2  https://learn.microsoft.com/zh-cn/microsoft-edge/webview2/concepts/distribution
.NET Framework  https://learn.microsoft.com/zh-cn/dotnet/framework/install/how-to-determine-which-versions-are-installed
FFmpeg 与其他组件的版本和许可请见创作工具许可说明.txt、tools 和 ui 下的许可文件。
