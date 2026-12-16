# ADR-101: Phase 4 载文中心顶部来源切换子系统组件化——抽成 HubSourceSwitcher，页面只留实例与信号接线（Phase 4-part30）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part29（ADR-100）收尾后，TextLoadHubPage 剩余的最后一块
内联逻辑是顶部来源切换：六来源定义（sourceKeys / sourceLabels /
sourceIcons）+ RinUI Segmented 本体 + 切源处理。ADR-100 的「后续」
已点名评估该布局壳是否值得组件化；本轮按同一模式将其整体落地。
此后页面剩余内联区只剩 GridLayout 布局壳、各组件实例及信号接线——
载文中心逻辑本体与顶部切换至此全部组件化。

该子系统只有一处绑定结构陷阱：页面 currentSourceIndex（HubSourceStack
的输入）原先由页面自有 sourceKeys 派生，定义迁入组件后，页面
currentSourceIndex 改为由组件实例的只读 sourceKeys 派生。组件实例
在文件后部声明，但 QML id 解析是文件作用域的，页面属性绑定可前向
引用实例 id（与 customTextLength 前向引用 hubSourceStack 的既有惯例
一致）。切源回路结构与原内联 Segmented 相同：组件 currentIndex 由
页面 currentSourceIndex 绑定供给，切源信号接线写回 currentSource 后
算回同一 subscript，不构成绑定环。

## 决策

- 新增 `src/qml/hub/HubSourceSwitcher.qml`（qmldir 注册 `module hub`，
  与其余载文中心组件同目录；根即原内联 Segmented，非 Item 处理器，
  与 HubRightPanel / HubSourceStack 的可视组件约定一致），行为逐字保留：
  - 六来源键为组件只读属性 `sourceKeys`（顺序 local / repos /
    trainer / wenlai / ai / custom，与原页面一一对应，也是全仓唯一
    定义；HubSourceStack 的 StackLayout 顺序与此一致）；
  - 六 SegmentedItem 文案与图标逐字搬运（sourceLabels / sourceIcons
    不再外露，只服务六 SegmentedItem）；
  - 切源为一路信号 `sourceSelected(string key)`：onCurrentIndexChanged
    守卫与原内联本体一致（越界不发），页面接线执行原本体（写
    root.currentSource）；组件内不读页面属性、不调页面函数、不直引
    桥接与各面板 / 对话框。
- 页面改动只做机械替换：删来源定义与 Segmented 本体，增
  HubSourceSwitcher 实例（currentIndex 绑定供给 + sourceSelected 接线）
  与 currentSourceIndex 的派生改写；GridLayout 壳、各组件实例及信号
  接线不动；页面 API 不变（currentSourceIndex 属性名与 HubSourceStack
  输入不变，readyForLoad 等薄转发函数名不变）。
- 既有测试同步：新增 `tests/test_qml_hub_source_switcher.py`（4 测）：
  组件与 qmldir 注册、六来源键顺序与六 SegmentedItem 文案图标、
  切源守卫与信号发射、组件无页面直引、页面只做实例化与信号接线且
  无来源定义与 Segmented 本体残留；其余载文中心组件测试无需改动
  （test_qml_pages.py 无 Segmented 断言）。

## 不做

- 不动 GridLayout 断点布局与左右栏组件实例；
- 不改来源顺序、文案、图标与切源守卫；
  不碰 TypingPage 与 SettingsPage；不改 components/ 与 typing/ 下
  各面板本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，71 个目标（70 → 71，随 part30 +1），
  加载失败 0、绑定环 0、警告 0；HubSourceSwitcher 与 TextLoadHubPage
  均加载成功且无消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_hub_source_switcher.py 4 测通过；与
  tests/test_qml_pages.py、tests/test_qml_hub_source_stack.py 合跑
  20 项均通过；ruff 新测试文件 check 与 format check 均通过。
- 全量 pytest：26 failed、1737 passed、4 skipped、3 errors（合计
  1770 测，较 part29 合计 1766 测 +4，即本轮新增 4 测）；失败 /
  错误节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：
  无新增失败节点——29 个中 28 个为基线已有节点（更新检查 httpx、
  内置源容器装配、规则解释器、ui_probe 真机 / 场景既有环境性
  失败）；另有 6 个基线节点本轮通过；其余 1 个节点
  tests/ui_probe/test_scenario.py::test_every_scenario_passes 在基线
  中以 ERROR 形态存在、本轮以 FAILED 形态出现，同一节点、同一
  根因（场景装配层 httpx InvalidURL 环境问题，全部 app 模式场景
  装配失败），且在改动前树上复跑同样失败，确证为既有环境性失败
  的形态波动、非本轮引入，故不带红提交成立。
  细节见 hidden_files/full_run_phase4_part30.txt。
- 页面行数 713 → 691 行（删来源定义与 Segmented 本体约 30 行、
  增组件实例与注释约 8 行，净 -22）；组件本身 42 行（含文件头约定注释）。

## 后续

- 载文中心逻辑本体与顶部切换至此全部组件化，页面剩余内联区只剩
  GridLayout 布局壳；下一轮按同一模式评估该布局壳是否值得组件化
  （壳内含左右栏组件实例的 Layout 约束，抽离收益有限），或转入
  分发瘦身（Phase 4 后段）。
