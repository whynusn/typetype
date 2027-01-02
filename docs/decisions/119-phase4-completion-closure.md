# ADR-119: Phase 4 完成宣告——页面层组件化与分发瘦身收口（Phase 4-part48）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4 自 part1（跟打页分段状态条，ADR-072）起，按“页面只留状态、
实例与信号接线，布局与逻辑本体全部落在组件里”的单一约定推进了
47 轮；part46（ADR-117）收口页面层根级具名函数，part47（ADR-118）
收口分发瘦身。本轮不再抽取新子系统：实地审计 Phase 4 的三项既定
范围是否全部落地，把收口不变量固化为自动化门禁，并宣告 Phase 4
完成；未完成或有意不做的项如实列在“不做 / 后续”中，不以宣告掩盖。

## 审计证据（本轮逐项实测，非推断）

### 1. 页面层：6 页 + 主壳只留状态、实例与信号接线

| 页面 | 行数 | 状态 |
|:---|---:|:---|
| ProfilePage.qml | 45 | 四区块编排（其中 ColumnLayout 为页面编排包装，非布局本体） |
| SettingsPage.qml | 56 | 七区块编排 |
| TextLoadHubPage.qml | 625 | 六来源状态 + 17 个 hub 组件实例与接线 |
| TypingPage.qml | 425 | 20 个 Typing* 组件实例与接线（part41 起 516 行 → 425 行） |
| UploadTextPage.qml | 139 | 上传状态、通知与信号接线 |
| WeakCharsPage.qml | 88 | 排序状态、薄弱字模型与接线 |
| Main.qml | 41 | 窗口属性与接线 |

- 全部页面（含 Main.qml）根级具名函数为零，门禁见
  `tests/test_qml_pages_named_functions.py`（ADR-117 口径：4 空格
  缩进的根级 `function`；Connections 内处理器与匿名回调是接线，
  不计入）。
- 跟打页“重做”即本项：TypingMainLayout（part41）承接页面最后的
  内联布局，TypingShortcuts / TypingSignalConnections /
  TypingPaneTextHandler 等 20 个 Typing* 组件承接快捷键、接线、
  pane 生命周期、分片、字帖、工具栏转发等子系统；页面不再持有
  布局本体与 Connections 本体。

### 2. 组件清单：src/qml 下共 96 个 QML 文件

hub 17、typing 35、settings 8、profile 4、weakchars 4、upload 8、
shell 2、components 10、managers 1、pages 6、Main 1。各组件目录
均有 qmldir；注册项不全是既有且有意的形态：部分组件经目录导入
按文件名解析，部分（如 AppNotification）经 `Qt.createComponent`
路径加载，故收口门禁只断言 qmldir 存在与清单下限，不强制逐项
注册——强制注册会把有意的加载形态误判为缺失。

### 3. ADR 序列连续：072–118 共 47 篇无缺口

part1–part47 每轮一篇 ADR，编号 072–118 连续；本篇 119 为收口篇。

### 4. 分发瘦身（本轮重跑清查工具复核，非沿用 part47 数字）

`scripts/packaging_inventory.py` 本轮输出：三个打包任务各 265 个
文件、4.6 MiB、缺失 0 项、包含项无漂移；`resources/` 未进包文件
只剩两份全量字体（32.18 MiB，即子集源）。与 ADR-118 的发版口径
一致：发版数据约 35.5 MiB → 约 4.6 MiB，全部来自字体一项；
Qt 运行时体积不在此口径内，不得用这两个数宣称整包缩减比例。

## 决策

- 宣告 Phase 4 完成：范围 = UI 组件化（页面层）+ 跟打页重做
  （TypingMainLayout 与 typing 子系统）+ 分发瘦身（子集字体发版
  与清单门禁）。后续 UI 工作按新需求立项，不再挂 Phase 4 名下。
- 新增收口门禁 `tests/test_qml_phase4_closure.py`（4 测）：
  页面行数预算（Hub 650 / 跟打 450 / 上传 160 / 薄弱字 100 /
  个人中心 60 / 设置 70 / 主壳 50，均为收口实测 + 宽松余量）、
  组件清单下限（总数 ≥90，各目录下限为收口数 −1）、各组件目录
  有 qmldir、Phase 4 ADR 序列 072–118 连续且 119 存在。超预算的
  功能性改动须先在 ADR 中说明并同步调预算，不能静默超。
- ARCHITECTURE.md 的 QML 目录树段落补 Phase 4 收口小结并指向
  本篇；目录树本身 part1–part47 已逐轮同步，本轮不重写。

## 实测验证（本轮逐项跑过，非推断）

- 新增门禁与目标测试合跑通过（新测试 4 测 + 页面具名函数 +
  打包清单门禁，20 测全过；ruff check / format 通过）。
- ui_probe 冒烟：96 个目标（与 src/qml 下文件数一致），加载失败
  0、绑定环 0、警告 1（Main.qml 离屏 GL 上下文与成员覆盖警告，
  属既有离屏环境噪声，非本轮改动所致——本轮未改任何 QML）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 全量 pytest：28 failed、1814 passed、4 skipped、6 errors
  （合计 1852 测，较 part47 的 1848 测 +4，即本轮新增 4 测且通过）；
  与 part47 基线（26 failed / 1815 passed / 3 errors）逐项比对：
  产品代码失败集完全一致（update_checker / rule_interpreter /
  builtin_default_source / container_adapters 等既有环境性失败），
  增减节点全部在 ui_probe 抖动家族内（scenario / isolation /
  app_run / smoke 警告，part41 与 part46 的 ADR 已记录同类波动，
  本轮 test_every_scenario_passes 由 FAILED 转 ERROR 即属此类），
  无新增产品失败。细节见 hidden_files/full_run_phase4_part48.txt。

## 不做的事（有意不做，勿当成遗漏补做）

- 不把页面状态收敛为状态对象：QML 侧没有既定的状态对象模式，
  为收口发明新模式会破坏 part1–part47 建立的“页面持状态、组件
  持本体”约定；页面 625 行（载文中心）是六来源状态与接线的编排
  规模，不是未抽取的布局本体。
- 不强制 qmldir 逐项注册：见上文第 2 项，目录导入按文件名解析
  与动态创建路径是既有加载形态。
- 不扩大子集字体覆盖面：ADR-118 已定，只有真实 tofu 反馈或真机
  验证能力时再做。
- 不动三仓（open-typing-texts / ott-source-hub）与 main 分支；
  本轮只改 typetype 的 dev/overhaul，提交只留本地。

## 后续

- Phase 4 已完成；下一阶段按新需求立项，不沿用 Phase 4-part 编号。
- 页面行数预算与组件清单下限由 `tests/test_qml_phase4_closure.py`
  长期看守；预算调整必须配 ADR 说明。
