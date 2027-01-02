# ADR-430: HCI H6——首屏与入口（首次打开展开第一组 + 空态加「浏览注册表」直达）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`OpenLibraryListModel`、`RepoEntriesPanel`、`HubSourceStack`、`HubMainLayout`、`TextLoadHubPage`、`HubAddRepoDialog`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H6（S-06，修 H-07、H-08，P1）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现新用户进开源文库的第一眼与第一步都是断的（H-07、H-08，均为 P1）：

- 多源默认全部收起：没切换过的组走“只有一个源时展开、多个源时收起”，新用户订了 2 个 hub 后打开开源文库，首屏只见组头、一条文本都看不到，容易误以为“没有内容”。
- 发现入口埋了两层：唯一入口是「添加订阅」对话框里的「浏览注册表」按钮；开源文库空态只有「添加订阅」「我的订阅」两个按钮，没有「浏览注册表」直达；不会粘贴 URL 的新用户到不了发现页。

## 已核实

- **默认展开是模型层的一处判定，不是 QML 状态**：`OpenLibraryListModel.default_expanded()` 是无参布尔（`len(self._groups) == 1`），`is_expanded(key)` 对所有组取同一值；改成按组判定只需给它传 key，第一组 = `_groups` 顺序首位（条目首次出现顺序），不改 `_rebuild` 的分组顺序、不改持久化口径（`_explicit` 仍优先于默认，搜索态仍走 `_search_collapsed`）。
- **信号链有现成四跳、只缺一环**：`RepoEntriesPanel` 已有 `addRepoRequested` / `subscriptionsRequested` 信号，`HubSourceStack` 与 `HubMainLayout` 各有一一对应的 `repos*` 转发信号，`TextLoadHubPage` 在 `HubMainLayout` 实例块里接线（`onReposAddRepoRequested: addRepoDialog.open()`）；页面实例化的 `HubRegistryDiscoveryDialog` 已有 `open()` 入口（H1/H5 在用）。H6 只需在三层各加一根同名转发线，不新增对话框、不改页面结构。实核时发现 `HubMainLayout` 这一跳容易漏（页面接线在 `HubMainLayout` 实例块里，不在 `HubSourceStack` 上），已补上。
- **「浏览注册表」主按钮样式有现成用法**：RinUI `Button` 的 `highlighted: true` 已在 `AiSourcePanel.qml:42`、`RepoConfigDialog.qml:261` 等处使用；`HubAddRepoDialog` 里的该按钮原先是 `flat: true`，改成 `highlighted: true` 即是主按钮样式，文案与 `discoveryRequested` 接线不变。
- **真机开箱有两个订阅**：全新配置启动时 `_ensure_builtin_default_repo()` 会补内置 `file://` 仓库 + 默认 hub URL；空态截图须预置干净 v2 配置（`source_repos` 在场、`repos` 为空，加载时不补默认订阅，见 `runtime_config.load_from_file`），否则空态拍不到。截图流程已按此预置并验证。
- **离屏对话框截图透明重叠已确诊是截图伪影，不是产品 bug（2026-11-16 用户指出，见 `hidden_files/dialog-shadow-fix.md`）**：RinUI `Dialog` 的 background 本身是不透明的 `backgroundAcrylicColor`（light `#F9F9F9` / dark `#2c2c2c`），但该矩形挂了 `layer.enabled: true` + `layer.effect: DropShadow`（Qt5Compat.GraphicalEffects）；offscreen 渲染画不出这一层，背景矩形整体消失，下层内容透出。`h6-discovery-opened.png` 与 `h6-add-repo-highlighted.png` 内容可辨（发现页搜索/筛选/排序/错误行、添加订阅输入框与两按钮均可见），但不适合直接当“最终效果图”发给用户看。本轮新增的两张页面级截图（空态、首组展开）渲染干净，无此问题。根治（阴影改成背景矩形后的独立兄弟项，RinUI 是 vendored 库，改动记 `LOCAL_MODIFICATIONS.md`）按 fix 文档留给下一轮，不在本阶段顺手改全部 Dialog。
- **行数预算**：`TextLoadHubPage.qml` 原预算 650 行，H1–H4 的接线已占满余量，H6 的一行接线（`onReposDiscoveryRequested`）使其到 651 行，`test_page_line_budgets` 因此失败。按该测试自身的说明（“须先在 ADR 中说明并调预算”），预算调为 651 行——页面仍只做实例化与接线，布局本体没有写回页面。
- **离屏下 highlighted 样式看不出来（H4 同款）**：离屏渲染里高亮/灰掉按钮的底色不出来；「浏览注册表」改主按钮样式一事由静态契约测试（`highlighted: true` 在按钮本体向后 200 字符内、且无 `flat: true`）锁定，真机有 GL 时正常显示。

## 决定

1. **默认展开改为“第一组展开、其余收起”**：`default_expanded(key)` 返回 `key == self._groups[0].key`（组为空时 False）；`is_expanded` 按 key 取默认。单源时第一组即唯一组，旧行为（单源展开）保持不变；显式切换（持久化 `_explicit`）仍优先于默认；搜索态仍走 `_search_collapsed`，清词后回到首组展开的默认。
2. **空态加第三个按钮「浏览注册表」**：与「添加订阅」「我的订阅」并排（顺序：添加订阅 → 浏览注册表 → 我的订阅），`flat: true`，点下发新增信号 `RepoEntriesPanel.discoveryRequested()`；面板不直调对话框。空态副文案按 S-06 线框改写为「还没有订阅，不知道订什么？先去注册表里看看大家推荐的 Hub」。
3. **信号链四跳**：`RepoEntriesPanel.discoveryRequested` → `HubSourceStack.reposDiscoveryRequested` → `HubMainLayout.reposDiscoveryRequested` → `TextLoadHubPage` 接线 `onReposDiscoveryRequested: registryDiscoveryDialog.open()`。中间两层只转发；`HubMainLayout` 头注释的“十五路”改为“十六路”。
4. **「添加订阅」对话框里的「浏览注册表」改主按钮样式**：`flat: true` → `highlighted: true`，文案不变。

## 不做的事

- **不动信任模型与许可白名单**：只改默认展开与入口，不动订阅、验签、TOFU、许可口径。
- **不动分组顺序与持久化**：`_rebuild` 的组顺序（条目首次出现顺序）与 `OpenLibraryViewStateStore`（只记显式切换、最多 500 键）均不动；“第一组”随条目顺序变是默认规则的自然结果，不另加“固定首组”状态。
- **不做 H-14（背书含义说明）与 H-20（加载骨架）**：分别是 H8 文案阶段与 H11 polish 下的活，不在本阶段顺手扩围。
- **不给空态副文案按“有订阅/无订阅”分两句**：空态在“有订阅但全部禁用/待信任/拉取失败”时也会出现，此时「还没有订阅」一句略有不准；S-06 线框只给了一句，本阶段按线框统一写，H8 文案阶段若要分句再改（见「未决」）。

## 未决 / 已知缺口

- **空态副文案在“有订阅但无可用条目”时略有不准**：见「不做的事」；用户仍可点「我的订阅」进管理，影响小，留给 H8 文案阶段按“有订阅/无订阅”分两句。
- **离屏对话框截图透明重叠（已确诊伪影，见「已核实」）**：阶段收口消息附图时需说明这是离屏调试截图，或只附两张干净的页面级截图；根治按 `hidden_files/dialog-shadow-fix.md` 留给下一轮。
- **多组首组展开未做真机双组截图**：双组需两个 file:// 仓库（第二个要改 manifest 的 repo_id 另做一份），本轮只拍了单组（内置仓库）首屏展开；多组规则由模型单测锁定（首组展开、其余收起、显式收起跨重建保持、首组随条目顺序变），app 模式由 `app-open-library` 场景的单组断言覆盖。

## 验证

- 目标测试 46 passed（`tests/test_open_library_model.py` 19 + `tests/test_qml_repo_entries_empty_discovery.py` 新增 3 + `tests/test_qml_hub_source_stack.py` 6 + `tests/test_qml_hub_main_layout.py` 6 + `tests/test_qml_hub_add_repo_dialog.py` 11 + `tests/test_qml_phase4_closure.py::test_page_line_budgets` 1；其中新增测试 6 则：模型 2 则净增 + 空态契约 3 则 + 添加订阅高亮 1 则，来源栈/主布局为既有测试内补断言）。
- ui-probe 场景 `component-open-library-empty-discovery`：5/5 步，错误 0、警告 0、绑定环 0（空态三按钮可见且文案在位、点「浏览注册表」不报错；初版 fixture 误给无 `bridge` 属性的面板注 `bridge` 引起 1 条警告，已去掉 fixture——`appBridge` 本就是引擎常驻上下文属性）。
- ui-probe 场景 `component-discovery-find`（H5）与 `component-discovery-subscribe`（H1）：未动其代码，本轮全量时复核（`test_every_scenario_passes` 失败项全在 app 模式场景，`InvalidURL: Invalid port: ':1]'` no_proxy 解析问题，H3 同款既有原因，与 H6 无关；本阶段新增的 component 场景单跑 5/5 全通，见上）。
- `ruff check` / `ruff format --check`：改动的 7 个 Python 文件全过（`ruff format` 顺带整理了 `test_qml_hub_add_repo_dialog.py` 与 `test_qml_phase4_closure.py` 里两处既有超长行）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，`full_run_h6.txt`，`compare_full_run.py`）：第二轮 6092 passed / 26 failed / 3 errors；新增失败 **0**（基线 34 节点，本轮 26 节点，8 个基线环境节点本轮未复现——`test_app_run` / `test_isolation` / `test_qml_smoke` / `test_scenario` 的 ui_probe 环境项，H4/H5 同款既有环境性波动）。通过数较 H5（6086）+6，即本阶段新增的 6 则测试。第一轮曾多 1 项新增失败（`test_page_line_budgets`：页面 651 行 > 预算 650 行），按该测试自身的说明在 ADR 中说明并把预算调为 651 行后，第二轮复核通过。
- 真机截图（`hidden_files/screenshots/h6/`，离屏，零网络）：四张——空态三按钮 + 新副文案；点「浏览注册表」后发现页对话框真的打开（搜索/筛选/排序/离线错误行在位）；「添加订阅」对话框（`highlighted` 离屏看不出底色，见「已核实」；对话框 chrome 错位，已确诊截图伪影）；订阅内置仓库后首组展开、三条目首屏可见 + 「订阅添加成功」toast。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，既有）/ 0 错误，与 H1–H5 持平。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H5 句后追加 H6 一句（首屏与入口已落地）。
- `CHANGELOG.md`：[Unreleased] Added 补 H6 条目。
- HCI 阶段 H6 已完成；下一阶段 H7（钉扎可用性：tag 下拉或退化方案，ADR-431）。
