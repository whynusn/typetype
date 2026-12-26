# ADR-628: 趋势图 hasData 语义修正——“区间内有场次”，空态在真实数据路径下可达

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`src/qml/profile/ProfileTrendChart.qml` 的 `hasData` 定义（1 处）；收口 ADR-627 已知局限“趋势图空态在真实数据路径下不可达”
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-626（重扫盘点 + R4 第一遍）；ADR-627（R4 第二遍删 Z1–Z4 + 第三遍合并收口）

## 背景

ADR-627 截图取证时发现：新鲜沙箱（无打字历史）下趋势图 EmptyState 根本不渲染——自然态 `hasData` 为真、空态 `visible` 为假。根因在数据层，不在 QML：

- `typingHistoryDailyTrend`（`bridge.py:4326` → `typing_history_gateway.get_trend(period)`）四路（hour/day/week/month）恒返回定长零填列表（24 / 30 / 12 / 12 条，无记录的桶也出项，`chars: 0`、`sessions: 0`）；
- `trendChart.hasData` 定义为 `displayData && displayData.length > 0`（`ProfileTrendChart.qml:454`），故恒真；EmptyState 的 `visible: !parent.hasData` 恒假。
- 换言之 Z1 的空态句是**当前不可达的死文案**：只有 `trendData` 本身为空（桥接未就绪时返回 `[]` 的一瞬）才可能闪现，正常使用中永不出现。

ADR-627 把 `hasData` 语义修正列为后续候选（需另立项做 R4 第一遍功能确认）。本轮即该立项。

## 决定

**`hasData` 指“区间内有场次”，不是“列表非空”**：任一桶 `sessions > 0` 即有数据，否则无数据。定长零填列表本身不再被误判为有数据。

不改网关：零填是图表渲染需要的形状（定长横轴 + 坐标标签），四路出项口径是既定契约（`tests/test_typing_history_gateway.py` 全量断言在位）；只改 QML 侧 `hasData` 的判定，改动面最小。

不碰另两处同名 `hasData`：`src/qml/settings/DailyTrendChart.qml:23` 与 `DailyTrendMetricChart.qml:39` 消费的是 CharStatsSyncSection 的 `trendDays`——“不补 0”口径（X 轴只含 days 里有日行的天，无记录的天不进图，ADR-154/158/159），空列表本身即“无日记录”，其 `length > 0` 判据是正确的，空态（「该区间内暂无日记录」）本来就可达。不在本次口径内。

## 改动

只改一处 QML 判定（R4 第一遍：功能确认；见下“第二 / 三遍合并收口”）：

```qml
// ADR-628：hasData 指“区间内有场次”，不是“列表非空”——
// 网关四路趋势（hour/day/week/month）恒返回定长零填列表
// （无记录的桶 sessions 为 0，见 typing_history_gateway），
// 旧的 length > 0 在真实数据路径下恒真，EmptyState 永不
// 出现（ADR-627 已知局限）。sessions 缺失 / 非法时
// Number() 得 NaN，> 0 为假，按无数据处理。
property bool hasData: {
    var data = displayData || []
    for (var i = 0; i < data.length; i++) {
        if (data[i] && Number(data[i].sessions) > 0)
            return true
    }
    return false
}
```

写法与本文件既有风格一致（`maxChars` 等派生属性同款 `for` 循环块绑定；全仓 QML 无 `.some(` / `.every(` 用法，不引入新形态）。守卫：

- `displayData` 为空 / 未就绪 → `[]` → `false`（与旧行为一致：桥接未就绪仍显示空态）。
- 桶缺 `sessions`（旧快照数据）或非法值 → `Number()` 得 `NaN` → `> 0` 为假，按无数据处理，不抛错。
- `sessions` 为字符串数字（如 `"2"`）→ `Number()` 正常转换。
- 负值（脏数据）→ `> 0` 排除。

图表区与横轴标签的 `visible: trendChart.hasData`（2 处）、空态的 `visible: !parent.hasData`、空态文案「暂无趋势数据」（ADR-627 短句）一字未动；`displayData`、`maxChars`、`axisMax` 等其余派生属性一字未动——无数据时图表区隐藏，派生值不参与渲染。

## 第二 / 三遍合并收口

R4 第二遍（UI）：空态组件已存在，文案已是 ADR-627 收口后的短句，无需删字、无需改布局——布局承接已由 ADR-627 截图复核成立（空态居中 + `textSecondaryColor`）。无 UI 改动。

R4 第三遍（交互）：空态无可聚焦控件；图表区隐藏时其内无焦点目标；范围切换（按小时 / 按天 / 按周 / 按月）仍走 `setTrendRange`，切换后 `hasData` 按新语义重算——场景在按月、按小时下均断言空态仍可见，焦点链不受影响（范围切换按钮本身不在图表区内）。只剩截图复核与焦点链确认，本轮已做完（见下），与第一遍合并收口，不再另开 ADR-629。

## 测试更新

1. **静态契约**（新文件 `tests/test_qml_profile_trend_chart_has_data.py`，3 则）：新定义逐桶检查 `sessions`（断言 `if (data[i] && Number(data[i].sessions) > 0)` 在位）、旧判据 `hasData: displayData && displayData.length > 0` 不在位；图表区 `visible: trendChart.hasData` 恰 2 处、空态 `visible: !parent.hasData` 与短句在位、全句不在位；`displayData || []` 空守卫在位。
2. **网关零填契约**（`tests/test_typing_history_gateway.py` 追加 2 则）：空历史时四路趋势定长（24 / 30 / 12 / 12）且每桶都有 `sessions` 键、值全为 0；单条今日记录只点亮当日桶（day 路仅 `trend[-1].sessions == 1`，hour 路仅 `trend[10].sessions == 1`，其余桶全 0）——`sessions > 0` 是 hasData 的唯一判据，数据契约钉死在网关层，QML 判定有所依。
3. **端到端场景**（新文件 `tools/ui_probe/scenarios/app_profile_trend_empty_state.yaml`，15 步）：新鲜沙箱断言历史为空 → 个人中心断言「暂无趋势数据」`visible: true`（改前必败的回归锚点）→ 切「按月」「按小时」各断言空态仍可见（三路零填都不误判）→ 回跟打页打满「你好，世界。」入库 → 再进个人中心断言空态 `visible: false`、趋势标题仍在位。场景单跑 15/15 步、0 错误 / 0 警告 / 0 绑定环。
4. 其余测试零改动：`tests/test_qml_profile_trend_chart.py` 只断言 `property bool hasData` 存在与「暂无趋势数据」子串，改后仍过；Phase 100–103 趋势测试只断言子串，仍过。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr628/capture_adr628.py`，新鲜沙箱 HOME，只播种内置离线仓库（file://）——不，本轮不播种任何仓库、不走网络；空态判定走真实 `hasData` 绑定（只读打印，不做显示定格——修复后空态在自然态下即应出现，定格反而掩盖回归）。before 用改前 HEAD `f26fd5c` 跑同一脚本，after 用当前检出跑；before/after 各 3 张同名对照：

- `profile-trend-empty-1280.png` / `profile-trend-empty-crop-1280.png`：新鲜沙箱个人中心趋势图自然态全窗与空态文本锚裁剪。before：`hasData: True`、空态 `visible: False`，画面是空网格 + 横轴日期（11-12 … 12-08），无空态文字——bug 原样取证；after：`hasData: False`、空态 `visible: True`，画面居中只剩「暂无趋势数据」，无空网格——修复点。
- `profile-trend-with-data-1280.png`：同窗打满一段范文后。before/after 均 `hasData: True`、空态隐藏，图表正常出柱（12-08 一根柱子；统计卡片 1 场 / 6 字）——回归对照：修 `hasData` 语义没有把有数据态修没。

目视复核通过；两版 QML 消息均为 0 条。离屏截图里个别 CJK 字形呈方框为已知离屏渲染 artifact（字体子集缺字），两版同款，不影响文案对照。

## 决定

1. **`hasData` 语义改为“区间内有场次”**：`ProfileTrendChart.qml` 一处判定改完；网关零填口径不动；另两处 settings 趋势图 `hasData` 不动（其数据源不补 0，旧判据正确）。
2. **R4 第二 / 三遍与第一遍合并收口**：无 UI 改动、无交互改动，只剩截图复核与焦点链确认，本轮已做完，不再另开 ADR-629。
3. **ADR-627 已知局限收口**：趋势图空态在真实数据路径下不可达的问题已修复；`profile-trend-natural-1280.png`（ADR-627 的取证图）自本轮起作废——自然态即空态，不再需要“自然态另存取证”。
4. **ARCHITECTURE.md 本轮不同步**：只改一处 QML 派生属性语义、未增删文件、未改目录结构与函数归属；与 ADR-437/445/453/474/627 同款处理。
5. **CHANGELOG**：Unreleased Fixed 追加一行（趋势图空态在无打字历史时真正出现）。

## 验证

- 目标测试 `tests/test_typing_history_gateway.py` + `tests/test_qml_profile_trend_chart_has_data.py` + `tests/test_qml_profile_trend_chart.py`：**21 passed**。
- 新场景 `app_profile_trend_empty_state`：**15/15 步、0 错误 / 0 警告 / 0 绑定环**。
- `ruff check` 全仓通过；`ruff format --check` 通过（898 文件）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对：**两遍均为 11171 passed / 0 failed / 1 warning**（上轮 11166/0，passed +5：本轮新增测试 5 则全过；唯一 warning 为既有 tarfile DeprecationWarning，与上轮相同、与改动无关）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）；tools/ 4258 句仍 99%（缺失仍 0，剩 1 未走完弧 525->539，ADR-624 已证不可达）。
- `verify-framework.sh`：14 通过 / 14 警告 / 0 错误（与 ADR-627 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段有界面变化（无历史时趋势图由空网格变为居中空态文案），截图对照见上；无功能、无交互变化（范围切换与焦点链不动）。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr628_full_run.log`）：**11171 passed / 0 failed / 1 warning**（上轮 11166/0，passed +5 为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 全量第二遍（`--source=tools,scripts`，`hidden_files/coverage_adr628_tools_full_run.log`）：同样 **11171 passed / 0 failed / 1 warning**；`compare_full_run.py` 新增失败 0。
- 结论：新增失败 0，可提交。

## 已知局限

- `hasData` 只认 `sessions > 0`：一局 0 字提交（极端情况：打开范文后立即结束、字数为 0 的场）会计入 `sessions`，趋势图显示该桶——与“有场次”的语义一致，不视为误判；若将来认为 0 字场不应点亮图表，需在网关层改 `sessions` 的计数口径（只计 `charNum > 0` 的场），不在本轮范围内。
- 截图里「最近成绩」表头在 1280px 下个别 CJK 字形呈方框、列头拥挤，是既有离屏渲染 artifact 与既有布局问题，与本轮改动无关（before 同款）。
