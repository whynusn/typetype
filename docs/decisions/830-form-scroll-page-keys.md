# ADR-830: 表单滚动面翻页/首末键收口

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-828/829 翻页键的表单侧补全。

## 盘点结论（实证）

真实 app 离屏探针（1024×780，进设置页聚焦字提示
开关，FluentPage Flickable contentH 4046、视口高
623）：

- 五页共用 FluentPage Flickable 与各表单滚动区此前
  只有 Tab 获焦跟随滚动（ADR-791/813），
  PageUp/PageDown/Home/End 全部无人接，contentY
  纹丝不动——长表单键盘用户只能逐个 Tab 走遍每个
  控件。ADR-828 收了历史表、ADR-829 收了六个
  ListView，表单滚动面是剩余同类缺口：FluentPage
  （五页）、订阅配置/源详情弹窗正文、键盘设备
  列表、打字页左栏。
- 控件按键归属实证：QQC ComboBox/TextField 只接
  Home/End、不接 PageUp/PageDown；ListView/历史表
  翻页键自有处理（ADR-828/829）。控件先接受的键
  不冒泡，无人接的键才落到滚动面。
- 打字输入区空文本时 TextArea 不接受四键，事件
  冒泡到左栏滚动面会让打字视图跳走（560×440 探针
  contentY 10→388）。

## 决策

- **接线归 FocusScroll 单点**：`handleScrollKey
  (flick, event)` 落点复用 `keyScrollY` 口径（翻页
  步长视口 90% 保留一行上下文、两端钳制）；只接
  翻页/首末四键，上下键不碰（控件自有语义）；
  Alt/Meta 不吞，Ctrl/Shift/无修饰同义（表单无
  横滚）；已在两端仍吞键，不漏给外层页面再滚一层；
  ScrollView 传 contentItem（本身无 contentY）。
- **FluentPage 内联同口径**：vendored 库不反向依赖
  应用 helpers（ADR-813 先例），`contentFlickable`
  上 `Keys.onPressed` 内联同公式，记
  RinUI/LOCAL_MODIFICATIONS.md。
- **四处应用侧滚动面各一行接入**：RepoConfigDialog/
  SourceInfoDialog 正文（内容根 Keys，与 Esc 兜底
  同处）、KeyboardDevicesSection 设备列表、
  TypingMainLayout 左栏。
- **打字输入区四键显式吞掉**：LowerPane
  `Keys.onPressed` 先判四键 accepted——光标本就钉
  在文末（中段编辑被还原逻辑拉回），无功能损失，
  打字视图不被翻页键带走。
- 文字一字不删（R2）；Tab 获焦跟随滚动不变，
  翻页后焦点仍在原控件，下一次 Tab 由 ADR-791/813
  滚回视口。

## 验证

- 目标测试 tests/test_adr830_form_scroll_page_keys.py
  （接线 QJSEngine 实跑 + 五面接线静态锁 + 打字区
  吞键锁）+ ruff check/format 过。
- 探针改后：设置页 PageDown 2280→2840.7→3401.4、
  End→3423（上限）、PageUp→2862.3、Home→0；
  ComboBox End 选中跳末项且页面不滚、PageDown 只
  滚页面选中不变；TextField End 光标到文末且页面
  不滚；打字页 560×440 输入区四键 contentY 不动、
  左栏按钮 PageDown 10→238.6、End→388、Home→0；
  截图 hidden_files/screenshots/adr830-after/ 与
  改前对照 adr830-before/。
- 全量分片与空基线比对见提交信息。
