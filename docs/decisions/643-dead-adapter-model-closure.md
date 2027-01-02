# ADR-643: 适配器内部信号盘点锁死、开源文库模型死面收口

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：全部适配器信号盘点断言 + `OpenLibraryListModel` 4 个死属性、2 个独占 notify 信号、1 个死槽删除
> 前置：ADR-640/641/642 锁死桥接信号/槽/属性三面；ADR-642 已知局限明记「适配器内部信号仍只靠转发链间接覆盖，无独立盘点」，本轮收口该局限

## 背景

全仓盘点 13 个适配器文件的全部 Signal（约 130 个）：逐个核发射点与承接 connect。结论是适配器面无真死信号——每个信号在本文件都有发射点（直写 `emit`，或把 `.emit` 作回调传出：char_stats 成功信号经 `_dispatch`、ziti 失败信号经 worker `failed.connect` 都是后者，初盘时直写计数为 0、复核后确认活），且在 src 内都有承接 connect（同名信号 `loadingChanged`/`configChanged`/`textLoaded` 各有 2 个声明适配器、2 处 connect，不存在一处承接冒充两处）。

盘点顺带扫到桥接之外的另一张假 API 面——`OpenLibraryListModel`（QML 经 `appBridge.openLibraryModel` 持有）：

1. `totalEntryCount` / `matchedEntryCount` / `groupCount` / `searchActive` 四个 Property 无任何 QML/JS 读取方（计数与搜索活跃态界面本就由行集本身与搜索框文本表达，R1 布局即说明）。
2. `countsChanged` / `searchActiveChanged` 两个信号只作上述死属性的 notify，无 connect 承接——每次重建/搜索切换都在发无人听的信号。
3. `isExpanded` 槽无 QML 调用方（展开态由行 role 表达，键盘左右键走 `toggleGroup`）；Python 侧 `is_expanded` 是活入口，保留。

危害与 ADR-640/641/642 同款：不在运行时，在读代码的人——后来者会以为计数属性有人读、为它维护 notify 与测试 pin。R3 三重收益：UX 不变（无可见行为变化）、DX 提升（模型面只剩真读取方 `sourceLabels` 与 5 个真调用槽）、AX 提升（适配器+模型两面盘点断言锁死，agent 不再误判承接关系）。

## 决定

**适配器信号盘点断言锁死；模型只留有读取方/调用方的面，死属性/死信号/死槽删除。**

1. **模型**（`presentation/models/open_library_model.py`，净删 30 行）：删 4 个 Property 与 getter、2 个 Signal 定义、2 处发射（`_rebuild` 尾的 `countsChanged`、`setSearch` 的活跃态翻转判定与 `searchActiveChanged`）、`isExpanded` 槽。`_search`/`_groups`/`_entries` 状态与 `is_expanded`/`default_expanded` Python 入口保留。
2. **盘点断言锁死**（新测试 3 则）：每个适配器信号必须有发射点且 connect 数不少于同名声明适配器数；模型每个 Property/Slot 必须有 QML/JS 读取方/调用方；7 个死名在模型文件中绝迹且下游状态保留。
3. **文档同步**：CHANGELOG Unreleased 追加 Removed 一行；ADR 索引由 `scripts/regen_adr_index.py` 重生。ARCHITECTURE.md 未逐属性列此四路，不同步；`docs/reference/qml-pages.md` 只登记模型本身，不同步。

不删的边界：worker 信号（`succeeded`/`failed`/`finished`/`chunk`/`infoReady`）与键盘监听 `keyPressed` 本轮人工核查均有发射与承接，但不在盘点断言口径内（声明形态与承接形态与适配器不同，硬并入会稀释断言语义）；`sourceLabelsChanged` 是活属性 `sourceLabels` 的 notify，保留。

## 测试

新文件 `tests/test_dead_adapter_model_closure.py`（3 则）：适配器信号全盘点无孤儿、模型属性/槽全盘点无孤儿、死面绝迹且下游保留。既有 pin 同步（`test_adr551_src_gaps.py`）：两处以 `countsChanged` 作重建探针的早退测试改锚模型内置 `modelReset`；`searchActiveChanged` 弧测试改锚行为（活跃态内换词仍重建、行集随词收窄、清词恢复）；`isExpanded` 槽测试改认 `is_expanded`；四 getter 测试改认活属性 `sourceLabels` 与搜索行集。

## 截图

本阶段无界面变化（删的都是无读取方的属性、无人听的信号与无调用方的槽，QML 一字未动），不附截图。

## 验证

- 目标测试（新盘点 + adr551 + 死信号/死槽/死属性三盘点）：**78 passed**。
- 全量与空基线比对结果见提交信息（新增失败 0 才提交）。
- hub / texts 本轮未动。

## 已知局限

- 盘点断言只查名字引用：同名字符串/注释会误判为有承接，动态拼名抓不到——本轮人工核查同名三组与模型死面无此情形（与 ADR-640/641/642 同款局限）。
- worker 与键盘监听信号仍无独立盘点（见上「不删的边界」）；桥接+适配器+模型三面至此全部有盘点断言。
