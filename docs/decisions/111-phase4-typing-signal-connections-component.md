# ADR-111: Phase 4 跟打页信号接线收尾——最后两处内联 Connections 抽成 typing/ 组件，页面不再持有接线本体（Phase 4-part40）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part39（ADR-110）收尾主壳时已点名：跟打页
（TypingPage，539 行）与载文中心页（691 行）的剩余内联为核心本体，
留待后段评估。本轮评估跟打页后确认：页面的逻辑子系统此前已全部
组件化（part1–part15），页面仅剩两处内联 Connections 本体未抽取——
载文结果六路转发与跟打结束 / 历史两路转发；其余皆为组件实例、
信号接线与布局编排。两处接线是页面持有的最后一批“本体”，抽取后
页面不再持有任何 Connections 块，跟打页的组件化在接线层正式收口；
布局编排（ColumnLayout 主体）仍是页面核心本体，留待后段评估，
不在本轮混做。

两处接线的守卫语义不同，不可合并（与 TypingBridgeSync 的 part14
结论同理），且各有一处必须逐字保留的陷阱语义：
- 载文结果接线无开关：载文结果必须始终处理，不守卫 active——
  否则异步载文完成时若页面恰好非活跃（如窗口管理器短暂失焦），
  textLoaded 信号被静默丢弃，readOnly 卡在 true；
- 结束 / 历史接线守卫 active：typingEnded / historyRecordUpdated
  来自后台定时器，守卫防止旧实例重复弹窗。

## 决策

- 新增 `src/qml/typing/TypingSignalConnections.qml`（qmldir 注册
  `module typing`，根为 Item），行为逐字保留：两处 Connections
  整体迁入，八路桥接处理器只发转发信号，不直引 appBridge /
  typingPage / 各处理器 / pane，动作执行一律在页面接线（与
  TypingBridgeSync、HubFederatedSync 的接线组件惯例一致）；
  载文结果块无 enabled 开关、结束 / 历史块 `enabled: root.active`，
  两块的 target 均为组件的 bridge 属性（页面以 `bridge: appBridge`
  供给，`active: typingPage.active` 供给开关）。
- 唯一改名：桥接 `localArticleSegmentLoadFailed` 在组件内转发为
  `localSegmentLoadFailed`（与组件其余短信号名一致），页面接线
  同步改名；其余七路信号名与桥接信号名同名（处理器函数名由桥接
  信号名决定，转发信号以 `root.` 前缀区分，不冲突）。
- 原页面以 Item 包裹载文 Connections，是为避免 Qt 在页面层级误报
  Window.window 警告；组件根即 Item，不再需要额外包裹层，该
  包裹随抽取删除（组件内无 Window.window 引用，符合
  `tools/ui_probe/lint.py` 静态门禁）。
- TypingPage 由 539 行缩为 516 行：两处接线块替换为组件实例与
  八路信号接线（结束接线的分片结果收集与判定委托体逐字保留在
  接线内）；三处注释同步——载文处理节、历史记录节的守卫归属改
  指组件，原第二接线块位置只留指向实例的短注。
- 测试契约同步迁移：新增 tests/test_qml_typing_signal_connections.py
  （组件与 qmldir 注册、两处守卫与八路转发、页面实例与接线、
  页面零 Connections 块与零残留处理器）；三份既有测试的桥接处理
  函数断言从页面改指组件（load_result、history、ended 各一处），
  其余断言（分发标题映射、接线动作、分支判定归属）不变。

## 不做

- 不改八路转发的守卫语义、失败 kind 区分、AI 局部文本的加载中
  守卫（仍在 TypingLoadResultHandler 内判定）、结束接线的分片
  结果收集顺序与判定委托；
- 不改 TypingLoadResultHandler / TypingHistoryHandler /
  TypingEndedHandler 三组件本体与各自的信号接线；
- 不碰跟打页布局编排（ColumnLayout 主体）与载文中心页——二者
  仍是核心本体，留待 Phase 4 后段评估。

## 验证

- ui_probe 冒烟：89 个目标（88 → 89，新组件 +1），加载失败 0、
  绑定环 0、警告 0。
- `tools/ui_probe/lint.py` 全树扫描：退出 0（新组件 Connections
  不引用 Window.window，符合静态门禁）。
- 新增 tests/test_qml_typing_signal_connections.py 3 测；与
  load_result、history、ended、bridge_sync、cursor_sync、pages
  合跑 29 项均通过；ruff 新测试文件与三份改动测试文件 check
  与 format check 均通过。
- 全量 pytest：26 failed、1781 passed、4 skipped、3 errors（合计
  1814 测，较 part39 合计 1811 测 +3，即本轮新增 3 测）；失败节点
  26 个中 25 个属于 fail_after.txt 基线 34 个，剩余 1 个
  test_every_scenario_passes 为基线内同一节点由 ERROR 翻转为
  FAILED，且 stash 对照（无本轮改动）同样失败，失败原因为全部
  13 个场景装配期 InvalidURL 环境问题，与本轮改动无关；另有 9
  个基线节点本轮未复现（ui_probe 环境敏感节点的显隐波动，
  非新回归）。细节见 hidden_files/fail_run_part40.txt。

## 后续

- 跟打页接线层收口；Phase 4 下一轮评估跟打页布局编排或载文中心
  核心本体，二者不在同一轮内混做。
