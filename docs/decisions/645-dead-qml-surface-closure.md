# ADR-645: QML 死面收口——死属性/死信号链删除、全仓 QML 面盘点锁死

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：src/qml 全仓（115 个 QML 文件）的 property / function / signal / Connections handler 四面盘点与死面删除
> 前置：ADR-640–644 锁死 Python 侧桥接/适配器/模型/worker/监听五面；QML 侧此前无盘点，本轮补齐，死面盘点链至此覆盖双侧

## 背景

全仓盘点 QML 四面（912 个 property 声明、427 个 function、209 个 signal、158 个 `function on*` handler），逐个核读取方/调用方/发射点/承接。发现三类死面：

1. **4 个无读取方 property**：`TextLoadHubPage.catalogLoading`（目录加载状态从未被读，加载态由各面板自管状态承接）、键盘设备对话框 delegate 的 `devPath`/`devIsKeyboard`（只写不读，行渲染用的是 `devName`/`devType`/`devSelected`/`devActive`）、`LowerPane.isFocus` 别名（焦点状态无人经此读，焦点变化走 `lowerPaneFocusChanged` 信号）。连带删 `LowerPane` 里一行注释掉的 `textReadOnly` 别名。
2. **1 条从未发射的信号链**：`ToolLine.requestOpenSliceConfig` 的发射按钮（载文）早已删除，信号却被测试 pin 住「still kept」，`TypingToolRequests` 的转发 handler、其 `sliceConfigRequested` 信号与 `TypingPage` 接线整链保留——一条永远不会触发的通路。分片配置的活入口是快捷键一路（`TypingShortcuts.sliceConfigRequested`），不受影响。
3. **1 个发射无人听的信号**：`SliceProgressRestoreDialog.restoreRejected` 取消时发射，全仓无承接（ADR-448 已核实无监听）；取消行为本就是关窗，Esc 同样只关窗。

handler 反向盘点（158 个 `function on*`）无孤儿：每个都对应真实信号（桥接/适配器/模型 Signal、QML signal、property 的 Changed 或 notify），仅 2 处名字像 handler 的普通函数（`onNotificationDestroyed` 由销毁回调直接调用、`onFailText` 是文案映射函数），登记例外并断言其调用点仍在。

R3 三重收益：UX 不变（删的都是无读取方/从未触发的面，可见行为一字未动）、DX 提升（工具栏转发从六路变五路与实际按钮一一对应，后来者不再为死链维护接线与 pin）、AX 提升（四面盘点断言锁死，agent 改 QML 时新死面出现即报红，删信号漏删 handler 也会被孤儿断言抓住）。

## 决定

**删除上述死面；QML 四面盘点断言锁死。**

1. **删除**：4 个 property（+1 行注释别名）、`requestOpenSliceConfig` 整链（ToolLine 信号、TypingToolRequests handler 与 `sliceConfigRequested` 信号、TypingPage 对应接线；文件头与页面注释六路改五路）、`restoreRejected` 信号与发射。既有 pin 同步：`test_qml_shortcuts` 改断言信号已删，`test_qml_typing_ziti_hint_tool_requests` 六路改五路。
2. **盘点断言锁死**（新测试 5 则）：每个 QML property 必须有读取方（声明外至少一处引用）；每个非 handler function 必须有调用方；每个 QML signal 必须有发射点且有 handler 或 connect 承接；每个 Connections `on*` handler 必须对应真实信号（2 处普通函数例外登记且断言调用点保留）；本轮死名在原文件绝迹、快捷键活链只剩一处接线。
3. **文档同步**：CHANGELOG Unreleased 追加 Removed 一行；ADR 索引由 `scripts/regen_adr_index.py` 重生。ARCHITECTURE.md 与 reference 未逐项列这些面，不同步。

不删的边界：`TypingShortcuts.sliceConfigRequested` 是活链保留；delegate 的 `required property` 角色注入面盘点口径内均有读取方，不动；同名 property（如各文件的 `text`/`active`）按名字计数会互相掩盖，属已知局限。

## 测试

新文件 `tests/test_dead_qml_surface_closure.py`（5 则）：property 读取方、function 调用方、signal 发射与承接、handler 对应真实信号、死面绝迹与活链保留。既有 pin 同步 2 个文件。目标测试（新盘点 + shortcuts + tool_requests + hub_progress_restore）32 passed。

## 截图

本阶段无界面变化（删的都是无读取方属性、从未发射/无人听的信号与对应接线，布局与文案一字未动），不附截图。

## 验证

- 目标测试：**32 passed**。
- 全量与空基线比对结果见提交信息（新增失败 0 才提交）。
- hub / texts 本轮未动。

## 已知局限

- 盘点断言按名字计数：同名 property/function 跨文件互相掩盖（一处活、一处死时报不出），同名字符串/注释会误判为有引用，动态拼名抓不到——本轮 4 个死 property 与死信号链均经人工逐处核实无此情形（与 ADR-640–644 同款局限）。
- handler 对应信号只查名字存在，不查 Connections 的 target 类型是否真有该信号；target 换错对象仍靠场景测试与运行时警告。
- Python 五面 + QML 四面至此全部有盘点断言——死面盘点链双侧收口。
