# ADR-426: HCI H2——信任确认引导（订阅成功后 pending 时 toast 带动作 + 「我的订阅」行内引导）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`AppNotification` / `AppNotificationManager` / `HubActivationHandler` / `TextLoadHubPage` / `HubAddRepoDialog` / `HubRepoDialogs` / `SubscriptionsDialog` / `RepoConfigDialog`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H2（S-02，修 H-02，P0）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现信任确认（TOFU pending）没有引导（H-02，P0）：订阅成功
只报 1.8 秒 toast「订阅添加成功」；待确认状态只藏在「我的订阅」状态行
（「待确认信任（脚本源暂不启用）」）和组头小徽章里；新用户不知道还要
去「我的订阅 → 管理 → 信任」走一步，L3 脚本源在确认前不启用且无任何
提示。H1 已把订阅成功反馈闭环做出来（ADR-425），本阶段在 H1 的成功
通知上分流：新订阅 pending 时改发一次带动作的信任引导。

另：ADR-425 留下的附录待核实项 1（Toast 是否支持动作按钮）至此有结论——
RinUI `Toast.qml` 无动作按钮 API，但应用自有的 `AppNotification`
（`InfoBar` 封装）可以扩展：动作按钮渲染进 `InfoBar` 的 custom 行，
本阶段即做这次扩展（H1 时评估为“后续阶段”，现由 S-02 驱动落地）。

## 决定

1. **通知动作按钮 API 扩展**（`AppNotification.qml` / `AppNotificationManager.qml` / `HubActivationHandler.qml`，纯加法）：
   - `AppNotification` 新增 `actions: [{id, label}]` 属性与 `actionTriggered(actionId)` 信号；`Repeater` 把动作按钮渲染进 `InfoBar` 的 custom 行（默认属性进 `customContent`）；点某动作发 `actionTriggered(id)` 并关闭本通知。无 `actions` 时不渲染按钮，复制按钮与自动关闭原样保留，行为与旧版一致。
   - `AppNotificationManager.show()` 的 `options` 新增 `actions` / `onAction`，透传给动态创建的通知项；管理器只按 id 转发回调，不解释动作语义，回调缺失时静默。
   - `HubActivationHandler.notifyWithActions(severity, message, duration, actions, onAction)`：在 `Window.window` 作用域内转发给管理器（遵守 AGENTS.md 陷阱：`Connections` 里不引用 `Window.window`，页面内收敛辅助函数）；severity / actions / onAction 一律由调用方传入，组件不解释动作语义、不碰 `appBridge`。
2. **订阅成功通知分流**（`HubActivationHandler.qml`，页面只做接线）：新增 `notifySubscriptionAdded(url, name, plainMessage, plainDuration)`，两条订阅路径（发现页 / 目录直加）共用。pending 判定读 `bridge.getRepos()` 摘要（页面绑定 `appBridge`；`reposChanged` 先于本信号到达——`RegistryAdapter.refreshRepos` 先写 `_repos_cache` 再发信号，见 ADR-425；查不到或非 pending 一律回落 H1 普通成功通知，不阻塞订阅成功反馈）。pending 时发 Warning 4 秒 toast「已订阅 X。脚本类文本源需你确认信任后才启用。」带两个动作：「去确认信任」→ 发 `confirmTrustRequested(repoId, url)` 信号，页面接线打开该订阅的 `RepoConfigDialog` 并定位到信任行；「稍后在「我的订阅」里确认」→ 发 `viewSubscriptionsRequested()` 信号，页面接线打开订阅列表。非 pending 时保持 H1 行为（发现页 4 秒成功 toast、目录直加 1.8 秒成功 toast）。**归属说明**：分流函数初版落在 `TextLoadHubPage` 根，被 Phase 4 页面瘦身门禁抓出（根级具名函数清零 `test_all_pages_and_main_have_no_root_named_functions` + 行数预算 650 `test_page_line_budgets`：页面一度 688 行），故按 Phase 4-part46 既定模式（薄弱字页 `reloadWeakChars` 迁入 `WeakCharsReloader` 的同类取舍）迁入本组件——通知辅助本就是本组件的职责（`notifySuccess` / `notifyWithActions` 已在此），页面只做实例化、输入供给（bridge）与信号接线；组件不直引对话框、不直引 `appBridge`，信任动作一律经信号回页面。
3. **成功信号带 (url, name)**（`HubAddRepoDialog.qml`）：`subscriptionAddedRequested` 由无参改为 `(string url, string name)`，供页面查新订阅 `trust_state`。目录直加行经 `_markDirSubscribed` 发 `(url, 目录 label)`（新增 `_dirRepoName(url)` 按 URL 在预览目录里找 label）；URL 输入路径经 `_awaitingUrl` 发 `(url, "")`，name 由页面以 `getRepos()` 摘要回退（`_notifySubscriptionAdded` 内 `pending.name || name || url`）。发现页信号 H1 已是 `(url, name)`，本阶段不动。
4. **订阅 Connections 的 target 直接走 `appBridge`**（`HubAddRepoDialog.qml`，H2 实测驱动的修正）：原 `target: root.bridge`（bridge 是页面供给的 var 属性）时，离屏真机验证表明预览结果、`reposLoadFailed`、`reposChanged` 均不到达对话框；改为 `target: appBridge`（与 `RepoConfigDialog` / `SubscriptionsDialog` 的惯例一致）后同款 Connections 正常触发。bridge 属性只留给对话框自身的 `addRepo` / `previewRepoManifest` 调用。另给「预览」按钮加 `objectName: "previewRepoButton"`（离屏真机按文本点会误中主窗口同名「预览」节点）。
5. **「我的订阅」行内引导**（`SubscriptionsDialog.qml`）：
   - pending 状态文案改大白话（S-02 文案拆开讲，H8 全仓文案 sweep 前先行一步）：「待确认信任（脚本源暂不启用）」→「还没确认信任：这个订阅里的脚本类文本暂时打不开，确认后就能用」。
   - pending 行在状态行下方加引导小字「脚本源暂不启用，点「管理」→「信任」后启用」（Caption，警示色）。
   - 「管理」旁加「去确认」快捷按钮，与「管理」走同一信号 `manageRequested(repoId, url, focusTrust)`，前者带 `focusTrust=true` 直达信任行，后者带 `false`。
   - pending 行高 56 → 96 px（状态长句可换两行 + 引导小字可换两行；最窄 300 px 时也需 96 px 才不裁切）；非 pending 行保持 56 px。
6. **配置弹窗信任行定位**（`RepoConfigDialog.qml` / `HubRepoDialogs.qml`）：`openRepoConfig(repoId, url, focusTrust)`，`focusTrust` 缺省为假。`RepoConfigDialog` 新增 `focusTrust` 属性：为真且摘要 pending 时信任行亮起警示边框 + 底色（`systemCautionColor` 12% 透明度，高亮只改边框与底色，不改布局尺寸）；摘要到达（`onReposChanged`）且 pending 时键盘焦点送到「信任」按钮（`trustConfirmButton.forceActiveFocus()`）；关窗即清 `focusTrust`，下次普通打开不残留。源详情「管理」入口不带引导标志（缺省）。

## 不做的事

- 不改信任判定、不改许可白名单、不改 TOFU 状态机；pending 时脚本源不启用（安全口径）不动；不自动替用户确认信任。
- 不做 H8 的全仓文案 sweep（本阶段只改 pending 这一处状态文案；术语对照表全仓统一替换是 H8 的事）。
- 不改订阅协议与后端数据口径（本阶段无后端改动；`getRepos()` / `refreshRepos()` 均为既有接口）。

## 未决 / 已知缺口

- **目录预览在真机上不渲染（既有缺陷，独立于 H2，另起里程碑修）**：`RegistryAdapter.repoManifestPreviewed = Signal(object)` 发出的 dict，QML 侧读不到任何键（离屏真机实测：`_preview.type` / `.repositories` 均为 undefined，`Object.keys(_preview)` 为空，`_directoryRepos` 恒为 `[]`，目录行永不渲染）；同机制影响 `registryIndexLoaded`（发现页，`Signal(object)`）。根治：信号改 `Signal(dict)`（与 `reposChanged = Signal(list)` 的可读口径一致）。H1 的目录直加闭环只经 mock bridge 场景验证，未覆盖真机信号口径，此为 H1 验收缺口。H2 截图的 toast 路改走 URL 输入重订（见验证），目录路径留待信号修复后补验。证据与复现探针：`~/workspace/goals/typetype-ott/hidden_files/screenshots/h2/capture_h2.py`（头注释“已知缺陷”节）与调试脚本 `/tmp/dbg_h2.py`（已删，结论见本 ADR）。
- **离屏截图的对话框亚克力背景缺失（截图环境限制，非产品缺陷）**：离屏启动日志 `Backdrop Effect: none`，RinUI Dialog 的半透明亚克力背景在离屏下无 backdrop 可模糊，主窗口内容会透过对话框头部与边缘；真实桌面（有合成器 + backdrop）下对话框背景实色。截图仍可辨认 H2 改动（见验证），以静态契约测试 + component 场景的精确断言为准。

## 验证

- 静态契约测试（新增 3 文件 15 则 + 既有 4 文件新增/更新 6 则；7 个 H2 相关文件目标测试 45 passed）：通知动作按钮接口（actions 声明 / custom 行渲染 / 点动作发 id 并关闭 / 管理器透传 / showCopy 与队列不变）；订阅引导（大白话文案、引导小字与行高、去确认快捷按钮、信号带 focusTrust、对话框 root objectName）；信任行定位（focusTrust 声明 / 高亮条件 / pending 摘要到达才聚焦 / 关窗清标志 / 信任写操作不变）；激活处理器 `notifyWithActions` 转发；成功信号带 (url, name)（目录 label / URL 路径 `_awaitingUrl`）；分流本体在 `HubActivationHandler`（bridge 供给 / 两信任动作信号 / pending 查表 / 回落普通通知）与页面接线（bridge 绑定 / 两信号接线 / 两路径各调一次分流函数 / 页面无根级分流函数）。另：分流函数初版落在页面根，被 `test_all_pages_and_main_have_no_root_named_functions`（根级具名函数清零）与 `test_page_line_budgets`（页面 688 行 > 预算 650）抓出后迁入组件，页面回落至 649 行；两项门禁与目标测试同批跑，54 passed。
- ui-probe 场景（新增 2 个，component 模式，mock bridge）：`component-notification-actions` 5/5 步（两个动作按钮渲染、文案、零 QML 噪声）；`component-subscriptions-trust-guide` 7/7 步（pending 行 96 px + 大白话文案 + 引导小字 + 「去确认」按钮、已验证行保持 56 px、零 QML 噪声）。错误 0、警告 0、绑定环 0。
- `ruff check` / `ruff format --check`：7 个改动 Python 文件全过。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，含 H2 目标测试与分流函数迁入组件后）：6080 passed / 26 failed / 3 errors；基线 34 节点逐项比对新增失败 0（26 failed 节点全部为基线既有项；8 个基线节点本轮未复现——`test_app_run.py` / `test_isolation.py` / `test_qml_smoke.py` / `test_scenario.py` 的环境项，属既有环境性波动，H1 轮次同款现象）。26 failed 全部为基线既有项（`test_update_checker.py` httpx 沙箱代理、`test_builtin_default_source.py`、`test_container_adapters.py`、`test_ott_rule_interpreter.py` 深度守卫、`ui_probe` 场景/真机环境项）。分流函数初版（页面根）曾被全量比对抓出 2 个新增失败（页面瘦身门禁两项），迁入组件后归零，见决定 2。
- 真机截图（`hidden_files/screenshots/h2/`，离屏，file:// 签名演示仓库，零网络）：三张——`h2-subscriptions-pending.png`（「我的订阅」pending 行：大白话状态文案 + 引导小字 + 「去确认」按钮）；`h2-trust-toast.png`（信任引导 toast：Warning 4 秒，「已订阅待确认演示 Hub 2。脚本类文本源需你确认信任后才启用。」+ 「去确认信任」/「稍后在「我的订阅」里确认」两个动作）；`h2-trust-row.png`（点「去确认信任」后配置弹窗：信任行警示边框高亮）。toast 由 URL 输入重订已订阅 pending 源触发（目录路径因上述信号缺陷暂不可用）。分流函数迁入组件后截图流程重跑一次，三张均重新捕获、流程全通。QML 消息仅基线既有「Parameter not declared」警告 10 条，无新增。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，既有）/ 0 错误，与 H1 持平。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H1 句后追加 H2 一句（信任确认引导已落地）。
- `CHANGELOG.md`：[Unreleased] Added 补 H2 条目。
- HCI 阶段 H2 已完成；下一阶段 H3（添加订阅输入校验，ADR-427）。
- 附录待核实项 1（Toast 动作按钮）已闭环：RinUI `Toast` 本身不支持，本阶段以 `AppNotification` 扩展实现，S-02 不再待核实。
