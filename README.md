# 《无声狂啸》简体中文补丁

为 Steam Windows 版《I Have No Mouth, and I Must Scream》制作的全剧情简体中文补丁，支持**决定版和经典版**。从 AM 的开场独白，到五位主角各自的经历，再到终章和各个结局，都可以读中文、听原版英文配音。

**[下载 v1.0.0 汉化补丁 ZIP](https://github.com/zhangchuancheng/ihnmaims-zh-cn/releases/download/v1.0.0/ihnmaims-zh-cn-v1.0.0.zip)** · [查看所有版本](https://github.com/zhangchuancheng/ihnmaims-zh-cn/releases) · [安装、校验与还原说明](full-release/安装与游玩.md)

## 开始游玩

1. 在 Windows 的 Steam 中安装《无声狂啸》，退出正在运行的游戏。本补丁适配 App ID `245390`、构建号 `21176455`。
2. 从上方链接下载补丁 ZIP，**完整解压**到一个准备长期保留的文件夹。
3. 根据自己玩的版本双击对应文件。首次运行会使用本机游戏文件生成中文版，之后仍从同一入口启动。

| 你玩的版本 | 双击文件 | 进入游戏后 |
| --- | --- | --- |
| 决定版 | **启动决定版中文.cmd** | 语言选择 **English**。选 **Continue / Load Game** 继续决定版存档，或选 **New Game**。启动器会一并打开中文字幕程序。 |
| 经典版 | **启动经典版中文.cmd** | 汉字直接显示在游戏画面里。经典版使用自己的存档，位置为原游戏目录下的 `ChineseStory\Saves`。 |

从新游戏开始时，开场石碑上出现中文「恨」，即可确认开场汉化已生效。要返回原版，关闭汉化版后，从 Steam 原有入口启动。需要手动指定安装目录、检查文件状态或保留存档后移除补丁，请参阅[详细安装说明](full-release/安装与游玩.md)。

## 汉化范围

戈里斯特、本尼、埃伦、尼姆多克、泰德的五条路线均已翻译，包含场景调查、物品互动、对话选项、失败反馈、心理档案，以及终章和各角色结局。七份正式剧本表合计 **4,078 条非空文本**，另有 524 条界面与场景名称等文本，以及游戏文件中保留的 492 条演示剧本文本。

译文依据英语版制作，使用离线翻译模型起草，并按人物、剧情与解谜语境对照校订。输入型谜题保留游戏识别的暗号拼写。配音、决定版外层菜单和部分场景美术保留英文。

![戈里斯特走出舱房后，飞艇走廊的对白以简体中文显示](preview/full/gorrister-corridor.png)

## 文件与致谢

补丁提供差异数据、译文和启动工具，需要玩家自己的 Steam 游戏文件。仓库中的 `full-release/` 对应玩家下载包，`tools/`、`player/` 和 `full/` 保存资源构建工具、字幕程序源码及译文校订。

中文位图使用 Noto Sans SC 生成。经典版使用游戏自带的 ScummVM。授权和适配细节见 [Noto Sans SC 授权](licenses/NotoSansSC-OFL.txt)与[经典版适配说明](full-release/Classic/ScummVM适配说明.md)。
