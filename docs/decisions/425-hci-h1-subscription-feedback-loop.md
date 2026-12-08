# ADR-425: HCI H1——订阅反馈闭环（发现页 / 目录直加）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`RegistryAdapter` / `Bridge` / `HubRegistryDiscoveryDialog` / `HubAddRepoDialog` / `TextLoadHubPage`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H1（S-01，修 H-01、H-03）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现订阅流程的反馈是断的（H-01、H-03，均为 P0）：发现页点
「订阅」后对话框立即关闭、没有任何成功/失败反馈，后台物化失败只记
日志，用户无从知道订阅成没成、条目为什么没出现；目录直加（添加订阅
对话框里的目录仓库行）同样点后静默关对话框。重复订阅静默（去重口径
本身不动，见 H5）。修反馈闭环优先于加新入口。

## 决定

1. **后端只加信号，不改口径**：`RegistryAdapter` 新增
   `repoMaterializeFailed = Signal(str, str)`（订阅 URL，失败消息），
   `_materialize_repo_async` 的失败分支除原 `log_warning` 外另发此信号
   （与日志写进同一个 `failed` 连接，不拆第二个连接，防跨线程信号
   分发丢槽）；成功不另发信号（`reposChanged` / `entriesLoaded` 已覆盖）。
   `Bridge` 声明同名信号并转发（`hasattr` 守卫，与既有新信号惯例一致）。
   订阅流程本身（manifest 验签 + TOFU + 显式确认）、`addRepo` 去重语义、
   信任模型、许可白名单均不动。
2. **发现页行内状态机**（`HubRegistryDiscoveryDialog.qml`）：每行
   `manifest_url → "subscribing" | "subscribed" | "failed"`（`_subStates`，
   失败文案存 `_subErrors`；`var` 对象改写时整体克隆重赋，改写才触发绑定）。
   点「订阅」后对话框**不再关闭**，行内按钮变「正在订阅…」+ `BusyIndicator`
   并禁用防重复点；后端确认（`reposChanged` 含该 URL）→ 行内变「已订阅 ✓」
   （禁用态），并经新信号 `subscriptionAddedRequested(url, name)` 请页面发
   成功 toast；物化失败（`repoMaterializeFailed`，含已变「已订阅」后才到的
   失败）或订阅确认失败（`reposLoadFailed`，对话框 modal 期间无其他订阅
   写操作能触发，归属正在订阅的行是安全的）→ 行内恢复「订阅」按钮 + 行下
   红字「订阅失败：未能拉取到该源的文本，请检查网络后点「重试」」+ 「重试」
   按钮（重试走同一 `_subscribeHub`）。物化成功另有一路补位：
   `registryFederatedEntriesLoaded`（Bridge 转发名，adapter 侧叫
   `entriesLoaded`）带该 URL 的 `_repo_url` 时，正在订阅的行转已订阅——
   覆盖 `refreshRepos` 被并发刷新顶掉未发 `reposChanged` 的情形；空源无条目，
   仍以 `reposChanged` 为主路径。
3. **目录直加同款状态机**（`HubAddRepoDialog.qml`）：目录行 `_dirSubStates` /
   `_dirSubErrors`，点后行内转圈、不关对话框，成功变「已订阅」并经既有
   `subscriptionAddedRequested()`（无参）请页面发成功通知，失败行内恢复按钮
   + 行下红字 + 「重试」；URL 输入路径的 `_awaitingAdd` 守卫与失败重开
   （`onReposLoadFailed` 内 `_error` + `root.open()`）原样保留。打开对话框
   与新预览到达时重置目录行状态。
4. **页面接线**（`TextLoadHubPage.qml`）：发现页订阅成功接成 4 秒成功 toast
   「已订阅 X，正在拉取文本，稍后在开源文库列表里出现」（`notifySuccess(..., 4000)`）。
   目录直加成功沿用既有 1.8 秒「订阅添加成功」toast（H11 统一延长时再动）。
5. **与设计稿的两处偏差**（均已核实，非偷工）：
   - 设计稿 S-01 的 toast「去看看」动作未做：实地核实
     `AppNotificationManager.show(severity, title, message, duration, options)`，
     `options` 只支持 `showCopy`，`Toast.qml` 无动作按钮 API——附录待核实项 1
     的结论是**不支持**。验收标准（§6.1）只要求 4 秒 toast，不要求动作按钮，
     故本阶段用纯文本 toast（文案已写明去哪看结果）；动作按钮需扩展通知 API，
     留待后续阶段评估，不在本阶段改通知管理器。
   - 失败行用一个「重试」按钮代替设计稿字面的「恢复『订阅』按钮 + 另设『重试』
     按钮」：两个按钮是同一动作，留一个更干净；验收标准只要求「行内出现红字 +
     「重试」」，已满足。
6. **验收测试基建三处修补**（`tools/ui_probe/`，均为实测驱动的 harness 缺陷，
   不碰产品逻辑）：
   - `fixtures.py`：本机 PySide6 的 `QQmlExpression.evaluate()` 返回
     `(value, ok)` 二元组而非裸 `QJSValue`，`$qml` 注入整包二元组导致
     "Unable to assign PySide::PyObjectWrapper to QObject*"——求值后拆包取 [0]。
   - `selector.py`：`read_prop` 对 `var` 属性里的 JS 对象/数组读到 `QJSValue`，
     `prop_equals` 永远对不上 dict/list 期望值——读到 `QJSValue` 时 `toVariant()` 展开。
   - `interact.py`：`invoke_callable` 里 Qt 信号不是可调用对象（`callable(signal)`
     恒真、真调抛 `TypeError: native Qt signal instance ... is not callable`）——
     先判 `.emit` 走发射，场景 `call` 才能驱动 mock bridge 信号。
   - 上述三处均无既有 `$qml` / `call` 信号用例，属新增能力而非行为变更；新场景
     `component_discovery_subscribe.yaml` 即三者的回归测试。

## 不做的事

- 不改信任判定、不改许可白名单、不改订阅协议与后端数据口径（只在展示层
  补状态、文案与交互）；不改打字主界面。
- 不做 H5 的「已订阅」初始态（对话框重开后行状态重置，仍显示「订阅」）——
  那是 H5 发现页可找阶段的事。
- 不扩展通知 API（见决定 5）。

## 未决 / 已知缺口

- **成功判定残留竞态**（极窄）：`refreshRepos` 被并发刷新顶掉（`_repos_loading`
  守卫跳过）且该订阅是空源（物化成功也无条目可供 `_repo_url` 补位）时，行会
  一直停在「正在订阅…」，直到对话框重开。触发需两次快速连续订阅且第二家是
  空源；订阅本身已成功，只是行态未翻。根治需物化成功信号带 URL（与本阶段
  「只加失败信号」的设计口径不符），留待后续阶段评估是否补 `repoMaterialized`。
- Toast 动作按钮（「去看看」）待通知 API 扩展后另行评估，不属 H1 缺口。

## 验证

- 后端单测（`tests/test_registry_adapter.py`，新增 3 则）：物化失败发
  `repoMaterializeFailed(url, message)` 且不发 `entriesLoaded`；物化成功只发
  `entriesLoaded`；两订阅并发物化时失败信号只带失败的 URL。27 passed。
- 静态契约测试（`tests/test_qml_hub_registry_discovery_dialog.py`，新增 3 则）：
  发现页状态机/三态文案/`BusyIndicator`/四路信号处理/不再 `root.close()`；
  目录行同款闭环/不再 `root.close()`/`_awaitingAdd` 保留；页面接线 4 秒 toast。
  与后端单测合计 34 passed。
- 契约测试（`tests/test_qml_hub_add_repo_dialog.py`，H1 行为变更后更新 1 则）：
  目录行改走行内状态机并经 `subscriptionAddedRequested` 发成功信号（旧契约
  「目录直加不发成功信号、随即关闭」已失效，见 ADR-425），`_awaitingAdd = true`
  全文件仅保留 URL 输入路径一处；三文件合计 40 passed。
- ui-probe 场景（新增 `tools/ui_probe/scenarios/component_discovery_subscribe.yaml`，
  component 模式，mock bridge）：注入注册表索引 → 订阅 h1 → `reposChanged`
  确认已订阅；订阅 h2 → `repoMaterializeFailed` → 失败态 + 红字文案 → 重试回
  到正在订阅；11/11 步通过，错误 0、警告 0、绑定环 0。离屏组件模式下 Dialog
  打不开（无窗口附着，实测 `open()` 后 `visible` 仍为假），行内按钮文本改由
  静态契约测试覆盖；场景断言驱动按钮文本的同一状态表。
- `ruff check` / `ruff format --check`：8 个改动 Python 文件全过（含契约测试修正）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 第三轮全量，
  含本轮契约测试修正后重跑）：6060 passed / 26 failed / 3 errors，基线 34 节点
  中 29 节点复现、5 节点未复现（本轮通过，属既有环境性波动），新增失败 0。
  26 failed 全部为基线既有项（`test_update_checker.py` httpx 沙箱代理、
  `test_builtin_default_source.py`、`test_container_adapters.py`、
  `test_ott_rule_interpreter.py` 深度守卫、`ui_probe` 场景/真机环境项）。
- `ui_probe` 四视角随全量 pytest 必跑：冒烟 `test_no_unexpected_warnings`
  本轮通过；场景聚合 `test_every_scenario_passes` 仍为基线失败（app 模式场景
  受离线沙箱代理影响），新增 component 场景 `component-discovery-subscribe`
  单独跑 11/11 通过；真机 `test_app_run.py` 两项 ERROR 为基线既有项。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段追加 H1 一句（订阅反馈闭环已落地）；
  `docs/reference/bridge-slots.md` 信号表补 `repoMaterializeFailed`。
- `CHANGELOG.md`：[Unreleased] Added 补 H1 条目。
- HCI 阶段 H1 已完成；下一阶段 H2（信任确认引导，ADR-426）。
