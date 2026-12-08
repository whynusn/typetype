# ADR-631: 键盘设备对话框空态门控——加载/失败不再冒充「未发现输入设备」

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：设置页键盘设备管理对话框（`KeyboardDevicesSection.qml`）的空态判据、首扫派发标志与失败文案兜底
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-629（薄弱字三态，空态只认成功回包）；ADR-630（字体对话框空态门控）；ADR-470/471（键盘扫描 worker 化与失败错误行）

## 背景

ADR-629/630 把“空态只认成功回包”推广到薄弱字页与字体对话框后，本轮复扫全仓 `EmptyState` 使用点（8 处），逐处核对空态判据是否与加载/失败混淆：

| 空态 | 判据 | 结论 |
|---|---|---|
| 趋势图 / 薄弱字 / 字体 | ADR-628/629/630 已门控 | 无混淆 |
| 日趋势 ×2 / 日榜 | `!hasData`（不补 0 数据 + 失败处理在位） | 可达 |
| 个人中心「暂无历史记录」 | 同步快照属性 | 可达，无混淆 |
| 键盘设备「未发现输入设备」 | `deviceListModel.count === 0` 单判据 | **本轮立项** |

键盘对话框三态塌陷的形态（截图定格实证，改前图）：

1. **首扫未回包冒充空**：`_refreshDeviceList` 首次填表派发异步首扫（ADR-470），但不置对话框的 `_refreshingDevices` 标志——首扫在飞时打开对话框，无转圈、空态先亮，把“还没查完”说成“没有设备”。
2. **刷新在飞与空态同屏**：列表为空时点刷新，转圈与「未发现输入设备」同时出现，互相矛盾。
3. **失败与空态同屏**：扫描失败时错误行（ADR-471）与空态同时出现——一边说查失败了，一边说没发现设备。
4. **失败文案为空时只剩空白**（门控后新增风险）：若失败 message 为空，错误行整行收起、空态又被门控，对话框只剩按钮行。

## 决定

**空态只认“已落定且无失败的真空”，布局承接，不新增提示文字。**

1. **空态门控**：`visible` 改为 `count === 0 && _deviceListLoaded && !_refreshingDevices && _refreshErrorMessage.length === 0`（新增 `objectName: "keyboardDevicesEmptyState"` 供探针定位）。空态文案一字未动。
2. **首扫派发同步置标志**：`_refreshDeviceList` 首次派发成功时置 `keyboardManagerDialog._refreshingDevices = true`，回包（成功/失败）清——与刷新按钮同一标志、同一转圈。首扫在飞时打开对话框看到转圈，刷新按钮同时禁用（在飞守卫本就返回 True，行为一致）。
3. **未派发直接落定**：无桥接、首扫未派发（无 key listener）、刷新按钮未派发三处直接置 `_deviceListLoaded = true`——无信号可等，空态如实显示，不被门控永久挡住（首扫失败后监听器消失的路径也覆盖）。
4. **失败文案兜底**：`onKeyboardDevicesRefreshFailed` 文案为空时兜底「键盘设备扫描失败」（ADR-629/630 同款），防错误行收起后只剩空白。

R4 三遍合并收口：第一遍功能确认即上表全仓空态复扫；第二遍 UI 即空态门控（无删字，兜底文案为 R2 例外）；第三遍交互——转圈/错误行/空态均无可聚焦控件，焦点链一字未动，失败后重试入口是现成刷新按钮。Python 一字未动，信号链复用既有。

## 测试

新文件 `tests/test_keyboard_devices_empty_state.py`（6 则）：空态门控四条件 + 旧判据不在位、首扫派发置刷新标志、未派发两处落定、刷新按钮未派发落定（落定点共四处计数）、失败文案兜底、成功回包清错误并落定。断言状态不断言文案（R5）。既有 pass3 I14 静态契约的失败赋值 pin 同步翻为三元形态。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr631/capture_adr631.py`，新鲜沙箱 HOME，不走网络。before 用改前 HEAD `51c59c8`、after 用当前检出，同名 1 组：

- `keyboard-dialog-error-empty-1280.png`：打开管理键盘设备对话框，定格刷新进行中 + 示例失败文案。before 转圈、红色错误行、「未发现输入设备」三者同屏（`emptyState visible: True`）；after 空态隐藏（`emptyState visible: False`），只剩转圈与错误行。

信号路径由单元测试覆盖，定格只验渲染与布局。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **空态四条件门控**：已落定、无刷新在飞、无失败文案、列表为空，四者齐备才显示「未发现输入设备」。
2. **首扫派发同步刷新标志**；未派发三处直接落定，空态不被永久门控。
3. **失败文案空时兜底**，防错误行收起后只剩空白。
4. **R4 三遍合并收口**，不再另开 ADR；Python 一字未动。
5. **文档同步**：ARCHITECTURE.md 未逐文件列 settings 组件（既有口径），不同步；`docs/reference/bridge-slots.md` 本轮未新增信号，不动。
6. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_keyboard_devices_empty_state.py` + pass3 剩余 + ADR-470/471：**29 passed**。
- `ruff check` 全仓通过；`ruff format --check` 通过（901 文件）。
- 全量（`--source=src`，`hidden_files/coverage_adr631_full_run.log`）：**11189 passed / 2 failed / 1 warning**（上轮 11185/0，+6 为本轮新增、总数 11191）；2 失败均为 `test_adr480_adr_index_generator` 索引检查——全量运行期间本轮 ADR-631 文件与 README 索引行先后落盘的竞速（测试读到“已解析 631、索引 630”的中间态）；落盘完成后单跑该文件 **10 passed**，证实非回归，基线新增失败 0；src/ 19789 句 100%。
- `verify-framework.sh`：14 通过 / 14 警告 / 0 错误（与 ADR-630 轮相同）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段有界面变化（加载/失败时空态不再与转圈/错误行同屏），截图对照见上。

## 已知局限

- 首扫在飞时打开对话框，刷新按钮禁用至回包——与在飞守卫语义一致（点了也只是返回 True），不视为回归。
- 对话框标题在离屏截图中不渲染（改前改后同款，RinUI Dialog 离屏 artifact），与本轮改动无关。
- 错误文案直接展示异常消息（与 ADR-629/630/471 同款），不做文案加工；全仓统一治理另立项。
