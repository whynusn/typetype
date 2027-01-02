# ADR-838: 应用层键盘处理器修饰键收口（激活只认无修饰）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-832/835 修饰键口径的应用层补全。

## 盘点结论（实证）

ADR-835 只收口了 RinUI 基类控件；应用层自写 `Keys`
处理器（列表、卡片、历史表、拖动柄、打字页分发、
弹窗 Esc）无一查修饰键。探针驱动真实
`TypingShortcuts.handleKeyPress` 与真实 `TextInfoCard`
逐键核查：

- **Alt+F4 乱序而不是关窗**（Windows 关窗组合被
  F4 分支吞掉）；Shift+F3（查找上一个惯例）重打、
  Ctrl+F3 重打、Ctrl/Shift+Enter 暂停。
- **Ctrl+Shift+V 被当剪贴板载文**（粘贴纯文本惯例
  组合），Ctrl+Alt+V、Ctrl+Shift+L 同样误触；
  LowerPane 输入区同款分支同病。
- **列表激活/切换/删除无视修饰**：订阅列表
  Ctrl/Alt/Shift+Space 照样切换启用、字体列表
  Ctrl/Shift+Delete 照样删字体、发现列表带修饰
  Enter/Space 照样订阅、历史表/个人中心带修饰
  Enter/Space 照样复制、条目列表 Shift+Enter
  照样激活（Ctrl+Enter 是既有变体）、左右折叠
  带修饰照样折叠；文本信息卡 Ctrl+Space 照样
  翻展开（探针实证）。
- **拖动柄 Ctrl/Alt+Up/Down 照样调高**（改值键，
  与 SpinBox ADR-835 口径不一致；Shift×5 是既有
  加速、保留）。
- **弹窗 Esc 带修饰照样关窗**（16 处自定义
  `onEscapePressed`）；历史表/个人中心
  Ctrl+Shift+C 照样复制。
- 同期核查正常、不动：纯导航键 Ctrl/Shift 同义
  （ADR-829/830 既有口径）、条目列表 Ctrl+Enter
  变体、历史表 Ctrl+Home/End 与 Ctrl+C、
  WindowShortcut 族（Ctrl+R/O/U/D/P/E，Qt
  Shortcut 本身按组合精确匹配）、缩放
  Ctrl+Shift+Plus（+ 号在多数布局要 Shift）。

## 决策

口径三分，文字一字不删：

- **激活/破坏/Esc 只认无修饰**（小键盘 Enter 的
  KeypadModifier 放行，与 ADR-832 一致）：六个
  键盘列表的 Enter/Space、字体 Delete、条目
  Space/左右折叠、历史表与个人中心复制、文本
  信息卡翻展开、16 处弹窗 Esc。条目 Enter 例外
  放行恰为 Ctrl 单独（既有变体）。特定键处理器
  默认吞键，带修饰组合停在原地不冒泡（探针实证
  accepted 恒真），与 ADR-835 吞键口径一致。
- **导航键拒 Alt/Meta、Ctrl/Shift 同义不变**：
  搜索框 Down 进列表（三处）、历史表方向键与
  翻页/首末、文本预览滚动。Alt/Meta 组合留给
  系统/窗口管理（FocusScroll 既有口径）。
- **改值/快捷分发精确匹配**：拖动柄只认无修饰/
  Shift；打字页 Enter/F2/F3/F4 只认无修饰
  （通用 `onPressed` 不设 accepted，Alt+F4 放行
  给窗口关闭），Ctrl+L/V 须恰为 Ctrl 或 Meta
  单独，缩放放行 Shift（+ 号布局原因）；
  LowerPane 输入区同款两分支同口径；复制须恰
  为 Ctrl 单独。

## 验证

- 离屏探针两组（须 `QML_DISABLE_DISK_CACHE=1`）：
  真实 TypingShortcuts 15 例——无修饰 Enter/F2、
  Ctrl+V/L、Meta+V、Ctrl/Ctrl+Shift+Plus 照常
  触发，Ctrl/Shift+Enter、Alt+F4、Ctrl/Shift+F3、
  Ctrl+Shift/Alt+V、Ctrl+Shift+L 全部不触发；
  真实 TextInfoCard 真实 Keys 分发 6 例——
  Ctrl/Alt/Shift 组合不翻展开、无修饰 Space/
  Enter 与小键盘 Enter 照常翻。
- `tests/test_adr838_app_level_modifier_guard.py`
  静态契约（逐文件断言守卫在位与既有变体保留）。
- 界面无视觉变化，不出截图（键盘行为收口，
  探针输出为证）。
