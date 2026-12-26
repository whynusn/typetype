# ADR-466: 场景噪声门禁收口——QML 信号处理函数声明形参 + 两处 stale 场景修复

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`src/qml/**`（48 处处理函数改写为 `function(形参)` 形式 + 1 处 undefined 赋 bool）；`tools/ui_probe/lint.py`（新增静态规则 3）+ `tests/ui_probe/test_scenario.py`（静态门禁测试）；`src/qml/profile/ProfileTrendChart.qml`（指标条包横向 Flickable）；`tools/ui_probe/scenarios/app_open_library_subscriptions.yaml`（过期文案断言改状态断言）+ `tests/test_qml_hub_repo_pinning_dialogs.py`（同步）

## 背景

场景噪声门禁（`test_scenarios_are_free_of_qml_noise` + `test_real_client_boots_without_qml_errors` + `test_every_scenario_passes` 的噪声步）在基线里长期飘红，历轮小结只记“既有 deprecation 警告红在基线内”，从未收口。本轮实查根因，是两类问题混在一起：

1. **Qt 6 废弃的隐式信号参数注入**：QML 处理函数里裸用信号参数（如 `onLoaded: { ... text ... }`）时，运行时每次信号分发报一次警告 `Parameter "text" is not declared. Injection of parameters into signal handlers is deprecated. Use JavaScript functions with formal parameters instead.`。改前实测：真机启动即报 6 条；全套场景 45 个里 11 个失败，其中 9 个的失败步全是这类噪声。
2. **两处非噪声的功能步失败**（同在 `test_every_scenario_passes` 里，须一并修掉门禁才算绿）：
   - `app-open-library-subscriptions` 的 `file:// 订阅显示不支持钉扎` 步：等待文案「不支持 tag 钉扎」出现——但该文案已在 ADR-441（R4 第三遍删说明文字）删掉，QML 里根本不存在；场景是 stale 断言。
   - `app-profile-stats` 的 `切到「按月」` 步：趋势图指标条 49 项约 4400px，裸放在标题行里把范围切换挤到 scene x=4790，1024px 视口外点不到——真机同款不可达，是真布局 bug，不是探针 artifact。

## 决定

### 1. 全部隐式参数处理函数改写为 `function(形参)` 形式（仓内惯例）

- 盘点方法：运行期清单（`ui_probe.scenario --all` 全量 JSON，20 个 distinct 警告点）+ 静态扫描（解析各组件 `signal` 定义，对照处理函数体是否裸用参数，48 处；`Connections` 块内已统一用 `function onXxx(p) {}` 方法定义，不受影响）。
- 改写规则：`onX: { ... }` → `onX: function(p1, p2) { ... }`；单表达式 `onX: expr` → `onX: function(p) { expr }`；只声明体内实际用到的形参，按信号声明顺序排。仓内已有 93 处 `function` 形式在先（另有 2 处箭头形式），本次与之统一，不引入新写法。
- 覆盖 5 个文件 48 处：`TypingPage.qml` 17 处（载文结果/信号接线/桥接同步/激活/历史/ pane 文本）、`TextLoadHubPage.qml` 23 处（激活/选择/启动/桥接同步/联邦同步）、`HubMainLayout.qml` 1 处、`UploadTextPage.qml` 6 处、`WeakCharsPage.qml` 1 处。语义零改动：形参遮蔽的正是原来隐式注入的同名参数，解析结果不变。
- 另修同类噪声 1 处：`TextLoadHubPage.qml:350` 的 `panelSelectedIsBundled`（`property bool`）在 `selectedItem.isBundled` 为 undefined 时（联邦条目无该字段）报 `Unable to assign [undefined] to bool`；改写为 `!!root.selectedItem.isBundled`，真值语义不变。

### 2. 新增静态门禁：未声明信号参数（lint 规则 3 + 测试）

- `tools/ui_probe/lint.py` 新增 `scan_undeclared_signal_params` / `scan_undeclared_signal_params_tree`：解析各 QML 类型 `signal` 定义，跟踪实例块类型栈，凡 `onXxx:` 属性赋值形式体内裸用信号参数、且未写成 `function(p)` / `(p) =>` 形式即报出；Qt 内置信号只收保守表（`mouse` / `wheel` / `index`），NOTIFY 型无参信号不误报。
- `tests/ui_probe/test_scenario.py` 新增 `test_no_undeclared_signal_params`，与已有的 `test_no_window_attached_property_inside_connections` 并列：以后再写隐式参数处理函数，提交前静态测试即红，不必等场景跑完才发现。
- 扫描器本身不进仓库（一次性盘点脚本在 `/tmp/scan_undeclared_params.py` / `/tmp/apply_adr466.py`）；仓库内只留 lint 规则 + 测试。

### 3. 过期场景断言改断言状态，不恢复已删文案（R5）

- `app_open_library_subscriptions.yaml` 的 stale 步改为两步状态断言：`pinRefField` 的 `visible: false`（file:// 订阅不可钉扎：不给输入框）+ 文本「跟随默认分支」可见（状态词即说明）。ADR-441 删文案的决定不推翻。
- `tests/test_qml_hub_repo_pinning_dialogs.py` 的 `test_scenario_covers_unpinnable_subscription` 同步：断言场景含 `pinRefField` 与「跟随默认分支」，且不再含「不支持 tag 钉扎」。

### 4. 趋势图指标条包横向 Flickable（布局修 bug，不补文字）

- `ProfileTrendChart.qml`：49 项指标条包一层 `Flickable`（`Layout.fillWidth` + `flickableDirection: HorizontalFlick` + `clip: true`，`contentWidth/Height` 取指标条自身尺寸），标题行删 `Item { Layout.fillWidth: true }` spacer，条内横向滚动；范围切换留在行尾，1024px 视口内可达。
- 指标切换逻辑、当前选中、图表联动一概不动；`id: trendMetricSelector` 与 `metricIndex: trendMetricSelector.currentIndex` 原位保留，既有静态断言不改。
- 已知局限：键盘 Tab 走到视口外的指标项时 Flickable 不自动跟随滚动（与改前“完全点不到”比是改进，不是根治）；指标条 49 项本身过长，是否改下拉/分组是后续设计问题，不在本轮。

## 验证

- 新静态测试 `test_no_undeclared_signal_params` 通过；静态扫描复跑 0 处。
- 两修复场景单跑：`app-open-library-subscriptions` 14/14，`app-profile-stats` 15/15，均为错误 0、警告 0、绑定环 0。
- 全套 ui_probe（场景 45 个 + 真机验收 + 冒烟 + 隔离 + 快照）与相关单元测试：39 passed（0 失败；含新静态测试与此前失败的 3 项）。
- ruff check / format 全过（全仓）；`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（基线数一致）。
- 全量测试（clean env，剥离代理环境变量，344.52s）：**6520 passed / 0 failed**（上轮 6516/3，+1 新测试、+3 旧失败消除）；`compare_full_run.py` 比对新增失败 0（exit 0）；旧基线 34 个节点本轮全部未复现，`fail_after.txt` 已刷新为空基线（ADR-466 注记在内）。
- 途中修的 11 处静态断言：首跑全量 11 failed，均为测试字面量匹配旧接线写法（非产品回归），已按新形式逐字更新（接线意图不变），复跑全绿。

## 后续

- 场景噪声门禁自此从基线移除：全量已全绿，`fail_after.txt` 已刷新为空基线（ADR-466 注记在内）；后续轮次以空基线比对，任何失败即新增失败。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问；本轮沿“认领中间态”线收口遗留噪声，不擅自开新方向。52dazi 官方格式 4 个待决策点仍为 backlog。
- 遗留：新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；指标条键盘跟随滚动未做。
