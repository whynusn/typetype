# ADR-417: D2-part2 订阅管理 UI 钉扎控件（D2 收口）

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

> 日期：2026-11-12 ｜ 状态：已接受 ｜ 范围：typetype `Bridge.setRepoPinnedRef` / `RepoConfigDialog` / `SubscriptionsDialog` / ui-probe 场景

## 背景

D2-part1（ADR-416）落了钉扎后端：纯核心校验、配置字段、钉扎拉取与
分槽缓存、摘要透传、`RegistryAdapter.setRepoPinnedRef`。但 QML 调不
到它——`Bridge` 没有同名槽位，订阅管理 UI 也没有任何钉扎入口：
用户没法在客户端看到某订阅钉在哪个 tag，更没法点“更新到新 tag”。
本轮补齐 UI 层，D2 收口。

## 决定

### 1. Bridge 槽位：薄转发，不另立逻辑

- `Bridge.setRepoPinnedRef(url, ref)`（`@Slot(str, str)`）：只转发给
  `RegistryAdapter.setRepoPinnedRef`，与 `setRepoEnabled` / `removeRepo`
  同一形态。空 ref = 清除钉扎；非法 ref / 地址不支持钉扎时适配器
  经 `reposLoadFailed` 报错（Bridge 已转发该信号，见 `bridge.py`
  信号接线），不返回值——QML 不靠返回值判定成败。
- `docs/reference/bridge-slots.md` 的 `setRepoPinnedRef` 行早在
  part1 已登记（当时只落了适配器槽位），本轮把说明补为“Bridge 槽位
  + UI 入口，D2-part2”。

### 2. RepoConfigDialog：钉扎的唯一写入口

- 展示：标题行右侧显示当前钉扎状态——已钉扎显示 `已钉扎 @<ref>`，
  未钉扎显示 `跟随默认分支`；取值只读 `root._repo.pinned_ref`
  （联邦摘要透传，part1 已落）。
- 可钉扎判定：`_pinnable` = 订阅 URL 以
  `https://raw.githubusercontent.com/` 开头（与 `ott_sdk.pinning`
  同一口径，ADR-416）。可钉扎才给输入框；不可钉扎（Pages /
  其它 http(s) / `file://`）只显示一行说明，不给输入框——后端
  `set_source_repo_pinned_ref` 同样拒绝，双层把关。
- 控件：输入框（`pinRefField`，`placeholderText` 为“输入 tag，如
  v1.2.3”，回车即提交）+ 钉扎按钮（`pinRefApplyButton`，未钉扎时
  文案“钉扎到该 tag”，已钉扎时文案“更新到该 tag”——这就是设计
  文档的“更新到新 tag”入口：改钉即更新，可随时钉回旧 tag）+
  清除钉扎按钮（`pinRefClearButton`，仅已钉扎时显示，flat 样式）。
- 失败反馈：`Connections.onReposLoadFailed` 回写 `_pinError`，以
  `systemCriticalColor` 显示在钉扎区内；成功时适配器刷新摘要，
  `_setRepo` 随之清除失败文案。空输入本地拦截（“请输入要钉扎的
  tag”），不调后端。
- 输入框与摘要回写互不打断：`_setRepo` 把输入框同步为当前钉扎值，
  但用户正在输入（`activeFocus`）时不覆盖，避免后台刷新打断编辑
  （与 Switch 的 `_syncingSwitch` 守卫同一思路）。
- 对话框高度上限由 420 放到 540：钉扎区约 120px，旧高度会在小窗
  口下裁掉危险区。

### 3. SubscriptionsDialog：列表只展示，不写

- 每行在 trust 徽章旁加钉扎徽章（`subscriptionPinBadge`），有钉扎
  才显示，文案 `钉扎 @<ref>`；行属性新增 `pinnedRef`
  （`modelData.pinned_ref || ""`），供 ui-probe 按行断言。
- 列表不设改钉控件：改钉仍走每行「管理」进 RepoConfigDialog，
  保持“列表只读展示、弹窗集中写”的分工。
- 既有 `statusText` / `statusLevel` 单一事实源不动：钉扎徽章是
  独立 Text，不并入状态文案，场景对状态的既有断言不受影响。

### 4. 验收与回归

- 真机场景 `app-open-library-subscriptions` 增加 4 步：打开已禁用
  `file://` 订阅的管理弹窗 → 断言“不支持 tag 钉扎”提示出现 →
  Escape 关闭 → 等待动画收尾。`file://` 订阅是最容易拿到的不可钉
  扎用例；可钉扎的 `raw.githubusercontent.com` 地址需联网，离线
  场景不覆盖，改由静态接口测试 + 适配器测试覆盖。
- 静态接口测试 `tests/test_qml_hub_repo_pinning_dialogs.py`（4 项）：
  Bridge 槽位存在且转发、RepoConfigDialog 控件与失败回写齐全、
  SubscriptionsDialog 徽章与行属性、场景覆盖不可钉扎分支。
- Bridge 转发测试 `tests/test_backend.py`：钉扎写盘、非法 ref 不写
  盘（保持旧值）、空 ref 清除钉扎。
- 镜像 fallback 与钉扎组合的验收（“断一个镜像仍可用”）已由 part1
  的 `test_pinned_fetch_jsdelivr_fallback_keeps_pin` 覆盖：主地址
  失败时 jsDelivr 降级由钉扎后 URL 派生（`@<ref>`），本轮不再重复。
- 回归比对：全量测试失败集与 Phase 133 run2 基线
  （`hidden_files/fail_after.txt`）逐项一致，新增失败 0；真机场景
  12/13 步通过，唯一失败的“全程无新增 QML 噪声”在基线（未改动前）
  同样失败，10 条警告全部来自 TypingPage / TextLoadHubPage /
  HubMainLayout 的既有参数注入 deprecation，与本轮改动无关。

## 后果

- D2 收口：订阅两个 hub、钉扎旧 tag、断一个镜像仍可用的验收链
  完整——后端（part1）+ UI 入口（part2）+ 场景/静态测试。
- 下轮 D3 背书机制：endorsement 文件格式 + 验签 + 注册表聚合 +
  客户端展示背书数。
