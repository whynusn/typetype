# ADR-469: 个人中心趋势图分组切换移出标题行，单独成行

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`src/qml/profile/ProfileTrendChart.qml`（分组切换移出行 + KeyNavigation.tab 直跳）；`tests/test_adr469_trend_group_selector_row.py`（新静态契约）；`tests/test_adr468_trend_metric_grouping.py`（`_labels` 适配多行 SegmentedItem）；`tools/ui_probe/scenarios/app_profile_stats.yaml`（峰值组键盘断言：Tab 两次 → 一次）

## 背景

ADR-468 已知局限：分组切换占标题行约 294px，指标条视口从 ADR-467 时的约 460px 缩到约 276px（1024px 视口下一次只见约 3 项）——跟随滚动仍保证键盘可达，但鼠标横扫要多滚几次；ADR-468 原文：“若后续嫌窄，考虑把分组切换移出行外或改下拉，另开 ADR”。本轮收口该局限。

两个候选方案：

| 方案 | 做法 | 取舍 |
|---|---|---|
| A. 移出行外、单独成行（采用） | 分组切换独占标题行下一行，左对齐；五组仍全可见 | 卡片多一行高（约 32px + 8px 间距）；指标条独占标题行整宽；Tab 链顺序变，需另保键盘短路 |
| B. 改下拉（否决） | 分组切换换成 ComboBox，只占约 120px | 五组藏进下拉、要多一次点击才看见分组（Hick 定律：可见选项从 5 变 1 是省了扫视、但多了开合一步）；布局不再自己说明分组，违背“布局自己会说话”（R1） |

方案 A 符合 R1（分组仍一眼可见，行本身就是分组导航）、R3（UX：视口放宽；DX：只挪位置、不动分组模型与同步逻辑；AX：键盘短路另有接线保住），代价只有一行高度，趋势图高度不动。

## 决定

### 1. 分组切换移出标题行，单独成行

- 标题行只剩：标题文本「打字趋势」+ 指标条 Flickable（`Layout.fillWidth`）+ 范围切换（行尾）。分组切换 Segmented（`trendMetricGroupSelector`，总量 / 速率 / 平均 / 峰值 / 平均峰值，缺省总量）移到 ColumnLayout 的第二个 RowLayout（分组行），位于标题行之后、趋势图之前，左对齐。
- 分组模型（`metricGroupFlatIndices` 五组划分 0..48）、切组记住各组上次位置、组内选中同步扁平下标、`ensureMetricVisible` 按组内位置跟随——一字不动（仍由 `test_adr468` 锁死）。
- 实测（1280×1200 窗口，探针）：指标条 Flickable 宽 276 → 575px（+299 ≈ 分组切换占的 294px + 间距）；峰值组 17 项（contentWidth 1516.78）16 次 Right 后 contentX 1240.78 → 941.78（= contentWidth − width，已滚到最右沿）。1024px 视口下一次约见 7 项（改前约 3 项）。

### 2. 键盘短路：分组按钮挂 KeyNavigation.tab 直跳当前组条的当前按钮

- 移出行后 Tab 链按树顺序走：指标条 → 范围切换 → 分组切换 → 图表。分组按钮在链上位于指标条之后，若无接线，点分组后 Tab 会走到图表、进不了条（ADR-468 的“点分组 → Tab 两次进条”断链）。
- 每颗分组按钮挂 `KeyNavigation.tab: metricGroupSelectors[metricGroupIndex].currentItem`，Tab 一次直跳当前组条首项按钮（场景从 Tab 两次改为一次，反而更短）。
- 目标必须是 `currentItem`（按钮本身），不是 TabBar 根：探针实测第一版目标写成 TabBar（`metricGroupSelectors[metricGroupIndex]`）时，Tab 后焦点落在 Segmented 根上（`activeFocus` 为真），Right 按下 `currentIndex` 不动——ADR-467 同款结论：焦点落在 TabBar 自身、内部 ListView 不接方向键（`forceActiveFocus` 打本体也走不通）。改 `currentItem` 后复测：Tab 落在 SegmentedItem 按钮上，Right 推动 `currentIndex` 0→1。
- TabBar 本体不接焦点，KeyNavigation 挂 Segmented 根上无效，必须挂在每颗按钮上（5 处）。Shift+Tab 从条回分组走默认链（条 → 范围 → 分组），不另接线。
- 静态测试锁死：5 颗按钮各一条 `KeyNavigation.tab`、目标为 `.currentItem`、根上无 KeyNavigation。

### 3. 静态测试适配（意图不变）

- `test_adr468` 的 `_labels` 只认单行 `SegmentedItem { text: … }`；分组切换的 5 颗按钮改成多行写法（text 行 + KeyNavigation 行）后断言多出 5 项。修法：正则放宽为 `SegmentedItem \{\s+text:`，单行组条与多行分组按钮都匹配；分组模型、五组条文案与扁平下标的对应关系断言一字不动。

## 探针结论：Tab 到 TabBar 根不等于 Tab 到按钮（写进 QML 注释与场景注释）

- 点分组项时焦点直接落在分组按钮上（不是其内层 Text）；Tab 一次经 KeyNavigation.tab 直跳当前组条首项按钮；点条目文本时焦点落在内部 Text 上，Tab 会先绕到导航栏（须 12 次才回条），故场景不点条目文本、只 Tab 一次进条。
- `forceActiveFocus` 直接打在 TabBar 本体上仍走不通（ADR-467/468 同款）；`KeyNavigation.tab` 的目标若写 TabBar 本体，焦点同样落在根上、方向键不走——目标必须写 `currentItem`。

## 验证

- 目标测试：新 `tests/test_adr469_trend_group_selector_row.py` 5 则全过（分组切换不在标题行内；分组行在标题行之后、趋势图之前且只装分组切换；5 颗按钮各挂 KeyNavigation.tab 到 `.currentItem`、根上无接线；Segmented 总数仍 7；门禁规则 3）；改写 `tests/test_adr468_trend_metric_grouping.py` 的 `_labels` 后 8 则全过；`tests/test_adr467_trend_metric_keyboard_follow.py` 4 则与 `tests/test_qml_profile_trend_chart.py` 4 则不动全过；合计 21 passed。
- 场景：`app-profile-stats` 单跑 40/40（改前 41/41，少一步是两次 Tab 合并为一次），错误 0、警告 0、绑定环 0（点「峰值」组 → Tab 一次进组条首项 → 16 次 Right → 断言组内 `currentIndex == 16`、扁平下标 `== 48`、`contentX > 800`；实测 `contentX == 941.78`）。
- 截图：`hidden_files/screenshots/adr469/` before/after 各 2 张（全窗 + 标题行/分组行裁剪，脚本 `capture_adr469.py`；before 用改前 HEAD `d08f373` worktree 跑同一脚本，截图后已删 worktree）。目视复核通过：改前标题行是分组切换 + 峰值组条（视口 276px）+ 范围切换；改后标题行是峰值组条（视口 575px）+ 范围切换，分组行在下一行左对齐、五组全可见、「峰值」带下划线选中态；16 次 Right 后末项「峰值最长连对」在右沿可见、下划线选中态在位；趋势图坐标轴与网格正常渲染；卡片只多一行高，其余布局一致。
- ruff：改动的 Python 文件（新测试 1 个 + 改写测试 1 个 + 场景 YAML 不走 ruff）`ruff check` / `ruff format --check` 全过；QML 改动 1 个文件。
- ui_probe 全套：23 passed（`tests/ui_probe/`；含 `app-profile-stats` 场景 40/40）。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与基线数一致）。
- 全量测试：6536 passed / 1 failed（clean env，356.70s；上轮 6532/0，+5 恰为新增测试，总数 6537）。唯一失败是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes`，内因是 `app-load-text-chain` 场景一步“未找到节点：text='打词必备单字'”（本地文库默认篇目未出现）——与本轮改动无关（本轮只动趋势图 + 其测试 + `app-profile-stats` 场景），且是既有间歇失败：ADR-458 全量（`full_run_adr458.txt`，4 failed）里同一节点、同一文案失败过；本轮后单跑 `tests/ui_probe/test_scenario.py` 6 passed（含全部 45 个场景）。`compare_full_run.py` 报新增失败 1 个节点（基线为空，无法区分抖动与回归），此处按上述两项证据判定为既有环境性抖动、不带红提交的理由已记；未把该节点写进 `fail_after.txt`（基线仍为空，抖动不进基线，见 ADR-466 的空基线口径）。

## 已知局限与遗留

- 分组行多占约 40px 纵向高度（卡片总高随之增长）；1024px 视口下峰值组（17 项）仍需横向滚动跟随，ADR-467 跟随滚动继续生效。
- 遗留：新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；方向提问 09:00 已发，用户截至本轮未回复，未重问。
