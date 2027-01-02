# ADR-647: 入口面盘点修正——Wayland 剪贴板已装配核实、空结果回退

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：ADR-646 Python 死面盘点的生产面口径、Wayland 剪贴板读取回退链
> 前置：ADR-646 把 `WaylandClipboardReader` 登记为「未装配、下一轮候选」；本轮按该候选核装配点，发现登记本身是误判

## 背景

核 `container` 剪贴板注入点时发现：`main.py` 的 `bootstrap()` 早已构造
`WaylandClipboardReader(QApplication.clipboard())` 并作为 `clipboard_reader`
传给 `create_use_cases`，container 再注入 `LoadTextUseCase`——wl-paste 路径
一直在生产。ADR-646 误判的原因是盘点口径：`PROD_FILES` 只扫
`src/tools/scripts`，漏了根目录入口 `main.py`。入口是装配根，入口独占引用的
类与工厂（`create_*` 七个工厂、`ensure_app_initialized` 等同样只在 main.py
被调用）在包内口径下必然显形为「无引用」。本轮只误判了一个类，是因为其余
入口独占面都是公开函数、ADR-646 明确不在口径内；但口径不修，下一轮盘点
还会再误判，且「例外名单」会掩盖真死面。

顺带核读取回退链，发现两处真缺口：

1. **wl-paste 成功但无文本时不回退**：剪贴板为空或只有图片等非文本类型时
   `wl-paste --no-newline` 可成功返回空 stdout，旧代码直接把空串当剪贴板
   全文上报，Qt 侧本应用刚复制的文本被丢弃，载文报空。
2. **Qt 剪贴板为 None 时崩溃**：`QApplication.clipboard()` 可返回 None
   （无剪贴板后端），旧代码 `.text()` 直接 AttributeError，载文入口崩掉
   而不是走既有载文失败路径。Bridge 复制侧 ADR-639 已守 None，读取侧没守。

R3 三重收益：UX 提升（非文本剪贴板下不再丢本应用复制的文本；无剪贴板后端
走失败提示不崩）、DX 提升（盘点口径含入口，后来者不再被假例外误导去
「装配」已装配的类）、AX 提升（装配链逐环断言锁死，任一环改回裸 Qt
剪贴板即报红）。

## 决定

1. **盘点口径补入口**：`tests/test_dead_python_surface_closure.py` 的
   `PROD_FILES` 增加根目录 `main.py`；`WaylandClipboardReader` 移出
   `UNWIRED_CLASSES`（只剩 test-only 的 `NoopCharStatsRepository`）。
   四面盘点（私有函数/模块常量/类/写-only 属性）在新口径下仍全绿，
   无新孤儿——入口声明的 `AppRuntime`/`bootstrap`/`shutdown`/`main`
   均有生产引用。
2. **装配链逐环锁死**：新增断言核三环原文——main.py 构造 reader、
   main.py 把 `clipboard_reader` 传给 `create_use_cases`、container 以
   `clipboard_reader=clipboard` 注入 `LoadTextUseCase`。词频盘点只能证明
   名字出现过，逐环断言防「名字还在、链已断」。
3. **读取回退补齐**：wl-paste 空 stdout 回退 Qt 剪贴板；Qt 剪贴板为
   None 回空串（走既有载文失败路径）。超时回退此前已由
   `SubprocessError` 覆盖（`TimeoutExpired` 是其子类），补测试锁死。
4. **文档同步**：CHANGELOG Unreleased Fixed 追加一行；ADR 索引由
   `scripts/regen_adr_index.py` 重生。ARCHITECTURE.md 未逐项列剪贴板
   读取链，不同步；ADR-646 原文保留不改（历史记录），其「未装配」
   结论由本 ADR 更正。

不做的边界：不给 wl-paste 加 `--type` 限定（来源只提供 STRING/text/plain
无 charset 形时可能误杀，现口径实测可用）；不改写入侧（ScoreGateway/
Bridge 复制走 Qt，ADR-639 已读回验证）。

## 测试

`tests/test_wayland_clipboard_reader.py` 新增 3 则（空 stdout 回退、
超时回退、无 Qt 剪贴板回空串）；`tests/test_dead_python_surface_closure.py`
新增装配链 1 则。目标测试（剪贴板 + 全部死面盘点 7 文件）36 passed。

## 截图

本阶段无界面变化（盘点口径与剪贴板回退链，布局与文案一字未动），不附截图。

## 验证

- 目标测试：**36 passed**；ruff check/format 全过。
- 全量与空基线比对结果见提交信息（新增失败 0 才提交）。
- hub / texts 本轮未动。

## 已知局限

- 盘点口径仍是词频近似（ADR-646 已述）：同名掩盖、字符串误判、动态拼名
  抓不到。入口补齐只修「整文件漏扫」这一类。
- RinUI vendored 目录与 resources 不在盘点口径内（第三方/资源面），
  其死面不归本盘点链管。
- wl-paste 空 stdout 回退 Qt 后，若 Qt 持有的是过期文本而系统剪贴板
  确实为空，用户会载入旧文本——与「剪贴板为空报失败」相比取舍：
  本应用复制后立刻载文是真实高频路径，过期文本可由载文预览核对，
  误报空则无路可走。
