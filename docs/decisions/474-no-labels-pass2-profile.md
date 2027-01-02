# ADR-474: “布局自己会说话”新主线——个人中心页 R4 第二遍（删 P2 + P20 后半句）+ 第三遍合并收口

<!-- 状态: accepted | 决策日期: 2026-11-25 | 最后验证: 2026-11-25 -->

> 日期：2026-11-25 ｜ 状态：已接受 ｜ 范围：typetype 客户端个人中心页（ProfilePage + profile/ 除趋势图外全部组件）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-473（个人中心页盘点 + R4 第一遍功能确认，盘点表 P0–P22）；ADR-437–472（开源文库四页 + 两下钻弹窗、设置页 / 打字页、导入文本页 / 薄弱字页、载文中心、趋势图的 R4 三遍与后续收口）已全部收口。

## 背景

ADR-473 把个人中心页（趋势图除外）盘点完毕：全页除头区块副标题与空态后半句外，其余文字全是内容本身；第二遍工作量只有 2 条删——P2 头区块副标题「打字历史与统计保存在本地」整句删、P20 空态后半句「，打完一局后会自动记录」删。盘点 pin 已由 `tests/test_qml_no_labels_pass1_inventory_profile.py` 钉住在位，本轮按 ADR-473 决定 1 逐条把 pin 从“在位”翻成“已删”。

## 改动

只动 UI（R4 第二遍），不改功能、不改交互：

### P2：头区块副标题整句删

`src/qml/profile/ProfileLocalStatsHeader.qml`：删掉副标题 `Text` 整项（`typography: Typography.Caption` + `textSecondaryColor` + `text: qsTr("打字历史与统计保存在本地")` + `elide`）。标题「本地打字统计」保留，「本地」二字仍在标题里，存储位置信息不丢。

布局承接（ADR-473 附带确认已预判，本轮截图证实）：删后 `ColumnLayout` 只剩标题一个子项，`spacing: __xs` 不再生效，无需补布局改动；标题仍垂直居中（`Layout.alignment: Qt.AlignVCenter`），Logo + 标题 + 场次计数三段式不变；头区块 Frame 随内容缩短一格，卡片区上移，无重叠、无裁剪（见截图对照）。

### P20：空态只删后半句

`src/qml/profile/ProfileRecentResults.qml:1585`：EmptyState 文案由 `qsTr("暂无历史记录，打完一局后会自动记录")` 改为 `qsTr("暂无历史记录")`。前半句是空态本身，保留；后半句是指令性提示，删。空态样式（居中 + `textSecondaryColor`，`Layout.preferredHeight: 60`）与可见条件（`typingHistoryRecords.length === 0`，与表格互斥）一字不动。

## 第三遍合并收口

ADR-473 决定 3 允许本轮收口时评估第三遍是否与第二遍合并。评估结论：**合并**，理由：

- 本页是纯展示页：头区块 / 卡片 / 表格 / 空态均无可聚焦控件，五个文件均无 `focusPolicy`（`test_profile_pages_have_no_nofocus` 锁死），键盘导航只在趋势图（ADR-467/469 已收口，本轮一字未动）；第三遍本无可改的交互。
- 第三遍剩下的工作只是截图复核与焦点链确认，本轮已做完：删前删后截图对照（见下）证明信息没丢、布局自明；无 NoFocus 测试与场景套件证明焦点链无变化。
- 合并后本页的 R4 三遍全部收口，不再为“只剩复核”的第三遍另开一轮。

## 测试更新

1. **清单 pin 翻面**（ADR-473 决定 1）：`tests/test_qml_no_labels_pass1_inventory_profile.py`——`test_inventory_pins_present` 改为参数化 `test_inventory_pin_removed`（两条 pin 各断言 `not in code`），`test_header_layout_and_count` 与 `test_recent_table_and_empty_state_visibility` 内的“在位”断言翻成“已删”断言（P20 另断言短句在位）；总数 16 → 17 则（pin 参数化多 1 则）。
2. **整页契约测试同步**：`tests/test_qml_profile_page_complete.py`——副标题断言翻成 `not in code`，空态断言改短句在位 + 全句不在位；模块 docstring 同步改写（副标题已删、空态只剩前半句）。
3. **58 个旧 Phase 测试机械替换**：`tests/test_phase{51,58,60,65,68,106–130}_closure.py` 与对应 `test_phase*_part1_recent_results_*.py` 各钉 1 处空态全文断言（`assert "暂无历史记录，打完一局后会自动记录" in code`），逐处改短句 `assert "暂无历史记录" in code`；替换前逐行核对——58 处全部只出现在 `assert ... in code` 形态，无其他上下文；替换后全仓只剩 3 处全句，均为本轮有意的“已删”断言/ pin（清单测试 2 处 + 整页测试 1 处）。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr474/capture_adr474.py`，新鲜沙箱 HOME（无打字历史 → 空态出现、场次计数收起），只播种内置离线仓库，不走网络。before 用改前 HEAD `a13fc59` 的 worktree 跑同一脚本（跑完已删 worktree），after 用当前检出跑；before/after 各 6 张同名对照：

- `profile-1280.png`：个人中心页全窗 1280×1200。
- `profile-1280-scrolled.png`：同窗滚到底部的全窗（空态行在位）。
- `profile-header-crop-1280.png`：以「本地打字统计」标题为锚的头区块裁剪放大。
- `profile-empty-crop-1280.png`：以「最近成绩」标题为锚、向下取表头 + 空态行的裁剪放大（宽 900，兜住居中的空态全文）。
- `profile-1024.png` / `profile-1024-scrolled.png`：1024×1200 全窗与滚到底（空态居中复核口径）。

目视复核通过：改前头区块 Logo + 标题 + 副标题两行、空态「暂无历史记录，打完一局后会自动记录」；改后头区块只剩 Logo + 标题一行、空态只剩「暂无历史记录」，标题仍垂直居中、空态在 1280 与 1024 下均居中、不与表头重叠；12 张卡片、趋势图、34 列表头一字未动；两版 QML 消息均为 0 条。Logo 在离屏截图里呈深色块为已知离屏渲染 artifact，两版同款（ADR-471 同款说明）。

## 决定

1. **P2 与 P20 按盘点表执行完毕**：两条删全部落地，pin 已翻面；本页盘点表无遗留删项。
2. **第三遍与第二遍合并收口**：本页 R4 三遍全部完成，不再另开 ADR-475；个人中心页（含 ADR-466–469 的趋势图）至此全部走完新主线。
3. **ARCHITECTURE.md 本轮不同步**：只删两处文案、未增删文件、未改目录结构与函数归属；与 ADR-437/445/453 同款处理。
4. **CHANGELOG**：Unreleased Fixed 追加一行（个人中心页头区块副标题与空态后半句删除）。

## 验证

- 目标测试 `tests/test_qml_no_labels_pass1_inventory_profile.py`：**17 passed**（原 16，pin 参数化多 1 则）。
- 相关套件：58 个 Phase 文件 + 清单/整页/快照/趋势图测试 **1088 passed**。
- `ruff check` 与 `ruff format --check` 全仓全过（731 文件）。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与基线数一致）。
- ui_probe 全套：**22 passed / 1 failed**（`test_every_scenario_passes`，见下）；单跑重验 **1 passed**。
- 全量测试：**6571 passed / 0 failed**（clean env，359.84s；上轮 6570/0；总数 6571 = 上轮 6570 + 本轮净增 1 则，清单测试 pin 参数化 16→17）。

## 基线比对

- ui_probe 唯一失败 `test_every_scenario_passes` 是既有间歇抖动：ADR-472 全量（`test_every_scenario_passes`，app-load-text-chain 同款）与 ADR-473 全量（同款失败）均出现过；本轮单跑重验 **1 passed in 226.03s**，确认为抖动而非回归。
- 全量（本轮，`hidden_files/full_run_adr474.txt`）：**6571 passed / 0 failed**。基线 `fail_after.txt` 为空（ADR-466 刷新：旧基线 34 个节点已全部消除）；本轮新增失败 0，可提交。

## 已知局限与遗留

- 本阶段有界面变化（删两处文字），截图对照见上；无功能、无交互变化。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- 个人中心页新主线三遍已全部收口；下一轮按 R4 盘点客户端下一块未盘点的页面，或等用户方向回复。
