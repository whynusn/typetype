# ADR-432: HCI H8——文案大白话（术语对照表全仓统一替换 + 错误文案重写）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端开源文库交互面（QML 展示层 + `SourceBadges.js`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H8（S-08，修 H-10，附带 H-13、H-24 的文案部分，P1）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现行话直接面向用户（H-10，P1）：「待确认信任（脚本源暂不
启用）」「仅 `raw.githubusercontent.com` 地址可钉扎」「L0 静态实例 /
L1 声明式规则」「跟随来源声明」「ott-instance」等术语没有任何大白话
解释，用户要先懂术语才能操作；超时与失败文案笼统（H-13，P2）：联邦
载文 45 秒超时只报一句「载文超时，请检查网络后重试」，注册表加载失败
把三个原因并列，不告诉用户先查哪一个、能不能点哪里重试；源详情信息
过载且术语未译（H-24 的文案部分，P2）。

设计文档 S-08 的做法是建一张“术语 → 人话”对照表，全仓统一替换用户
可见文案；后端错误原文只改 QML 展示层的转述，不改后端信号原文（附录
待核实项 4：哪些测试断言了后端错误原文——断言了的只改展示层）。

## 已核实（设计文档附录待核实项 4 至此闭环）

- **断言后端错误原文的测试**（2026-11-16 本轮实核，全仓 grep）：
  - `tests/test_registry_adapter.py:392` 断言后端源状态 message 含
    “缓存快照”；`:454` 断言总刷新全部失败的报错含“缓存快照”——后端
    `registry_adapter.py:907` 的“刷新失败（网络不可达或源不可用），
    当前显示的是缓存快照”**不能改**。
  - `tests/test_qml_hub_federated_sync.py:148` 断言页面接线写状态消息
    的 QML 原文 `qsTr("源刷新失败，正在显示缓存快照：%1")`——这是 QML
    展示层字符串，随本次文案替换同步更新（不是后端信号）。
  - `tests/test_qml_hub_load_dispatcher.py:189` 断言页面超时文案 QML
    原文——同为展示层，随本次替换同步更新。
  - 没有任何测试断言 `registry_adapter.py:426` 的“注册表索引加载失败
    （网络不可达、索引无效或签名不通过）”与 `:200` 的钉扎提示原文，
    但 S-08 约束仍要求后端信号原文不动——本阶段一律只改 QML 展示层，
    由新契约测试 `tests/test_qml_hci_h8_plain_language.py` 锁死。
- **生产路径的失败消息带 BaseWorker 前缀**（2026-11-16 真机截图实测
  发现）：`refreshRegistryIndex` 的 worker 以
  `error_prefix="加载注册表索引失败"` 构造，`failed` 信号实际发出的是
  `"加载注册表索引失败：<后端原文>"`，不是后端原文本身。`_plainRegistryError`
  若按全等匹配，在生产路径上永远命中不了——首版实现正是这个错误，
  截图驱动 40 秒等不到“注册表打不开”才暴露；修复为子串匹配
  （`indexOf`）。`_plainSourceStatusMessage` 同理按子串匹配（源级 worker
  失败路径可能带 `error_prefix` 前缀）。契约测试锁死两处均为 `indexOf`
  匹配。
  行早已是“还没确认信任：这个订阅里的脚本类文本暂时打不开，确认后
  就能用”（ADR-426），本阶段核实后不重复改，只在契约测试里断言在位。
- **发现页「刷新」按钮在错误态仍可点**：`HubRegistryDiscoveryDialog.qml`
  头部「刷新」按钮平时就在，`enabled` 只看 `bridge !== null && !_loading`，
  因此注册表打不开的转述文案里写“点「刷新」再试一次”是可操作的
  （不是空头指引）。H-13 提到的“发现页失败时只有「刷新」按钮可作重试，
  未标明是重试”是 H-22（S-10，H10）的改名范围，本阶段不动按钮文案。

## 决定

对照表定稿（设计文档 S-08 表格原文，落地时个别长句按布局拆成“行内短句 +
悬停/下方完整解释”，见第 6–8 条）：

1. **tier 标签**（`SourceBadges.js` `tierLabel()`，单一事实源地位不动，
   改它一处全仓同步）：`L0 静态实例` → `静态文本`、`L1 声明式规则` →
   `规则抓取`、`L2 桥接` → `在线接口`、`L3 签名脚本` → `脚本（需签名）`。
   短标签 `tierShort()` 的 `L0`–`L3` 是组头徽章的紧凑代号，本阶段不
   动（对照表只列长标签；短徽章是否也换人话留待 H10/H11 复核）。
2. **刷新频率**（`SourceInfoDialog.qml:277`）：`跟随来源声明` →
   `按这个源自己定的频率`。ComboBox 选项只留短句；对照表括号里的
   “（每小时/每天/每周，见下方说明）”由该行下方已有的说明文字承担
   （“仅手动 = 只在组头点刷新；每小时/每天/每周会在到期时后台自动
   检查”），不重复写。
3. **不可钉扎提示**（`RepoConfigDialog.qml:477`）：`该订阅地址不支持
   tag 钉扎（仅 raw.githubusercontent.com 地址可钉扎）。` →
   `只有地址是 raw.githubusercontent.com 开头的订阅才能钉版本，你这个
   订阅的地址不是这种，所以钉不了。`
4. **载文超时**（`TextLoadHubPage.qml:134`）：`载文超时，请检查网络后
   重试` → `载入超过 45 秒没回来，可能是网络慢或源没响应。已回到列表，
   你可以点组头「刷新该源」再试`。
5. **注册表加载失败**（`HubRegistryDiscoveryDialog.qml`，展示层转述）：
   新增 `_plainRegistryError(message)`——后端原文
   `注册表索引加载失败（网络不可达、索引无效或签名不通过）` 与空消息
   均转述为 `注册表打不开。先检查网络；网络没问题就点「刷新」再试一次；
   反复失败可能是注册表本身有问题，稍后再试`；未知文案原样透传，不把
   未来的后端消息吞掉。`onRegistryIndexFailed` 改走该函数；原后备
   `qsTr("注册表索引加载失败")` 随之消失。
6. **源级刷新失败 chip**（`RepoEntriesPanel.qml:459`）：`刷新失败 · 显示
   缓存` → chip 只留短句 `这次没刷到新内容`（chip 在组头行内，长句会
   挤占刷新/详情按钮），完整解释 `这次没刷到新内容，下面是上次缓存的
   旧内容` 放悬停提示。新增 `_plainSourceStatusMessage(message)`：
   后端原文 `刷新失败（网络不可达或源不可用），当前显示的是缓存快照`
   与空消息均转述为完整解释；未知文案原样透传。
7. **源刷新失败状态消息**（`TextLoadHubPage.qml:636`，与 chip 同族措辞
   统一）：`源刷新失败，正在显示缓存快照：%1` → `这次没刷到新内容，
   正在显示上次缓存的旧内容：%1`（`%1` 仍为 authority 原样透传，只
   换措辞）。
8. **发现页状态与背书**（`HubRegistryDiscoveryDialog.qml`，同页同术语
   统一措辞；页头说明早已写“有人推荐这个 Hub”）：`未维护` → 行内短句
   `很久没更新` + 悬停提示 `内容还能用，但可能过时`；`背书 %1 个` →
   `被 %1 个 Hub 推荐`；`背书最多` → `推荐最多`；`由 %1 背书` →
   `由 %1 推荐`；`%1 条背书未通过验证，已忽略` → `%1 条推荐未通过验证，
   已忽略`。后端字段名（`endorsements` / `endorsed_by` /
   `endorsements_invalid`）与排序键 `_sortMode: "endorsements"` 是
   代码标识，不动。
9. **契约测试**（`tests/test_qml_hci_h8_plain_language.py`，新增 3 则）：
   - 黑名单扫描：抽取 8 个交互面文件的全部 `qsTr("...")` 字面量，
     断言不含 `TOFU` / `manifest` / `ott-instance` / `ott-rule` /
     `ott-bridge` / `ott-script` / `待确认信任` / `L0 静态实例` /
     `L1 声明式规则` / `L2 桥接` / `L3 签名脚本` / `跟随来源声明` /
     `注册表索引加载失败` / `载文超时` / `刷新失败 · 显示缓存` /
     `上次刷新失败` / `缓存快照` / `未维护` / `背书`。
   - 人话逐项在位：对照表右列 9 行（含 H2 已落地的第 1 行）逐一断言。
   - 后端信号锁死：`registry_adapter.py` 两条后端原文仍在；QML 必须
     以 `_plainRegistryError` / `_plainSourceStatusMessage` 映射函数
     转述，而不是改后端。
   另同步更新 3 处旧文案断言：`test_qml_hub_load_dispatcher.py:189`
   （超时）、`test_qml_hub_federated_sync.py:148`（源刷新失败状态消息）、
   `test_qml_hub_registry_discovery_dialog.py:76/80/209`（背书 → 推荐）。

## 不做的事

- 不改任何后端信号原文（`registry_adapter.py:200/426/907` 等）与信任
  判定、许可白名单；不改 `SourceBadges.js` 作为文案单一事实源的地位
  （只改 `tierLabel` 的返回值）。
- 不改后端字段名与排序键（`endorsements` 等是代码标识，不是用户文案）。
- 不动“钉扎”一词本身（`版本钉扎` / `钉扎到该 tag` / `请输入要钉扎的
  tag`）：对照表只列了不可钉扎那句；用户经 H7 的说明文字已能理解
  “钉扎 = 钉住某个版本”，本阶段不扩大 sweep。
- 不动 `NetworkSection.qml:91` 的 `ott-script` 设置项文案（设置页，不在
  S-08 审计的开源文库交互面内；若以后要扫设置页文案，另起一轮）。
- 不做 H9 的键盘可达性与 H10/H11 的 polish（搜索清除、目标放大、加载
  骨架、Toast 去向等），各按阶段顺序。

## 未决 / 已知缺口

- **组头徽章的 `L0`–`L3` 短标签未换**：`tierShort()` 仍返回 `L0`–`L3`
  （目前仅定义，未在 QML 引用；`SourceInfoDialog` 只用长标签）。
  若以后组头徽章启用短标签，需同步换成人话短词，见本 ADR 决定第 1 条。
- **目录预览在真机上不渲染（既有缺陷，独立于 H8，另起里程碑修）**：
  见 ADR-426「未决 / 已知缺口」。
- **「已下架」与「正常」状态短句未动**：对照表未列这两项；「已下架」
  本身已是大白话，「正常」无歧义。

## 验证

- 目标测试 29 passed（新契约 3 则 + `test_qml_hub_load_dispatcher.py` +
  `test_qml_hub_registry_discovery_dialog.py` +
  `test_qml_hub_federated_sync.py` + `test_qml_subscriptions_trust_guide.py`）。
- `ruff check` / `ruff format --check`：改动的 Python 测试文件全过
  （`test_qml_hub_load_dispatcher.py` 的长断言由 `ruff format` 折行，
  改动前该文件格式本已通过）。
- ui-probe（`tests/ui_probe/`）：18 passed / 1 failed / 3 errors——失败
  项全是 app 模式场景装配阶段的 `InvalidURL: Invalid port: ':1]'`
  （沙箱代理环境问题）与 `test_app_run.py` / `test_isolation.py` 的
  3 个 ERROR，与 H3/H7 轮次记录的既有模式完全一致，与 H8 无关。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，
  `full_run_h8.txt`）：6098 passed / 26 failed / 3 errors；基线 34 节点
  逐项比对新增失败 0（见下文“基线比对”一节）。通过数较 H7（6095）+3，
  即本阶段新增的 3 则契约测试。另：单独跑 `tests/ui_probe/` 时
  `test_every_scenario_passes` 失败——失败项全在 app 模式场景的装配阶段
  （`InvalidURL: Invalid port: ':1]'`，沙箱代理环境问题）与
  `test_app_run.py` / `test_isolation.py` 的 3 个 ERROR，同 H3/H7 轮次
  记录的既有模式；与 H8 无关。
- 真机截图（`hidden_files/screenshots/h8/`，离屏，零网络）：两张——
  发现页注册表打不开的转述文案在位（`h8-discovery-error.png`）；
  管理弹窗不可钉扎提示换成人话（`h8-pin-plain.png`）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，
  既有）/ 0 错误，与 H1–H7 持平。

## 基线比对

- 全量第二轮（修复两处新增失败后重跑，`full_run_h8.txt`）：
  6098 passed / 26 failed / 3 errors；失败集与 `fail_after.txt`
  （34 节点）逐项比对，**新增失败 0**——26 个失败节点全部为基线既有项
  （内置默认源 3、容器装配 2、规则解释器深度守卫 2、更新检查器 18、
  ui-probe 场景装配 1）；8 个基线环境节点本轮未复现（ui-probe
  `test_app_run` / `test_isolation` / `test_qml_smoke` /
  `test_scenario` 自检类，与 H4/H5/H6/H7 同款既有环境性波动）。
- 首轮全量曾多出 2 个新增失败，均已修复（不是基线漂移）：
  ① `test_qml_hub_repo_pinning_dialogs::test_repo_config_dialog_has_pinning_controls`
  断言旧提示“不支持 tag 钉扎”——H8 已把该句换成人话，测试同步更新
  为断言新句；② `test_qml_phase4_closure::test_page_line_budgets`——
  `TextLoadHubPage.qml` 因两处各加 2 行注释超预算（651 → 655），
  本阶段是纯文案替换，不应涨行数：删掉 4 行新增注释（理据见本 ADR），
  页面回到 651 行，预算不动。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H7 句后追加 H8 一句（文案大白话已落地）。
- `docs/decisions/README.md`：索引补 ADR-432 一行。
- `CHANGELOG.md`：[Unreleased] Added 补 H8 条目。
- HCI 阶段 H8 已完成；下一阶段 H9（键盘可达性，ADR-433）。
- 附录待核实项 4（哪些测试断言了后端错误原文）已闭环：后端两条原文
  由 `test_registry_adapter.py:392/454` 与新契约测试共同锁死；展示层
  只转述、不改信号。
