# ADR-791: 滚动容器键盘收口（预览可滚 + 焦点跟随）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-790 ListView 收口后的同类残差
> （CI 三轮推送前的本地修复）。

## 背景（实证）

ADR-790 后全仓 ListView 键盘可达，但 Flickable/ScrollView
还有两类残差，离屏探针实证：

- **纯文本溢出区键盘滚不动**：`TextInfoCard` 展开预览
  （250px 上限）不在 Tab 链，卡片获焦按
  Down/PageDown/End 后 `contentY` 纹丝不动；长预览只有
  滚轮/拖滚动条一条鼠标路径。
- **焦点不跟随滚动**：Qt Quick 的 Flickable/ScrollView
  不把 Tab 获焦的后代滚回视口——通用探针里第 21 个
  CheckBox 获焦时落在 200px 视口外 y=820 处，
  `contentY` 不动。受影响三处：键盘设备列表（240px
  上限、行高 36，7 台以上即溢出）、源详情弹窗（内容
  超高时刷新频率下拉框）、跟打主布局左栏（小窗口内容
  超高时拖动柄/分片按钮/历史表）。

其余滚动区盘点无残差：UpperPane/LowerPane 是跟打自动
滚动；TextLoadPanel/WeakPracticeGenerator/UploadContentArea
的 ScrollView 内是 TextArea，光标键自带滚动；指标条
Flickable 已有 ADR-467 焦点跟随。

## 决策

- **几何单点** `src/qml/helpers/FocusScroll.js`
  （`.pragma library`）：`clampContentY` /
  `ensureVisibleY`（已在视口内不动、出界最小滚动、
  项比视口高时部分可见不动/完全出界贴上沿）/
  `keyScrollY`（方向键 48px、翻页 90% 视口、Home/End
  到两端、未知键返回当前值不吞键）/ `isDescendantOf`
  （父链成环深度上限兜底）。入参只认有限 number，
  毒化值不强转、绝不产出 NaN contentY。
- **预览区进 Tab 链**：只在真溢出
  （`contentHeight > height`）时 `activeFocusOnTab`，
  内容装得下不添空站；上/下/PageUp/PageDown/Home/End
  滚动，Enter/Space 不接、冒泡回卡片仍是展开/折叠；
  焦点环 2px 主色描内容区内沿（ADR-449 同款），
  不推布局。
- **三处焦点跟随**：键盘设备勾选框与源详情下拉框在
  `onActiveFocusChanged` 时把自身（设备以整行判定）
  滚回视口；主布局左栏由栏内各可聚焦区块获焦时调
  `leftFlickable.ensureItemVisible` 最小滚动——上/下
  pane 与历史区是 Pane 根、能感知内部焦点，拖动柄
  以分隔线整行判定，分片条根是 Rectangle 感知不到
  内部焦点、经新增 `focusEntered` 信号上报。主布局
  组件不碰 `Window` 附加属性（纯布局约定，门禁
  锁死），故不用窗口级 `activeFocusItem` 监听。
  ScrollView 两处走内部 Flickable 写 `contentY`
  （ScrollView 本身无此属性，AGENTS.md 陷阱）。

## 后果

- 键盘用户能滚完长预览、且在三处滚动容器里始终看得见
  焦点；鼠标路径（滚轮/拖滚动条/点按）逐字不变。
- 契约测试 `test_adr791_focus_scroll_closure.py`：
  QJSEngine 实跑单点几何（含毒化输入）+ 四处接线
  静态锁死。
- 无文案增删，布局零变化（焦点环为内沿描边）。
