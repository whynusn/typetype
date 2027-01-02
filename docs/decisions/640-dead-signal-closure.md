# ADR-640: 死信号与死路径收口——无承接信号删除、本地预览整链移除

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：桥接 6 个无 QML 承接信号 + 适配器对应信号/转发；本地预览批量读取死路径整链（桥接槽、适配器方法、信号、代次计数、构造注入）
> 前置：ADR-630 已知局限点名 `localTextContentsLoadFailed` 死路径删除另立项；ADR-639 已知局限点名桥接死信号 API 面清理另立项——本轮即该清理

## 背景

全仓盘点桥接 165 个 Signal 的发射与承接（QML `Connections` handler 或 Property `notify`）：恰好 6 个无承接——

1. `aiTextGenerated`：从不发射。AI 生成走 `aiTextPartial` 流式累积 + 载文信号，生成完成无独立信号需求。
2. `localTextContentsLoaded` / `localTextContentsLoadFailed`：入口槽 `requestLocalTextContents` 全仓无 QML/Python 调用方（本地文库预览早已由载文中心本地 tab 承担，`test_qml_pages` 甚至断言面板不得调用它）。桥接槽、适配器方法、两信号、预览代次计数、`TextAdapter` 的 `local_text_loader` 构造注入整链皆死；`LocalTextLoader` 端口本身仍被文本源网关使用，不动。
3. `zitiSchemeImported`（适配器 `schemeImported`）：导入成功后适配器连锁 `loadSchemes()` + `loadScheme(name)`，界面反馈由 `zitiSchemesLoaded` / `zitiSchemeLoaded` 回包承接，导入信号无人听。
4. `readerFontUrlChanged`：QML 只读 `readerFontPath` 属性（`readerFontPathChanged` 为其 notify），URL 形信号无人听，`setReaderFontPath` 为它多算一次 `QUrl`。
5. `registryIndexLoadingChanged`（适配器同名信号）：发现页自管 `_loading`，成败由 `registryIndexLoaded` / `registryIndexFailed` 回包落定。适配器内部 `_registry_loading` 防重入标志是活的，只删信号与转发，标志保留。

死信号的危害不在运行时（发射无人听、无开销），在读代码的人：误以为有反馈承接、为它维护转发与测试 pin、新增失败路径时还要逐个判断它算不算承接（ADR-630 就为它多做一轮核查）。R3 三重收益：UX 不变（无可见行为变化）、DX 提升（API 面只剩真承接）、AX 提升（盘点断言锁死，agent 不再误判承接关系）。

## 决定

**桥接信号只留有承接的：6 个死信号连同转发与适配器对应信号删除，本地预览死路径整链移除。**

1. **桥接**（`presentation/bridge.py`）：删 6 个 Signal 定义、3 处转发 connect（文本预览两路、注册表加载、字提示导入）、`requestLocalTextContents` 槽、`setReaderFontPath` 尾部的 `QUrl` 计算与发射。
2. **适配器**：`text_adapter` 删两信号、`requestLocalTextContents` 方法、`_preview_generation` 代次计数、`local_text_loader` 构造参数与字段（容器装配与 22 处测试构造同步去参；网关的同名注入保留）；`ziti_adapter` 删 `schemeImported`，`_on_scheme_imported` 只留连锁重载；`registry_adapter` 删 `registryIndexLoadingChanged`，`_set_registry_loading` 只维护防重入标志。
3. **盘点断言锁死**：新测试全仓盘点桥接 Signal——每个必须有 QML handler 或作 Property notify，否则红。新写信号若无人承接，当场被抓，不再攒到下一轮清理。
4. **文档同步**：`docs/reference/bridge-slots.md` 删本地预览三行；ARCHITECTURE.md 未逐信号列此六路，不同步。CHANGELOG Unreleased 追加 Removed 一行（用户不可见，记 API 面变化）。

不删的边界：桥接槽的无 QML 直调者（如 `exportCharStats*To` 程序化变体、`importZitiScheme`）不在本轮——槽是程序化 API 面、内部亦有分派调用，与「发射无人听」的信号性质不同；若将来清理，须逐槽核内部调用方，另立项。

## 测试

新文件 `tests/test_dead_signal_closure.py`（3 则）：桥接信号全盘点无孤儿、死信号与死路径名字在桥接/三适配器中绝迹、注册表防重入标志删信号后仍如实置位复位。既有 pin 同步：本地预览 4 则适配器测试与桥接分派 2 则随死路径删除；`test_adr585` 字体路径三则改只认 `readerFontPathChanged`；`test_adr608` 导入三则删信号断言、保留连锁重载断言；phase8/9 五处相邻槽 pin 改锚 `queueTextSession`；`test_ziti_import` pin 改锚失败信号。

## 截图

本阶段无界面变化（删的都是无人承接的信号与无调用方的路径，QML 一字未动），不附截图。

## 验证

- 目标测试 `tests/test_dead_signal_closure.py` + 相关既有（text_adapter / ziti_import / adr608 / adr585 / adr580 / qml_pages / registry_adapter）：**208 passed**；`ruff check`（src 全量 + 改动测试）通过，改动 Python 文件 `ruff format --check` 通过。
- 全量（`--source=src`，`hidden_files/coverage_adr640_full_run.log`）：**11238 passed / 10 failed**——10 则均为本轮 pin（mock 桥计数 191 槽/165 信号改 190/159）与一处误删（`test_adr556` 的 Infra 构造参被机械删除误伤，已恢复），修复后单跑 75 passed；有效全量 **11248 passed / 0 failed**（上轮 11251，删死路径测试 6 则、新增 3 则），与空基线比对新增失败 0。src/ 19912 句：全量仅 container.py 因上述 9 则失败缺 54 句，该两文件单跑覆盖率 container 100%，合并口径 src 100%。
- hub / texts 本轮未动。

## 已知局限

- 盘点断言只查桥接 Signal 的 QML handler / notify 承接；适配器信号若只转发到桥接死信号之外的无人听处、或 QML handler 存在但函数体为空，盘点抓不到——本轮人工核查适配器信号转发链无此情形。
- 桥接槽的死 API 面（无 QML 直调的程序化变体）未清理，见上「不删的边界」。
