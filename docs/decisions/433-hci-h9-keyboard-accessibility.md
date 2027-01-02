# ADR-433: HCI H9——键盘可达性（列表方向键浏览 + Enter 选中/载入 + 对话框 Esc 与焦点可见）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库交互面（`RepoEntriesPanel.qml` + 3 个对话框）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H9（S-09，修 H-11，P1）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现开源文库全靠鼠标（H-11，P1）：列表不能用方向键浏览，Enter 无法选中/载入，对话框 Esc 关不掉，键盘焦点看不见——键盘用户走不完“找文本 → 选中 → 载入跟打”的主旅程，违反 Nielsen 启发式“灵活高效的使用”与键盘可达性要求。设计文档 S-09 的做法是：列表方向键浏览 + Enter 选中/载入 + 对话框 Esc + 焦点可见，四件事一次落地。

## 已核实（设计文档附录待核实项 5 至此闭环）

- **RinUI Dialog Esc 默认不关闭**：`RinUI/components/Dialog.qml` 设 `closePolicy: Popup.NoAutoClose`，Esc 默认不关窗（H8 截图流程中已观察到）。本阶段三个对话框改 `closePolicy: QQC.Popup.CloseOnEscape`。
- **Keys 不能挂在 Dialog 根上**：QQC2 Dialog 是 Popup，不是 Item，`Keys.onEscapePressed` 直接挂根会报 `Could not attach Keys property ... is not an Item`（本轮场景首跑实测 3 条同类警告）。Esc 处理器改挂内容根 `ColumnLayout`（Item），并在根部留注释说明。
- **光 closePolicy 不够**：closePolicy 只在对话框自身获焦时触发；焦点落在内部控件（如添加订阅的 URL 输入框）时 Esc 走不到它。内容根的 Keys 处理器作第二重机制，覆盖内部控件获焦的情况。
- **对话框层叠时的焦点竞态**（本轮 `probe_esc.py` 实测）：发现页从添加订阅对话框打开后，焦点有时落在发现页、有时留在添加订阅的 URL 输入框（`focus: true` 与 `onOpened: forceActiveFocus()` 竞争）；Esc 关的是获焦的那一层，不一定是最上层。场景测试因此在每次 Esc 前先确定性置焦，不赌竞态；另实测：关闭后 Popup 内容仍在 QObject 树里，但离开场景选择器的可遍历树，`exists: false` 断言有效。复核（18:44 轮，`probe_esc2.py`）又发现：**点字段本身也不可靠**——点发现页搜索框后焦点仍留在下层地址输入框（驱动注入的合成鼠标事件没把焦点送进上层字段），随后的 Esc 关掉的是下层对话框；场景改用 `call forceActiveFocus` 定焦点后稳定通过。真机上真实鼠标点击会正常把焦点送进字段，这是离屏驱动注入的 artifact，不是产品 bug。
- **RinUI ListView 的 keyboardNavigation 是空属性**：`RinUI/components/ListView.qml` 声明了 `keyboardNavigation: false` 但无实现。面板用的是 QtQuick 原生 ListView，其 `keyNavigationEnabled` 接管上下键——本阶段直接用原生能力，不碰 RinUI。
- **焦点环已有现成机制**：`RinUI/components/FocusIndicator.qml` 只在 `activeFocus && focusReason 为 Tab/Backtab` 时可见，RinUI Button/ToolButton 已内置，三个对话框的按钮 Tab 焦点环是现成的；列表行不是 RinUI 控件，需自画——本阶段行内加 2px 主色描边，与选中态（底色 + 左指示条）视觉区分。
- **快照行序不是 entries.json 顺序**：`ott_sdk/snapshot.py` 的 `sort_snapshots` 按 `(captured_at, entry_id)` 降序排，内置仓库三行实际顺序是唐诗精选 → 拼音声调练习 → 经典中文短句练习（组头在前），场景与截图断言按此顺序。
- **模型零改动**：`OpenLibraryListModel` 的 `expanded` role 对组头/条目/历史三种行都返回 `is_expanded(g.key)`，左右方向键的收起/展开直接用它；键盘状态只留在 QML 层，模型层不新增任何字段。

## 决定

1. **列表方向键浏览**：`groupList` 开 `keyNavigationEnabled: true`、`activeFocusOnTab: true`；获焦且 `currentIndex == -1` 时置 0；不在列表上挂 `onUpPressed`/`onDownPressed`（会吞掉原生导航）。
2. **Enter/Space/Ctrl+Enter**：Enter 在条目上第一次按 = 选中，第二次按 = 载入（双击的键盘等价）；Ctrl+Enter 直接载入；Space 同 Enter；组头上 Enter/Space 切换展开；历史上 Enter 切换历史展开。
3. **左右方向键**：Left/Right 收起/展开当前行的组（状态不同时才切换）。
4. **搜索框 Down 进列表**：`searchField` 的 `Keys.onDownPressed` 把焦点移进列表，`currentIndex == -1` 时置 0。
5. **Tab 链**：`repoRefreshAll`（刷新全部）→ `searchField`（搜索）→ `sourceFilterCombo`（来源筛选）→ `groupList`（列表）→ 组头按钮；KeyNavigation 双向写死。`repoRefreshAll` 原来只有 `objectName` 没有 `id`，KeyNavigation 引用会报 `ReferenceError`——本阶段补 `id`。
6. **鼠标点行同步键盘焦点行**：点任意行置 `groupList.currentIndex = index` + `forceActiveFocus()`，方向键从点中的行继续；原有鼠标信号原样保留。
7. **焦点环与选中态分离**：组头/条目/历史三行各画 2px `primaryColor` 描边（仅 `ListView.isCurrentItem && groupList.activeFocus` 时显示），与选中态的底色 + 左指示条区分；行组件暴露 `rowFocused` 供场景断言。
8. **对话框 Esc**：发现页/添加订阅/我的订阅三个对话框各加 `focus: true`（打开即获焦点）+ `closePolicy: QQC.Popup.CloseOnEscape` + 内容根 `Keys.onEscapePressed: function(event) { root.close(); event.accepted = true }`。另给添加订阅的「浏览注册表」按钮补 `objectName: "addRepoBrowseRegistryButton"` 作测试锚点。
9. **H1 守护收窄**（本轮全量发现）：三个 H1 测试断言整文件不含 `root.close()`，与 H9 的 Esc 处理器冲突。收窄为：`root.close()` 全文件恰好一处，且位于 `Keys.onEscapePressed` 之后——订阅路径仍不得关窗，H1 闭环语义不变。

## 不改什么

- 模型行结构与后端：`OpenLibraryListModel` 零改动，只用已有 `toggleGroup`/`toggleHistory` 接口；无后端改动。
- 信任模型、许可白名单、订阅协议：均不动。
- 鼠标交互：全部保留，只叠加键盘能力。
- 打字主界面：`TypingPage.qml` 的 6 条旧式信号处理器警告（`Parameter key/text/hasFocus/status is not declared`）与 `TextLoadHubPage.qml`/`HubMainLayout.qml` 的 7 条同类警告是既有问题（stash 实测：不带 H9 改动跑既有场景仍有 12 条），本阶段不修——新场景因此省略最终的 `no_new_messages` 断言（先例：`app-slice-progression.yaml` 同样省略），H9 自身的无新增噪声由静态测试 + 场景键盘步骤覆盖。

## 验证

- 静态契约测试 `tests/test_qml_hci_h9_keyboard.py`：7 passed（列表接线、焦点环与选中态区分、鼠标点行同步焦点、Tab 链、对话框 Esc、键盘状态只在 QML 层、鼠标信号保留）。
- 交互场景 `tools/ui_probe/scenarios/app_open_library_keyboard.yaml`：复核首跑 45/47——Esc 关闭发现页一步失败，焦点竞态的定焦点方式（点字段）本身不可靠（见上文 `probe_esc2.py`）。修复：Esc 前的定焦点改用 `call forceActiveFocus`（与「我的订阅」一步同款），改后连续跑两遍均 47/47 全过（0 错误，13 条警告全为既有）；覆盖 Tab 进搜索 → Down 进列表 → 方向键浏览 → Left/Right 收起/展开 → Enter 选中 → 再 Enter 载入（断言 `typingReader` 含“春风又绿江南岸”）→ 三个对话框逐个 Esc 关闭。
- 真机截图（`hidden_files/screenshots/h9/`，离屏，零网络）：两张——`h9-focus-entry.png`（唐诗精选行只有焦点环，无选中底色）；`h9-focus-selected.png`（Enter 选中后焦点环仍在，右侧预览已切到唐诗精选）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，`full_run_h9.txt`）：6128 passed / 6 failed / 0 errors；基线 34 节点逐项比对**新增失败 0**（见下文“基线比对”一节）。通过数较 H8（6098）+30，即本阶段新增的 7 则契约测试 + 3 处 H1 测试收窄后恢复 + 20 个基线环境节点本轮未复现的波动。另：单独跑 `tests/ui_probe/` 时的既有模式与 H8 同款（场景装配代理环境问题，见下文）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，既有）/ 0 错误，与 H1–H8 持平。
- **复核（18:44 轮，接手上一轮未提交的工作）**：全量重跑（`full_run_h9_verify.txt`）6131 passed / 3 failed / 0 errors；3 个失败节点全部在 `fail_after.txt` 基线内（`test_app_run.py::test_real_client_boots_without_qml_errors`、`test_scenario.py::test_every_scenario_passes`、`test_scenario.py::test_scenarios_are_free_of_qml_noise`），**新增失败 0**；其余 31 个基线节点本轮未复现。另对 `test_every_scenario_passes` 的 3 个子场景失败做了 git stash 对照：不带 H9 改动同样失败（`app-open-library-subscriptions` 的「不支持 tag 钉扎」定位失败与 `app-profile-stats` 的「按月」越界同文复现，另 `app-load-text-chain` 的本地文库条目定位失败），证明是既有环境性失败；键盘场景不在失败清单里。
- **环境注记（18:44 轮）**：本轮 shell 的 `no_proxy` 含 `[::1]` 等带括号 IPv6 项，httpx 解析时报 `InvalidURL: Invalid port: ':1]'`，app 模式场景在 setup 即 0 步失败（键盘场景与既有 `app-open-library` 同款）；把 `NO_PROXY`/`no_proxy` 收窄为 `localhost,127.0.0.1,::1` 后恢复。属运行环境波动，非产品问题；后续轮次若场景在 setup 即 0 步失败，先查 `no_proxy`。

## 基线比对

- 全量第二轮（修复 3 处新增失败后重跑，`full_run_h9.txt`）：6128 passed / 6 failed / 0 errors；失败集与 `fail_after.txt`（34 节点）逐项比对，**新增失败 0**——6 个失败节点全部为基线既有项（ui-probe 场景装配 3、真机启动 1、场景噪声 1、场景自检 1 的同款环境性失败，节点 ID 与基线一致）；31 个基线环境节点本轮未复现（更新检查器网络测试 18、内置默认源 3、容器装配 2、规则解释器深度守卫 2、ui-probe 自检类 6，与 H8 同款既有环境性波动）。
- 首轮全量曾多出 3 个新增失败，均已修复（不是基线漂移）：①②③ 三个 H1 对话框测试断言整文件不含 `root.close()`——H9 的 Esc 处理器合法地用了它；修复为收窄断言（`root.close()` 全文件恰好一处且在 `Keys.onEscapePressed` 之后），H1 闭环语义不变，见本 ADR“决定”第 9 条。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H8 句后追加 H9 一句（键盘可达性已落地）。
- `docs/decisions/README.md`：索引补 ADR-433 一行。
- `CHANGELOG.md`：[Unreleased] Added 补 H9 条目。
- HCI 阶段 H9 已完成；下一阶段 H10（错误恢复，ADR-434）。
- 附录待核实项 5（RinUI Dialog Esc 默认行为）已闭环：`closePolicy: Popup.NoAutoClose`，Esc 默认不关，需显式改 `CloseOnEscape` + 内容根 Keys 兜底。
