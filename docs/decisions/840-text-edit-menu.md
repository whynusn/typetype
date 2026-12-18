# ADR-840: 文本编辑菜单收口（鼠标/键盘都打得开、菜单内键盘完整）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，RinUI 文本输入族编辑菜单（剪切/复制/
> 粘贴/全选）与 Menu 基类键盘面，本地修改 45。

## 盘点结论（实证）

编辑菜单此前基本是摆设，离屏探针逐项实证：

- **右键打不开**：TextField 与 SpinBox 内层 TextInput
  右键毫无反应——TextField 的 MouseArea 被内层文本
  盖住，TextInput 的右键传播被当作弹窗外按压、菜单
  刚打开就关。TextArea 右键能开，但菜单被 enter
  动画甩到窗口左上角外（`position: -1` 自由定位的
  posX/posY 自引用），且三处都传 `mouse.scenePosition`
  给只认父项相对坐标的 `popup()`，再叠一层父项偏移。
- **键盘打不开**：Shift+F10 / Menu 键在三基类上均
  无反应，菜单功能只有右键一条路（动作快捷键
  Ctrl+X/C/V/A 本身可用，但菜单不可达）。
- **菜单内键盘残缺**：自定义 Flickable contentItem
  让 QQC Menu 只剩原生 Up/Down——Home/End/翻页/
  首字母跳转无反应，Tab 在菜单项间打转出不去，
  Esc 关菜单后焦点丢到窗口根（选区还在、焦点没了），
  Ctrl+Down 移项、Ctrl+Space/Ctrl+Enter 照样触发，
  键盘当前项无底色（背景只认 hovered/pressed），
  重开菜单落在上次的项上。

同期核查正常、不动：Up/Down 跳过禁用项、Enter/
Space 触发、Ctrl+C 在菜单内触发复制并关菜单、
窗边位置由 QQC popup 自动翻转钳制、DropDownButton
菜单打开路径、打字页 QQC.TextArea（无编辑菜单，
不在本轮）。

## 决策

收口 RinUI 基类单点，文字一字不删：

- **打开**：TextField/TextArea/TextInput 三基类加
  Shift+F10（恰 Shift）/ Menu 键（无修饰）打开
  编辑菜单，落在光标下方、聚焦首个可用项（无选区
  时跳过剪切/复制落粘贴，读屏随焦点播报）；右键
  MouseArea 抬 z 到内层文本之上、坐标改父项相对
  `mouse.x/y`、右键不传播；左键点选/拖选/清除钮
  不受影响（探针实证）。
- **位置**：Menu enter 动画对自由定位（position
  -1）锁定弹出坐标只淡入不滑 x/y（NumberAnimation
  无 enabled 属性，探针实证后改 from/to 锁定）。
- **菜单内键盘**（Menu._menuKey 单点，MenuItem
  本体转发——Tab/Space 原生处理在冒泡之前，祖先
  处理器太晚；contentItem 兜底）：Home/End 首末
  可用项、PageUp/PageDown ±10 钳制跳可用项、
  首字母/前缀跳转（800ms 缓冲、同字轮换、环绕、
  ADR-837 同口径）；Tab/Shift+Tab 不触发当前项、
  关菜单后焦点移到归还处下/上一个 Tab 站
  （KeyNavigation 覆盖优先）；Esc 关菜单焦点归还
  输入框、选区光标不动；带修饰导航/激活键吞键
  （ADR-835/838 口径，Alt+Up 不再关菜单丢焦点）；
  Ctrl+字母不接管，动作快捷键照常。关闭后焦点
  只在已丢到窗口根时归还，触发动作自设焦点、
  点外落点、菜单项打开的弹窗都不抢。
- **当前项可见**：MenuItem 背景认 highlighted
  （与 hover 同底，ContextMenu delegate 同款）。

## 验证

- 离屏探针（须 `QML_DISABLE_DISK_CACHE=1`，坐标须
  mapToScene——RinUI 导入给窗口内容加 +5/+32 偏移）：
  改前右键/Shift+F10/Menu 键均打不开、菜单在窗口
  左上角外；改后 30 余项全过——键盘打开落首项、
  Home/End/翻页/首字母跳转、Ctrl+Down 不移项、
  Ctrl+Space/Ctrl+Enter 不触发、Esc 归还焦点保
  选区、Tab/Shift+Tab 关菜单移焦、Enter 复制、
  三处右键在鼠标处打开、左键点选与清除钮不回归、
  Ctrl+Shift+F10/裸 F10 不打开、Ctrl+C 菜单内
  复制、窗边自动翻转、DropDownButton 菜单导航
  与 Esc 归还不回归。
- `tests/test_adr840_text_edit_menu.py` 静态契约。
- 截图 hidden_files/screenshots/adr840-after/ 含
  改前对照 adr840-before/（菜单在光标下、首项高亮
  vs 窗口左上角外）。
