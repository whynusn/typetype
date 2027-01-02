# ADR-477: “布局自己会说话”新主线——主壳 R4 第三遍（通知内「去更新」按钮 Tab 可达实测 + 6000ms 复核）

<!-- 状态: accepted | 决策日期: 2026-11-25 | 最后验证: 2026-11-25 -->

> 日期：2026-11-25 ｜ 状态：已接受 ｜ 范围：typetype 客户端主壳（`src/qml/shell/MainGlobalNotifier.qml`，复核无改动）+ 跟打页历史表（`src/qml/typing/HistoryArea.qml`，Tab 交棒修复）
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5，2026-11-22 用户定稿）；ADR-475（主壳盘点 + R4 第一遍）与 ADR-476（R4 第二遍：S7 正文缩短 + 「去更新」动作按钮，本轮即 ADR-476 决定 4 留待第三遍的两项复核）；HCI 设计文档 `hci-open-library-design.md` 仍为背景参考，H1–H11 结论不推翻。

## 背景

ADR-476 把更新通知从“标题 + 一行长正文”改成“标题 + 版本号 + 「去更新」动作按钮”，把两项交互复核留给第三遍：**（1）通知内按钮的 Tab 可达实测；（2）6000ms 停留够点与否**。本轮是主壳新主线的第三步：**R4 第三遍（优化交互）**。主壳三遍至此收口；客户端六页 + 主壳的新主线 R4 三遍全部收口。

## 实测发现：历史表会吞 Tab（真 bug）

第三遍先做实测，不做假设。真机离屏探针（桥接注入 `updateCheckFinished(True, "9.9.9", "")`，不走网络）从启动焦点（跟打输入框）出发连按 Tab：

- 改前：Tab 1 → 表头，Tab 2 → 历史表，之后 **40 次 Tab 全部停在历史表上**，`_currentRow` 恒为 -1（沙箱空历史）——焦点再也走不出去。
- 链枚举（`nextItemInFocusChain`）证明按钮本身没问题：它就在链上，表后第 1 位；`forceActiveFocus()` 能获焦；`activeFocusOnTab` 真、`focusPolicy` 11（StrongFocus）、可见、可启用——按钮可聚焦，只是 Tab 到不了它。
- 结论：**不是按钮不可达，是上游的历史表把 Tab 吞了**。表是 ADR-449（R4 第三遍，I3）有意放进 Tab 链的（行式键盘模型：上下键移行、Enter/Space/Ctrl+C 复制当前行），但 Qt 的 TableView 会消费 Tab 键（表内无单元格移动时也是空耗），焦点一旦进表就被困住。键盘用户若先 Tab 进表（或鼠标点行，点行会 `forceActiveFocus()`），通知出现后也到不了「去更新」——6 秒够不够点根本无从谈起，先修困 Tab。

## 决定

1. **历史表 Tab/Shift+Tab 显式交棒**（`src/qml/typing/HistoryArea.qml`，TableView 内新增两处 `Keys` 处理）：
   ```qml
   Keys.onTabPressed: function(event) {
       var next = tableView.nextItemInFocusChain(true)
       if (next) next.forceActiveFocus()
       event.accepted = true
   }
   Keys.onBacktabPressed: function(event) {
       var prev = tableView.nextItemInFocusChain(false)
       if (prev) prev.forceActiveFocus()
       event.accepted = true
   }
   ```
   交棒目标取链上动态下一/上一项（有通知时是「去更新」按钮，无通知时是链上后一位），不硬编码目标——通知是动态创建的，写死目标会在无通知时断链。反向 Shift+Tab 同样会困在表里，对称处理。
2. **行式键盘模型一字不动**：表仍进 Tab 链（`activeFocusOnTab: true` 保留），上下键移行、Enter/Space/Ctrl+C 复制当前行全部保留。表内没有单元格间 Tab 移动（ADR-449 的模型就是行式），Tab 离表与既有模型不冲突。
3. **6000ms 保留，不延长**：修复后复测，从跟打输入框出发 **3 次 Tab、406ms** 即获焦（表头 → 历史表 → 「去更新」）；链上最远起点（链尾控件）绕一圈也不超过 18 次 Tab，6 秒有近 15 倍余量。延长只会让通知更久地遮住跟打页顶部操作行，没有收益。
4. **通知本身一字不动**：标题「发现新版本」、正文「v%1 可用」、动作接线（`go-update` / 「去更新」/ `onAction: root._onUpdateAction`）、守卫、触发条件、管理器几何、队列全部保留。

## R1–R5 对照

- **R1 布局即说明**：本轮不改任何可见布局——交互修的是焦点链路，不是文字与排版；通知“标题 + 版本号 + 按钮”三者各就其位的布局已在 ADR-476 落地。
- **R2 砍掉提示文字**：本轮无文字改动（无新增提示、无删文字）；修的是 ADR-476 按钮“够得着”这一前提——按钮够不着，等于寻路信息还在。
- **R3 三重收益**：UX——键盘用户 3 次 Tab 即达按钮，焦点不再困在表里；DX——两处 `Keys` 处理复用 Qt 焦点链 API，不新增组件、不改管理器与通知项；AX——Tab/Shift+Tab 双向畅通，按钮获焦后 Space 激活，键盘全程可走。硬约束：功能、加载/空/错三态、键盘可达性、全量测试基线全部保持（见验证）。
- **R4 三遍工作法**：本轮只做第三遍（交互）；第一遍（ADR-475 功能确认）与第二遍（ADR-476 UI）各独立提交、可独立验证。本轮的修复只动交互层（焦点交棒），不碰 UI 文字与布局。
- **R5 验收**：布局自明（获焦截图：通知一行看清，按钮焦点环在位）+ 目标测试（断言焦点交棒接线与 6000ms 保留，不断言文案之外的东西）+ ui_probe 截图前后对照（改前 Tab 链困表、改后 3 次 Tab 获焦 + Space 激活推设置页）。

## 评估标准对照

- **Nielsen 十大启发式**：用户控制与自由（焦点不被困住，Tab/Shift+Tab 双向可走）；一致性与标准（Tab 离表走标准焦点链，不另造一套导航）；错误预防（交棒目标动态取链上下一项，无通知时不断链）；识别优于回忆（按钮在链上即入口，不用记住设置页里的区块位置）；系统状态可见（获焦按钮有 RinUI 焦点环，见截图）。
- **Fitts 定律**：键盘路径 3 次 Tab（406ms），目标（按钮）在链上第 3 位；修复前是“无限次 Tab 也到不了”，距离不是长短问题、是通路问题。
- **Hick 定律**：通知内仍只有一个按钮，选择仍是“点一个目标”；表内 Tab 离表不增加任何选择。
- **加载/空/错三态**：主壳无加载态、无空态（ADR-475 已锁死现状）；错态仍归属设置页 `UpdateSection` 错误行；历史表空态（沙箱 0 行）下 Tab 交棒同样实测通过（`_currentRow` -1 时 Tab 仍离表）。
- **键盘可达性**：本轮即键盘可达性收口——按钮 Tab 可达（3 次 Tab）+ Space 激活（推设置页）双实测；表内方向键/复制键模型不变；Shift+Tab 反向畅通。
- **中文文案清晰度**：本轮无文案改动。

## 改动清单

| 文件 | 改动 |
|---|---|
| `src/qml/typing/HistoryArea.qml` | TableView 新增 `Keys.onTabPressed` / `Keys.onBacktabPressed`：Tab/Shift+Tab 显式交棒给链上下一/上一项（`nextItemInFocusChain` + `forceActiveFocus`，`event.accepted = true`）；其余一字不动 |
| `tests/test_adr477_shell_interaction.py`（新） | 第三遍契约 5 则：表 Tab 交棒 / 表 Shift+Tab 交棒 / 行式键盘模型不变 / 按钮可聚焦（无 NoFocus 覆盖）/ 6000ms 保留 |
| `docs/decisions/477-no-labels-pass3-shell.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引 |

## 验证

- 目标测试：`tests/test_adr477_shell_interaction.py`（5 则）+ ADR-476 契约（4 则）+ 盘点测试（12 则）+ 主壳测试（4 则相关）+ 打字页键盘导航测试 = **36 passed**。
- ui_probe 全套：**23 passed**（292.56s）。
- `ruff check` 与 `ruff format --check`（改动文件）全过；全仓 `ruff check` 全过、`ruff format --check` 734 文件已格式化。
- docs 校验：`scripts/verify-framework.sh` **13 通过 / 14 警告 / 0 错误**（与基线数一致）。
- 全量测试：**6592 passed / 0 failed**（clean env，404.34s；上轮 6587/0；总数 6592 = 上轮 6587 + 本轮新增 5 则，5 则新测试全部通过）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr477.txt`）：**6592 passed / 0 failed**。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 截图

- `hidden_files/screenshots/adr477/`（脚本 `capture_adr477.py`；触发方式为桥接注入 `updateCheckFinished(True, "9.9.9", "")`，不走网络；诊断脚本 `diag_tab_chain.py`）：
  - `tab-focus-chain.json`：从跟打输入框出发的 Tab 链实录——Tab 1 表头、Tab 2 历史表、Tab 3 「去更新」获焦，耗时 406ms。
  - `update-action-focused.png` / `update-action-focused-crop.png`：按钮获焦时的主窗口全图 + 裁剪放大——通知「发现新版本 v9.9.9 可用 ［去更新］」一行，按钮焦点环在位，无重叠、无裁剪。
  - `update-action-keyboard-settings.png`：获焦后按 Space 激活，设置页「关于与更新」区块滚入视野——键盘全程可走已真机验证。
  - 改前对照（同脚本在改前跑）：40 次 Tab 仍停在历史表，`_currentRow` 不变——困 Tab 是实测，不是推测。
  - 两版 QML 消息均为 0 条。
- 目视复核通过：信息没丢（事件、版本号、去更新的入口三者都在），焦点环可见；其余布局一致。

## 已知局限与遗留

- 主壳三遍收口（ADR-475 第一遍 + ADR-476 第二遍 + 本轮第三遍）；客户端六页 + 主壳的新主线 R4 三遍全部收口，新主线在客户端的落地范围闭合。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问；下一轮方向仍待用户定。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- 推送导出已刷新到本提交（batch1 1337 文件/15,718,622 B，batch2 274 文件/4,847,433 B，+2/−0），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。

## ARCHITECTURE.md 同步

- 本轮不同步：只给历史表加两处 `Keys` 交棒（焦点链路修复），未新增/删除文件、未改目录结构；`ARCHITECTURE.md` 无 `HistoryArea` 条目。与 ADR-476 同款处理。
