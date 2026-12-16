# ADR-429: HCI H5——发现页可找（搜索 + tag 筛选 + 背书排序 + 「已订阅」态，`Repeater` 换 `ListView`）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`HubRegistryDiscoveryDialog`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H5（S-05，修 H-05、H-06，含 H-17，P1）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现发现页是个“只能逐行扫的列表”（H-05、H-06、H-17，均为 P1）：

- 无搜索/筛选/排序：`Repeater` 全量渲染，无搜索框、无 tag 筛选、无按背书数排序；后端 `list_hubs` 只按状态 + `repo_id` 排序。注册表 hub 数一多，用户只能逐行扫 `manifest_url` 辨认。
- 无「已订阅」状态：每行一律显示「订阅」按钮；后端同 URL 去重是“改为启用、静默返回”，用户重复订阅同一 hub 得不到任何反馈，也分不清哪些已经订了。
- `Repeater` 无虚拟化：全量实例化每行；注册表 hub 数增长后首屏成本线性增长（同仓 `RepoEntriesPanel` 已用单 `ListView` + 模型虚拟化）。

## 已核实

- **「已订阅」态有现成只读口径，无需新后端接口**：`Bridge.getRepos()` 已是 `@Slot(result=list)`，返回的订阅摘要与 `reposChanged` 同形（含 `url` 字段，`SubscriptionsDialog` 已在用 `modelData.url`）；去重口径与 `runtime_config.add_source_repo` 一致（同 URL 即已订阅）。mock bridge 由 bridge API 面自动生成，`getRepos` 默认返回 `[]`，组件侧以 `root.bridge.getRepos` 存在性守卫，离屏场景不受影响。
- **搜索字段现成**：`registry_hub_to_dict` 已透传 `name` / `repo_id` / `description` / `tags` / `maintainer`（维护者名）/ `endorsed_by`（已验背书人）；搜索覆盖这六处，子串匹配即可，不用后端改口径。
- **ComboBox 回调走 `onCurrentIndexChanged`**：AGENTS.md 已知陷阱——`textRole`/`valueRole` 下 `onActivated` 不触发；tag 下拉用 `ListModel` + `_filterSyncing` 守卫（`RepoEntriesPanel` 来源筛选同款），模型重建期间不响应，`_rebuildTagModel` 恢复当前选中 tag（不存在则回「全部标签」）。
- **排序字符串比较用码点序，不用 `localeCompare`**：Qt JS 引擎间 `localeCompare` 对中文的排序结果不保证一致；码点序行为确定、可测（场景断言名称排序为冷 < 古 < 唐，即 U+51B7 < U+53E4 < U+5510）。用户侧名称排序不求拼音序，本阶段不引入拼音库。
- **过滤与排序只在展示层做**：`_visibleHubs` 是 `_hubs` / `_searchText` / `_tagFilter` / `_sortMode` 的派生绑定，返回新数组再排序，不改 `_hubs` 本身；`ott_sdk.registry.list_hubs` 的后端排序口径（active 在前、unmaintained 在后、按 `repo_id`）不动，索引只做发现、不做信任不动，suspended 默认不列不动。
- **离屏组件模式下 `ListView` 只实例化首行 delegate（实测）**：闭合对话框里布局不解算，视口高度不足，每份对话框内容只建首行 delegate；且 RinUI Dialog 内容在对象树里出现三份副本（对话框 chrome 与内容的离屏复制，H2 场景注释的同款现象）。后果：行数计数与非首行定位在组件模式下不稳定（H2 已有定论）。场景因此只断言首行按钮态 + `_visibleHubs` 状态表；行数变化由 `_visibleHubs` 覆盖，行内按钮文案由静态契约测试覆盖（H1 同款分工）。
- **真机截图离线、无真实行（H1 同款限制）**：远端 `main` 尚无 `registry/registry.json`（D1–D6 只落在本地 dev 分支，远端只有 main，推送形式待用户确认），实测 `raw.githubusercontent.com` 对该路径 404；且本机 httpx 走代理时 `no_proxy` 里的 `[::1]` 会触发 `InvalidURL: Invalid port: ':1]'`（须把 `no_proxy` 置干净才走得通代理）。故截图只有 H5 控件 chrome（搜索框、tag 筛选、排序、计数行）+ 离线加载错误，无真实 hub 行；行内态由场景覆盖。

## 决定

1. **搜索框**：`TextField`（占位「搜索名字、标签或维护者…」）+ 200 ms 去抖（`RepoEntriesPanel` 搜索同款节奏）写入 `_searchText`；有词时右侧出现 ✕ 清除按钮，点后清空并立即复位 `_searchText`。匹配字段：名字 / `repo_id` / 描述 / 维护者 / tags / 背书人，大小写不敏感子串匹配。
2. **tag 筛选**：`ComboBox`（`ListModel`，「全部标签」+ 全表去重 tag，按码点序），选中即 `_tagFilter`；索引到达与对话框打开时 `_rebuildTagModel()` 重建并恢复选中。
3. **排序**：`ComboBox` 两档——「背书最多」（默认：背书数降序，并列按名称码点序）与「名称」（名称码点序，并列按背书数降序）。只有两档：hub 无逐项更新时间字段，按“最近更新”排序做不了（索引口径问题，不在本阶段编造字段）。
4. **计数行**：未筛选时「共 N 个 Hub」；筛选/搜索生效时「共 N 个 Hub（全部 M 个）」。
5. **「已订阅」态**：打开时与每次 `reposChanged` 时 `_refreshSubscribed()` 从 `bridge.getRepos()` 重建 URL 集合；`_isSubscribed(url)` = 集合内有该 URL，或本轮刚订成（`_subState === "subscribed"`，H1 状态机）；命中时按钮文案「已订阅 ✓」且禁用，不再静默重订。H1 的 `_subState` 分支被 `_isSubscribed` 吸收，按钮 `enabled` 不再单列 `"subscribed"` 判断。
6. **`Repeater` 换 `ListView`（H-17）**：模型走 `_visibleHubs`，`spacing 4`，`QQC.ScrollBar` 按需出现；delegate 根改 `width: ListView.view.width`（`ListView` 内 `Layout.fillWidth` 不生效）；列表高度 `min(360, max(120, 行数 × 120))`，无可见行时隐藏（无匹配态另有文案，不留空列表区）。
7. **无匹配态**：有 hub 但过滤后为空时，显示「没有找到符合条件的 Hub，换个关键词或清除筛选再试。」+ 「清除筛选」按钮（复位搜索/tag/排序三项）；无 hub 时仍走既有「注册表里暂无可展示的 Hub。」。
8. **搜索框清除与「清除筛选」都直通 `_clearFilters()`**：搜索词、`_searchText`、`_tagFilter`、`_sortMode`（回「背书最多」）、排序下拉 index、tag 模型一次复位。

## 不做的事

- **不动后端**：`ott_sdk.registry.list_hubs` 排序口径、`registry_adapter`、`Bridge.getRepos` 均不动；不新增任何后端接口或信号。
- **不动信任模型与许可白名单**：只读展示不变，订阅仍走既有 `addRepo`（验签 + TOFU + 显式确认）。
- **不做拼音/模糊搜索**：子串匹配已覆盖名字/标签/维护者；拼音首字母是另一需求，另立项。
- **tag 筛选只做单选**：多 tag 组合筛选未做（选项数少时单选够用，Hick 定律上多选组合反而加重决策）。
- **不做 H-14（背书含义说明）与 H-20（加载骨架）**：分别是 H8 文案阶段与 H11 polish 下的活，不在本阶段顺手扩围。
- **不给发现页加「已订阅」筛选档**：S-05 没要；已订阅态只做行内标识，不再加第四个控件。

## 未决 / 已知缺口

- **离屏截图透明重叠（H2/H3 同款）**：离屏下对话框亚克力背景缺失，内容与背后页面重叠、对话框 chrome（Close 按钮框）与内容上下错位；内容本身可辨（搜索框、tag、排序、计数、错误文案均可见），但不适合直接当“最终效果图”发给用户看——阶段收口消息附图时需说明这是离屏调试截图。
- **组件模式下 ListView 非首行 delegate 不实例化**：见「已核实」；非首行的行内态（按钮文案/禁用）只由静态契约测试 + `_visibleHubs` 状态表覆盖，未做逐行场景断言；真机验收（`app_run`）可补，但本阶段未单列——H6 起若改动同类列表，沿用“首行断言 + 状态表断言”分工。
- **排序只有两档**：无“最近更新”（索引无逐 hub 更新时间字段）；注册表后续若补该字段，排序档可扩展，另起 ADR。
- **搜索框清除按钮用文字「✕」**：RinUI `TextField` 无现成清除能力（H-18 的待核实项，H10 再定）；本阶段用行内小 `ToolButton` 实现，与 S-10 的 H-18 方案一致。

## 验证

- 目标测试 9 passed（`tests/test_qml_hub_registry_discovery_dialog.py`，含新增 H5 契约 1 则：搜索/筛选/排序/`_visibleHubs`/已订阅态/`ListView`/无匹配态/只读禁令）。
- ui-probe 场景 `component-discovery-find`：24/24 步，错误 0、警告 0、绑定环 0（默认背书序、名称序、名字/tag/维护者搜索、tag 筛选、无匹配、已订阅首行按钮「已订阅 ✓」禁用态及复位、清除筛选复位）。
- ui-probe 场景 `component-discovery-subscribe`（H1）：11/11 步，错误 0、警告 0、绑定环 0（H5 未动 H1 状态机）。
- `ruff check` / `ruff format --check`：改动的 1 个 Python 测试文件全过。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，`full_run_h5.txt`，`compare_full_run.py`）：第一轮 6086 passed / 26 failed / 3 errors；第二轮 `-rf` 复核新增失败 **0**（基线 34 节点，本轮 26 节点，8 个基线环境节点本轮未复现——`test_app_run` / `test_isolation` / `test_qml_smoke` / `test_scenario` 的 ui_probe 环境项，H4 同款既有环境性波动）。通过数较 H4（6085）+1，即本阶段新增的 1 则契约测试。另：全量跑时 `test_every_scenario_passes` 仍失败——失败项全在 app 模式场景（`InvalidURL: Invalid port: ':1]'`，no_proxy 解析问题，H3 同款既有原因，见 ADR-427），与 H5 无关；本阶段新增的 component 场景单跑 24/24 全通（见上）。
- 真机截图（`hidden_files/screenshots/h5/`，离屏，零网络）：两张——发现页打开后搜索/筛选/排序/计数行在位；搜索框填「唐诗」后 ✕ 清除按钮出现。说明：离屏透明重叠（见「未决」），行区为空（远端 main 无 registry.json，见「已核实」）；行内态由场景覆盖。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，既有）/ 0 错误，与 H1–H4 持平。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H4 句后追加 H5 一句（发现页可找已落地）。
- `CHANGELOG.md`：[Unreleased] Added 补 H5 条目。
- HCI 阶段 H5 已完成；下一阶段 H6（首屏与入口：首次打开展开第一组 + 空态加「浏览注册表」直达，ADR-430）。
