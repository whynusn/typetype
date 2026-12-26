# ADR-637: 剩余无适配器静默写路径收口——写不进必回失败、控件先回滚再报错

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：桥接无适配器/写不进配置失败信号（晴发文带分载文、晴发文退出/配置写、AI 配置写四路、源刷新覆盖写两路、键盘设备选择写两路）、四个新失败信号与四处 QML 错误行承接
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-636（其已知局限点名本轮四簇）

## 背景

ADR-632–636 把「无适配器必回失败信号」推广到更新检查、晴发文登录/载文/选项、本地长文/练单器/AI 请求、设置页字提示/字体、注册表簇。ADR-636 已知局限点名剩余四簇，本轮复扫同簇另发现晴发文退出/配置写，容器 lane 未就绪（适配器为 None）或写不进配置时桥接仍静默返回：

1. **晴发文带分载文绕过失败信号**：`loadNextWenlaiSegmentWithScore` 把无适配器与在飞合并静默——自动换段触发时无事发生且无任何反馈，绕过了 `loadNextWenlaiSegment` 的载文失败信号。
2. **设置写说谎**：AI 配置四路（地址/模型/格式/字数）、晴发文配置写、源刷新覆盖写（无适配器/无 catalog/无配置）、键盘设备选择写（无监听器）静默时，输入框/下拉/开关/勾选停在用户刚改的未生效值，与实际配置不一致且不回滚；晴发文退出静默时登录态显示不变、点击无事发生。

生产装配里各适配器恒注入，本轮与 ADR-632–636 同为防御性口径（lane 未就绪/替身环境），不改变正常路径行为；适配器内部复扫确认：晴发文/AI 适配器在位时恒写配置并发配置变更，源刷新覆盖的配置方法对合法入参恒写，无内部假成功。

## 决定

**无适配器/写不进配置必回失败信号，先回滚控件再进错误行；布局承接，不新增提示文字。**

1. **晴发文带分载文**：无适配器与在飞分开——无适配器回既有载文失败（清 pending 成绩、不复制成绩）；在飞必有回包，仍静默（ADR-636 同款）。
2. **四个新失败信号**：`wenlaiSettingsChangeFailed`（退出/配置写）、`aiConfigChangeFailed`（四路）、`sourceRefreshOverrideChangeFailed`（设/清覆盖）、`keyboardDevicesChangeFailed`（设选择/恢复自动）。写失败前先发既有状态变更让控件回滚到实际值（配置变更/登录态变更/设备列表变更，ADR-635 字提示开关同款），再发失败信号。
3. **源刷新覆盖判定收敛**：`_source_override_config()` 统一无适配器/无 catalog/无配置三路判定，设/清共用；catalog 门控口径不变（读路径同样门控，写成功也读不回，不改装配语义）。
4. **QML 承接**：AI/晴发文区块各加区块下红色错误行（成功回写清、空文案兜底；失败在回滚之后到达，不被回滚的清错动作吞掉）；键盘设备写失败进管理对话框既有错误行（勾选已由先到的设备变更回滚）；源详情弹窗刷新频率行下加错误行，失败时重读实际覆盖并经抽出的 `_syncOverrideCombo()` 回滚下拉（打开与回滚共用，`_syncingOverride` 锁防回滚重写），且只承接弹窗打开时自己发起的写。

R4 三遍合并收口：第一遍功能确认即上表复扫；第二遍 UI 即失败信号进同款错误行（无删字、无新组件形态）；第三遍交互——错误行无可聚焦控件，焦点链一字未动，失败后重试入口都是现成控件（应用/下拉/勾选）。

## 测试

新文件 `tests/test_remaining_no_adapter_writes.py`（8 则）：带分载文无适配器报失败且清 pending、在飞仍静默、晴发文设置写回滚序、AI 四路回滚序、源覆盖三路判定失败、键盘两路回滚序、有适配器仍正常委托且不误报、QML 四处接线锚点。断言状态不断言文案（R5），失败文案只断言非空。既有 pin 同步：`test_adr614_mock_bridge_chain.py` 信号计数 161→165。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr637/capture_adr637.py`，新鲜沙箱 HOME，不走网络（打开设置页后置空桥接 AI/晴发文适配器并触发配置写）。before 用改前 HEAD `718828e`（独立 worktree）、after 用当前检出，同名 2 组：

- `settings-wenlai-write-no-adapter-1280.png`：before 晴发文区块无任何错误（与正常同貌）；after 载文卡下红色错误行「晴发文设置不可用」出现，服务地址回滚为实际值。
- `settings-ai-write-no-adapter-1280.png`：before AI 区块无错误；after 生成参数卡下红色错误行「AI 设置不可用」出现，字段回滚为实际配置。

其余各路（带分载文、源覆盖、键盘选择）无法在真机场景注入时序，由单元测试覆盖；截图覆盖无适配器真实信号路径与两条新错误行渲染。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **剩余静默写路径全部回失败信号**（带分载文/晴发文设置/AI 配置/源覆盖/键盘选择），控件先回滚、空态与显示只认实际值。
2. **新增四个失败信号**，其余复用既有载文失败与状态变更信号。
3. **R4 三遍合并收口**，不再另开 ADR。
4. **文档同步**：ARCHITECTURE.md 未逐信号列设置页失败路由（既有口径），不同步。
5. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_remaining_no_adapter_writes.py` + `tests/test_adr614_mock_bridge_chain.py` + `tests/test_registry_no_adapter.py` + `tests/test_settings_ziti_font_no_adapter.py` + `tests/test_qml_pages.py`：**63 passed**；`ruff check`（改动文件）与 `ruff format --check`（改动文件）通过。
- 全量（`--source=src`，`hidden_files/coverage_adr637_full_run.log`）：**11238 passed / 1 failed**——1 则为源详情弹窗 qsTr 计数 pin（本轮新增失败兜底文案 1 处），已同步 pin 并单跑全过；有效全量 **11239 passed / 0 failed**（上轮 11231，+8 为本轮新增）；与空基线比对新增失败 0；src/ 19913 句 100%。
- hub / texts 本轮未动。
- 本阶段有界面变化（无适配器时设置页晴发文/AI 区块出现红色错误行），截图对照见上。

## 已知局限

- 无适配器静默路径至此按簇复扫收口完毕（ADR-632–637）；同步查询类入口（`getZitiHint`、`getFederatedSourceStatuses`、`getSourceRefreshOverrides`、`listAvailableInputDevices` 等）无适配器回空值口径不变——同步回值即回包，不存在等不到信号。
- 错误文案直接展示异常消息（与 ADR-629–636 同款），不做文案加工；全仓统一治理另立项。
