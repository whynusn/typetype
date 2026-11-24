# ADR-468: 个人中心趋势图指标条按统计口径分组

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`src/qml/profile/ProfileTrendChart.qml`（指标分组 + 扁平下标持有者）；`tests/test_adr468_trend_metric_grouping.py`（分组静态契约）；`tests/test_adr467_trend_metric_keyboard_follow.py`（跟随滚动契约改写）；`tools/ui_probe/scenarios/app_profile_stats.yaml`（峰值组键盘断言）；`tools/ui_probe/interact.py`（`scroll_into_view` 纵向不可滚祖先跳过）

## 背景

ADR-466/467 留下的已知局限：趋势图指标条 49 项本身过长——扁平一条到底约 4400px，找一项要横扫 49 个选择（Hick 定律），即使包进 Flickable 加跟随滚动，导航负担仍在。本轮收口该局限：按统计口径分组。

分组依据是指标名自带的前缀，不新发明分类：

| 组 | 项数 | 成员（扁平下标） |
|---|---|---|
| 总量 | 10 | 字数 0、耗时 1、错误字 2、正确字 3、场次 6、总击键数 12、总修正次数 13、总退格次数 14、总标顶次数 15、总击键总数 44 |
| 速率 | 3 | 正确率 4、速度 5、键准 8 |
| 平均 | 16 | 平均正确率 11、平均码长 16、平均打词率 17、平均击键 22、平均有效速度 23、平均错字 28、平均修正 30、平均退格 32、平均标顶 34、平均耗时 36、平均字数 38、平均正确字数 40、平均击键总数 42、平均最慢字耗时 45、平均最长连对 46、平均最长连错 47 |
| 峰值 | 17 | 最高速度 7、峰值速度 9、峰值码长 18、峰值击键 20、峰值有效速度 24、峰值正确率 25、峰值打词率 26、峰值键准 27、峰值错字 29、峰值修正 31、峰值退格 33、峰值标顶 35、峰值耗时 37、峰值字数 39、峰值正确字数 41、峰值击键总数 43、峰值最长连对 48 |
| 平均峰值 | 3 | 平均峰值速度 10、平均峰值码长 19、平均峰值击键 21 |

五组下标合起来恰好是 0..48 的一个划分（无遗漏、无重复），组内顺序与旧扁平条一致。扁平下标仍为图表唯一键：`axisMax` / `chartValues` / 轴文案的 49 路分支一字不动，只认扁平下标，组只是导航。

## 决定

### 1. 分组切换 + 每组一条，组切换记住各组上次位置

- 标题行新增分组切换 Segmented（`trendMetricGroupSelector`，总量 / 速率 / 平均 / 峰值 / 平均峰值，缺省总量），放在标题文本与指标 Flickable 之间；范围切换仍在行尾。
- 指标 Flickable 内是五组分条，一次只显示当前组的一条（`visible: metricGroupIndex === k`）；Flickable 尺寸跟当前组条走（最长 17 项的峰值组仍超宽，仍横向滚动，ADR-467 跟随滚动继续生效）。
- 切组即把该组记住的位置（`metricGroupPositions[g]`，初始各组第 0 项）写回对应条并同步扁平下标；切回来不丢选中项。

### 2. 扁平下标的唯一持有者是 `trendMetricSelector`（ColumnLayout 内的不可见 Item，选型模型）

- 旧版 121 个 Phase 静态测试按字面钉死 `property int metricIndex: trendMetricSelector.currentIndex` 与 `id: trendMetricSelector`、以及全部 49 条 `SegmentedItem { text: qsTr("…") }`。改名重构要动 121 个文件、只换字面不断言行为，收益为负；故保留该绑定行原样：`trendMetricSelector` 是只持有一个 `currentIndex`（扁平下标）的 Item，五组条只写它、图表只读它。49 条 `SegmentedItem` 文案原样保留在五组条内（只换归属，不改文案）。
- **持有者的放法有坑（截图复核抓到的真 bug，已修）**：它一开始是 Frame 的直接子项、放在 ColumnLayout 之前，结果 Frame 的 `implicitHeight` 从 252 塌到 32（只剩上下 padding 各 16），RinUI Frame 的 `clip: true` 把标题行下半与整张趋势图（180px 高的图表区）全部裁掉——标题行文字只剩上半截、图表区空白、卡片变矮。探针实测：塌后 ColumnLayout 高 0、Frame 高 32；去掉该 Item 后 ColumnLayout 高 220、Frame 高 252。修法：把持有者移进 ColumnLayout 做第一个子项、加 `visible: false`（布局按文档行为忽略不可见项，不占高度、不吃 spacing）；静态测试锁死该放法（`test_flat_index_holder_and_metric_binding_unchanged`）。
- 组切换处理器直接同步扁平下标：条的 `currentIndex` 不变时不触发其 `onCurrentIndexChanged`（如切回某组、记住的位置恰好等于条当前值），故不依赖条的处理器。
- 每组条的 `onCurrentIndexChanged` 守卫 `metricGroupIndex !== k` 时直接返回（切组写回对应条时，旧组条不误写）；生效时记位置、同步扁平下标、调 `ensureMetricVisible(currentIndex)`。`onActiveFocusChanged` 同 ADR-467（Tab 进入时跟随）。

### 3. 跟随滚动按组内位置走

- `ensureMetricVisible(index)` 的 `index` 改为当前组内的位置，项取自当前组条（`activeMetricSelector.itemAt(index)`）；其余守卫与钳制逻辑与 ADR-467 一字不动。组内最长 17 项（峰值组约 1517px），在 1024px 视口下仍需滚动跟随——分组没有取消跟随的必要，只是把最坏情况从 49 项缩到 17 项。

### 4. Phase 收口测试的顺序断言从扁平顺序改到组顺序（73 则，73 个文件）

- 分组后文件内文案顺序是组顺序，121 个 Phase 趋势静态测试里 73 则“顺序门禁”（`positions == sorted(positions)`，断言 N 项指标在文件内按规范顺序出现）在全量里失败——它们断言的是旧扁平顺序。修法（脚本 `hidden_files/adr468_phase_tests_fix.py`，每处断言计数）：每文件在 `METRIC_LABELS`（扁平顺序，集合与缺省仍以它为准）之后加 `GROUP_ORDER_LABELS`（从 QML 五组条实测顺序过滤出该文件的子集，断言长度与集合一致），顺序断言改迭代该表、文案换成 ADR-468 短说明。扁平顺序本身由 `test_adr468` 的分组模型断言锁死，不由这些文件再断言。**不要**把这 73 则的失败读成“分组弄坏了指标”：指标集合、缺省“字数”、图表派生逻辑全都没变，变的只是选择器里的呈现顺序——这正是本次里程碑要改的东西。

### 5. 探针结论：800px 高窗口下合成点击落空是探针滚动缺陷，不是产品 bug

- 场景初版在默认 1280×800 下失败：点「峰值」后分组切换不断言（`currentIndex` 恒为 0）。探针复现定位：趋势图标题行在 800px 高窗口下位于页面折叠区下沿（y≈772），`Driver.click` 的 `scroll_into_view` 沿祖先链找到的第一个带 `contentY` 的 Flickable 是指标条自身的横向 Flickable（纵向不可滚，`contentHeight == height`），它对纵向越界无能为力，却把真正能滚的页面 Flickable 挡在身后；点击于是落在底部的 `QQuickShaderEffectSource` 背景上，TabButton 收不到。真机用户会先滚页面再点，不受此限。
- 修 `tools/ui_probe/interact.py` 的 `scroll_into_view`：沿祖先链逐个判断，跳过纵向不可滚的（`contentHeight <= height`），只滚第一个纵向可滚且目标在其视口外的；目标已在某层视口内时继续往上找外层（外层仍可能裁掉它）。其余场景行为不变（第一个祖先即可滚且目标在其视口外时，与改前完全一致）。
- 修后探针复现：800px 下点「峰值」分组切换生效（`currentIndex` 0→3、扁平下标 0→7）；场景单跑 41/41。

### 6. 探针结论：分组后 Tab 链顺序与真实键盘路径（写进场景注释）

- 分组切换 Segmented 插在标题行 Flickable 之前，Tab 链顺序随之变为：分组切换（5 项）→ 当前组条 → 范围切换。点**分组项**时焦点直接落在分组按钮上（不是其内层 Text），Tab 一次走到「平均峰值」、再一次进峰值组条首项；点**条目文本**时焦点落在内部 Text 上（ADR-467 同款），Tab 会先绕到导航栏（须 12 次才回条），故场景不点条目文本、只 Tab 两次进条。
- `forceActiveFocus` 直接打在 TabBar 本体上仍走不通（ADR-467 同款：焦点落在 TabBar 自身、内部 ListView 不接方向键；本轮复测：`activeFocus` 为真但 3 次 Right 后 `currentIndex` 不动）。场景不得用此路径。

## 验证

- 目标测试：新 `tests/test_adr468_trend_metric_grouping.py` 8 则全过（分组模型恰好划分 0..48、五组条文案与扁平下标一一对应、持有者放 ColumnLayout 内且 `visible: false`、绑定行原样、切组恢复位置并同步扁平下标、组内选中同步、Flickable 跟当前组条、门禁规则 3）；改写 `tests/test_adr467_trend_metric_keyboard_follow.py` 4 则全过（跟随滚动契约改按组内位置）；既有 `tests/test_qml_profile_trend_chart.py` 4 则不动全过；121 个 Phase 趋势静态测试：73 则顺序门禁按 ADR-468 改到组顺序（`GROUP_ORDER_LABELS`，见“决定 4”）后全过，其余不动全过；全量（clean env，331.14s）：6532 passed / 0 failed（上轮 6524/0，+8 恰为新增测试），基线比对新增失败 0。
- 场景：`app-profile-stats` 单跑 41/41，错误 0、警告 0、绑定环 0（ADR-467 块改写：点「峰值」组 → Tab 两次进峰值组条 → 16 次 Right → 断言组内 `currentIndex == 16`、扁平下标 `== 48`、`contentX > 800`；实测 `contentX == 1240.78`，即条滚到最右沿）。
- 截图：`hidden_files/screenshots/adr468/` before/after 各 2 张（全窗 + 标题行裁剪，脚本 `capture_adr468.py`；before 用改前 HEAD `5a6fbc1` worktree 跑同一脚本，截图后已删 worktree）。目视复核通过：改前标题行是 49 项扁平条（首屏只见前 7 项）；改后标题行是分组切换 + 峰值组条（17 项），16 次 Right 后末项「峰值最长连对」在右沿可见、下划线选中态在位，趋势图坐标轴与网格正常渲染；范围切换仍在行尾；其余布局一致。**复核过程抓到一个真 bug**：初版把扁平下标持有者 `trendMetricSelector` 做成 Frame 的直接子项，截图显示标题行文字只剩上半截、趋势图空白、卡片变矮——探针定位是 Frame `implicitHeight` 从 252 塌到 32（只剩 padding），`clip: true` 裁掉了下半与图表区；修法是把持有者移进 ColumnLayout、加 `visible: false`（见“决定 2”），修后重截 after 两张、像素复核（裁剪图深色像素 2861、字形行 20–35 与选中下划线行 40–42 齐全，与 before 的 2802 同量级）。
- ruff：改动的 Python 文件（新测试 1 个 + 改写测试 1 个 + `tools/ui_probe/interact.py` + 73 个 Phase 收口测试文件）`ruff check` / `ruff format --check` 全过；QML 改动 1 个文件。
- ui_probe 全套：23 passed（`tests/ui_probe/`，252.76s；含 `app-profile-stats` 场景 41/41）。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与基线数一致）。
- 全量测试：6532 passed / 0 failed（clean env，331.14s；上轮 6524/0，+8 恰为新增测试），`compare_full_run.py` 比对基线新增失败 0。

## 已知局限与遗留

- 分组名取自指标名前缀（总量无前缀、速率是周期率值）；若后续新增指标名前缀不在五组内，分组表须随之扩展（静态测试会先失败：划分断言要求恰好覆盖 0..48）。
- 分组切换占了标题行约 294px，指标条视口从 ADR-467 时的约 460px 缩到约 276px（1024px 视口下更窄），一次只见约 3 项——跟随滚动仍保证键盘可达，但鼠标横扫要多滚几次；若后续嫌窄，考虑把分组切换移出行外或改下拉，另开 ADR。
- 持有者放法是硬约束：非可视 Item 不得做 Frame（或任何 Control）的直接子项、放在布局之前——会把 Control 的 implicitHeight 塌到只剩 padding（本轮实测 252→32），且 `clip: true` 会静默裁掉内容；放 ColumnLayout 内加 `visible: false`，静态测试锁死。
- `scroll_into_view` 的修复只覆盖纵向越界：横向越界仍取第一个可横滚祖先（与改前一致）；内外双层纵向可滚且内层已含目标、外层仍裁掉的情形仍未处理（本轮未遇到）。
- 遗留：新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；方向提问 09:00 已发，用户截至本轮未回复，未重问。
