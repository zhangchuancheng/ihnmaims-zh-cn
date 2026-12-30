# 《无声狂啸》简体中文补丁

**[下载 v1.1.1 中文补丁 ZIP](https://github.com/zhangchuancheng/ihnmaims-zh-cn/releases/download/v1.1.1/ihnmaims-zh-cn-v1.1.1.zip)**　·　[版本记录](https://github.com/zhangchuancheng/ihnmaims-zh-cn/releases)　·　[校验文件](https://github.com/zhangchuancheng/ihnmaims-zh-cn/releases/download/v1.1.1/ihnmaims-zh-cn-v1.1.1.zip.sha256)　·　[反馈问题](https://github.com/zhangchuancheng/ihnmaims-zh-cn/issues/new?template=feedback.md)

[I Have No Mouth, and I Must Scream](https://store.steampowered.com/app/245390/)　·　Steam · Windows · Build 21176455　·　游戏所在盘建议留出 5 GB，供两个版本共用

同一个补丁包含决定版和经典版。决定版用独立窗口显示中文字幕，经典版由引擎直接绘制汉字。两者都保留英文配音。

![决定版 · 飞艇走廊对白](preview/full/gorrister-corridor.png)

## 安装与启动

补丁需要本机已安装的游戏。请下载上方 ZIP，完整解压后再操作。

1. 在 Steam 安装游戏并退出正在运行的游戏和字幕程序。把补丁完整解压到独立文件夹，保留整个文件夹。
2. 选择下表中的一个入口。首次运行时会生成对应副本。若找不到游戏，粘贴 Steam「管理 → 浏览本地文件」打开的 `IHNMAIMS` 路径。
3. 以后从同一个脚本进入。新游戏开场石碑上的中文「恨」可用于确认汉化。

| 版本 | 每次启动用哪个文件 | 进入游戏后 |
| --- | --- | --- |
| 决定版 | **启动决定版中文.cmd** | 选择 **English**，保持字幕程序运行。选 Continue / Load Game 读档，或选 New Game。 |
| 经典版 | **启动经典版中文.cmd** | 游戏引擎直接显示中文，无需另开字幕程序。 |

[手动指定目录、检查状态与还原](full-release/安装与游玩.md)

## 本版更新

**v1.1.1**　查找游戏时跳过离线的 Steam 库。修复从部分 PowerShell 环境启动时找不到校验命令、报错后仍返回成功码的问题。决定版新增启动文件检查和修复。沿用 v1.1.0 的修订译文。

## 游戏内实测截图

![决定版 · 对话选项](screenshots/choices.png)

| 经典版 · 埃伦的独白 | 经典版 · 泰德的操作界面 |
|:---:|:---:|
| ![经典版 · 埃伦的独白](screenshots/ellen.png) | ![经典版 · 泰德的操作界面](screenshots/ted.png) |

## 汉化范围

覆盖戈里斯特、本尼、埃伦、尼姆多克、泰德五条路线的调查、互动、对话、选项、心理档案、终章及各结局。七份正式剧本有 4,078 条非空文本，另有 524 项界面及场景名称等文本和 492 条演示剧本文本。输入型谜题保留暗号拼写，决定版外层菜单与部分场景美术保留英文。

## 存档、更新与卸载

- 决定版副本 `IHNMAIMS_zh_cn` 位于原游戏目录旁，可继续决定版进度。经典版副本在原游戏目录内的 `ChineseStory`，存档在 `ChineseStory\Saves`。两版进度分开。
- 从 v1.0.0 或 v1.1.0 升级时，先退出游戏和字幕程序，备份存档，把新版解压到新文件夹，从新入口启动。启动器会更新对应副本并保留已有存档。请勿混用不同版本的字幕表和程序。
- 返回原版可从 Steam 启动。如果原版装过开场样章，仍会看到样章。要卸载请先备份进度，特别是经典版 Saves，再移除本补丁生成的两个副本和解压目录，保留原版 `IHNMAIMS`。

## 常见问题

**看到短条纹却没有字幕？** 退出游戏和字幕程序，用决定版中文脚本重新进入。不要直接打开副本 EXE。也可尝试经典版。

**显示 Not ready？** 关闭游戏和字幕程序，检查原版文件，重新从相应脚本启动。决定版会补齐缺失的启动文件。如果提示补丁文件缺失，请重新解压整个 ZIP。

**找不到 Steam 库？** 接好游戏所在硬盘，再按提示粘贴原版目录路径。经典版也要选择 IHNMAIMS 根目录。

**如何校验下载包？** 同时下载 ZIP 和同名的 `.sha256` 文件。在下载目录打开 PowerShell，运行 `Get-FileHash -Algorithm SHA256 .\ihnmaims-zh-cn-v1.1.1.zip`，核对输出与校验文件中的 64 位值。若不一致，请重新下载。

## 测试与反馈

已在两版检查中文显示。用隔离测试目录验证决定版升级、存档保留、缺失 EXE 的检测和修复、经典版准备与状态检查。字幕缩放和心理档案续页通过回归测试。未穷举全部分支、分辨率和显示缩放组合。

欢迎在 [Issues](https://github.com/zhangchuancheng/ihnmaims-zh-cn/issues) 提交[问题反馈](https://github.com/zhangchuancheng/ihnmaims-zh-cn/issues/new?template=feedback.md)。请附上补丁版本、游戏 Build、决定版或经典版、角色、场景、显示缩放比例，有报错时请保留原文。截图请遮住个人信息，涉及剧情请在标题标记剧透。

## 制作与授权

译文依据英文版，使用离线翻译模型起草，并结合剧情和解谜语境校订。v1.1.0 修订 1,121 条剧本文本和 13 处界面及物品、场景名称。中文位图使用 [Noto Sans SC](licenses/NotoSansSC-OFL.txt)。经典版使用游戏附带的 [ScummVM](full-release/Classic/ScummVM适配说明.md)。[full-release](full-release/) 保存玩家版文件，构建工具、字幕源码和校订表分别在 tools、player 和 full 目录。

本项目为非官方玩家汉化，需自行拥有游戏。补丁不含游戏本体。原作及相关素材归各自权利人所有。详见[使用与授权说明](LICENSE.md)。
