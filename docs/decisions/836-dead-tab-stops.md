# ADR-836: 死/冗余 Tab 停点收口（滚动箭头、表头、指标钮）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-826–835 键盘收口的 Tab 链补全。

## 盘点结论（实证）

整页走 Tab 链（离屏探针，打字页/设置页真实控件）发现
三类不该占停点的停点：

- **滚动条箭头钮**：RinUI `ScrollBar` 的两端 15px
  ToolButton 无 `activeFocusOnTab: false`、无无障碍名。
  ListView/TableView/ScrollView 基类都挂本组件，每条可滚
  滚动条往 Tab 链塞 2 个无名停点——打字页 13 个停点里
  占 2 个（历史表横向滚动条左右箭头），获焦静默、焦点环
  落在 15px 图标上。键盘滚动已有列表/表单/表格的方向
  与翻页键（ADR-826/828/829/830），箭头只是鼠标步进。
- **历史表表头**：`HorizontalHeaderView` 默认
  `activeFocusOnTab`，但获焦后 Right/End/Space/Down
  全无反应（探针实证 contentX 纹丝不动）、本体无无障碍
  名，是死停点；键盘横滚/移行都在下方 TableView
  （ADR-826/828），列名由 delegate 的 ColumnHeader
  承载（ADR-797）。
- **SpinBox/ComboBox 指标钮**：一个 SpinBox 占 3 个
  停点（内层文本+增加+减少，设置页实测 12 个可见
  SpinBox 每个如此）；可编辑 ComboBox 同理（内层文本+
  展开+清除）。键盘步进/开弹窗/清空在内层文本上已有
  Up/Down、翻页键、Enter/Space/Alt+Down
  （ADR-833/835）；TextField 清除钮早已 NoFocus
  （ADR-834 同口径），指标钮是漏网的一致性缺口。

同期核查无问题、不动：弹窗 Esc 关窗与焦点归还触发钮、
弹窗内 Tab 循环、多行 TextArea Tab 插入制表符且
Shift+Tab 可逃逸、通知动作/复制/关闭钮进 Tab 链、
上栏高度拖动柄（ADR-452/804 有意停点）、侧边导航
roving 单停点（ADR-831）。

## 决策

`activeFocusOnTab: false` 只去 Tab 停靠，点击、读屏名、
键盘本体路径全部不变，文字一字不删：

- **ScrollBar**（LOCAL_MODIFICATIONS 43）：两端箭头钮
  退出 Tab 链，补方向名（向上/向下/向左/向右滚动），
  读屏浏览/点击获焦不再静默。
- **HistoryArea 表头**：退出 Tab 链，鼠标拖列宽不变。
- **SpinBox 增减钮 / ComboBox 展开+清除钮**
  （LOCAL_MODIFICATIONS 43）：退出 Tab 链，保留
  StrongFocus 点击获焦与既有读屏名（ADR-794/801）；
  ADR-813 焦点环注释同步（指标钮不再是 Tab 站，
  点击获焦时本体环不亮的逻辑不变）。

## 验证

- 离屏探针：打字页 Tab 链 13→10 停点（表头+两箭头
  消失，TableView/typingInput 仍达）；全部 10 个滚动
  箭头 `activeFocusOnTab` 为 false，右箭头点击
  contentX 0→33 步进不变；设置页 40 步 Tab 无滚动箭头、
  无 SpinBox 指标钮停点，指标钮点击步进与内层 Up
  步进不回归。探针须 `QML_DISABLE_DISK_CACHE=1`。
- `tests/test_adr836_dead_tab_stops.py` 静态契约。
- 截图：hidden_files/screenshots/adr836-before/ 与
  adr836-after/（界面无视觉变化，链序为证）。
