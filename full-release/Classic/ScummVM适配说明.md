# 经典版识别与中文字库

此入口使用玩家安装目录 `Classic\ScummVM\scummvm.exe` 中的 ScummVM 2.9.1。安装器制作该程序的独立副本，并将 SAGA 中文 CD 版本识别表中 `scream.res`、`scripts.res` 的数据指纹和文件大小更新为本补丁生成的值。这四项修改的原值、新值和位置均记录于 `patch\engine.json`。程序会核验输入与结果的 SHA-256。

对应上游源码在随 Steam 游戏提供的 `Classic\Source\scummvm-2.9.1.zip` 中。版本表位于 `engines/saga/detection_tables.h`，中文字形读取与换行位于 `engines/saga/font.cpp`。中文 CD 模式使用双字节字形索引；本补丁根据简体译文生成字形，沿用这个模式进行显示。因此，调试日志或窗口标题中可能出现引擎原有的 Chinese (Traditional) 名称。

ScummVM 由 ScummVM 团队开发，其授权和版权声明见随游戏提供的源码及 `Classic\ScummVM\docs`。[ScummVM 项目](https://www.scummvm.org/)
