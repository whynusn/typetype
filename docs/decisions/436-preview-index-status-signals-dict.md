# ADR-436: 目录预览 / 发现页 / 源状态信号改 Signal(dict)（QML 读不到 Signal(object) 的 dict）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库交互面（`registry_adapter.py` + `bridge.py` 信号声明 + `HubAddRepoDialog.qml` 预览结果分支）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H1–H11 已全部落地；本修复是 H2/H3 摘要与 ADR-426/427「已知缺口」节记录的 H1 验收缺口的独立里程碑修，不属于 H1–H11 任一阶段。

## 背景

目录 manifest 预览在真机上不渲染：用户在「添加订阅」对话框粘贴一个目录地址、点「预览」，对话框里永远不出现目录行（“该地址是一个目录，选择要添加的仓库”一节），只能改走 URL 输入逐个订阅。H1 的目录直加闭环只经 mock bridge 场景验证——mock bridge 发的是原生 JS 对象——未覆盖真实 Python 信号口径，此为 H1 验收缺口；H2 截图流程实测确认后，记为独立于 H2/H3 的里程碑。

根因是信号声明类型：`RegistryAdapter.repoManifestPreviewed = Signal(object)` 发出的 dict，到 QML 侧是一个不透明的 `PyObject` QVariant——JS 里 `typeof` 是 `'object'`，但 `.type` / `.repositories` 均为 undefined，`Object.keys()` 为空。`_preview` 被赋成这个不透明值后，`result.type === "directory"` 恒为假，`_directoryRepos` 恒为 `[]`，目录行永不渲染。同机制影响发现页（`registryIndexLoaded`，`payload.name` / `.hubs` 不可读）与源状态（`sourceStatusChanged` → bridge `federatedSourceStatusChanged`，`status.state` 不可读）。

## 已核实（本轮实测与代码核对）

- **QMetaObject 实测**：修复前 `repoManifestPreviewed(PyObject)`、`registryIndexLoaded(PyObject)`、`sourceStatusChanged(QString,PyObject)`；对照组 `reposChanged(QVariantList)` / `entriesLoaded(QVariantList)` 在 QML 侧一直可读。结论：dict payload 必须声明 `Signal(dict)`（QVariantMap → QML 原生 JS 对象），list payload 用 `Signal(list)`。
- **修复前真机复现**（`hidden_files/screenshots/preview-signal-fix/capture_preview_signal.py`，真实客户端离屏 + 真实 bridge/adapter + file:// 目录 manifest）：`_preview.type` 为 undefined、`Object.keys(_preview)` 长度 0、`_preview.repositories` 不可读、`_directoryRepos.length` 为 0、目录行对象不存在；同时 `_error` 为空——manifest 本身拉取成功，只是 QML 侧读不到 payload，排除了“网络/校验失败”的误判。修复后同一探针：`preview.type` 为 `'directory'`、`preview.name` 为 `'预览演示目录'`、`Object.keys` 长度 10、`repositories.length` 为 2、`_directoryRepos.length` 为 2、目录行可见，截图见下。
- **第三链核实，纠正 H2 备注**：H2 摘要称“`sourceStatusChanged` 的 object 参数无 QML 消费方，不用动”——实地核对有误。该信号经 bridge 转发为 `federatedSourceStatusChanged` 后，QML 有两处消费且都读 dict 的键：`SourceInfoDialog.qml` 把 `status` 赋给 `_status` 再读 `._status.state` / `.last_checked_at` / `.last_success_at` / `.last_error`；`TextLoadHubPage.qml:645` 读 `status.state === "failed"` 才写“这次没刷到新内容”提示。同一缺陷类，本轮一并修（adapter + bridge 各一处声明）。
- **不动的同类信号**：`BaseWorker.succeeded = Signal(object)` 等三个 worker 信号是 Python→Python（接 Python lambda），不走 QML，不动；`getRegistryIndex` 的 `@Slot(result=object)` 无 QML 调用方（全仓 grep 无调用），不动；`previewRepoManifest` 的 `@Slot(str, result="QVariantMap")` 返回值口径已是 QVariantMap，不动。
- **mock bridge 不受影响**：`tools/ui_probe/mock_bridge.py` 由 `bridge_introspect.py` 从 bridge.py 的 AST 生成，信号只记参数个数（`Signal(dict)` 仍为 1 参、`Signal(str, dict)` 仍为 2 参），mock 的 QML `signal` 声明不变；`test_qml_hub_bridge_sync.py` 的桥接同步断言不受影响。
- **场景发现的附带缺陷（QML 一行修）**：新组件场景 `component-add-repo-directory-preview` 在第 5 步发现：`onRepoManifestPreviewed` 只在 `type === "directory"` 时写 `_directoryRepos`，非目录预览到达时不清空——先预览目录、再预览单仓库，旧目录行残留，点旧行还会订阅旧地址。修复：else 分支加 `root._directoryRepos = []`（`_dirSubStates/_dirSubErrors` 仍由下一次目录预览重置，不管）。
- **探针写法教训（已记入脚本注释）**：外部 `QQmlExpression` 里 `root` 这个 id 不会解析到对话框（会绑到别的 root），求值须用裸属性名（`_preview`、`_directoryRepos`）；PySide6 6.10 的 `evaluate()` 返回 `(value, isUndefined)` 二元组，须解包；Python 侧读 QML `var` 属性会把原 dict 原样还回，测不出这个缺陷，必须在 JS 侧求值。
- **导航 flake（探针侧已处理）**：沙箱总会载入内置演示仓（`resources/ott-repo`「经典中文短句」），开源文库空态只在条目到达前短暂出现，等 `emptyAddRepoButton` 是竞态；探针改走 H2 同款「我的订阅」→「添加」路径（头部的 `subscriptionAddButton` 与订阅数无关），并给每步导航加显式等待 + 失败诊断截图。

## 决定

1. **六处信号声明改具体类型**（adapter 与 bridge 各三处，只改声明，不改发射点与 payload 结构）：
   - `repoManifestPreviewed`：`Signal(object)` → `Signal(dict)`；
   - `registryIndexLoaded`：`Signal(object)` → `Signal(dict)`；
   - `sourceStatusChanged` / `federatedSourceStatusChanged`：`Signal(str, object)` → `Signal(str, dict)`。
   - 规则固化：**QML 消费的信号，dict payload 一律 `Signal(dict)`、list payload 一律 `Signal(list)`，不得用 `Signal(object)`**（见 AGENTS.md 新增陷阱）。
2. **QML 一行**：`HubAddRepoDialog.qml` 的 `onRepoManifestPreviewed` 非目录分支加 `root._directoryRepos = []`，清上一次目录预览残留行。
3. **测试三层锁死**：
   - 声明层：`tests/test_registry_adapter.py::TestRegistrySignalQmlTypes`（adapter 三信号 QVariantMap 声明 + 无 PyObject 残留 + 两路 emit 原样送达）与新建 `tests/test_bridge_registry_signals.py`（bridge 三信号声明 + adapter→bridge 转发链 dict 原样到达；Bridge 用 `__new__` + `QObject.__init__` 轻量拼装，只接 registry 信号，不走完整 `__init__`）。
   - 消费层：新组件场景 `tools/ui_probe/scenarios/component-add-repo-directory-preview.yaml`（5 步：目录预览进模型 + 首行按钮文案、单仓库预览清目录行；注明 mock 只能锁消费分支，真机口径由声明断言 + 真机探针覆盖）。
   - 真机层：`hidden_files/screenshots/preview-signal-fix/capture_preview_signal.py`（真实客户端离屏，QQmlExpression 在 JS 侧求值 `_preview` / `_directoryRepos`，断言目录行渲染并出图）。

## 不改什么

- 信任模型、许可白名单、订阅协议与后端数据口径：均不动；只改信号声明类型与一行 QML 清理，发射的 dict 内容与结构不变。
- Worker 信号（`BaseWorker.succeeded` 等）与 `getRegistryIndex` 的 `result=object`：不动（见上“已核实”）。
- mock bridge 生成与 `test_qml_hub_bridge_sync.py`：不受影响，不动。
- 打字主界面与 HCI H1–H11 已落地行为：均不动；目录直加的订阅状态机（H1）与信任引导（H2）只在“预览结果可读”后才真正走通，本轮是补它们的验收缺口，不改其逻辑。

## 验证

- 目标测试 6 passed（`TestRegistrySignalQmlTypes` 4 则 + `test_bridge_registry_signals.py` 2 则）；`tests/test_registry_adapter.py` 与新文件合计 33 passed；`ruff check` 与 `ruff format --check`（改动 4 个 Python 文件）全过。
- 交互场景 `component-add-repo-directory-preview`：5/5 全过（0 错误，0 警告，0 绑定环）——首轮第 5 步失败，暴露非目录预览不清旧目录行的附带缺陷（见上），QML 一行修后重跑通过。
- 真机探针 `capture_preview_signal.py`：修复前 FAIL（`preview.type` undefined、`Object.keys` 长度 0、`_directoryRepos.length` 0、无目录行），修复后 PASS（`preview.type` 为 `'directory'`、`preview_keys` 10、`repositories.length` 2、`_directoryRepos.length` 2、目录行可见）；截图 `hidden_files/screenshots/preview-signal-fix/preview-signal-directory.png`（对话框内“该地址是一个目录，选择要添加的仓库：”下「演示 Hub A」「演示 Hub B」两行在位）。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（本轮，`full_run_adr436.txt`）：6128 passed / 26 failed / 3 errors，失败集 26 个节点逐项核对，**新增失败 0**（见下“基线比对”）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（均为旧文档缺状态标记，与本轮无关）/ 0 错误，验证通过。
- **发现页真机联网验证（2026-11-16 22:44 轮补记，本节“未决”缺口已闭环）**：探针 `hidden_files/screenshots/registry-live/capture_registry_live.py`（真实客户端离屏 + 真实 bridge/adapter）。失败方向：默认注册表 URL（远端 main 尚无 `registry.json`，curl 实测 404；本机 Qt 侧 HTTPS 另有 `SSL: WRONG_VERSION_NUMBER` 透传问题，见下）→ 发现页 `_loading` false、`_hubs` 空、`_error` 为 H8 大白话「注册表打不开。先检查网络；……」，无 Hub 行（截图 `discovery-live-fail.png`）。成功方向：本地 HTTP 服务真实 `registry.json`（ott-source-hub dev/hub-rebuild 原文件，只换传输层）→ `_hubs.length` 1、`_visibleHubs.length` 1、`_hubs[0].name` 为 `'OTT Source Hub'`、`Object.keys(_hubs[0]).length` 为 14、`_registryName` 为 `'OTT Registry'`、`_signatureStatus` 为 `'unsigned'`、Hub 行与「订阅」按钮渲染（截图 `discovery-live.png`）。结论：`registryIndexLoaded` 的 `Signal(dict)` 口径在真机联网路径上可读，H1 验收缺口全部闭环。

## 基线比对

- 本轮全量（`hidden_files/full_run_adr436.txt`）：6128 passed / 26 failed / 3 errors；26 个失败节点全部逐字在 `fail_after.txt` 基线（34 项）之内，**新增失败 0**。其中 `tests/ui_probe/test_scenario.py::test_every_scenario_passes` 的失败与 H11 轮同源。场景套件独立全量（`hidden_files/scenarios_adr436.json`，`ui_probe.scenario --all`）进一步分清：12 个组件场景全部通过（含本轮新增的目录预览 5/5、H3 校验 18/18——QML 一行清理未回归 H3）；16 个 app 模式场景全部在装配期失败，同一原因 `InvalidURL: Invalid port: ':1]'`（本机 `NO_PROXY` 含 `[::1]` 等带方括号 IPv6 字面量、httpx 解析代理绕行规则抛错，`UpdateChecker.__init__` 建 `httpx.Client()` 时触发，与本轮改动无关；基线里 `test_update_checker.py` 的失败同源）。
- 基线内本轮未复现的 8 项：`tests/ui_probe/test_app_run.py` 2 项、`tests/ui_probe/test_isolation.py` 3 项、`tests/ui_probe/test_qml_smoke.py::test_no_unexpected_warnings`、`tests/ui_probe/test_scenario.py` 2 项——均为 ui_probe 隔离/噪声类环境波动项（H2 轮同款记录）；不改基线文件（基线是“至多这些失败”的允许集，通过项变多不构成回归）。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段追加一句（信号口径修复已落地，见 ADR-436）。
- `docs/decisions/README.md`：索引补 ADR-436 一行。
- `CHANGELOG.md`：[Unreleased] Fixed 补目录预览修复条目。
- `AGENTS.md`：§8 新增陷阱“QML 消费的信号不得用 Signal(object)”（声明类型规则 + mock 场景测不出的原因 + QQmlExpression 探针写法）。
- HCI 设计文档 `hci-open-library-design.md` 不动（H1–H11 已收口；本修复是 H1 验收缺口的独立里程碑，见文件头前置）。
- ~~未决 / 已知缺口：发现页 `registryIndexLoaded` 的真机验证离线无法做（需联网取注册表索引）——该路只由声明断言锁定（adapter + bridge 的 `Signal(dict)` 与转发测试），未伪造联网验证；待有网环境再以真实注册表索引走一遍发现页加载断言。~~ **已闭环（2026-11-16 22:44 轮）**：见上“验证”新增一条——失败方向（默认 URL 404）与成功方向（本地 HTTP 服务真实 `registry.json`）均已真机走通，`registryIndexLoaded` 的 `Signal(dict)` 口径在联网路径上可读。遗留两个与本修复无关的环境/部署事实（不改代码）：① 默认注册表 URL 指向的远端 main 尚无 `registry.json`（hub 的 dev/hub-rebuild 分支未推送，推送仍阻塞在用户需把该仓加入 GitHub App 安装），故生产环境打开发现页目前会走到失败态——失败文案本身是大白话且带重试指引，行为正确；待 hub 推送后该 URL 即恢复。② 本机 Qt 客户端直连 `https://raw.githubusercontent.com` 时报 `SSL: WRONG_VERSION_NUMBER`（curl 同地址可达并返回 404），疑似本机出口透传代理所致，与客户端代码无关；用户自己电脑上的正常网络不受此影响。
