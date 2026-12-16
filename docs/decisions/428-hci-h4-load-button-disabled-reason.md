# ADR-428: HCI H4——「载入跟打」禁用原因（状态文案常驻未就绪原因 + 按钮悬停说明）

<!-- 状态: accepted | 决策日期: 2026-11-16 | 最后验证: 2026-11-16 -->

> 日期：2026-11-16 ｜ 状态：已接受 ｜ 范围：typetype 客户端（`HubActionBar` / `HubRightPanel`）
> 前置：HCI 优化设计 `~/workspace/goals/typetype-ott/files/hci-open-library-design.md` §5 阶段 H4（S-04，修 H-04，P1）；用户 2026-11-16 确认按 H1–H11 顺序推进。

## 背景

HCI 审计发现「载入跟打」按钮灰掉时没有任何原因（H-04，P1）：
`enabled` 取 `readyForLoad && !federatedContentLoading`，无 ToolTip、
无禁用原因文案；未选中条目时按钮灰掉，用户不知道缺的是“先选
一条文本”。更糟的是同一时刻状态文案区也是空的——`errorMessage`
与 `statusMessage` 皆空时 Text 直接隐藏，右栏底部只剩一个灰按钮，
用户没有任何下一步。

## 已核实

- **校验文案已是大白话，无需重写**：`readyForLoad` 里的校验一路
  只取 `SliceCriteriaPanel.validationMessage`（击键/速度/键准/
  达标次数阈值越界四则，如「击键阈值必须在 0 到 999 之间」），
  本身已是 plain 中文。设计文档 S-04 的例子「每段字数不能超过
  全文字数」指的是分片尺寸校验——当前 `readyForLoad` 不含这路
  校验（`SliceSettingsPanel` 无 validationMessage），故本阶段
  不引入新校验文案，只透传既有校验文案；分片尺寸校验如后续
  立项，另起 ADR。
- **禁用态按钮收不到 hover（Qt 既有限制）**：禁用控件不产 hover
  事件，`ToolTip { visible: parent.hovered }` 直接挂在禁用按钮
  上永远不出现（仓库既有 8 处同款写法全挂在可用按钮上）。故
  悬停说明必须由覆盖层提供，见决定 4；覆盖层 MouseArea 的
  `visible` 与 tooltip 文案绑定由场景断言（覆盖层可见性）+
  静态契约测试（文案绑定）双重覆盖，tooltip 本体是 Popup、
  不在 ui-probe 可视树里，场景定位不到（实测）。

## 前置修复：本地/练单器点选从未落到页面（Phase 4-part45 遗留，P0）

H4 验收要求“选中后原因句消失、按钮高亮可点”；真机验证时发现
这条在本地/练单器来源上**根本走不通**，与 H4 本身无关：

- **现象**：点本地条目后标题、预览、状态文案（「已选择：X」）
  全对，唯独「载入跟打」永灰；`loadHint` 仍是未选中句。离屏
  真机实测：点选后 `page.selectedItem` 仍为 `null`，而
  `hubSelection.selectedItem` 已是该条目。
- **根因**：Phase 4-part45（2026-10-31，`8280a67`）把选择改为
  信号入口时，`onSelectionApplied` 接线写在了
  `HubSelectionHandler` 实例块内；接线里的裸名 `selectedItem =
  selected` / `previewContent = ""` 按 QML 作用域命中组件自身
  的同名属性（组件以绑定从页面取这两个值），赋值只改组件属性
  并打断其绑定，页面的 `selectedItem` 永远是 `null`。`canLoad()`
  读的是页面 `selectedItem`，故本地/练单器来源的按钮永不可点；
  开源文库走 `root.selectedItem = entry` 直接赋值，不受影响；
  `errorMessage` / `hasProgress` 组件上没有，裸名本就落到页面，
  不受影响。`HubSelectionHandler.qml` 文件头自述“页面写
  selectedItem”是正确意图，实现写错了对象。
- **修复**（`TextLoadHubPage.qml`，H4 同批提交）：接线内页面的
  赋值一律写 `root.` 限定（`selectedItem`、`previewContent`、
  `errorMessage`、`hasProgress` 四处，含 `onSelectionCleared`
  的 `root.selectedItem = null`）；页面行数 649 → 650，仍卡
  650 行门禁。`tests/test_qml_hub_selection_handler.py` 的
  part45 旧断言（`onSelectionCleared: selectedItem = null`）
  随之改写，并按整行断言锁死三种裸名赋值不得再出现。
- **验证**：真机离屏实测——点选「打词必备单字」后
  `page.selectedItem` 落地、按钮 `enabled` 翻转为真（修复前
  同款实测为假，改动前后对照见截图脚本旁的 probe 记录）；
  另：本 bug 是 H4 的验收前置——不修它，H4 的原因句会在用户
  已选中后仍谎称“先选一条文本”，故不单独立项，随 H4 同批修。

## 决定

1. **未就绪原因 `loadHint` 在 `HubActionBar` 内由已有输入直接派生**
   （只读属性，不读页面函数、不调桥接、不新增后端口径）：
   - 联邦载文进行中 → `正在载入文本，请稍候…`；
   - 校验不通过 → 校验文案本身（透传 `validationMessage`）；
   - 来源加载中 → `正在加载条目，请稍候`；
   - 其余未就绪即未选中 → 按来源一句人话：custom 来源是自定义
     文本为空，`先在左侧输入框里输入或粘贴文本，再点「载入跟打」。`；
     其余来源是列表未选，`先在左侧列表里点一条文本，再点「载入跟打」。`；
   - 就绪时为空。
   - 派生关系保证最后一支无需再传 `canLoad`：`!readyForLoad` 且
     三路进行态/校验皆无时必为 `!canLoad()`（`readyForLoad =
     canLoad && !loading && !validation` 的逆否）；校验与加载同在
     时校验优先（用户先修可修的）。
2. **状态文案优先级：错误 > 原因 > 状态**。`actionBarStatusText`
   的 text 绑定由二元改为三元：`errorMessage` 非空仍最优先；
   其次 `loadHint`；最后 `statusMessage`。这是对设计文档 S-04
   「状态文案区常驻提示（取代空白）」的一处有意收紧：若按字面
   「只取代空白」，订阅成功后 `statusMessage = 「已订阅 X」`
   会盖住原因，订阅完刚好没选中的旅程里按钮仍灰着却无原因，
   H-04 等于没修。成功反馈另有 toast 承载（H1/H2 的 4 秒 toast），
   故未就绪时原因优先于状态；选中后 `loadHint` 为空，状态文案
   自动回到状态本身。
3. **校验文案透传只加一行接线**：`HubRightPanel`
   已有 `validationMessage` 只读别名（供页面 `readyForLoad`
   判定用），本阶段只在 `HubRightPanel` 的 `HubActionBar`
   实例块里加 `validationMessage: root.validationMessage` 一行；
   `TextLoadHubPage.qml` 除“前置修复”一节的 5 行作用域限定 +
   1 行注释外零改动（649 → 650 行，仍卡 650 行门禁；无新增
   根级具名函数）；`readyForLoad` 的判定逻辑与 `canLoad()` 均不动。
4. **按钮悬停说明由覆盖层 MouseArea 提供**：`载入跟打` 按钮包进
   `Item`（`Layout.preferredWidth: loadButton.implicitWidth`，
   高 34 不变），按钮上覆盖一个 `MouseArea`（`visible:
   !loadButton.enabled`，`hoverEnabled: true`），其内 `ToolTip`
   文案即 `loadHint`、`visible: parent.containsMouse`。启用时
   覆盖层隐藏，按钮正常收点击；禁用时覆盖层接 hover，tooltip
   出现。按钮本身的高亮/enabled 绑定与点击信号原样不动。
5. **锚点 objectName**：根 `hubActionBar`、状态文案
   `actionBarStatusText`、按钮 `actionBarLoadButton`、覆盖层
   `loadButtonHoverArea`、tooltip `loadButtonToolTip`，供
   ui-probe 场景锚定（H3 同款做法）。

## 不做的事

- 不改 `readyForLoad` / `canLoad()` / `currentSourceLoading()` 的
  判定逻辑；不改后端信号原文；不改信任判定、不改许可白名单。
- 不做 H11 的状态文案展开（H-21）：长原因句在窄右栏下仍单行
  `ElideRight` 截断，见已知缺口；不做 H8 的全仓文案 sweep（本
  阶段只新增两则原因句，校验文案透传原文）。
- 不引入分片尺寸校验（见“已核实”）。

## 未决 / 已知缺口

- **长原因句窄栏截断**：`先在左侧列表里点一条文本，再点「载入跟打」。`
  在右栏窄到约 300 px 时会被 `ElideRight` 截断，用户看不到后半
  句；悬停 tooltip 可补全（同一句话），彻底修复等 H11（H-21，
  状态文案最多 2 行 + 悬停全文 + 复制）。
- **离屏截图的按钮本体不渲染**（截图环境限制，非产品缺陷）：
  灰掉与高亮的「载入跟打」按钮在离屏软件渲染下均不可见（与
  ADR-427 的「确定」白字白底同源：`layer.effect: OpacityMask`
  图层不画），且改动前后同区域截图逐像素相同——几何（81.9×34，
  位置不变）与可见性均未受本阶段改动影响；真机有 GL 时正常
  渲染。按钮 `enabled` 的翻转由脚本断言 + 组件场景覆盖，不依
  赖截图。
- **离屏下 tooltip 的关闭未复现**（harness 限制，非产品缺陷）：
  合成 HoverLeave 只把 `containsMouse` 置假，tooltip 仍可见；
  真机上鼠标移开经窗口路由正常关闭（仓库 8 处同款
  `ToolTip { visible: parent.hovered }` 写法）；截图脚本收尾
  时直接置 `visible` 假清理。
- **离屏截图的亚克力背景缺失**（截图环境限制，非产品缺陷）：
  见 ADR-426 同款说明。

## 验证

- 静态契约测试（目标 5 文件 31 passed）：`test_qml_hub_action_bar`
  7 则（新增 `loadHint` 判定表 1 则，改动根属性/状态文案/按钮
  3 则）、`test_qml_hub_right_panel` 7 则（新增转发断言 1 则）、
  `test_qml_hub_main_layout` 6 则（未改动，回归）、
  `test_qml_hub_selection_handler` 7 则（前置修复：改写 part45
  旧断言 1 则，新增裸名锁死断言）、`test_qml_phase4_closure`
  4 则（含 650 行门禁，页面 650 行整卡线通过）。
  `TextLoadHubPage` 只改了选择接线的作用域限定与 1 行注释。
- ui-probe 场景（新增 `component_load_button_hint.yaml`，component
  模式，无 bridge 依赖）：29/29 步，错误 0、警告 0、绑定环 0——
  默认未选中（列表句/按钮灰/状态文案现身/覆盖层可见）、custom
  输入框句、选中后原因消失/按钮亮/状态文案隐藏/覆盖层隐藏、联邦
  载入中句（就绪也不例外）、校验透传、来源加载中句、校验与加载
  同在校验优先、错误 > 原因 > 状态三级优先级。说明：tooltip 本体
  是 Popup 不在可视树里，场景曾 29/30（定位不到
  `loadButtonToolTip`），已改为断言覆盖层可见性 + 静态契约测试
  覆盖文案绑定（H1 同款“状态表断言 + 静态覆盖”分工）。
- `ruff check` / `ruff format --check`：改动的 3 个 Python 测试文件全过。
- 全量测试与 `hidden_files/fail_after.txt` 基线比对（2026-11-16 本轮，
  `full_run_h4.txt`，含前置修复后重跑）：6085 passed / 26 failed /
  3 errors；基线 34 节点逐项比对新增失败 0（26 failed 节点全部为
  基线既有项；5 个基线环境节点本轮未复现——`test_isolation.py` /
  `test_qml_smoke.py` / `test_scenario.py` 的环境项，与 H3 轮次同款
  既有环境性波动）。通过数较 H3（6083）+2，即本阶段新增的 2 则
  契约测试（`loadHint` 判定表、`validationMessage` 转发）；前置
  修复的 1 则 selection-handler 测试是改写旧断言，不计新增。
  另：单独跑 `test_scenario.py` 时 `test_every_scenario_passes`
  会失败——失败项全在 app 模式场景（H3 同款既有原因，见 ADR-427），
  与 H4 无关；本阶段新增的 component 场景单跑 29/29 全通（见上）。
- 真机截图（`hidden_files/screenshots/h4/`，离屏，零网络）：三张——
  未选中时右栏状态文案出现原因句；悬停灰按钮出现 tooltip（覆盖层
  MouseArea 实测出 tooltip，文案即原因句）；选中本地条目「打词必备
  单字」后原因句消失、状态文案回到「已选择：打词必备单字」、按钮
  `enabled` 翻转为真（脚本内断言）。说明：离屏下灰掉/高亮的按钮
  本身渲染不出来（改动前后截图逐像素相同，见本节末），故三张图
  以状态文案句与 tooltip 为准；按钮 enabled 的翻转由脚本断言 +
  组件场景覆盖。截图流程另发现两点 harness 限制（非产品缺陷，
  见「未决 / 已知缺口」）：离屏下窗口 MouseMove 不路由 hover，
  须把 QHoverEvent 直达覆盖层（先 Enter 再 Move）；合成 HoverLeave
  关不掉已打开的 tooltip，截图脚本收尾时直接置 `visible` 假，
  否则打开的 popup 会吃掉下一次点击。
- `scripts/verify-framework.sh`：13 通过 / 14 警告（旧文档缺状态标记，
  既有）/ 0 错误，与 H1–H3 持平。

## 影响

- `ARCHITECTURE.md`：D6 权利门禁段 H3 句后追加 H4 一句（未就绪原因
  已落地）。
- `CHANGELOG.md`：[Unreleased] Added 补 H4 条目。
- HCI 阶段 H4 已完成；下一阶段 H5（发现页可找：搜索 + tag 筛选 +
  背书排序 + 「已订阅」态，ADR-429）。
