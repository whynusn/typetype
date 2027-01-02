# ADR-633: 晴发文失败路由分流——登录/选项失败不再冒充载文失败、无适配器不再永久转圈

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：晴发文失败信号路由（`WenlaiAdapter.login` / `refreshDifficulties` / `refreshCategories` / 新增 `optionsLoadFailed(kind, message)`）、桥接无适配器失败信号（`loginWenlai` / `loadRandomWenlaiText` / `loadNextWenlaiSegment` / `loadPrevWenlaiSegment` / `refreshWenlaiDifficulties` / `refreshWenlaiCategories`，新增 `wenlaiOptionsLoadFailed` 转发）、`WenlaiSection.qml` 卡下选项错误行与登录空文案兜底
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-629–632（失败有信号、空文案兜底、无适配器回失败同款）；ADR-450 I6（登录对话框进行中标志与焦点回落，本轮不动）

## 背景

ADR-629–632 把“失败必须有信号、且信号要到对的地方”推广到薄弱字、字体/字提示、键盘设备、更新检查后，本轮复扫晴发文，三处同款塌陷：

1. **登录失败双发且可能误登出**：`login` 走 `_run_worker` 默认 `connect_failed=True`，失败同时发 `loginResult(False, …)`（对话框错误行）与 `loadFailed`——打字页与载文中心随即误报“载文失败”；更糟的是 `_on_failed` 对含 `401`/`token`/`未登录` 等标记的文案走认证失效处理，**一次登录失败会登出既有会话并清掉当前文本**。
2. **难度/分类刷新失败串到载文错误**：`refreshDifficulties` / `refreshCategories` 失败同样发 `loadFailed`，设置页下拉只剩「随机」/「全部」占位项，与未加载同貌，用户在设置页看不到失败，错误却出现在打字页/载文中心。
3. **无适配器静默返回**：容器在晴发文 lane 未就绪时 `wenlai_adapter` 为 None，桥接 `loginWenlai` 静默返回——QML 已置 `_loggingIn` 并禁用登录按钮，无回包清标志，转圈永久停留（ADR-632 更新检查同款）；载文三入口与选项刷新同样静默。

## 决定

**失败信号按来源分流，各回各的界面；无适配器必回失败信号。** 布局承接，不新增提示文字（兜底文案为 R2 错误行动项例外）。

1. **登录失败只走 `loginResult`**（`WenlaiAdapter.login`）：`connect_failed=False`，不再发 `loadFailed`，不再触发认证失效登出——登录失败不是会话失效。载文失败的认证失效处理（登出清态）一字不变。
2. **选项刷新失败单独路由**（新增 `optionsLoadFailed(kind, message)`，kind 为 `difficulties`/`categories`）：桥接转发为 `wenlaiOptionsLoadFailed`；`WenlaiSection.qml` 载文卡下加红色错误行，两路分开记、成功只清自己那路（一路成功不掩盖另一路失败），空文案分 kind 兜底。选项刷新遇认证失效仍登出清态（token 真过期时下拉与登录态一起落定）。
3. **无适配器回失败信号**（`Bridge`）：`loginWenlai` 发 `wenlaiLoginResult(False, "晴发文登录不可用")`；载文三入口经 `_on_wenlai_load_failed` 发 `wenlaiLoadFailed("晴发文载文不可用")`（顺带清待发成绩文本）；选项刷新发 `wenlaiOptionsLoadFailed(kind, …)`。适配器在位但载文在飞时重复请求仍静默忽略（已有回包在路上）。
4. **登录错误空文案兜底**（`WenlaiSection.qml`）：失败 message 为空时兜底「晴发文登录失败」，防只剩空白行。

R4 三遍合并收口：第一遍功能确认即上表三处塌陷复扫；第二遍 UI 即失败信号进既有对话框错误行 + 新增卡下错误行（无删字、无新组件）；第三遍交互——错误行无可聚焦控件，登录按钮禁用/焦点回落链一字未动，失败后按钮恢复可用即现成重试入口。

## 测试

新文件 `tests/test_wenlai_failure_routing.py`（7 则）：登录失败只发 loginResult 且不登出不清文本（401 文案）、难度失败走 options 不走 load 且不登出、分类认证失败走 options 且登出、桥接无适配器登录/载文三入口/选项刷新各回失败信号、QML 错误行与空文案兜底锚点。断言状态不断言文案（R5），兜底只断言非空。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr633/capture_adr633.py`，新鲜沙箱 HOME，不走网络（置空桥接晴发文适配器后真实打开登录对话框、填用户名/密码并点「登录」）。before 用改前 HEAD `0e8914a`、after 用当前检出，同名 1 组：

- `wenlai-login-no-adapter-1280.png`：before 对话框无错误行（`error visible: False`，登录按钮 `enabled: False`，转圈永久停留）；after 对话框内红色错误行「晴发文登录不可用」出现（`error visible: True`，按钮恢复可用）。

登录/选项失败分流无法在真机场景注入时序，由单元测试覆盖；截图覆盖无适配器真实信号路径与对话框错误行渲染。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **登录失败只走 `loginResult`**，不发 `loadFailed`、不误登出既有会话。
2. **难度/分类刷新失败走新增 `optionsLoadFailed(kind, message)`** 进设置页卡下错误行，认证失效仍登出。
3. **无适配器回失败信号**（登录/载文/选项刷新），转圈必有落点；载文在飞重复请求口径不变。
4. **登录错误空文案兜底**，防失败与无事同形。
5. **R4 三遍合并收口**，不再另开 ADR；载文失败与认证失效处理口径不变。
6. **文档同步**：`docs/reference/bridge-slots.md` 新增 `wenlaiOptionsLoadFailed` 一行；ARCHITECTURE.md 未逐信号列晴发文失败路由（既有口径），不同步。
7. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_wenlai_failure_routing.py` + `tests/test_wenlai_adapter.py` + `tests/test_backend.py` + `tests/test_adr480_adr_index_generator.py` + `tests/test_qml_no_labels_pass3_settings_entry.py` + `tests/test_qml_hub_federated_sync.py`：**102 passed**（含 `DummyWenlaiAdapter` 补新信号、`test_adr614_mock_bridge_chain.py` 信号计数 pin 157→158）。
- `ruff check` 全仓通过；`ruff format --check` 通过（903 文件）。
- 全量（`--source=src`，`hidden_files/coverage_adr633_full_run.log`）：**11206 passed / 0 failed / 1 warning**（上轮 11199，+7 为本轮新增）；`compare_full_run.py` 与空基线比对新增失败 0；src/ 19819 句 100%（`_run_worker` 的 `connect_failed` 参数已无调用方，删除后恢复全覆盖）。
- `verify-framework.sh`：14 通过 / 14 警告 / 0 错误（与 ADR-632 轮相同）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段有界面变化（无适配器登录错误行出现、选项错误行新增），截图对照见上。

## 已知局限

- `logoutWenlai` / `updateWenlaiConfig` 无适配器时仍静默：两者无进行中标志、无转圈，界面状态（未登录/配置回显）与无适配器事实一致，不另加信号。
- 选项错误行在设置页重开时不主动清：成功回包清自己那路，失败文案保留到下一次成功为止，与 ADR-630/631 错误行口径一致。
- 错误文案直接展示异常消息（与 ADR-629–632 同款），不做文案加工；全仓统一治理另立项。
