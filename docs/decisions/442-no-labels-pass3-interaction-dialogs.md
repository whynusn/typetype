# ADR-442: “布局自己会说话”新主线——R4 第三遍（两下钻弹窗交互收口 + J6/J8 附带修复）

<!-- 状态: accepted | 决策日期: 2026-11-23 | 最后验证: 2026-11-23 -->

> 日期：2026-11-23 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库下钻弹窗（订阅源配置 RepoConfigDialog、源详情 SourceInfoDialog）+ 订阅管理 SubscriptionsDialog 附带修复
> 前置：ADR-440（两弹窗盘点表 + R4 第一遍功能确认）、ADR-441（R4 第二遍删 8 条文字 + 2 条改布局表达）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。

## 背景

R4 第三遍（只动交互，不动功能逻辑、不动文案）：两下钻弹窗的焦点顺序、键盘可达、反馈时序。ADR-439 已做四页（发现页 / 订阅管理列表 / 添加订阅 / 目录预览），本轮补两下钻弹窗；组头刷新 / 详情按钮的键盘等价仍留待后续（ADR-439 遗留）。

交互缺口由 ui_probe 实测与代码走查定位：两弹窗此前无 Esc 关窗（RinUI Dialog 默认 `closePolicy` 是 `NoAutoClose`）；钉扎提交与源刷新无进行中锁定（重复点可重复调后端）；信任确认/拒绝后焦点无确定去向（按钮消失后焦点滑到对话框根）；另有两处附带发现——订阅管理四路进管理入口自 H10 起全断（J6），订阅行点按自 ADR-439 起就断（J8）。

## 改动清单

### J. 订阅源配置（RepoConfigDialog.qml）

| # | 改动 | 交互如何承接 |
|---|---|---|
| J1 | 拒绝按钮点下后即消失，焦点直接落到信任行剩下的「信任」按钮（先立 `_trustRejected`、再送焦点、最后调后端，H10 时序不变） | 回头路本身就是焦点去向（ADR-441 E11 的按钮）；焦点不丢、不滑到对话框根 |
| J2 | 信任确认点下即记 `_trustFocusReturn`；摘要回包到 `_setRepo` 时按钮组消失才清标志、焦点回落到启用开关（`enableRepoSwitch`，新增 `id` + `objectName: "repoConfigEnableSwitch"`）；两点击回路中回到 pending / 拒绝态时按钮仍在、标志保留；关窗清标志 | 确认是异步回包才生效，焦点回落等终态、不抢在中途；回路中途焦点不动 |
| J3 | 钉扎提交进行中 `_pinApplying`：格式通过后才置（非法输入不调后端，H7 守卫顺序不变）；钉扎/清除按钮 `enabled: !root._pinApplying`、输入框 `readOnly: root._pinApplying`（只读仍可获焦，焦点不丢）；回包两路（`_setRepo` 成功 / `onReposLoadFailed` 失败）都清标志 | 提交中防重复点；失败重开时标志已清，自动恢复可编辑，不会卡死在禁用态 |
| J4 | 删除确认取消 / Esc 后焦点回到删除按钮（`onRejected: deleteRepoButton.forceActiveFocus()`；删除按钮新增 `id: deleteRepoButton` + `objectName`；确认弹窗新增 `objectName: "removeConfirmDialog"`） | 确认弹窗关掉后焦点无默认去向，不锁死会滑到对话框根 |
| J7 | 两弹窗 + 嵌套删除确认弹窗补 H9 同款 Esc 关窗三件套：打开即获焦点（`focus: true`）+ `closePolicy: QQC.Popup.CloseOnEscape` + 内容根 `Keys.onEscapePressed` 兜底；嵌套确认弹窗内容只有一个 Text（无可聚焦子项），Keys 兜底不适用、只补 closePolicy | 探针核实：此前嵌套确认弹窗 Esc 后仍可见；层叠逐层关 |

### K. 源详情（SourceInfoDialog.qml）

| # | 改动 | 交互如何承接 |
|---|---|---|
| K1 | 「立即刷新这个源」进行中：按钮 `enabled: !root._refreshing` + 行内转圈（20 px 占位，出现/消失不推挤后面的按钮，ADR-439 添加订阅预览转圈同款）；进行中状态不另立本地标志，由后端既有 `refreshingFederatedSources` 派生（组头刷新动画同款口径，适配器在完成/失败/超时三路都清状态，按钮不会卡死在禁用态；mock bridge 未定义该属性时守卫回落为 `false`） | 刷新是后端异步过程，按钮禁用防重复点；状态口径与组头一致，不另立本地标志 |
| K2 | 同 J7：补 H9 同款 Esc 关窗三件套（`focus: true` + `CloseOnEscape` + 内容根 Keys 兜底） | 与管理弹窗一致的关窗手感 |

### 附带修复（SubscriptionsDialog.qml，J6 / J8）

| # | 问题 | 修复 |
|---|---|---|
| J6 | `manageRequested` 是 4 参信号（H10 加 `focusTakenDown`），行点按、键盘 Enter、「去确认」「管理」四路发射点只传了 3 参——QML 报 `"Insufficient arguments"`、信号根本不发，四路进管理自 H10 起全断，只有已下架徽章的 4 参调用能进管理 | 四路发射点补齐第 4 参（`false`；「去确认」仍带 `focusTrust=true`，已下架徽章仍带 `focusTakenDown=true`）；静态测试锁死全部 5 个发射点 + 声明共 6 处均为 4 参 |
| J8 | 订阅行 delegate 声明了 `required property var modelData`，Qt 6 即收回隐式的 `index` 上下文属性——行点按 `onClicked` 里的 `repoList.currentIndex = index` 抛 `ReferenceError`，整行点按自 ADR-439 起就是断的（ui_probe 实测：点行只报 212 行错、管理弹窗打不开） | delegate 显式声明 `required property int index`；行点按仍用 `index` 同步键盘焦点行，再进管理（4 参，J6 同款） |

### 回归守卫

- H2 信任引导原样保留：`focusTrust` 且 pending 时摘要到达即聚焦「信任」按钮；`_trustRejected` 生命周期（回到非 unverified 即清）原样保留。
- 两弹窗的 `root.close()` 关窗路径各恰好两处：RepoConfigDialog——内容根 Esc 处理器（J7）与删除确认接受；SourceInfoDialog——内容根 Esc 处理器（J7）与「管理所属订阅」转场。本遍不加别的关窗路径。
- H7 钉扎格式校验、`_pinFormatError` 清除时序、删除确认接受即删并关窗路径均不动。

## file:// 语义修正（E11 两点击回路只对远端订阅成立）

ADR-441 核实的 E11 两点击回路（拒绝态点「信任」→ 刷新重评估回 pending → 再点确认）只对远端订阅成立：`file://` 订阅经 `load_local_manifest` 直读，设计上绕过缓存与 `_verify_trust`（本地文件即最新源），刷新不重评估信任——拒绝态点「信任」不回 pending、不确认，状态保持 unverified、焦点留在信任按钮。app 场景据此分两路覆盖：订阅 1 走 J1 拒绝、订阅 2 走 J2 确认（pending + 已固定公钥 → verified）；两点击回路的标志保留逻辑由组件场景（mock 桥不改态、刷新回 pending）确定性覆盖。

## 附带发现：源详情弹窗 460px 上限致刷新行被页脚遮住（既有布局缺陷，本轮不修）

截图复核时发现：`SourceInfoDialog` 高度硬上限 460 px（`height: Math.min(460, …)`），内容列隐含高 390 px、实得 331 px——标题栏 + 页脚占去约 129 px，内容溢出 59 px，末行的刷新按钮行（转圈 + 「立即刷新这个源」）被推到内容区之外、落在页脚区之后，不可见。几何探针（真机离屏，内置源默认态）实测：对话框 440×460；内容 ColumnLayout y=244、h=331、implicitH=390；刷新按钮 x=504、y=597、w=153、h=33、`visible=True`（对象在位、属性正常）；转圈 x=478、y=606。按钮在对象树里存在、可 Tab 到达（焦点环顶部一线可见）、可点击，但像素上被页脚盖住——键盘用户能 Tab 到一个看不见的按钮，鼠标用户根本看不到刷新入口。

这是既有缺陷（460 上限与布局早于本轮；ADR-441 的源详情 after 图里同一位置同样没有刷新按钮），不是本轮改动造成：K1 只在同一行内加了一个 20 px 转圈占位，不改变行高与内容总高。健康状态三行、刷新频率行、所属订阅源一节均无条件显示，只有权利来源/状态两行与描述/许可行是条件显示——内容稍长的源都会溢出，内置源默认态必现。本轮按 R4 第三遍范围只做交互，不动布局尺寸；修复（放宽上限 / 加滚动容器 / 重排内容）留待后续布局工作，与 ADR-441 遗留的“弹窗 540px 上限溢出”同一类问题。

后果：本轮源详情两张截图（`sourceinfo-refreshing.png` / `sourceinfo-focus-refresh.png`）无法用像素证明按钮禁用与转圈——按钮行本身被页脚遮住。交互证明以组件场景（16/16 步，属性级断言）与静态契约测试为准，ADR-439 同款处理（“锁定以静态测试为准，不以截图为准”）；焦点环顶部一线可见，佐证 Tab 确实落到了刷新按钮。

## 决定

1. **交互收口全清**：J1–J4、J7、K1–K2 全部落地；附带修复 J6、J8（两处断路均为 H10/ADR-439 引入的回归，不修则第三遍的入口本身就是断的）。
2. **不改文案、不改功能逻辑**：本遍零文案改动（R4 第三遍）；钉扎/信任/刷新/删除的后端调用与时序均不动，只加进行中标志、焦点去向与 Esc 接线。
3. **H2/H7/H9/H10 的既有结论不推翻**：信任引导、钉扎校验、Esc 三件套、按钮后果说明的时序与生命周期全部保留，改的只是交互接线。
4. **附带发现不随手修**：源详情 460px 溢出遮住刷新行是既有布局缺陷，已用几何探针核实并记入“后续”，本轮不动布局尺寸（R4 第三遍范围外）。

## 验证

- 目标测试：新增 `tests/test_qml_no_labels_pass3_interaction_dialogs.py`（13 则静态契约：J1–J4、K1、J7、H2/关窗回归守卫、J6 四参锁死、J8 index 声明）+ 改写 `tests/test_qml_hci_h10_polish.py`（J6/J8 断言更新）与 `tests/test_qml_subscriptions_trust_guide.py`（J6 四参断言更新 + 修正“旧的三参调用仍合法”的错误注释）+ 关联盘点/第三遍测试共 **54 passed**；`ruff check` / `ruff format --check` 全过。
- 过程问题（已修）：J6 改四参调用时只改了 `test_qml_hci_h10_polish.py` 的断言，漏了 `test_qml_subscriptions_trust_guide.py` 的两处三参断言——首轮全量比对报 1 个新增失败节点（`test_pending_row_has_confirm_shortcut_next_to_manage`），定位即为该漏改，与改动本身无关；已补改并重跑全量，新增失败归零。教训：改信号参差须全仓 grep 断言文本，不只改“相关”文件。
- ui_probe 组件场景：`component-repo-config-pass3-interaction` **21/21 步**、`component-source-info-pass3-interaction` **16/16 步**，错误 0、警告 0、绑定环 0（钉扎提交进行中标志与回包两路、信任焦点回落标志生命周期、刷新派生状态与按钮使能/转圈均由场景断言）。
- ui_probe app 场景：`app-open-library-dialogs-keyboard` 装配失败——`setup_error: InvalidURL: Invalid port: ':1]'`，与 ADR-437/438/439/440/441 轮相同的既有环境性失败（16 个 app 场景同款），与本轮改动无关；场景本身已写就（两待确认订阅：订阅 1 走 J1 拒绝、订阅 2 走 J2 确认；两个带有效签名的 fixture 经 ott_sdk `verify_manifest_signature` 核实均为 True），待环境恢复后可跑。
- 全量测试与 `hidden_files/fail_after.txt` 基线逐项比对（本轮，`full_run_adr442.txt`）：**6189 passed / 26 failed / 3 errors**（155.93s），与基线逐项比对，**新增失败 0**（见下“基线比对”）。
- 截图（`hidden_files/screenshots/adr442/`，after-only：第三遍不改文案，无删前删后对照；`capture_adr442.py`）：`repoconfig-pin-applying.png`（钉扎提交进行中：输入框 v1.2.4、「钉扎到该 tag」禁用灰显）、`repoconfig-focus-switch.png`（管理弹窗 Tab ×2 落到启用开关，焦点环可见）、`sourceinfo-refreshing.png` / `sourceinfo-focus-refresh.png`（刷新行被页脚遮住，见上“附带发现”；焦点环顶部一线可见，佐证 Tab 落到刷新按钮）。离屏对话框背景透明、与下层重叠是已知离屏渲染 artifact（见 MEMORY），不是产品 bug。
- 几何探针：`/tmp/probe_sourceinfo_geometry.py`（一次性的核查脚本，未入仓）实测数字见上“附带发现”。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr442.txt`）：**6189 passed / 26 failed / 3 errors**（155.93s）。基线 `fail_after.txt` 为 34 个失败/错误节点；逐项比对：
  - 失败数与基线持平（26 failed / 3 errors）；passed 6189 = ADR-441 轮 6176 + 本轮新增 13 则（`test_qml_no_labels_pass3_interaction_dialogs.py`，全部绿）。
  - 失败集 29 个节点全部在基线内：`test_builtin_default_source` 3 则、`test_container_adapters` 2 则、`test_ott_rule_interpreter` 2 则、`test_update_checker` 18 则（均为 httpx/网络相关既有环境性失败）、ui_probe `test_every_scenario_passes` 1 则 FAILED（16 个 app 场景装配失败，`InvalidURL: Invalid port: ':1]'`，与 ADR-437/438/439/440/441 轮同一环境根因）+ app_run/isolation 3 则 ERROR。
  - 基线中另 5 个 ui_probe 节点（`test_app_scenarios_are_sandboxed` / `test_scenario_subprocess_env_is_sandboxed` / `test_no_unexpected_warnings` / `test_scenario_engine_reports_failures_selfcheck` / `test_scenarios_are_free_of_qml_noise`）本轮通过，与 ADR-437/438/439/440/441 轮相同的 5 个，属环境抖动。
- **结论：新增失败 0，可提交。**

## 后续

- 组头刷新 / 详情按钮的键盘等价仍留待后续（ADR-439 遗留）。
- 源详情弹窗 460px 上限溢出：刷新行被页脚遮住（本轮附带发现，已几何核实）；修复属布局工作——放宽上限、加滚动容器或重排内容，与 ADR-441 遗留的“弹窗 540px 上限溢出”一并处理。
- app 场景 `app-open-library-dialogs-keyboard` 待环境恢复（`InvalidURL` 装配失败消除）后补跑，覆盖 J1/J2 的真实键盘走查与焦点回归。
