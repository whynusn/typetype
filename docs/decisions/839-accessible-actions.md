# ADR-839: 自定义元素读屏动作收口（宣告的动作必须真能执行）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-797/804 无障碍名与角色的动作面补全。

## 盘点结论（实证）

ADR-797/804 给自定义元素补了角色与名，但全仓无一处
`Accessible.onPressAction`（及 Toggle/Increase/Decrease/
Scroll 动作处理器）。离屏探针经 `QAccessible` 动作接口
实证：`TextInfoCard` 是 Button 角色、`actionNames` 含
`Press`，执行 Press/Toggle 后展开态纹丝不动——读屏
宣告了动作、按下去毫无反应（VoiceOver VO+Space、
NVDA Enter 走的正是这条路）。同病元素：

- **六个自定义列表行**（ListItem 角色、Rectangle/Loader/
  Item delegate）：订阅行、字体行、开源文库条目行、
  Hub 发现行、个人中心历史行——键盘 Enter 与鼠标点行
  都有，读屏 Press 无处理器。
- **历史表单元格**（Cell 角色）：右键/Enter 复制有，
  读屏 Press 无。
- **上栏拖动柄**（Splitter 角色）：上下键与点击步进
  有，读屏 Increase/Decrease 无，调不了高度。
- **文本预览区**（Pane 角色）：键盘滚动有，读屏
  Scroll Up/Down、Previous/Next Page 无。

同期核查正常、不动：真控件（Button/Switch/CheckBox/
ComboBox/SpinBox/Segmented/ItemDelegate 族）走 QQC
原生动作接口；只读角色（Graphic/StaticText/
ColumnHeader/ProgressBar/AlertMessage/Heading）不
宣告动作；订阅行启用开关、字体行删除、发现行订阅
都有行内真按钮/开关承载，不给行本身再加 Toggle/
删除动作免得与行内控件重复宣告。

## 决策

读屏动作与既有键盘/鼠标入口同路，文字一字不删：

- **Press = Enter 语义**：列表行先同步 `currentIndex`
  到被激活行再走既有激活函数（订阅打开管理、字体
  选中、条目选中/二次载入/组头与历史展开收起、发现
  订阅、个人中心与历史表复制该行成绩）——读屏浏览
  位置与键盘焦点行可以不一致，不同步会作用到另一行；
  不抢键盘焦点，焦点归属由读屏 SetFocus 决定。
- **TextInfoCard Press/Toggle** 与 Enter/Space/鼠标
  同入口翻展开，无内容时既有守卫不翻、不许诺假动作。
- **拖动柄 Increase/Decrease** 与下/上键同粒度同播报
  （Increase = 高度增大 = 下键方向）。
- **预览区 Scroll/翻页动作** 与键盘滚动共用抽出的
  `_scrollBy`，几何仍走 FocusScroll 单点钳制。

## 验证

- 离屏探针（须 `QML_DISABLE_DISK_CACHE=1`）：改前真实
  TextInfoCard Press/Toggle 后展开态不变；改后 Press
  展开、Toggle 收起、空卡 Press 不翻，预览区
  Scroll Down/Next Page/Scroll Up/Previous Page
  contentY 依次 0→48→258.6→210.6→0。
- `tests/test_adr839_accessible_actions.py` 静态契约
  （逐元素断言动作处理器在位、先同步后激活，并守卫
  「可操作角色所在文件必带动作处理器」防回潮）。
- 界面无视觉变化，不出截图（读屏动作行为收口，
  探针输出为证）。
