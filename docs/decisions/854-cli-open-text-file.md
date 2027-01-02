# ADR-854: 命令行打开文本文件（位置参数进导入预览）

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，cli_args 预检、main 启动接线、桥接信号、
> MainDropImport 路由。无新界面文字（R2）。

## 盘点结论

拖放线（ADR-841–848）、粘贴线（ADR-849/852）与仓库链接
（ADR-853）让文件、纯文本与订阅地址任意页进窗；剩的入口
缺口是启动本身。ADR-753 起命令行位置参数一律退出 2
（「打开文本文件请在应用内操作」），于是文件管理器「打开
方式」选 TypeType、终端 `typetype ~/text.txt` 都打不开——
文件明明已经在手边，还得先开应用再拖/选一遍。

## 决策

- **收一个文本文件位置参数**：`.txt`/`.md`/`.markdown`
  （大小写不敏感，与导入对话框/拖放同口径），本地路径或
  `file://` 地址（桌面文件关联 %f/%u 两种形态，% 转义、
  Windows 盘符、UNC 主机名与桥接 `_dropped_file_path`
  同口径还原）。Qt 开关可混排，`--` 后全是位置参数
  （`-x.txt` 这类横线开头文件名可打开）。
- **预检在 cli_args（Qt 导入与播种之前）**：只 stat 不
  打开——不存在/不是普通文件（目录、FIFO、设备，预览
  读取会阻塞或无尽读）/扩展名不认/非 file 协议地址/
  一次给多个/`-` 标准输入，一律退出 2 明说、不播种。
  脚本拼错路径立刻知道，不等窗口开了才发现没打开。
  `--help`/`--version` 仍优先退出 0。
- **启动后进导入预览，不直接载入跟打**：main 把文件参数
  从 argv 剥掉再交给 QApplication（位置参数不是 Qt
  开关），原文经 `bootstrap(open_file=...)` 在主窗口加载
  后由桥接 `request_open_text_file` 统一成 `file://`
  地址发 `openTextFileRequested`（信号 156→157，无新
  槽）；MainDropImport 常驻 Connections 按拖放文本同路
  `routeFiles([url], "text")`——push 导入文本页、核对
  currentPage、调 `loadDroppedTextFile` 填预览，标题/
  确认仍归用户，与拖放/粘贴完全同口径。桥接再认一次
  扩展名且拒绝 `https://…/x.txt` 冒充本地路径（防御
  程序化调用）；相对路径按启动 cwd 解析成绝对地址。
- **单实例不变**（ADR-755）：已有实例运行时带文件参数的
  第二次启动仍明说退出 1；把文件转发给运行中实例需要
  IPC 通道，不在本轮范围。

## 验证

- 目标测试 `tests/test_adr854_cli_open_file.py` 18 例：
  单文件/md/markdown/大写、file:// 转义、Qt 开关混排与
  `--`、横线文件名、不存在/类型不认/目录/多文件/`-`
  退出 2、help/version 优先、桥接发 file:// 与拒绝
  https 冒充、main 剥离与加载后发信号、QML 路由契约。
  ADR-753 旧断言同步（不存在的 .txt 改报「文件不存在」），
  信号计数 156→157。
- 离屏真机探针（隔离 HOME，`bootstrap(open_file=...)`
  打开含空格/# 的 .md）：启动即落导入文本页，预览含
  正文与文件名，截图
  `screenshots/adr854-after/cli-open-preview.png`。
- ruff check 过（bridge.py 既有 format 差异不动）；
  全量分片与基线比对见提交信息。
