# ADR-797: 键盘可达列表行无障碍收口（行名 + 移行播报）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793/794/795/796 无障碍线同类残差
> （图标钮/输入控件/加载转圈/通知之后，键盘可达的
> 列表行是最后一个完全静默的导航通道）。

## 背景（实证）

离屏探针（`QAccessible.setActive(True)` 后查接口）实证：

- 6 个键盘可达 ListView（文本源、我的订阅、字体、
  开源文本、Hub 发现、个人中心历史成绩）本体**无
  无障碍接口**；Rectangle/Item delegate 行同样无
  接口；TextSourceListPanel 的 ListViewDelegate 有
  ListItem 角色但**名为空**（标题在 middleArea 的
  Text 里，不在无障碍树）。HistoryArea 表头与
  单元格无接口。
- 键盘导航（ADR-439/448/449/790）焦点在列表本体、
  方向键移 `currentIndex`，读屏完全静默：能 Tab
  进列表，却不知道移到了哪行、行里是什么。
- Qt QML `Accessible` 无 `expanded` 位（探针实证
  赋值报错），组头展开态只能写进行名。
- `currentItem.Accessible.name` 可读，方向键移行时
  `onCurrentIndexChanged` 能拿到新行名（探针实证）。

## 决策

- **列表本体给 `Accessible.name`**（文本源列表 /
  我的订阅列表 / 字体列表 / 开源文本列表 / Hub
  发现列表 / 历史成绩列表），Tab 到达时读屏先报
  这是什么列表。
- **每行给 `Accessible.role: Accessible.ListItem` +
  行名 + selectable/selected**，行名取行内可见主
  文字同源拼装：文本源标题+副标题；订阅名+状态
  短句（`statusText` 单一事实源）；字体标签；
  开源组头名+条数+已展开/已收起、条目标题、历史
  切换文案（挂 Loader 统一三类行）；Hub 名+状态+
  推荐数；历史成绩日期+速度+键准+字数摘要，完整
  成绩文本放 `Accessible.description`（与复制同源）。
- **selected 语义**：有持久选中态的列表指持久
  选中（字体=当前字体，行名附「当前字体」；开源
  条目=已选条目，组头/历史行不冒充选中），其余
  指键盘焦点行。
- **移行播报**：`onCurrentIndexChanged` 且列表获焦
  时 `Accessible.announce(行名, Polite)`；Tab 进
  列表已有焦点行也播一次定位（补首行路径由移行
  播报覆盖，不重复）。鼠标点行先设 `currentIndex`
  后 `forceActiveFocus`，未获焦时不播，不打扰鼠标
  路径。播报是导航反馈本职，与 ADR-795 转圈不
  播（近即时操作刷屏）不冲突。
- **HistoryArea 同款**：表名「历史成绩表」；表头
  `ColumnHeader` + 列名；单元格 `Cell` + 「列头
  值」；`_currentRow` 变化且表获焦时播报行摘要
  （段号/速度/键准/字数/日期）。列头与角色键抽
  `_columnHeaders`/`_columnKeys` 单一事实源，表头
  model、单元格文本、单元格无障碍名共用
  `_cellText()`，改列只改一处。

## 后果

- 读屏用户 Tab 进任一键盘列表先听到列表名与当前
  行，方向键逐行播报行名，浏览无障碍树也能读到
  每行；鼠标路径、布局、可见文案零变化。
- 旧契约两处按新口径修正（ADR-789/790 获焦补行
  guard：获焦处理先 `if (!activeFocus) return`
  以便播报已有焦点行，补行语义不变）。
- 契约测试
  `test_adr797_list_row_accessible_announce.py`
  锁死列表名/行名同源/selected 语义/移行播报/
  表格单元格名；离屏探针复核 HistoryArea 表头
  ColumnHeader、单元格 Cell「速度 88」、Loader
  行 ListItem 名与方向键移行取到新行名。
- 无界面变化（仅读屏名与播报），无截图。
