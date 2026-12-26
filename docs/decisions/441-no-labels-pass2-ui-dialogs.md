# ADR-441: “布局自己会说话”新主线——R4 第二遍（两下钻弹窗：删 8 条文字 + 2 条改布局表达）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库下钻弹窗（订阅源配置 RepoConfigDialog、源详情 SourceInfoDialog）
> 前置：ADR-440（两弹窗盘点表 + R4 第一遍功能确认）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

ADR-440 盘点了两下钻弹窗 47 条常驻文字，定下 10 条删 / 改（删 8、改布局表达 2）。本轮是 R4 第二遍（只动 UI）：按盘点表执行全部 10 条，每删一条消一项测试 pin，附删前删后截图对照（before 图本轮开始时现取，见 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr441/`，before/after 各 5 张）。

## 改动清单（逐条对照 ADR-440 盘点表）

### E. 订阅源配置（RepoConfigDialog.qml）

| # | 改动 | 布局如何承接 |
|---|---|---|
| E8 | 删「信任状态」标签 | 信任徽章本身就是状态表达（待确认 / 已信任 / 未验证 + 颜色） |
| E11 | 删拒绝说明小字，拒绝态信任行只留「信任」按钮（拒绝按钮只在 pending 时出现） | 回头路由按钮本身表达：点「信任」触发刷新重评估回 pending，再点一次即确认（见下“E11 两点击回路”） |
| E14 | 删下架说明句 | 标题「已下架的源（N）」+ 「已下架」徽章已说明；订阅保留由其余各节表达 |
| E16 | 删禁用后果小字 | 开关本身就是动作，拨动后开关 On/Off 状态即是反馈；聚合列表随启用状态变化（既有行为，开关拨动即调 `setRepoEnabled`） |
| E22 | 删问句与说明，Releases 链接做成独立行内按钮「查看 Releases 里的可用版本」（`pinRefReleasesButton`，flat 按钮，`Qt.openUrlExternally`） | 文字只剩动作本身；按钮可键盘聚焦，比富文本链接更易到达（R3） |
| E24 | 删清除说明小字 | 清除后状态词回落为「跟随默认分支」即说明 |
| E25 | 删钉扎语义小字 | 语义由「已钉扎 @x」状态词 + 钉扎 / 更新 / 清除三按钮并存表达（截图复核通过，见下） |
| E27 | 删不可钉说明句 | 状态词「跟随默认分支」说明结果；钉扎入口不出现即说明不可钉（截图复核通过，见下） |
| E28 | 删删除行内后果小字，删除按钮右对齐（补 `Item` 撑满，ADR-438 A8 同款） | 确认弹窗已完整说明同一后果（E30）；危险区由位置与删除确认表达 |

### F. 源详情（SourceInfoDialog.qml）

| # | 改动 | 布局如何承接 |
|---|---|---|
| F11 | 删刷新频率说明句 | 选项文案自明（“仅手动”“每小时”即含义）；作用范围由单源弹窗上下文（标题“源详情”+ 单源数据）表达 |

例外保留 10 条（E5、E7、E21、E26、E30、F4、F5、F6、F14、F15）本轮不动，只字未改。另加 `SourceInfoDialog` 根 `objectName: "sourceInfoDialog"`（ui_probe / 截图锚点，与 `repoConfigDialog` 同款；R3 AX）。

## E11 两点击回路（核实结论）

拒绝态点「信任」不是空点也不是一次确认，是两点击回路，后端语义已核实：

- `RuntimeConfig.confirm_source_repo_trust` 委托 `ott_sdk.trust.decide_user_confirm`，**仅 pending + 已固定公钥生效**；拒绝后状态是 unverified 且公钥已清，第一次点「信任」本身不改状态。
- 但 `RegistryAdapter.confirmRepoTrust` 随后无条件调 `refreshRepos()`；`decide_manifest_trust` 对**有签名 manifest**：有效签名 + 未固定公钥 → 重新固定回 pending（`pending_new_key`）。于是第一次点击后徽章回到「待确认」，第二次点「信任」即确认启用。
- 无签名 manifest 的源刷新后仍是 unverified（信任本无意义：脚本类文本无签名可验），按钮此时只是刷新触发，无害。
- 悬停说明「确认后，这个订阅里的脚本类文本就能启用」（E10 保留）描述的是这条回路终点的后果，不是第一次点击的即时效果；pending 态仍是立刻启用，文案在两种状态下都成立，不改。

## 截图复核（R5 布局自明）

删前删后对照 5 组（`hidden_files/screenshots/adr441/before|after/`）：

- `repoconfig-default`：E8/E16/E22/E24/E25/E28 六处消失；「已验证」徽章独撑信任状态；「查看 Releases 里的可用版本」按钮在位；「清除钉扎」按钮独占一行；删除按钮右对齐。
- `repoconfig-rejected`：E11 小字消失，拒绝态信任行只剩高亮「信任」按钮，「未验证」徽章在左，回头路一眼可辨；E27 同框已删（该态地址非 raw）。
- `repoconfig-takendown`：E14 消失，「已下架的源（1）」+ 「旧诗集 已下架」清单在位。
- `repoconfig-nonpinnable`：E27 消失，钉扎一节只剩「版本钉扎 / 跟随默认分支」，无输入框无说明。**复核通过**：状态一眼可辨——订阅跟随默认分支、无钉扎入口即说明不可钉；“为什么不能钉”属于二阶问题，地址栏本身就显示着非 raw 域地址，不改回“改布局表达”。
- `sourceinfo`：F11 消失，「刷新频率 / 按这个源自己定的频率」行与下拉框在位，选项自明。

## 附带发现：删文字顺带修了弹窗溢出

before 图暴露了一个既有布局缺陷：弹窗内容高超过 540px 上限时，危险区被挤出弹窗框外渲染（下钻态 before 图里「删除订阅将同时清除该源的全部已缓存文本。 🗑 删除订阅」一行落在弹窗背景之外、与底层面板重叠）。本轮删 8 条小字后内容缩短约 5 行，默认态与下钻态的 after 图里危险区已回到框内。这是 R1 的直接收益：少读字的不只是干净，还让原本够不着的操作回到可视范围。弹窗本身无滚动容器、仍有 540px 上限，内容再长仍会溢出——不属本轮范围，留待后续布局工作。

## 决定

1. **10 条全部落地**：删 8 条 + 改布局表达 2 条（E11、E22），无遗漏、无超范围删除（例外保留 10 条与内容/状态词/动作按钮均未动）。
2. **信息不丢的证据**：删前删后截图 5 组对照 + 目标测试（状态断言 + 10 则消项 pin，全部绿）；截图对照见“验证”。
3. **H8/H10 的既有结论不推翻**：H8 的人话口径仍是 E27 原文的依据（本轮按 ADR-440 决定删句，复核通过）；H10 的拒绝标志会话内生命周期、按钮悬停后果说明、`_trustRejected` 清除时序均保留，改的只是拒绝说明小字的表达方式（小字 → 按钮）。`ARCHITECTURE.md` 对应两处已同步。
4. **本轮修掉的两个过程问题**：删拒绝小字时一度少留一个 `}` 致 QML 语法错误（冒烟 3 目标加载失败）——已修，并以冒烟全绿验证；拒绝按钮 `visible` 初版漏了 `_repo` 判空致 `TypeError: Cannot read property 'trust_state' of null` 警告——已补判空，静态测试锁死带守卫的写法。

## 验证

- 目标测试：`tests/test_qml_no_labels_pass1_inventory_dialogs.py`（盘点 pin 改为消项断言 + 状态机断言更新）与 6 个关联测试文件共 **72 passed**（含 10 则消项 pin + 2 则状态机）；`ruff check` / `ruff format --check` 全过。
- ui_probe：`tests/ui_probe/` **18 passed / 1 failed / 3 errors**——失败集与 ADR-440 基线一致：`test_every_scenario_passes` 仍为 16 个 app 场景装配失败（`InvalidURL: Invalid port: ':1]'`，既有环境性失败，与本轮改动无关；12 个组件场景全过，含本轮改过的两个场景 `component-repo-config-pinning-format` 与 `component-repo-config-h10`）；3 errors 为 `test_app_run` ×2 + `test_isolation` ×1（基线同款）。
- 全量测试与 `hidden_files/fail_after.txt` 基线逐项比对（本轮，`full_run_adr441.txt`）：**6176 passed / 26 failed / 3 errors**（152.34s），与 ADR-440 轮计数完全一致；与基线逐项比对，**新增失败 0**（见下“基线比对”）。
- 截图对照（`hidden_files/screenshots/adr441/before|after/`，各 5 张）：见上“截图复核”。
- 离屏截图的对话框背景透明、与下层重叠是已知离屏渲染 artifact（见 MEMORY，Dialog 的 DropShadow 层离屏不渲染），不是产品 bug；before/after 同条件对照有效。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr441.txt`）：**6176 passed / 26 failed / 3 errors**（152.34s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 失败数与基线持平（26 failed / 3 errors）；passed 6176 与 ADR-440 轮相同（本轮测试数无增减：盘点测试改写为消项断言，数量不变；H10/H8/钉扎测试为断言改写，数量不变）。
  - 失败集 29 个节点全部在基线内：`test_builtin_default_source` 3 则、`test_container_adapters` 2 则、`test_ott_rule_interpreter` 2 则、`test_update_checker` 18 则（均为 httpx/网络相关既有环境性失败）、ui_probe `test_every_scenario_passes` 1 则 FAILED（16 个 app 场景装配失败，`InvalidURL: Invalid port: ':1]'`，与 ADR-437/438/439/440 轮同一环境根因）+ app_run/isolation 3 则 ERROR。
  - 基线中另 5 个 ui_probe 节点（`test_app_scenarios_are_sandboxed` / `test_scenario_subprocess_env_is_sandboxed` / `test_no_unexpected_warnings` / `test_scenario_engine_reports_failures_selfcheck` / `test_scenarios_are_free_of_qml_noise`）本轮通过，与 ADR-437/438/439/440 轮相同的 5 个，属环境抖动。
- **结论：新增失败 0，可提交。**

## 后续

- R4 第三遍（交互）：两弹窗的焦点顺序、键盘可达、反馈时序（ADR-440 决定 3 留待后续；ADR-439 已做四页，组头刷新 / 详情按钮的键盘等价仍留待后续）。
- 弹窗 540px 上限溢出：本轮删文字后默认态与下钻态已回框内，但无滚动容器仍是隐患；后续内容再长仍会溢出，宜在布局工作里处理。
