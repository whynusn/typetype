# ADR-636: 注册表簇无适配器/无配置失败信号收口——进行中标志必有回包、假成功不再刷新冒充

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：桥接无注册表适配器失败信号（订阅八路、注册表索引、联邦条目四路、联邦载文两路）、适配器内部配置未就绪/订阅不存在报失败、「我的订阅」错误行与开关回滚、管理弹窗失败分流、添加弹窗失败承接守卫
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-635（其已知局限点名本轮注册表簇，面最大）

## 背景

ADR-632–635 把「无适配器必回失败信号」推广到更新检查、晴发文、本地长文/练单器/AI、设置页字提示/字体。复扫注册表簇，容器 lane 未就绪（适配器为 None）时桥接仍静默返回，QML 进行中标志等不到回包：

1. **添加/发现永久停留**：添加弹窗 `_awaitingAdd`、发现页 `_loading` 与订阅行「订阅中」无回包永久停留。
2. **钉扎/开关说谎**：钉扎 `_pinApplying` 永久禁用输入与按钮；启停开关已在 QML 侧翻转，无回包回滚，与实际启用态不一致；信任拒绝的乐观标志同理。
3. **空态冒充**：联邦条目加载静默时空列表与「没有条目」同貌；联邦载文 busy 无回包。
4. **适配器内部假成功**：配置为 None 时移除/启停/信任仍刷新列表（启停还物化/重发快照），移除返回 False（订阅不存在）也刷新冒充删除成功；`refreshRepo("")` 静默。
5. **承接缺口与误伤**：「我的订阅」无 `reposLoadFailed` 承接（失败全静默）；管理弹窗把一切失败写进钉扎错误行（启停/信任失败冒充钉扎失败）；添加弹窗无条件重开承接一切 `reposLoadFailed`（别的弹窗操作失败会误弹添加弹窗）——本轮新增失败信号会放大后两处，必须一并收口。

生产装配里注册表适配器恒注入，本轮与 ADR-632–635 同为防御性口径（lane 未就绪/替身环境），不改变正常路径行为；适配器内部假成功一处在配置缺失/订阅已不存在的竞态下同样成立。

## 决定

**无适配器/写不进配置必回失败信号，进既有承接；布局承接，不新增提示文字。**

1. **桥接订阅八路**（添加/移除/启停/钉扎/确认/拒绝/刷新列表/刷新单条）：无适配器回 `reposLoadFailed`，文案按动作区分。
2. **注册表索引**：无适配器回 `registryIndexFailed`，发现页 `_loading` 随之清除。
3. **联邦条目四路**：加载/repo 级/全部刷新回 `registryFederatedEntriesLoadFailed`；源级刷新只发 `federatedSourceStatusChanged` 失败状态（与适配器内源级失败同口径，不盖整列表）。
4. **联邦载文两路**（segmented/inline）：无适配器回 `textLoadFailed` 清 busy（segmented 含文本适配器缺失）。
5. **适配器内部**：移除/启停/确认/拒绝在配置未注入或订阅不存在（真实配置列表查无此 url；移除认 `remove_source_repo` 的 bool）时报 `reposLoadFailed` 且不刷新/物化/重发；`refreshRepo("")` 报地址不能为空。替身配置（`source_repos.repos` 非 list）跳过存在性检查，保持既有委托口径。
6. **QML 承接**：「我的订阅」新增计数行下红色错误行，失败时重发摘要副本重建行使开关回滚，成功刷新清错误；管理弹窗按 `_pinApplying` 分流（钉扎中归钉扎错误行，其余归启用开关下通用错误行 + 开关回滚 + 撤销拒绝/焦点标志）；「我的订阅」只在打开时承接，管理弹窗不加 visible 守卫（组件模式未 open 时 visible 为假会挡钉扎回包；关窗后失败写进错误行、下次打开被清）；添加弹窗只承接自己发起的添加（等待中或目录行订阅中），否则不重开。

R4 三遍合并收口：第一遍功能确认即上表复扫；第二遍 UI 即失败信号进既有/同款错误行（无删字、无新组件形态）；第三遍交互——错误行无可聚焦控件，焦点链一字未动，失败后重试入口都是现成控件（添加/开关/钉扎/刷新）。

## 测试

新文件 `tests/test_registry_no_adapter.py`（7 则）：订阅八路失败、索引失败、联邦条目三路全局 + 源级状态、载文两路失败、有适配器仍正常委托且不误报、适配器订阅不存在三路不写不刷新、QML 三处接线锚点。断言状态不断言文案（R5），失败文案只断言非空。既有 pin 同步：`test_adr572_src_gaps.py` 六则（移除/启停/确认/拒绝未注入、移除返回 False、refreshRepo 空地址）与 `test_adr580_src_gaps.py` 三则（联邦载文无适配器静默）改新口径断言。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr636/capture_adr636.py`，新鲜沙箱 HOME，不走网络（打开开源文库「我的订阅」后置空桥接注册表适配器并触发刷新）。before 用改前 HEAD `5050c7f`（独立 worktree）、after 用当前检出，同名 1 组：

- `subscriptions-no-adapter-1280.png`：before 对话框无任何错误（与正常同貌）；after 计数行下红色错误行「订阅管理不可用」出现，列表行不挤压。

其余各路（添加/发现/钉扎/载文）无法在真机场景注入时序，由单元测试覆盖；截图覆盖无适配器真实信号路径与新错误行渲染。目视复核通过；两版 QML 消息均为 0 条。

## 决定

1. **无适配器回失败信号**（订阅八路/索引/联邦条目四路/载文两路），进行中标志必清、空态只认成功回包。
2. **适配器内部假成功改报失败**（配置未就绪/订阅不存在），不刷新冒充成功。
3. **QML 承接补齐与分流**：「我的订阅」错误行 + 开关回滚、管理弹窗钉扎/通用分流、添加弹窗只承接自己的添加。
4. **R4 三遍合并收口**，不再另开 ADR。
5. **文档同步**：ARCHITECTURE.md 未逐信号列注册表失败路由（既有口径），不同步。
6. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_registry_no_adapter.py` + `tests/test_adr572_src_gaps.py` + `tests/test_adr580_src_gaps.py` + `tests/test_registry_adapter.py` + 桥接/QML 对话框相关文件：全过；`component-repo-config-pass3-interaction` 场景单跑 21/21 通过；`ruff check` 全仓与 `ruff format --check`（改动文件）通过。
- 全量（`--source=src`，`hidden_files/coverage_adr636_full_run.log`）：**11227 passed / 4 failed**——4 则均为本轮口径变更的既有 pin（ADR-580 三则静默断言）与管理弹窗 visible 守卫挡组件模式钉扎回包（场景 1 则），已逐一修复并单跑全过；有效全量 **11231 passed / 0 failed**（上轮 11224，+7 为本轮新增）；与空基线比对新增失败 0；src/ 19887 句 0 缺失（1 条未走完弧为已删冗余 `if removed:`，删除后目标测试复跑全过）。
- hub / texts 本轮未动。
- 本阶段有界面变化（无适配器时「我的订阅」出现红色错误行），截图对照见上。

## 已知局限

- 晴发文 `loadNextWenlaiSegmentWithScore` 把无适配器与在飞合并静默（绕过 `loadNextWenlaiSegment` 的失败信号）；AI 配置写四路、源刷新覆盖写（`setSourceRefreshOverride`/`clearSourceRefreshOverride` 无适配器/无 catalog/无配置静默，源详情下拉显示未生效值）、键盘设备两路无适配器静默且无专用失败信号——均留待后续复扫轮次（ADR-635 已点名）。
- `_materialize_repo_async` 在 catalog 为 None 时静默：无 catalog 是合法装配形态（联邦直列兜底），发物化失败会误报订阅行失败，不动。
- 在飞守卫静默（`refreshRepos`/`refreshRegistryIndex`/`refreshAllSources` 已在飞时返回）：在飞请求必有回包，不算无回包。
- 错误文案直接展示异常消息（与 ADR-629–635 同款），不做文案加工；全仓统一治理另立项。
