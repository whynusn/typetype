# ADR-438: “布局自己会说话”新主线——R4 第二遍（删 13 条文字 + 3 条改布局表达）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库四页（发现页、订阅管理、添加订阅弹窗、目录预览）
> 前置：ADR-437（盘点表 + R4 第一遍功能确认）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

ADR-437 盘点了四页 47 条常驻文字，定下 16 条删 / 改（删 13、改布局表达 3）。本轮是 R4 第二遍（只动 UI）：按盘点表执行全部 16 条，每删一条消一项测试 pin，附删前删后截图对照（before 图本轮开始时现取，见 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr438/`，before/after 各 10 张）。

## 改动清单（逐条对照 ADR-437 盘点表）

### A. 发现页（HubRegistryDiscoveryDialog.qml）

| # | 改动 | 布局如何承接 |
|---|---|---|
| A1 | 删页头长句“注册表只做发现，不做信任：……” | 签名状态行置顶（本列第一项）加视觉权重：Body 字号 + 主文字色；订阅确认流程本身即“验签 + 确认” |
| A2 | `_signatureText()` 删“注册表签名：”前缀 | 状态词（已验证 / 无效 / 未签名 / 未知）+ 颜色表达信任状态 |
| A3 | 删骨架下小字“正在加载注册表…” | 三根灰条已说明“正在加载一个列表” |
| A4 | 删搜索框 placeholder | 搜索框在筛选行首位，上下文自明 |
| A7 | 删空态句“注册表里暂无可展示的 Hub。” | 空列表 + 头行「刷新」按钮已说明 |
| A8 | 删无匹配解释句，留「清除筛选」按钮 | 按钮右对齐（补 `Item` 撑满），按钮本身就是回头路；无匹配态由计数“共 0 个 Hub（全部 N 个）”+ 按钮表达 |

### B. 订阅管理（SubscriptionsDialog.qml + RepoEntriesPanel.qml）

| # | 改动 | 布局如何承接 |
|---|---|---|
| B2 | pending 状态长句缩短为短句“还没确认信任” | “去哪确认”由行内「去确认」按钮表达；状态文本改单行截断 |
| B3 | 删 pending 行引导小字（`subscriptionTrustGuideText`） | 同 B2；行高统一回 56（pending 行不再加高） |
| B5 | 删订阅管理空态句“还没有订阅，点「添加订阅」加入源仓库” | 头行「添加订阅」按钮已在；空态由列表为空表达 |
| B8 | 删面板搜索框 placeholder | 同 A4 |
| B9 | 删「来源筛选」标签 | 下拉框位置 + 选项自明；Tab 链不变（搜索框 → 来源筛选下拉框 → 列表） |
| B13 | 删条目行悬停“双击直接载入跟打”ToolTip（含 `rowHover`） | 双击行为由交互本身 + 选中高亮表达；双击可载入仍由右栏提示区在选中后补一句（`actionBarDoubleClickHint` 保留），双击手势不动 |
| B15 | 删面板加载小字“正在聚合开源文本...” | BusyIndicator 已说明加载态 |
| B17 | 删面板空态第二句 | 标题「暂无可用条目」是状态锚点，保留；三按钮本身说明去向，保留 |

### C/D. 添加订阅弹窗与目录预览（HubAddRepoDialog.qml）

| # | 改动 | 布局如何承接 |
|---|---|---|
| C1 | 删输入框上方长句说明 | 输入框 placeholder 已有格式示例（`https://example.com/ott-repo.json`） |
| C4/D2 | 删目录说明句“该地址是一个目录，选择要添加的仓库：” | 目录行按钮列表在对话框内分组出现即说明；每行按钮文案即仓库名 |

例外保留 6 条（A6、A15、B16、C6、C7、D3）本轮不动，只字未改。

## 决定

1. **16 条全部落地**：删 13 条 + 改布局表达 3 条（A1、A2、B2），无遗漏、无超范围删除（例外保留 6 条与内容/状态词/动作按钮均未动）。
2. **信息不丢的证据**：删前删后截图 10 组对照（before/after 各 10 张）+ 目标测试（状态断言 + 16 则消项 pin，全部绿）；截图对照见“验证”。
3. **H2/H10/H11 的既有结论不推翻**：H2 的「去确认」按钮、H10 的右栏双击提示与 ToolTip 不挂 MouseArea 的回归锁、H11 的 3 根骨架灰条均保留；改的只是 H2 的引导小字、H10 的行悬停提示、H11 的骨架小字。`ARCHITECTURE.md` 对应三处已同步。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass1_inventory.py`（改名未改文件：盘点 pin 改为消项断言 + 状态机断言更新）与 8 个关联测试文件共 **76 passed**（含 16 则消项 pin + 4 则状态机）；`ruff check` / `ruff format --check` 全过。
- ui_probe：`tests/ui_probe/` **18 passed / 1 failed / 3 errors**——失败集与 ADR-437 基线一致：`test_every_scenario_passes` 仍为 16 个 app 场景装配失败（`InvalidURL: Invalid port: ':1]'`，既有环境性失败，与本轮改动无关；12 个组件场景全过，含本轮改过的两个场景）；3 errors 为 `test_app_run` ×2 + `test_isolation` ×1（基线同款）。
- 全量测试与 `hidden_files/fail_after.txt` 基线逐项比对（本轮，`full_run_adr438.txt`）：**6149 passed / 26 failed / 3 errors**（147.6s），与 ADR-437 轮计数完全一致；与基线逐项比对，**新增失败 0**（见下“基线比对”）。
- 截图对照（`hidden_files/screenshots/adr438/before|after/`，各 10 张）：
  - `discovery-loaded`：长句、placeholder、空态句消失；签名行“官方注册表 · 已验证”置顶加粗体量，信息没丢。
  - `discovery-skeleton`：只剩 3 根灰条。
  - `discovery-nomatch`：只剩计数“共 0 个 Hub（全部 1 个）”+ 右对齐「清除筛选」。
  - `subscriptions-pending`：pending 行由 96 px 两行长句 + 引导小字变为 56 px 单行短句「还没确认信任」+ 「去确认」按钮。
  - `subscriptions-empty` / `panel-empty`：空态句消失，标题 + 按钮在位。
  - `panel-loaded`：搜索 placeholder 与「来源筛选」标签消失，下拉框 + 搜索框在位。
  - `panel-loading`：只剩 BusyIndicator。
  - `addrepo` / `addrepo-directory`：长句与目录说明句消失，输入框 placeholder 与目录行按钮在位。
- 离屏截图的对话框背景透明、与下层重叠是已知离屏渲染 artifact（见 MEMORY，Dialog 的 DropShadow 层离屏不渲染），不是产品 bug；before/after 同条件对照有效。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr438.txt`）：**6149 passed / 26 failed / 3 errors**（147.6s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 失败数与基线持平（26 failed / 3 errors）；passed 6149 与 ADR-437 轮相同（本轮测试数无增减：盘点测试改写为消项断言，数量不变）。
  - 失败集 29 个节点全部在基线内：`test_builtin_default_source` 3 则、`test_container_adapters` 2 则、`test_ott_rule_interpreter` 2 则、`test_update_checker` 18 则（均为 httpx/网络相关既有环境性失败）、ui_probe `test_every_scenario_passes` 1 则 FAILED（16 个 app 场景装配失败，`InvalidURL: Invalid port: ':1]'`，与 ADR-437 轮同一环境根因）+ app_run/isolation 3 则 ERROR。
  - 基线中另 5 个 ui_probe 节点（`test_app_scenarios_are_sandboxed` / `test_scenario_subprocess_env_is_sandboxed` / `test_no_unexpected_warnings` / `test_scenario_engine_reports_failures_selfcheck` / `test_scenarios_are_free_of_qml_noise`）本轮通过，与 ADR-437 轮相同的 5 个，属环境抖动。
- **结论：新增失败 0，可提交。**
