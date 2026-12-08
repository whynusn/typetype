# ADR-097: Phase 4 载文中心右侧面板组件化——抽成 HubRightPanel，页面不再持有右栏内联块（Phase 4-part26）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part25（ADR-096）收尾后，TextLoadHubPage 仍留有最后一块
大体量内联区：右侧 Frame（标题行 HubHeaderBar + 分隔线 + 信息卡
TextInfoCard + 分片设置 SliceSettingsPanel + 达标设置
SliceCriteriaPanel + 底部撑满 + 操作区 HubActionBar，约 110 行），
以及散落在页面各处的面板直引：偏好加载写 sliceCriteriaPanel、
启动编排读 sliceSettingsPanel / sliceCriteriaPanel、就绪判定读
sliceCriteriaPanel.validationMessage。ADR-096 后续已点名右栏切片
面板区为下一候选；本轮按同一模式把右栏整体（不只是切片面板区）
一次落地，右栏至此全部组件化——此前 part22/part23 已抽出的
HubActionBar / HubHeaderBar 不再由页面直接实例化，改为由
HubRightPanel 持有并转发信号。

右栏自包含程度高：标题行与操作区此前已是组件，信息卡与两块
设置面板均为纯展示 / 纯输入面板；页面侧的动作（打开文章管理
对话框、按来源分派刷新、继续上次进度、载入跟打）全部是信号
接线体，不属于面板本职。唯一需要特殊处理的是两类直引，见决策。

## 决策

- 新增 `src/qml/hub/HubRightPanel.qml`（qmldir 注册 `module hub`，
  与其余载文中心组件同目录；根类型即原内联 Frame，radius 6 /
  hoverable false / padding 12、内层 ColumnLayout spacing 10 逐字
  保留，页面侧实例以原内联 Frame 的 Layout.*（fillWidth /
  fillHeight）与 visible（isListSource）承接 GridLayout 外层布局），
  行为逐字保留：
  - 输入（页面以绑定供给，组件内不读 TextSourceBehaviors、不调
    页面函数、不直引桥接与对话框；能力位与选中状态由页面查
    SrcBehav / selectedItem 后以布尔值传入，与 part22/part23 的
    约定一致）：`title`（页面以 root.itemDisplayTitle() 供给，
    标题行与信息卡同取此值）；`infoTextId` / `infoCharCount` /
    `infoContent`（信息卡三路，页面以 itemDisplayId() /
    itemDisplayCharCount() / itemDisplayContent() 供给）；
    `infoVisible`（信息卡可见性，页面按原内联条件供给：
    supportsPreview 且 custom 靠自定义字数、其余靠是否选中，
    组件内不算）；`supportsEdit` / `hasSelected` /
    `selectedIsBundled`（标题行编辑能力）；`errorMessage` /
    `statusMessage` / `currentSource` / `supportsRefresh` /
    `supportsProgress` / `currentSourceLoading` / `canContinue` /
    `federatedContentLoading` / `readyForLoad`（操作区输入，与
    part22 的 HubActionBar 输入一一对应，原样转发）；
  - 面板属性转发（页面原先直读面板 id，面板迁入组件后 id 不再
    对外可见，故以属性别名转发，绑定链仍为直接 QML 属性读取，
    不经 JS 库函数指针——见 AGENTS.md「QML 绑定的依赖不能经由
    .pragma library 的函数指针读取」陷阱）：分片设置
    `sliceSize` / `startSlice` / `totalSlices`（只读）/
    `fullShuffleChecked`；达标设置 `conditionChecked` /
    `keyStrokeMinValue` / `speedMinValue` / `accuracyMinValue` /
    `passCountMinValue` / `onFailActionValue` /
    `autoDecreaseEnabled` / `keyStrokeDecreaseValue` /
    `speedDecreaseValue` / `accuracyDecreaseValue` /
    `advanceModeValue`；只读校验文案 `validationMessage`
    （页面 readyForLoad 取反用；validationMessage 不依赖
    readyForLoad 输入，无绑定环）；
  - 分片开关特殊处理（不用别名）：`sliceModeChecked` 为组件自有
    属性（默认 true，与页面原默认值一致），内层
    SliceSettingsPanel 以原页面模式双向同步
    （sliceModeChecked: root.sliceModeChecked，
    onSliceModeCheckedChanged: root.sliceModeChecked = ...）；
    页面侧只以 onSliceModeCheckedChanged 处理器把组件值镜像回
    页面 root.sliceModeChecked，绝不能再写
    sliceModeChecked: root.sliceModeChecked 绑定——内层复选框改值
    时对绑定属性的赋值会打断页面供给的绑定，组件值与页面值此后
    分叉，HubLaunchHandler 读到的页面开关将是陈旧值；页面
    root.sliceModeChecked 除本镜像外无其他写入方，故镜像不构成
    回路；
  - 分发信号五路（页面接线执行原内联 onClicked 本体，时序与守卫
    不变）：标题行 `renameRequested` / `deleteRequested`（页面
    接线打开对应文章管理对话框）；操作区 `refreshRequested` /
    `continueRequested` / `launchRequested`（页面接线：刷新按来源
    分派 repos 全量换新或 loadCurrentSource、继续走
    continueLastProgress、载入走 hubLaunchHandler.launch()）。
- 页面改动只做机械替换：删内联 Frame 右栏，增组件实例与五路信号
  接线；偏好加载、启动编排、就绪判定全部改走 hubRightPanel.*
  转发属性；选择与展示函数、启动编排、桥接与联邦接线、对话框区、
  左栏来源栈不动。
- 至此 TextLoadHubPage 不再持有任何右栏面板实例：
  hubHeaderBar / textInfoCard / sliceSettingsPanel /
  sliceCriteriaPanel / hubActionBar / rightPanel 均只存在于
  HubRightPanel 内；页面剩余内联区只剩顶部 Segmented、GridLayout
  壳、对话框与接线组件实例、选择与展示函数。
- 既有测试同步：新增 `tests/test_qml_hub_right_panel.py`（6 测）：
  组件与 qmldir 注册、根 Frame 与内层五块、输入与五路信号、
  别名转发与分片开关镜像规则、无页面直引约束、页面只做实例化
  与接线且无内联面板残留；
  `tests/test_qml_hub_header_bar.py` 与
  `tests/test_qml_hub_action_bar.py` 同步页面断言：标题行 /
  操作区的唯一实例现位于 HubRightPanel 内，页面只实例化
  HubRightPanel 并转发信号；
  `tests/test_qml_hub_launch_handler.py` 同步启动编排绑定断言：
  分片参数改走 hubRightPanel.*；
  `tests/test_qml_pages.py` 的桥接契约测试同步尾部断言：
  SliceCriteriaPanel / TextInfoCard 现位于 HubRightPanel 内。
- qmllint 说明：脱离 RinUI import 路径的裸 qmllint 调用曾对新
  组件报 advanceModeValue 别名环与 Frame 继承环，均为未解析
  import 下的误报——真实 Qt 加载（ui_probe 冒烟）中 HubRightPanel
  与页面均 0 错误 0 警告，别名链（含 advanceModeValue 经
  SliceCriteriaPanel 到 RinUI ComboBox currentValue 的两层别名）
  正常工作；判定以冒烟为准，不以裸 qmllint 为准。

## 不做

- 不动选择与展示函数本体（selectListItem / itemDisplay* /
  checkProgress / continueLastProgress 本体，仍在页面；本轮只改
  它们读面板的方式，不改逻辑）；
- 不动顶部来源切换 Segmented 与 GridLayout 断点布局；
- 不改守卫与时序：信息卡可见性条件、分片开关双向同步、刷新
  的 repos 防卫分支、联邦 Busy 与就绪判定、达标面板随开关显隐
  均不变；不碰 TypingPage 与 SettingsPage；不改 components/ 与
  typing/ 下各面板本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），67 个
  目标（66 → 67，随 part26 +1），加载失败 0、绑定环 0、警告 0；
  HubRightPanel 与 TextLoadHubPage 均加载成功且无消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_hub_right_panel.py 6 测通过；与
  tests/test_qml_pages.py、tests/test_qml_hub_header_bar.py、
  tests/test_qml_hub_action_bar.py、tests/test_qml_hub_launch_handler.py
  等载文中心组件测试合跑通过；ruff 新测试文件与同步文件 check
  与 format check 均通过。
- 全量 pytest：26 failed、1713 passed、4 skipped、3 errors（合计
  1746 测，较 part25 合计 1740 测 +6，即本轮新增 6 测）；失败 /
  错误节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：
  无新增失败节点，29 个全部是基线已有节点（更新检查 httpx、
  内置源、容器装配、规则解释器、ui_probe 真机 / 场景 InvalidURL
  既有环境性失败；test_every_scenario_passes 基线记 ERROR、本轮
  记 FAILED，同一节点）；另有 5 个基线节点本轮通过，故无新增
  失败，不带红提交成立。细节见
  hidden_files/full_run_phase4_part26.txt。
- 页面行数 795 → 740 行（删内联右栏约 110 行，增组件实例与接线
  约 55 行）；组件本身约 190 行（含文件头约定注释）。

## 后续

- 载文中心剩余大块：选择与展示函数本体（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress）；下一轮按
  同一模式评估该完整子系统，或转入分发瘦身（Phase 4 后段）。
