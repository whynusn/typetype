# ADR-629: 薄弱字页加载三态——失败有信号、空态只认成功回包

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：薄弱字查询失败信号链（`CharStatsAdapter` → `Bridge` → `WeakCharsPage`）+ 页面 loading / error / 空三态拆分
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-628（趋势图空态可达性，同属“空态语义”线）；ADR-471（键盘刷新错误行，本轮错误行同款）；ADR-451（固定占位转圈，本轮 loading 同款）

## 背景

ADR-628 修完趋势图空态后，顺手全仓扫了一遍 `EmptyState` 的 8 处使用点，核对每处空态在真实数据路径下是否可达、是否与加载/失败混淆：

| 空态 | 数据路径 | 结论 |
|---|---|---|
| 趋势图「暂无趋势数据」 | 网关零填列表 | ADR-628 已修 |
| 个人中心「暂无历史记录」 | 同步快照属性 | 可达，无混淆 |
| 日趋势「该区间内暂无日记录」×2 | 不补 0 的日行列表 + `charStatsDailyTrendFailed` 失败处理 | 可达 |
| 日榜「暂无达标字」 | 榜单条目列表 + `charStatsDailyRankingFailed` 失败处理 | 可达 |
| 键盘设备「未发现输入设备」 | 设备模型 + 刷新转圈 + ADR-471 错误行 | 可达，三态齐 |
| 字体「暂无字体」 | `fontModel.count === 0` | 可达（失败路另议，见已知局限） |
| 薄弱字「暂无薄弱字记录」 | worker 异步查询，**失败无信号** | **本轮立项** |

薄弱字查询走防抖 + `QThreadPool` worker（`WeakCharsQueryWorker`），回包经 `weakestCharsLoaded` 灌 `ListModel`。但失败路 `_on_weak_chars_failed` 只写一行 log 就结束——适配器没有失败信号，桥接无从转发，QML 无从得知。页面侧只有一个判据 `weakCharsModel.count === 0`，于是三态塌成一态：

1. **加载中冒充空**：模型初始为空，首次进入页面、回包未到时空态先亮——把“还没查完”说成“无记录”。
2. **失败冒充空**：首次查询失败时模型仍为空，画面与真无记录一模一样，用户无从分辨、无从行动。
3. **重载失败静默**：切排序/权重后查询失败，旧列表原样保留且无任何提示，看起来像“切了没反应”。

同仓对照：薄弱字练习生成早有 `weakPracticeFailed` 信号与页面处理，设置页各卡失败信号在 ADR-461 已按卡拆分——唯独薄弱字查询本身是漏网的一路。

## 决定

**失败必须有信号，空态只认“成功回包且为空”。** 三态拆开，布局承接（R1），不新增提示文字：

1. **信号链**：`CharStatsAdapter.weakestCharsLoadFailed = Signal(str)`，`_on_weak_chars_failed` 在签名为最新请求时发出（过期签名——用户已切排序——不打扰当前列表，与 `_on_weak_chars_loaded` 同口径）；`Bridge` 同名信号转发。无服务时 `loadWeakChars` 仍同步回包空列表（既有降级口径不动，见已知局限）。
2. **派发通知**：`WeakCharsReloader` 新增 `reloadRequested()`，在桥接调用**之前**发出——无服务同步回包时页面先置 loading 再被回包清掉，顺序反了会卡在转圈。页面四处重载调用点一字未动。
3. **三态组件**（新文件 `src/qml/weakchars/WeakCharsLoadStatus.qml`，qmldir 注册；页面行数预算 100 行已满，三态本体按既有组件化惯例入 weakchars/，页面只接线、仍 100 行）：
   - `loading`：派发置真（`beginLoad()`），成功/失败回包清；转圈占位固定 20px（ADR-451 同款），出现/消失不推挤列表，无文字。
   - `errorMessage`：失败回包写入（`failLoad(message)`；文案为空时兜底「薄弱字加载失败」，防错误行因空文案整行收起又退回与空态同貌）；新一轮派发与成功回包时清。错误行与 ADR-471 同款（Caption + `systemCriticalColor` + 可见条件绑文案长度，无错误整行收起不占位）。R2 例外：错误行动项，文案本身就是反馈，保留。失败时旧列表保留不清空，错误行说明它为何没更新。
   - `loadedOnce` + 空态门控：组件派生 `showEmptyState = loadedOnce && errorMessage.length === 0 && modelCount === 0`（`modelCount` 由页面绑定供给），页面空态可见条件绑它。未回包与失败都不再冒充无记录；空态文案「暂无薄弱字记录」一字未动（W1/ADR-454 已收口）。

R4 三遍合并收口：第一遍功能确认即上表全仓空态扫查；第二遍 UI 即转圈 + 错误行 + 空态门控（无删字，错误文案为 R2 例外新增）；第三遍交互——转圈与错误行均无可聚焦控件，排序/权重焦点链一字未动，失败后切排序即新一轮派发并清错误，无需新增重试按钮（排序下拉与重进页面都是现成重试入口）。不再另开 ADR。

## 连带修正

`app_weak_chars` 场景的「不是空态」断言此前兼作同步点（空态在回包前为真、回包后为假，轮询它等于等回灌）；新判据下它在回包前也为假，不再能同步。条目断言「渲染出薄弱字条目」补 `timeout_ms: 6000` 自带轮询等异步回灌，断言内容不变。旧静态断言 `visible: weakCharsModel.count === 0`（`test_qml_weakchars_page.py`）同步翻为新门控 + 旧判据不在位。

## 测试

1. **新文件 `tests/test_weak_chars_load_states.py`（6 则）**：最新签名失败发信号且清 inflight、过期签名失败静默、桥接声明与转发在位、reloader 通知先于桥接调用、页面三态接线（状态位/派发/成功/失败/转圈与错误行锚点）、空态门控与旧判据不在位。断言状态不断言文案（R5），兜底文案只断言存在。
2. **新场景 `app_weak_chars_empty_state`（6 步）**：新鲜沙箱打开薄弱字页，成功回包后空态可见、错误行不可见、转圈已停、全程无 QML 噪声。失败路无法在真机场景注入，由单元测试覆盖信号、截图定格覆盖错误行渲染。
3. 既有 `app_weak_chars` 场景 17/17（补轮询后）；`test_qml_weakchars_page.py`、`test_char_stats_adapter.py`、`test_adr546_src_gaps.py` 目标测试全过。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr629/capture_adr629.py`，新鲜沙箱 HOME，不走网络。before 用改前 HEAD `7fac87d`、after 用当前检出，同名 3 组：

- `weak-chars-empty-1280.png`：自然空态。before/after 均显示居中「暂无薄弱字记录」（after 为成功回包后显示，`loadedOnce: True, loading: False, error: ''`）；after 空态下移约 28px——20px 固定转圈占位 + 间距的代价，换取转圈出现/消失不推挤列表。
- `weak-chars-error-1280.png`：失败态。before 无错误行、画面与空态相同（失败与空不可区分，即本轮要修的形态）；after 用显示定格把 `errorMessage` 置为示例失败文案渲染真实错误行（信号路径由单元测试覆盖，定格只验渲染）：排序区下方红色错误行在位，空态同时隐藏（`weakCharsErrorText visible: True, emptyState visible: False`）。
- `weak-chars-loading-1280.png`：加载态。before 同空态；after 定格 `loading` 后转圈可见（`weakCharsLoadingIndicator visible: True`）。

目视复核通过；两版 QML 消息均为 0 条。脚本从错误行沿 `parentItem` 链定位三态组件根（持有 `loadedOnce` 的祖先）。

## 决定

1. **新增 `weakestCharsLoadFailed` 信号链**（适配器 → 桥接 → 页面），只报最新签名；无服务空列表降级口径不动。
2. **三态组件拆分**：新组件 `WeakCharsLoadStatus` 持有 loading 转圈（固定占位）、错误行（ADR-471 同款）与空态门控 `showEmptyState`；页面只接线、守 100 行预算；失败保留旧列表。
3. **R4 三遍合并收口**，不再另开 ADR；`app_weak_chars` 场景同步点修正随本轮落地。
4. **文档同步**：`docs/reference/bridge-slots.md` 信号表与 `docs/reference/qml-pages.md` 依赖信号各补一行；ARCHITECTURE.md 目录树未逐文件列 weakchars/ 组件（既有口径），不同步。
5. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_weak_chars_load_states.py` + `tests/test_char_stats_adapter.py` + `tests/test_qml_weakchars_page.py` + `tests/test_adr546_src_gaps.py`：**48 passed**。
- 场景 `app_weak_chars_empty_state` **6/6**、`app_weak_chars` **17/17**，均 0 错误 / 0 警告 / 0 绑定环。
- `ruff check` 全仓通过；`ruff format --check` 通过（899 文件）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对：**两遍均为 11177 passed / 0 failed / 1 warning**（上轮 11171/0，passed +6 为本轮新增测试；唯一 warning 为既有 tarfile DeprecationWarning，与上轮相同）。src/ 19789 句 100%（0 缺失、0 未走完弧；语句 +4 为新信号与 emit）；tools/ 4258 句 99%（缺失 0，剩 1 未走完弧 525->539，ADR-624 已证不可达）。
- `verify-framework.sh`：14 通过 / 14 警告 / 0 错误（与 ADR-628 轮相同）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段有界面变化（失败时出现红色错误行、加载时出现转圈、空态下移约 28px），截图对照见上。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr629_full_run.log`）：**11177 passed / 0 failed / 1 warning**（上轮 11171/0，+6 为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 全量第二遍（`--source=tools,scripts`，`hidden_files/coverage_adr629_tools_full_run.log`）：同样 **11177 passed / 0 failed / 1 warning**；`compare_full_run.py` 新增失败 0。
- 结论：新增失败 0，可提交。

## 已知局限

- 无服务（`char_stats_service is None`）时 `loadWeakChars` 仍同步回包空列表，页面显示空态而非错误行——这是既有降级口径（`generateWeakPractice` 无服务同样回空材料），本轮不改；若将来认为无服务应报错，适配器两路一起改。
- 页面 `Connections` 由 `active` 门控：失败回包到达时若用户已离开薄弱字页，错误行不会置位、loading 标志留真；重进页面触发新一轮重载（派发清错误、回包清 loading），自愈，不卡死。
- 字体空态「暂无字体」的失败路（`fontsLoadFailed` 是否有 QML 承接）本轮只确认空态可达，未深挖；与薄弱字同款问题若存在，另立项。
- 错误文案直接展示 worker 异常消息（与 `weakPracticeFailed`、ADR-471 同款），不做文案加工；异常消息若含内部细节，用户看到的即内部细节——全仓失败信号同此口径，统一治理另立项。
