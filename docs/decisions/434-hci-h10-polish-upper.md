# ADR-434: HCI H10——P2 polish 上（搜索清除、双击提示、订阅行可点、拒绝说明、刷新改名）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库交互面（`RepoEntriesPanel.qml` + `HubActionBar.qml` + `SubscriptionsDialog.qml` + `RepoConfigDialog.qml` + `SourceInfoDialog.qml` + `HubRepoDialogs.qml`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H10（S-10 一半，修 H-12、H-15、H-18、H-19、H-22，P2）；用户 2026-11-16 确认按 H1–H11 顺序推进。
> 纠正：ADR-433 末尾写“下一阶段 H10（错误恢复，ADR-434）”是模板笔误，H10 实际是 P2 polish 上（以设计文档 §5 的分阶段表为准），本 ADR 予以纠正；错误恢复（H-13）已由 H3/H8 覆盖，不另立阶段。

## 背景

P0/P1 修完后剩下的都是小摩擦，但每处都让用户多想一步：搜索框没有一键清除（搜完要手动全选删除）、双击载入是隐藏手势（界面只字不提）、订阅行只有开关和「管理」按钮能点（点行空白没反应）、点了「拒绝」不知道后果和回头路、三处「刷新」全靠悬停才分得清。设计文档 S-10 把这批 polish 分两批做，H10 做上半（H-12、H-15、H-18、H-19、H-22），H11 做下半（H-16、H-20、H-21、H-23）。

## 已核实（设计文档附录待核实项 6、7 至此闭环）

- **下架原因取不到（附录项 6）**：manifest 源级 `rights` 只含 `license` / `provenance` / `status` 三个字段（`ott_sdk.manifest._normalize_source_rights`），没有原因字段；`federation.taken_down_sources()` 每项只返回 `{label, authority}`。故「已下架的源」清单只列源名 + 「已下架」状态，不编造原因；静态测试锁死清单区不含“原因”二字。
- **RinUI TextField 自带清除按钮，但只在获焦时显示（附录项 7）**：`RinUI/components/Text/TextField.qml` 的 `clearBtn`（✕，`onClicked: parent.text = ""`）的 `visible` 绑定含 `root.activeFocus`——输完词点进列表后 ✕ 就消失，用户想清空得先点回输入框，审计 H-18 的“无清除按钮”就这么来的。现成能力有，但焦点门控不符合设计“有词才显示”。故本阶段关掉内置（`clearEnabled: false`，否则两个 ✕ 叠在一起），改用行内覆盖的 ✕ 按钮（`repoSearchClearButton`，有词就显示，`focusPolicy: Qt.NoFocus` 不进 H9 的 Tab 链，右内边距留 30 px 免得文字跑到按钮底下）；点后清空文本，去抖随后恢复全表（复用已有 200 ms 去抖机制）。
- **ToolTip 挂在 MouseArea 下面会吞掉点击（本轮实测，QML 陷阱）**：双击提示最初把 `ToolTip` 挂在条目行 `rowMouse` 下面、`visible` 绑 `rowMouse.containsMouse`，结果条目点不中——既有 `app-open-library` 场景「该行高亮」失败；探针确认点后 `currentIndex` 停在 0（只是 `Driver.click` 的 `forceActiveFocus()` 的副作用）、`selectedEntry` 为空；去掉 ToolTip 即恢复。机理：MouseArea 的 `containsMouse` 在按下时也会置真，提示弹窗在按下与松开之间弹出来吞掉松开事件，`onClicked` 拿不到松开。修复：提示改挂行根 Rectangle，可见条件改走 `HoverHandler`（`rowHover`，只跟鼠标移动，合成点击不触发它；标题提示同款做法）。静态测试锁死两点：`ToolTip {` 不在 `rowMouse` 块内，可见条件含 `rowHover.hovered`。
- **file:// 订阅不跑网络验签（截图流程中核实）**：`RepoManifestCache.load_local_manifest`（`_manifest_for` 对 `file://` 的分支）只校验不验签，故 file:// 订阅的 `trust_state` 永为配置默认值 `unverified`，pending 只可能来自远程 manifest 的首次有效签名（且首签 manifest 会被 `_accept_manifest` 拒绝入缓存、只留旧缓存——TOFU 未确认内容不服务，见 `ott_repo_manifest.py:180`）。截图用的临时 file:// 仓因此无法自然进入 pending：pending 靠种子配置直写 `trust_state` + `pinned_pubkey`（与 TOFU 落盘字段一致），不造签名。这是信任模型对本地订阅的既有语义（本地文件即用户已持有），本阶段不改，只记在这里。
- **组件模式下 `visible` 断言恒假（场景写作教训）**：`QQuickItem` 的 `visible` 属性读的是有效可见性，Dialog 未打开时整树恒假。组件场景因此不断言 `visible`，改断言数据属性（`_trustRejected` 标志、`takenDownCount` 锚点、文案本身）；小字的可见绑定由静态契约测试锁死。`takenDownSection` 为此补了一个 `takenDownCount` 只读锚点（与 `SubscriptionsDialog` 行的同名锚点同款）。

## 决定

1. **刷新改名（H-22）**：三处刷新统一措辞——列表头 tooltip「刷新全部」→「刷新全部源」、组头「刷新该源」→「只刷新这个源」、详情「立即刷新该源」→「立即刷新这个源」。ott-instance 组头 tooltip 保留行为说明，改成「只刷新这个源（内容未变不刷新时间）」——作用域名不变， nuance 不丢。45 秒超时报错里指的组头按钮同步改名（「你可以点组头「只刷新这个源」再试」），否则指着一个不存在的按钮名；两处注释同步。右栏「刷新」按钮在 repos 时继续隐藏（已有约定，不动）；发现页注册表的刷新不在三处之列，不动。
2. **搜索清除（H-18）**：搜索框右侧加 ✕ 清除按钮（见上“已核实”）；无匹配态从单个 `Text` 改成 `ColumnLayout`，文案下加「清除搜索」按钮（只在搜索框有词时出现；源筛选导致的无匹配与此无关）。
3. **双击提示（H-12）**：条目行悬停提示「双击直接载入跟打」，标题与新鲜度徽章各有自己的悬停说明，悬停在它们上面时不抢（`!entryTitleHover.hovered && !freshHover.hovered`）；选中后右栏状态文案区下方补一句「双击条目可直接载入」（`actionBarDoubleClickHint`，只在 `readyForLoad && currentSource === "repos"` 时出现，其余来源不占这行）。双击手势本身与 H9 的 Enter 二次载入（键盘等价）都不动。
4. **订阅行可点（H-15）**：`SubscriptionsDialog` 的行加底层 `MouseArea`（垫在 `RowLayout` 下面，开关与按钮在上层优先响应），点行空白处与点「管理」同一入口；悬停时行底色微变，提示“这行能点”。已下架徽章本身可点，点开直达管理弹窗的「已下架的源」清单：信号 `manageRequested` 加第四参 `focusTakenDown`（旧的三参调用仍合法），经 `HubRepoDialogs.openRepoConfig` 一路透传到 `RepoConfigDialog.focusTakenDown`，打开时本节亮起临界色边框（与 H2 的信任引导同款，关窗即清）。
5. **已下架清单（H-15）**：`RepoConfigDialog` 在信任行与启用行之间加「已下架的源（N）」一节：`Repeater` 列出 `taken_down_sources` 的源名 + 「已下架」状态，下附一句「这些源已被下架，不再提供新内容；订阅本身保留，其余源不受影响。」。下架原因取不到（见上），不编造。
6. **拒绝说明（H-19）**：信任行改 `ColumnLayout`——拒绝小字挂在按钮行下方，与信任行同框；点「拒绝」后（本次打开内、状态仍是 `unverified` 时）出现一行小字，文案按设计文档 S-10 原文：「已拒绝信任：脚本类文本不会启用，想改主意可随时点「信任」」。`unverified` 同时也是无签名订阅的常态（与“刚拒绝”无法从摘要区分），故显示条件不用状态本身判断，改用会话内标志 `_trustRejected`（点「拒绝」时先立标志再调后端，不依赖回包时序；关窗或状态回到非 `unverified` 即清）。回头路是真实存在的：拒绝只清固定公钥，下次刷新重新评估又回到待确认，到时再点「信任」即可（见 `ott_sdk.trust`：拒绝仅对 pending 生效）。
7. **按钮后果说明（H-19 的另一半）**：信任/拒绝按钮各加悬停提示——信任：「确认后，这个订阅里的脚本类文本就能启用」；拒绝：「拒绝后，脚本类文本保持不启用；下次刷新时会重新问你」。拒绝按钮补 `objectName: "trustRejectButton"` 作测试锚点。
8. **超时文案与注释同步**：见决定 1。`TextLoadHubPage.qml` 的超时报错与两处旧名注释随改名同步；三处既有测试（H8 文案测试、load-dispatcher 测试、订阅信任引导测试）断言了旧名/旧信号签名，随之更新（信号测试改断言四参，另两处改断言新名）。

## 不改什么

- 信任模型、许可白名单、订阅协议：均不动；本阶段不新增任何后端 Slot（`RepoConfigDialog` 调的后端入口仍是原有七个，静态测试用正则抽取调用名集合锁死）。
- `OpenLibraryListModel` 行结构与后端：零改动；搜索去抖（200 ms）与恢复全表的机制不变；H9 的 Tab 链与键盘操作不变。
- 鼠标交互：全部保留，只叠加提示与行点击；组头/列表头的 28 px 目标尺寸是 H11（H-16）的事，本阶段不改。

## 验证

- 静态契约测试 `tests/test_qml_hci_h10_polish.py`：9 passed（刷新改名、搜索清除、双击提示、右栏提示、订阅行可点、徽章直达、已下架清单、拒绝小字与按钮提示、信任模型不动；含 ToolTip 吞点击的回归锁）。
- 交互场景 `tools/ui_probe/scenarios/component_repo_config_h10.yaml`：14/14 全过（0 错误，0 警告，0 绑定环）——注入 pending + 已下架源 → 清单计数 1 → 点「拒绝」立标志 → 摘要回 unverified 后小字文案按原文 → 状态回 pending 后标志清除。
- 交互场景 `tools/ui_probe/scenarios/app_open_library_h10_polish.yaml`：18/18 全过（0 错误，11 警告全为既有，0 绑定环）——搜索「唐诗」剩 1 条、✕ 出现、点 ✕ 恢复 3 条、无匹配态「清除搜索」恢复 3 条、选中后右栏双击提示出现。本场景省略最终的 `no_new_messages` 断言（见下文）。
- 真机截图（`hidden_files/screenshots/h10/`，离屏，零网络）：五张——`h10-search-clear.png`（搜「唐诗」剩 1 条，搜索框右侧 ✕ 可见）、`h10-no-match.png`（「无匹配条目」+「清除搜索」按钮）、`h10-double-click-hint.png`（选中后右栏「双击条目可直接载入」）、`h10-taken-down.png`（管理弹窗「已下架的源（1）」+「旧诗集 / 已下架」+ 高亮边框）、`h10-rejected-note.png`（信任行下方拒绝小字 + 已下架清单同在）。对话框两张走真机流程：临时 file:// 仓（内置源 + 一个已下架源）+ 种子配置直写 pending（见上“已核实”），脚本见 `capture_h10_dialogs.py`；面板三张见 `capture_h10.py`。
- `app-open-library` 既有场景复核：22/23，唯一失败是最后的 `no_new_messages`（5 条新消息）；git stash 对照：不带 H10 改动跑同样失败（6 条同类消息），证明是既有环境性失败——app 模式下 `TextLoadHubPage` / `HubMainLayout` / `TypingPage` 的旧式信号处理器有 12 条既有「Parameter ... is not declared」警告，H9 的 ADR-433 已记（键盘场景同款省略 `no_new_messages`）。H10 自身的无新增噪声由组件场景（0 警告）覆盖。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，`full_run_h10b.txt`）：6114 passed / 26 failed / 3 errors，失败集 29 项**全部在基线内**（新增失败 0）；基线 34 项里另有 5 项本轮通过（ui_probe 的隔离/噪声类测试，环境波动所致）。中间一轮曾报 3 项新增失败（`test_qml_hub_repo_dialogs` 两项、`test_qml_repo_config_trust_focus` 一项），均为 H10 改动后静态断言未同步：`openRepoConfig` / `manageRequested` 改四参、`trustRow` 改 `trustColumn`；已把三处测试断言更新到新形状后重跑，全量回归为 0 新增失败。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（均为旧文档缺状态标记，与 H10 无关）/ 0 错误，验证通过。

## 基线比对

- 本轮全量（`hidden_files/full_run_h10b.txt`）：6114 passed / 26 failed / 3 errors；失败集 29 项逐项核对，**全部在 `fail_after.txt` 基线（34 项）之内，新增失败 0**。
- 基线内本轮通过的 5 项：`tests/ui_probe/test_isolation.py::test_app_scenarios_are_sandboxed`、`test_scenario_subprocess_env_is_sandboxed`、`tests/ui_probe/test_qml_smoke.py::test_no_unexpected_warnings`、`tests/ui_probe/test_scenario.py::test_scenario_engine_reports_failures_selfcheck`、`test_scenarios_are_free_of_qml_noise`——均为 ui_probe 隔离/噪声类环境波动项，上一轮（`full_run_h10.txt`）仍在失败集中；不改基线文件（基线是“至多这些失败”的允许集，通过项变多不构成回归）。
- 中间轮 `full_run_h10.txt` 的 3 项新增失败已修（见“验证”），非环境问题，不记入基线。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H9 句后追加 H10 一句（P2 polish 上已落地）。
- `docs/decisions/README.md`：索引补 ADR-434 一行。
- `CHANGELOG.md`：[Unreleased] Added 补 H10 条目。
- HCI 阶段 H10 已完成；下一阶段 H11（P2 polish 下：目标放大到 32 px、加载骨架、状态展开、Toast 加去向，ADR-435）。
- 附录待核实项 6（下架原因）、项 7（TextField 清除能力）已闭环；剩余待核实项见设计文档附录（RinUI `InfoBar` 的 `showCopy` 能力等，H11 用）。
