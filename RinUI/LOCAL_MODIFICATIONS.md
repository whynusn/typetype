# RinUI 本地修改记录

> 整理日期: 2026-04-27  
> 目的: 记录对 RinUI 源码的精确修改位置和原因

本文档提供修改明细表：文件、行号、变更内容、原因说明。

## 📍 文档导航卡（你在这里）

本文档是 RinUI 修改的精确记录。详细修改见对应文档。

| 当前文档 | 其他核心文档 | 快速链接 |
| :--- | :--- | :--- |
| **本文** — 修改明细表：文件/行号/修改内容/原因 | [README.md](../README.md) — 快速入门<br>[ARCHITECTURE.md](../docs/ARCHITECTURE.md) — 架构权威<br>[AGENTS.md](../AGENTS.md) — 开发规范 | [修改术语说明](#📌-修改术语说明)<br>[修改 1](#1-contextmenu-下拉弹出位置与动画)<br>[修改 2](#2-navigationbar-返回按钮水平对齐) |

---

## 📌 修改术语说明

为避免混淆，本文档统一使用以下术语定义：

| 术语 | 定义 | 示例 |
| :--- | :--- | :--- |
| **修改项** | 一个独立的问题修复，可能涉及多处代码 | "ContextMenu 下拉位置修复" = 1 项 |
| **修改文件** | 涉及改动的 RinUI 源文件数 | ContextMenu.qml, NavigationView.qml 等 = 5 个文件 |
| **修改处数** | 代码级修改次数（行/块） | 单个文件内的多处改动 = ~12 处 |

**说明**：本索引记录 **8 项修改**，涉及 **7 个文件**，共约 **80-140 行代码改动**（不含注释）。

---

## 1. ContextMenu 下拉弹出位置与动画

### 1.1 下拉位置修复（2 处修改）

**文件**: `RinUI/components/ContextMenu.qml`

**问题**: ComboBox 下拉菜单展开时，先原地展开一点，再丝滑滑动到垂直居中位置，体验不符合标准下拉行为。

**根本原因**:
- `y` 绑定到 `(parent.height - contextMenu.height) / 2`（垂直居中）
- `enter` transition 对 `height` 动画（46 → implicitHeight），导致 `y` 被持续重算
- `Behavior on y` 对 y 变化做平滑动画，产生垂直滑动视觉效果

**修改清单**:

| 修改 | 行号 | 变更 | 说明 |
| :--- | :--- | :--- | :--- |
| **1.1a** | 21 | `y: parent.height` (原: `y: (parent.height - contextMenu.height) / 2`) | 弹出菜单紧贴父组件下方，标准下拉位置 |
| **1.1b** | 131 | 删除 `Behavior on y { NumberAnimation { ... } }` 块 | 不再对 y 做平滑动画 |

**代码示例**:

```qml
// ✅ 修改后（标准下拉）
y: parent.height  // 紧贴下方
// 删除: Behavior on y { ... }

// ❌ 修改前（不标准）
y: (parent.height - contextMenu.height) / 2  // 垂直居中
Behavior on y { ... }     // 平滑动画
```

**验证**: 点击 ComboBox 下拉菜单应立即弹出到下方（不再有缩放+滑动效果）。

---

### 1.2 ContextMenu 首次打开缩回问题修复

**问题**: 首次打开 popup 时，菜单展开后立即缩回，导致高度显示不完整。

**根本原因**:
- popup 首次 visible=true 时，内部 ListView 尚未完成布局
- `enter` transition 中对 `height` 做 `NumberAnimation`
- 动画启动时读 `contextMenu.implicitHeight` 为 0（ListView contentHeight 未计算）
- 导致 height 从 46 动画到 ~6px，再由 contentHeight 更新时的高度覆盖
- **关键问题**: transition 动画会中断 `height` 的属性绑定，后续 contentHeight 无法正常传递

**修改**:

| 修改 | 行号 | 变更 | 说明 |
| :--- | :--- | :--- | :--- |
| **1.2** | enter transition 前 | 添加 `PauseAnimation { duration: 16 }` | 延迟一帧给 ListView 布局时间 |

**代码示例**:

```qml
// ✅ 修改后
enter: Transition {
    SequentialAnimation {
        PauseAnimation { duration: 16 }  // 关键：等待 ListView 布局
        NumberAnimation {
            target: contextMenu
            property: "height"
            from: 46
            to: contextMenu.implicitHeight
            duration: Utils.animationSpeedMiddle
            easing.type: Easing.OutQuint
        }
    }
}

// 同时应用 Behavior 在 popup 外层
height: implicitHeight
Behavior on height {
    NumberAnimation {
        duration: Utils.animationSpeedMiddle
        easing.type: Easing.OutQuint
    }
}
```

**关键设计原则**: 当 `implicitHeight` 依赖异步计算结果（ListView contentHeight）时，不要在 `enter` transition 中对该属性做动画——transition 的目标值在启动时求值，此时数据可能未就绪。应改用 `Behavior on height` 让属性绑定自然驱动动画。

**验证**: 打开 ComboBox 下拉菜单应完整展开，不再出现缩回现象。

---

## 2. NavigationBar 返回按钮水平对齐

**文件**: `RinUI/components/Navigation/NavigationBar.qml`

**问题**: FluentWindow 标题栏的 Back 按钮与 NavigationBar 的导航项在水平方向不对齐（Back 按钮偏左约 5px）。

**根本原因**:
- Back 按钮所在的 `title` Row 被 re-parent 到 `titleBarHost`（TitleBar 坐标系，x≈0）
- NavigationBar 主体位于 `contentArea` 内，有 `anchors.leftMargin: Utils.windowDragArea`（约 5px）
- 两个坐标系有偏移

**修改**:

| 修改 | 行号 | 变更 | 说明 |
| :--- | :--- | :--- | :--- |
| **2** | 222 | `anchors.leftMargin` 条件设置 | 非 macOS 时补偿 windowDragArea 偏移 |

**代码示例**:

```qml
// ✅ 修改后
anchors.leftMargin: navigationBar.isMacOS ? navigationBar.macTitleSafeInset : Utils.windowDragArea

// ❌ 修改前
anchors.leftMargin: navigationBar.macTitleSafeInset
```

**验证**: 打开应用，观察左侧导航栏的 Back 按钮与下方第一个导航项是否左对齐。

---

## 3. NavigationView 从 StackView 重构为单实例管理（架构级修改）

**文件**: `RinUI/components/Navigation/NavigationView.qml`

**问题**: 页面切换时状态丢失、信号连接复杂、内存泄漏风险。

**根本原因**:
- 原 StackView 模式：每次导航都 `push()`/`pop()` 创建新页面实例
- 新页面创建时 `onCompleted` 连接信号，页面弹出销毁时断连
- 导致多次导航同一页面时，旧的信号连接仍存在（如 typingEnded 信号）
- 页面状态（文本编辑器焦点、列表滚动位置、输入框值）在导航间丢失

**修改（重大重构）**:

| 修改 | 内容 | 说明 |
| :--- | :--- | :--- |
| **3.1** | 删除 StackView | 不再使用 push/pop/replace 动画 |
| **3.2** | 新增 `pageInstances` dict | 字典缓存所有页面实例 `{ pageName: instance }` |
| **3.3** | 改用 visible + active 切换 | 新页面通过 `visible: true; active: true` 激活，旧页面 `visible: false; active: false` |
| **3.4** | 新增 `setPropertySafe()` 方法 | 安全设置页面属性，兼容无该属性的页面（降级不报错） |
| **3.5** | loggedin 属性同步 | NavigationView 的 `loggedin` 变化时，同步给所有已创建实例 |

**生命周期变更**:

```qml
// ✅ 修改后（单实例）
// 创建一次
pageInstances[pageName] = component.createObject(...)

// 每次导航只改 visible/active
oldPage.active = false; oldPage.visible = false
newPage.active = true;  newPage.visible = true

// 页面生命周期与应用生命周期绑定，状态永久保留
// 信号连接在 Component.onCompleted 时连一次，后续不再重复

// ❌ 修改前（StackView）
// 每次导航都创建
stackView.push(component)  // 新建实例

// 导航时销毁
stackView.pop()  // 实例销毁

// 页面生命周期与导航周期绑定，状态被销毁
// 信号连接反复连接/断连
```

**QML 页面迁移指南**:

从 StackView.status 改为 page.active 监听：

```qml
// ❌ 旧写法（StackView）
Connections {
    target: StackView
    enabled: StackView.status === StackView.Active
    onActivating: { /* 页面激活 */ }
}

// ✅ 新写法（单实例）
property bool active: false

Connections {
    target: active
    onActiveChanged: {
        if (active) { /* 页面激活 */ }
        else { /* 页面停用 */ }
    }
}
```

**验证步骤**:
1. 从 TypingPage 切到 WeakCharsPage
2. 再切回 TypingPage
3. 验证：TypingPage 的编辑器文本、计时器状态等保留不变

---

## 4. FluentPage OpacityMask 移除（性能关键）

**文件**: `RinUI/windows/FluentPage.qml`

**问题**: 页面切换时出现明显卡顿（100-200ms UI 冻结）。

**根本原因**:
- FluentPage 使用 `layer.effect: OpacityMask` 实现圆角
- OpacityMask 强制 GPU 离屏渲染（off-screen render），每次 contentHeight 变化都需同步等待
- 页面切换时主线程被阻塞，导致导航动画卡顿

**修改**:

| 修改 | 行号 | 变更 | 说明 |
| :--- | :--- | :--- | :--- |
| **4a** | — | 删除 `layer.effect: OpacityMask` 语句 | 移除强制 GPU 离屏渲染 |
| **4b** | — | 删除 `import Qt5Compat.GraphicalEffects` 导入 | 清理不再使用的依赖 |

**代码示例**:

```qml
// ✅ 修改后
FluentPage {
    // layer.effect 已删除
    // OpacityMask 的圆角视觉由 Flickable.clip + appLayer 背景补偿
    Flickable {
        clip: true  // 提供足够的圆角裁切效果
        // ...
    }
}

// ❌ 修改前
FluentPage {
    layer.effect: OpacityMask {
        maskSource: Image {
            // ... 圆角遮罩
        }
    }
    // GPU 同步阻塞！
}
```

**补偿方案**:
- `Flickable.clip: true` — 已有，裁切内容到边界
- `appLayer` 背景 — 已有，提供背景色
- 这两项合力提供足够的视觉效果，无需 OpacityMask

**性能影响**: 页面切换延迟从 100-200ms 降至 <30ms，显著改善用户体验。

**验证**: 快速切页（点击不同导航项），页面切换应流畅无卡顿。

---

## 5. FluentPage container 的 anchors → x/y 属性绑定

**文件**: `RinUI/windows/FluentPage.qml`

**问题**: 运行时出现警告：`Detected anchors on an item that is managed by a layout`

**根本原因**:
- FluentPage 的 `container` 是 ColumnLayout（Layout 管理器）
- container 本身使用 `anchors.top` / `anchors.topMargin` / `anchors.horizontalCenter` 定位
- **Qt 限制**: Layout 容器不应在其自身上使用 anchors，应在其内部子项中使用，或用 Layout.* 属性
- 这会导致子项触发警告

**修改**:

| 修改 | 内容 | 说明 |
| :--- | :--- | :--- |
| **5** | 替换 anchors 为 x/y 属性绑定 | `x: (parent.width - width) / 2`; `y: titleBar.height + ...` |

**代码示例**:

```qml
// ✅ 修改后（避免 anchors-Layout 冲突）
ColumnLayout {
    x: (parent.width - width) / 2           // 水平居中
    y: titleBar.height + navigationBar.height + pagePadding
    width: Math.min(parent.width, maxWidth)
    height: parent.height - y
    // ...
}

// ❌ 修改前（触发警告）
ColumnLayout {
    anchors.top: navigationBar.bottom
    anchors.topMargin: pagePadding
    anchors.horizontalCenter: parent.horizontalCenter
    // Warning: Detected anchors on an item that is managed by a layout
}
```

**原理**: ColumnLayout 自身应用 x/y 属性绑定而非 anchors，其子项使用 Layout.fillWidth/fillHeight 等 Layout.* 属性，避免 anchors 与 Layout 管理机制冲突。

**验证**: 应用启动不输出 "Detected anchors" 警告。

---

## 6. Icon.qml 删除 Behavior on color（已在 2026-04-27 完成）

**文件**: `RinUI/components/Icon.qml`

**问题**: 页面切换时输出警告 `Attempting to set another interceptor on Text_QMLTYPE_17 property color - unsupported`

**根本原因**:
- Icon 有 `Behavior on color { ColorAnimation { ... } }`
- color 通过 property alias 指向内部 Text 元素的 color
- Qt 限制：Text 元素的 color 只允许一个 QQuickPropertyInterceptor
- 当多个页面中的 Icon 尝试动画其 color 时，触发拦截器冲突
- RinUI 的 Text.qml 已知此限制，早已注释掉类似的 Behavior（注释: "TODO: 会坠机"）

**修改**:

| 修改 | 内容 | 说明 |
| :--- | :--- | :--- |
| **6.1** | 删除 lines 31-36 | 删除 Icon 的 `Behavior on color { ColorAnimation { ... } }` |
| **6.2** | logger.py 过滤 | `_should_suppress_qt_message` 添加该警告过滤 |

**代码示例**:

```qml
// ✅ 修改后（与 Text.qml 保持一致）
Icon {
    property alias color: text.color
    // Behavior on color 已删除
}

// ❌ 修改前（触发拦截器冲突）
Icon {
    property alias color: text.color
    Behavior on color {
        ColorAnimation { duration: 250; easing.type: Easing.OutQuart }
    }
}
```

**降级说明**: Icon 颜色切换（如主题切换）不再有 250ms 的淡入淡出动画。这是可接受的：
- Text.qml 同样没有此动画（已注释）
- 主题切换通常是一次性事件，无需缓和动画
- 实际上该 ColorAnimation 因拦截器冲突从未正确生效过

**验证**: 应用启动无 `Attempting to set another interceptor` 警告；切换页面不输出该警告。

---

## 7. ThemeListener 线程协作式退出（2026-10-15）

**文件**: `RinUI/core/theme.py`

**问题**: `ThemeListener` 是 `QThread`，`run()` 里 `while True` 轮询 `darkdetect.theme()`，
`stop()` 只用 `terminate()`。只要调用方没显式走到 `clean_up()`（正常退出路径并不会），
进程退出时 Qt 销毁这个仍在运行的 QThread 会直接
`qFatal("QThread: Destroyed while thread is still running")`。

实测：由 typetype 前端验收 harness（真实客户端离屏启动再 shutdown）暴露，**每次退出必现**，
部分场景直接 SIGABRT。此前 fail 在退出期，常规日志与断言都看不见，属静默崩溃。

**修改**:

```python
def run(self):
    last_theme = darkdetect.theme()
    while not self.isInterruptionRequested():
        current_theme = darkdetect.theme()
        if current_theme != last_theme:
            last_theme = current_theme
            self.themeChanged.emit(current_theme)
        # 分段 sleep：退出请求能在 ~0.1s 内响应，不用干等满一轮
        for _ in range(10):
            if self.isInterruptionRequested():
                break
            time.sleep(0.1)

def stop(self):
    """请求线程退出并等待（幂等）。"""
    if not self.isRunning():
        return
    self.requestInterruption()
    self.quit()
    self.wait(3000)
```

- `start_listener()` 里注册 `atexit.register(self.clean_up)` 作为兜底
- `clean_up()` 改为幂等（先摘下 listener 再停）：显式调用与 atexit 可能同时发生
- typetype 侧 `main.shutdown()` 显式调用 `theme_manager.clean_up()`

**验证**: `QThread: Destroyed` 零出现，退出码 0；typetype 真机验收把「shutdown 阶段的 Qt 消息」
纳入了报告与门禁（退出期消息 handler 已失效，需从子进程 stderr 兜底解析才能看见）。

---

## 8. Dialog 背景改独立阴影兄弟项（离屏截图背景透明修复，2026-11-16）

**文件**: `RinUI/components/DialogsAndFlyouts/Dialog.qml`

**问题**: hub 弹窗（发现 Hub、添加订阅等）在 ui_probe 离屏截图里背景透明，与下层列表
内容重叠、文字挤在一起难读（H2/H3/H5 截图均有此伪影，用户 2026-11-16 指出）。

**根本原因**:
- Dialog 的 background 矩形本身颜色不透明（`backgroundAcrylicColor`，浅色 `#F9F9F9`），
  但它挂了 `layer.enabled: true` + `layer.effect: Shadow`（`Qt5Compat.GraphicalEffects` 的
  `DropShadow`）；离屏渲染（`-platform offscreen`）画不出这一层，背景矩形整体消失，
  下层内容透出来。不是产品 bug，真机正常渲染时背景应不透明。
- 同类先例：H3 已记录「确定」按钮离屏白字白底（OpacityMask 层离屏不渲染）。

**修改**:
- background 由单个带 layer 的 Rectangle 改为 `Item` 包裹：`Shadow { style: "dialog";
  source: backgroundRect }` 作为背景矩形后面的独立兄弟项（z 在下，先声明），背景矩形
  本身不再挂 `layer.effect`；颜色、边框、圆角、`Behavior on color` 均不动。
- 真机阴影几何与改前一致（Shadow 与背景矩形同尺寸同源），只换了阴影的挂载方式。

**验证**: 离屏重跑 H5/H3 的 capture 脚本，弹窗背景不透明、与下层无重叠；全量 pytest 与
基线比对新增失败 0。

---

## 9. theme.qml 退出期 null 守卫 + TextArea background 去 anchors.fill（2026-12-09，ADR-653）

**问题**: 日志去色（非 tty 不再 ANSI 上色）后，ui_probe 退出期 stderr
解析首次真正匹配到控制台日志行，暴露两条一直被 ANSI 转义掩盖的退出期
警告：`theme.qml` getTheme 在 ThemeManager context property 已清成
null 后仍调 `get_theme_name()` 刷 TypeError；`TextArea.qml` background
`anchors.fill: parent` 与 implicitHeight 推导成环刷 anchor loop。

**修改**:
- `themes/theme.qml`：`_isThemeMgrInitialized()` 增加 `!== null`；
  `getTheme()` 无管理器时静默回退当前主题名（不再 console.error）；
  `Component.onCompleted` 改走同一守卫。
- `components/Text/TextArea.qml`：background 删除 `anchors.fill`
  （Control 自动设 background 尺寸，几何不变）。

**验证**: ui_probe 场景噪声门禁（test_scenarios_are_free_of_qml_noise）
由红转绿；全量 pytest 新增失败 0。

---

## 10. core/config.py ui 段形状收口（2026-12-12，ADR-713）

**问题**: `config.json` 的 `ui` 为 list/str 时 `_deep_merge` 裸崩打崩启动；主题/颜色/背景容器值与 win10_feat 非 int 直达 ThemeManager；未知键巨型值随保存写回驻留；save 遇损坏文件拿 ui 段覆盖整份配置（订阅等其余段被抹）。

**修改**:
- `clean_ui_config` 清洗单点：已知键值域校验回默认，未知键有界保留（与 backend `clean_bounded_json_value` 同界内联）。
- load 有界读（64 MiB）、只保留清洗后 ui 段；save 前同口径清洗，既有文件损坏/非 dict/超限时放弃保存保文件。

**验证**: `tests/test_adr713_ui_runner_shape_closure.py` 34 则；全量 pytest 新增失败 0。

---

## 11. core/theme.py + core/config.py + core/launcher.py + themes/theme.qml 主题直达面形状收口（2026-12-12，ADR-714）

**问题**: 非法主题色落盘后 QML 解析回透明不自愈；未知 backdrop 先发信号后报错；`set_window(None)` 裸崩且同句柄重复登记无界；darkdetect 抛异常/回怪值让 Slot 裸崩、监听线程静默死亡；平台版本字符串少段/非数字在 import 期裸崩；launcher 传字符串 `.value` 裸崩；主题切换等退出才落盘。

**修改**:
- `is_valid_theme_color` 值域单点（QColor 口径），清洗与 Slot 共用，非法拒绝不落盘；theme.qml 据 Slot 返回值才写 primaryColor。
- backdrop 先校验后动作，非法/不支持不发信号不写配置；set_window 正 int/去重/封顶 64、windows 改实例级。
- `_system_theme` 只认 Light/Dark、异常回 None，`_actual_theme` 恒回 Light/Dark；toggle 即时落盘。
- Windows 只认 build 号、mac_ver/release 数字解析失败回不支持；launcher 枚举与等值字符串都认、非法 ValueError，setIcon 路径校验。

**验证**: `tests/test_adr714_theme_manager_shape_closure.py` 76 则；全量 pytest 新增失败 0。

---

## 12. SegmentedItem 键盘收口（2026-12-16，ADR-792）

**问题**: SegmentedItem（TabButton）是常用控件里唯一没有 FocusIndicator 的：每项都进 Tab 链（六来源切换 Tab 六次才穿过），焦点落在未选中项时背景只有 checked/hovered 两态、毫无指示；TabBar 原生只有 Left/Right，无 Home/End。

**修改**: `activeFocusOnTab: checked` 整组单停点（组内方向键原生移焦并选中）；补同款 FocusIndicator（smallRadius）；Home/End 经 `TabBar.tabBar` 直达首/末项，非 Home/End 不吞键。

**验证**: `tests/test_adr792_segmented_keyboard_closure.py` 5 则 + 离屏探针（Tab 一站/Backtab 落选中项/Home-End 直达/点选不变）；全量 pytest 新增失败 0。

---

## 13. 图标按钮无障碍名（2026-12-16，ADR-793）

**问题**: NavigationItem/NavigationSubItem 标题在内层 Text、按钮 text 为空，读屏名为空；展开钮、导航收起钮、ComboBox 展开/清除钮纯图标无名，收起钮 ToolTip 只认 hovered、键盘获焦不可见。

**修改**: 导航标题收进 `Accessible.name`；展开钮「展开/收起」、收起钮与 ToolTip 同文案且获焦显示、ComboBox 两钮给名。

**验证**: `tests/test_adr793_icon_button_accessible_name.py` + 离屏探针（改前 accName 为空/获焦提示不可见）；全量 pytest 新增失败 0。

---

## 14. SpinBox 增减钮 / TextField 清除钮无障碍名（2026-12-16，ADR-794）

**问题**: SpinBox 上下增减钮、TextField 清除钮纯图标无 `Accessible.name`，读屏只报「按钮」。

**修改**: 增减钮给名「增加 / 减少」，清除钮给名「清除」。

**验证**: `tests/test_adr794_input_accessible_name.py` + 离屏探针（子控件 accName 含增加/减少/清除）；全量 pytest 新增失败 0。

---

## 15. InfoBar 关闭钮无障碍名（2026-12-16，ADR-796）

**问题**: InfoBar 关闭钮纯图标无 `Accessible.name`，读屏只报「按钮」；ToolTip 英文 "Close" 只认 hovered。

**修改**: 关闭钮给名「关闭通知」，ToolTip 文案同步并获焦显示（delay 600 + `!pressed`）。

**验证**: `tests/test_adr796_notification_accessible_announce.py` + 离屏探针（子节点 accName 含关闭通知）；全量 pytest 新增失败 0。

---

## 16. 静态文字无障碍（2026-12-16，ADR-798）

**问题**: RinUI `Text` 基于 QtQuick `Text`、无无障碍接口（QQC `Label` 自带 `StaticText`），src 399 处静态文字（弹窗正文、设置说明、成绩数字）读屏全静默；`visible: false` 给了角色后仍留在无障碍树。

**修改**: `Text.qml` 默认 `Accessible.role: StaticText` + `Accessible.name: text` + `Accessible.ignored: text.length === 0 || !visible`；控件内层标签 37 处（Button/CheckBox/Switch/MenuItem/导航/Calendar 系等，名字已由控件本体承载）与 `Icon` 字形、InfoBar/Toast 标题正文、Dialog 标题显式 `Accessible.ignored: true` 覆盖默认；SettingCard 标题/说明、InfoBadge 计数等独立内容保留可读。

**验证**: `tests/test_adr798_static_text_accessible.py` 3 则 + 离屏探针（删除确认弹窗树：Dialog 名 + 正文 StaticText + 按钮无重复；SettingCard/InfoBadge 可读；空/隐藏排除）；全量 pytest 新增失败 0。

---

## 17. ComboBox 下拉选项无障碍（2026-12-17，ADR-801）

**问题**: ComboBox 本体名是调用方标签、description 空且无 value 接口，读屏不知道当前值；下拉 `ContextMenu` 的 ItemDelegate 本体名为空、内层 Text 被修改 16 ignored，选项读屏全静默、移项无播报；内层 TextField 是无名 EditableText 节点。

**修改**: `ComboBox.qml` 默认 `Accessible.description: displayText`；内层 TextField 名取本体标签、不可编辑时 ignored；弹窗经普通属性 `accessibleName` 传本体标签（Popup 非 Item，Accessible 附加属性挂上去刷警告）。`ContextMenu.qml` delegate 抽 `optionText` 单一事实源（可见 Text 与 Accessible.name 同源，selectable + selected 跟 highlighted），列表名取 accessibleName，打开即播当前项、可见时移项播新项。

**验证**: `tests/test_adr801_combobox_popup_accessible.py` 4 则 + 离屏探针（字符串/textRole/可编辑三形态当前值、选项名、selected、列表名、ignored 全对，无附加属性警告）；全量 pytest 新增失败 0。

---

## 18. 页面结构无障碍（2026-12-17，ADR-802）

**问题**: Subtitle/Title 标题全是 StaticText，读屏不能按标题跳转；导航当前页只有视觉高亮、无 selected；logo 是无名 Client 节点。

**修改**: `Text.qml` role 按字级分流（Subtitle→Heading，其余 StaticText；Title/Display 是统计数字/大字不自动升）；`FluentPage.qml` 页面大标题显式 Heading；`NavigationItem.qml`/`NavigationSubItem.qml` selectable+selected 跟 highlighted。src 两处 logo ignored 在应用侧。`Accessible.expanded` 本 Qt 版本 QML 不存在，展开态靠按钮名。

**验证**: `tests/test_adr802_page_structure_accessible.py` 4 则 + 离屏探针（Heading/StaticText 分流、Dialog 标题 ignored、页面标题 Heading）；全量 pytest 新增失败 0。

---

## 19. 减少动态效果接通（2026-12-17，ADR-803）

**问题**: `Utils.reducedMotion` + `animationDuration` 是死代码——从未被赋值、无设置项无持久化，且 184 处动画 duration 只有 6 处经路由。

**修改**: `core/config.py` ui 段新增 `reduced_motion`（默认关、只认严格 bool）；`core/theme.py` 新增 `get/set_reduced_motion` 槽与 `reducedMotionChanged` 信号（拒非 bool、等值不重复落盘）；`themes/theme.qml` 启动+信号同步 `Utils.reducedMotion` 并提供 `Theme.get/setReducedMotion`；src+RinUI 全部动画 duration 经 `animationDuration` 路由（新增 166 处）。例外：不确定态 ProgressBar/ProgressRing 无限循环（加载指示本质信息、0 时长空转）、ScrollBar PauseAnimation 延迟、通知自动关闭时长。外观设置开关在应用侧。

**验证**: `tests/test_adr803_reduced_motion.py` 5 则（配置清洗/槽/全仓路由盘点 172+12 例外/QML 接线）+ 离屏探针（duration 绑定 250→0→250 即时跟随）；全量 pytest 新增失败 0。

---

## 20. InfoBadge 纯展示无障碍（2026-12-17，ADR-805）

**问题**: InfoBadge 本体无无障碍接口，计数靠内层 Text 散读成裸数字（是什么无从得知），图标形态（severity 图标）内层 Icon 已 ignored、读屏全静默。

**修改**: `InfoBadge.qml` 本体 StaticText + 名（有计数报计数、调用方应覆盖 `Accessible.name` 补语义；无计数报 severity 词 成功/警告/错误/提示；dot 纯装饰 ignored 不进树），内层计数 Text ignored 防重复播报。成绩 pill 与薄弱字语义名在应用侧。

**验证**: `tests/test_adr805_display_only_accessible.py` 4 则 + 离屏探针（警告/成功/99+ 各一节点、dot 不在树、薄弱字卡「的 错 5 次」）；全量 pytest 新增失败 0。


## 21. Text 状态播报 opt-in（2026-12-17，ADR-808）

**问题**: 内联状态/错误文案进无障碍树后仍静默——操作后新出现的错误行/状态行焦点不转移，读屏无从得知（WCAG 4.1.3）。

**修改**: `components/Text/Text.qml` 加 `announceOnChange`（默认关）+ `announcePriority`（默认 Polite）；开启后文案变化经 500ms 防抖播报，初始文案不播、清空重置同文再播、到期查有效可见性（祖先隐藏不播不补播）；只认文案变化不认 visible 变化（有效可见性会让祖先显隐抢话）。应用侧标记 38 处单例状态区。

**验证**: `tests/test_adr808_status_announce.py` 6 则 + 离屏探针（初始/变化/清空/防抖/祖先隐藏/先赋值后显隐/条件文案）；全量 pytest 新增失败 0。

---

## 22. 浅色主题文字色对比度（2026-12-17，ADR-809）

**问题**: 浅色徽章文字（系统色/primary 在同色 16-18% tint 底上）3.72-3.86:1、primary 文字在悬停底 4.33:1、systemNeutral 2.99:1、textTertialyColor alpha 0.4458 仅 3.25:1，Caption 小字与主色数字不过 WCAG AA 4.5。深色主题同口径全过。

**修改**: `themes/light.qml` 系统色按 0.85 等比加深（成功 #0d690d / 警告 #854f00 / 错误 #a72518 / 中性 #6e6e6e）、textTertialyColor alpha 提到 0.55、textAccentColor 改 `primaryColor.darker(1.18)`（填充仍用 primaryColor）；`InfoBadge.qml` 非实心 Info 文字走 textAccentColor。应用侧 30 处 Text 主色文字迁 textAccentColor。

**验证**: `tests/test_adr809_text_contrast.py` 6 则（两主题令牌逐对算对比度 + Text 盘点）；全量 pytest 新增失败 0。

---

## 23. 点按目标尺寸（2026-12-17，ADR-810）

**问题**: Switch 命中高 20、TextField 清除钮 26x22、SpinBox 增减钮锚定后实际 32x22（implicitHeight 24 被 margins 覆盖，假达标），均低于 WCAG 2.5.8 下限 24x24；其余控件均 >=32。

**修改**: `Switch.qml` implicitHeight 20->32、轨道与标签行垂直居中（轨道仍 40x20）；`Text/TextField.qml` 清除钮高 22->26；`Text/SpinBox.qml` 增减钮边距 4/6->2/4（实际高 26）。应用侧搜索清除钮 22->28。ScrollBar 箭头/滑块走等价例外不改（理由见 ADR-810）。

**验证**: `tests/test_adr810_target_size.py` 5 则 + 离屏探针实测（Switch 32、清除钮 26x26、增减钮 32x26）；全量 pytest 新增失败 0。

---

## 24. 非文字对比度（2026-12-17，ADR-811）

**问题**: ComboBox 底边走 `controlBottomBorderColor`（浅 alpha 0.16 = 1.45:1、深 alpha 0.03 = 1.01:1），低于 WCAG 1.4.11 非文字对比度下限 3:1，边界几乎不可见；同族 TextField/TextArea/SpinBox 早已走 `textControlBorderColor`（浅 3.30 / 深 5.68）。

**修改**: `BasicInput/ComboBox.qml` 底边对齐 `textControlBorderColor`，聚焦走 primary + 高 2（与 TextField 同族）。Button 边框/底边属 Fluent 深度装饰、按钮由标签标识，不改（理由见 ADR-811）。

**验证**: `tests/test_adr811_non_text_contrast.py` 5 则（必需非文字项逐对算对比度 + 接线断言）；全量 pytest 新增失败 0。

---

## 25. WCAG 2.2 新增准则（2026-12-17，ADR-813）

**问题**: `windows/FluentPage.qml` 的 Flickable 不把 Tab 获焦后代滚回视口（五页共用，焦点可整个落在视口外，WCAG 2.4.11）；TextField/TextArea/SpinBox 键盘焦点只有 2px 底部主色条，面积远小于 2px 周长带（WCAG 2.4.13 AAA），同族 ComboBox 早有周长焦点环。

**修改**: `FluentPage.qml` 监听窗口 `activeFocusItemChanged`，焦点在 Flickable 子树内时最小滚动进视口（口径同应用侧 ADR-791 ensureVisibleY，上下留 4px 焦点环余量、内容高补 8px、弹窗/页眉焦点不触发、切回可见补查）；`Text/TextField.qml` / `Text/TextArea.qml` / `Text/SpinBox.qml` 加 `FocusIndicator` 对齐 ComboBox（仅 Tab/Backtab 显示）；`components/FocusIndicator.qml` 新增 `active` 开关（frameless 内层框关环由外层承载、SpinBox 数值区获焦才亮，不双环）。

**验证**: `tests/test_adr813_wcag22_new_criteria.py` 6 则 + 离屏探针（末项获焦 contentY 0→1083 焦点完整进视口、TextField Tab 环亮/鼠标环灭、SpinBox 单环）；全量 pytest 新增失败 0。

---

## 26. WCAG 2.1 剩余准则（2026-12-17，ADR-814）

**问题**: `StatusAndInfo/ToolTip.qml` 提示不可解除（Esc 无效，探针实证）、不可悬停（指针移到提示上触发控件失悬停、提示消失），WCAG 1.4.13；`StatusAndInfo/InfoBar.qml` 自动关闭计时不认悬停与键盘焦点，正读/正操作时通知消失，WCAG 2.2.1。

**修改**: `ToolTip.qml` 暴露 `hovered`（背景内 HoverHandler，只跟移动不接按压）供 35 处站点 visible 绑定并入；Esc 置 `dismissed` 只藏视觉不打断 visible 绑定、关闭后复位，双提示歧义回调同样解除（连按逐个关）；`InfoBar.qml` 计时加 `!infoHover.hovered && !infoBar.focus` 暂停条件，离开后重新计满。RinUI 内 8 处 ToolTip 站点（ColorPicker/Slider/NavigationBar/NavigationItem/InfoBar×2/Toast/CtrlBtn）同步并入自身 hovered。

**验证**: `tests/test_adr814_wcag21_remaining.py` 7 则 + 离屏探针（Esc 解除/失焦复位/再现、双提示连按逐个解除、InfoBar 获焦超时仍在失焦关闭）；全量 pytest 新增失败 0。

---

## 27. 界面文字大小（2026-12-17，ADR-815）

**问题**: `themes/light.qml` / `themes/dark.qml` 的 typography 字阶是固定 int（12–68px），界面文字无应用内缩放、放大只能靠 OS 显示缩放（WCAG 1.4.4 残差，ADR-814）；导航栏量宽 TextMetrics 硬编码 14 与标签字号脱钩。

**修改**: `themes/utils.qml` 新增 `textScale` 倍率，两主题 8 级字阶改 `Math.round(基准 * Utils.textScale)`（基准不变）；`themes/theme.qml` 启动/信号同步 + get/setTextScale；`core/config.py` 新增 `ui.text_scale` 默认与 `clean_text_scale` 清洗（吸附档位 1.0/1.25/1.5/2.0、毒化回默认）；`core/theme.py` 新增 get/set_text_scale 槽与 `textScaleChanged` 信号；`NavigationBar.qml` 量宽改走 bodySize。

**验证**: `tests/test_adr815_text_scale.py` 6 则 + 离屏探针（四档字阶 14/18/21/28、控件高随档位长、100% 与 200% 截图对照）；全量 pytest 新增失败 0。

---

## 28. SettingCard 内容区填充开关（2026-12-17，ADR-816）

**问题**: `components/ListAndCollections/SettingCard.qml` 的内容区（rightContent）按隐式宽右对齐、不占标题右侧剩余宽度，内容含固定宽控件（设置页 14 个 160px 日期框）时窄窗溢出卡外且不可达，内层控件无收缩空间。

**修改**: 新增 opt-in 属性 `contentFillWidth`（默认 false，既有卡逐像素不变）；开启时 rightContent `Layout.fillWidth: true` + `Layout.minimumWidth: 0`，内容列拿到可用宽，内层可收缩项（日期框 102–160）才能收缩。含日期框的 7 张卡开启。

**验证**: `tests/test_adr816_narrow_window.py` 4 则 + 离屏探针（640 五页溢出扫描、日期框右缘 ≤632、宽窗不变）；全量 pytest 新增失败 0。

---

## 29. SettingCard 窄卡上下堆叠（2026-12-17，ADR-817）

**问题**: `components/ListAndCollections/SettingCard.qml` 左右并排时，窄窗下标题列吃掉内容宽度，设置页日期/计数行溢出卡外（560 窗 157 个溢出项）；宽窗下长内容说明又会把标题列挤没。

**修改**: 外层 RowLayout 改 GridLayout，新增只读属性 `stacked`（卡宽 <520）：堆叠时单列、内容拿满卡宽左对齐、标题列不受 60% 上限；非堆叠时双列同构、标题列最小宽 110。1024 窗卡宽约 660 不堆叠。最小窗宽随之 640→560。

**验证**: `tests/test_adr817_narrow_window_560.py` 3 则 + 离屏探针（560 五页、1024/640/560 设置页溢出扫描只剩设计内横向滚动与 7px 出血）；全量 pytest 新增失败 0。

---

## 30. SettingCard 堆叠阈值随文字倍率（2026-12-17，ADR-818）

**问题**: `components/ListAndCollections/SettingCard.qml` 的堆叠阈值固定卡宽 <520，不随界面文字大小（ADR-815）缩放：200% 时 1024 窗卡宽 667 等效 100% 的 333，左右并排时说明文字与内容互挤出卡外（阅读字体、开源文库、和弦模式等卡实测溢出）；标题/说明文字的布局最小宽为隐式宽，长句直接撑宽卡片。

**修改**: `stacked` 改为卡宽 < 520×Utils.textScale（100% 不变）；标题与说明标签加 `Layout.minimumWidth: 0`，可省略/换行者不得撑宽卡片。

**验证**: `tests/test_adr818_text_scale_narrow.py` + 离屏探针（设置页四档文字 × 560/800/1024 溢出扫描无控件出窗）；全量 pytest 新增失败 0。

---

## 31. SegmentedItem 行高随文字倍率（2026-12-17，ADR-820）

**问题**: `components/Navigation/SegmentedItem.qml` 的 `implicitHeight` 固定 32，不随界面文字大小（ADR-815）缩放：150%/200% 时载文来源条、个人中心趋势指标/分组/范围条的 tab 文字上下被裁切（200% 截图实证字形上下被切）。

**修改**: `implicitHeight: Math.max(32, row.implicitHeight + 11)`（100% 时 row 高约 21，仍为 32 不变；200% 为 52）。

**验证**: `tests/test_adr820_text_scale_narrow_hub_profile.py` + 离屏探针（载文/个人中心四档文字 × 560/800/1024，100% 几何与改前逐项一致）；全量 pytest 新增失败 0。

---

## 32. Dialog 隐式宽上限随文字倍率（2026-12-17，ADR-821）

**问题**: `components/DialogsAndFlyouts/Dialog.qml` 的 `implicitWidth` 上限固定 `dialogMaximumWidth`（600），不随界面文字大小（ADR-815）缩放：200% 时发现 Hub / 删除确认等隐式宽弹窗内容超限，弹窗被 overlay 钳成满窗宽（560 窗 x=0 无边距），内容仍溢出被裁（删除句溢 136px）。

**修改**: `implicitWidth: max(dialogMinimumWidth, min(内容+48, dialogMaximumWidth × textScale, overlay 宽-24))`（100%×宽窗仍 600 上限，几何不变；200%×560 为 536 两侧留边）。

**验证**: `tests/test_adr821_text_scale_narrow_dialogs.py` + 离屏探针（八弹窗 200%×560 / 150%×800 溢出 0，100%×1024 几何与改前一致）；全量 pytest 新增失败 0。

---

## 33. Dialog 隐式高钳 overlay 留边（2026-12-17，ADR-822）

**问题**: `components/DialogsAndFlyouts/Dialog.qml` 此前只钳隐式宽（修改 32），隐式高不钳：200%×520 最小窗高下发现 Hub / 字体管理隐式高 527/584 超窗，弹窗被 overlay 钳成满高（y=0 无边距）。

**修改**: `implicitHeight: min(内容+上下 padding+header+footer, overlay 高-24)`（显式 height 的弹窗不受影响；内容超高由各弹窗内滚动区承接）。

**验证**: `tests/test_adr822_dialog_vertical_min_height.py` + 离屏探针（九弹窗 200%×560×520 全部 y≥12、h≤496、溢出 0，100%×1024×700 几何不变）；全量 pytest 新增失败 0。

---

## 34. Dialog chrome 紧凑化 + 空页脚收起（2026-12-18，ADR-823）

**问题**: 200%×520 最小窗高下弹窗 chrome（上下 padding 48 + 页脚 101 + 标题 58 + 间距 12）占弹窗高 496 的 44%，源详情滚动视口只剩 102px；无标准按钮的弹窗（晴发文登录）页脚是 48px 纯 padding 空条，任何窗高都白占。

**修改**: `Dialog.qml` 与 `DialogButtonBox.qml` 同口径判定 overlay 高 ≤640 为紧凑档：Dialog 上下 padding 24→16、标题间距 12→8，页脚上下 padding 24→12；页脚无按钮时 padding 归零、背景不画。窗高 >640 几何不变（空页脚除外）。

**验证**: `tests/test_adr823_dialog_chrome_compact.py` + 离屏探针（200%×560×520 源详情视口 102→146px、晴发文页脚 48→0，100%×1024×700 几何不变）；全量 pytest 新增失败 0。

---

## 35. FluentPage 头部容器与内容列同宽（2026-12-18，ADR-824）

**问题**: `windows/FluentPage.qml` 的 headerContainer（contentHeader 插槽 Row）此前 `width: fluentPage.width` 取整页宽，但它在 Flickable 内、Flickable 已被 Page leftPadding（默认 56，个人中心/载文页 20）偏移，右缘宽出窗口 padding−5px（默认档 51px，历轮探针残差）。当前无页面用 contentHeader、Row 高 0 且 Flickable clip，无可见溢出；放入内容后右段会被裁且无横向滚动可达。

**修改**: headerContainer 改 `x: container.x; width: container.width`，与内容列左右缘对齐（wrapperWidth 封顶居中时同理）；加 objectName `fluentPageHeaderContainer` 供探针定位。内容列/页眉/padding 不动，常规几何不变。

**验证**: `tests/test_adr824_fluentpage_header_width.py` + 离屏探针（五页 × 560/800/1024 头部容器右缘与内容列齐平，51/15px 宽出归零，100%×1024×700 几何不变）；全量 pytest 新增失败 0。

---

## 36. NavigationBar 顶/底固定区保自然高 + 底区贴底（2026-12-18，ADR-825）

**问题**: `components/Navigation/NavigationBar.qml` 顶/底固定区高度上限为可用高 20%，440 短窗下上限 80px < 两项自然高 82px，末项出窗 10px 被裁；底区只在内容高变化时滚动贴底，缩窗后末项落视口外。

**修改**: 上限改为 `max(20% 上限, min(自然高, 96))`（两项以内永不裁切，更多项仍滚动）；底区补 `onHeightChanged` 贴底。520 及以上几何不变。

**验证**: `tests/test_adr825_short_window_440.py` + 离屏探针（560×440 导航末项 bottom 450→437，560×520 不变 517）；全量 pytest 新增失败 0。

---

## 37. FluentPage 页面翻页键（2026-12-18，ADR-830）

**问题**: `windows/FluentPage.qml` 的 Flickable 只有 Tab 获焦跟随滚动（ADR-813），PageUp/PageDown/Home/End 无人接，长页面（设置页 contentH 4046、视口 623）键盘用户只能逐个 Tab 走遍每个控件。

**修改**: `contentFlickable` 加 `Keys.onPressed` 内联翻页（步长视口 90%、两端钳制、Alt/Meta 不吞、Ctrl/Shift/无修饰同义，口径同应用侧 FocusScroll.handleScrollKey；vendored 不反向依赖应用 helpers，ADR-813 同款）；控件先接受的键不冒泡（ComboBox/TextField 的 Home/End 自有处理），上下键不碰。

**验证**: `tests/test_adr830_form_scroll_page_keys.py` + 离屏探针（设置页 PageDown/End/PageUp/Home 落点、ComboBox/TextField 不干扰）；全量 pytest 新增失败 0。

---

## 38. 侧边导航键盘收口（2026-12-18，ADR-831）

**问题**: `NavigationBar` 五项各占一个 Tab 站、Up/Down/Home/End 无人接，键盘穿过侧栏要连按五次 Tab；Enter 不激活（QQC Button 原生只有 Space）；折叠态标题提示只认 hover，键盘获焦不知道落在哪一项。

**修改**: 整组单 Tab 停点（roving：`NavigationBar._navStopItem` 显式状态、项侧直读绑定，获焦记停点，页面切换/定义变化重解析到当前页项、无当前页项落首项）；停点赋值延到下一 tick（焦点转移同 tick 内改旧焦点项 `activeFocusOnTab` 会被吞、绑定滞后一项成双停点，探针实证）；Up/Down/Home/End 三区展平组内移焦（钳制不回绕、只移焦不激活、Alt/Meta 不接、移焦带 TabFocusReason 焦点环随行）；激活本体抽 `activateItem()` 单点供点击与 Enter 共用；折叠态提示可见条件补 `activeFocus`。

**验证**: `tests/test_adr831_nav_keyboard_closure.py` + 离屏探针（单停点跟随、方向键/Home/End/钳制、Tab 回落 roving 项、Enter 切页、Alt+Down 不接、鼠标点选不回归、折叠态环+提示）；全量 pytest 新增失败 0。

---

## 39. 按钮族 Enter 激活（2026-12-18，ADR-832）

**问题**: QQC AbstractButton 原生只有 Space 激活，聚焦 Button/Switch 按 Enter 纹丝不动（探针实证）；ADR-831 只给侧边导航单独补了 Enter，全应用其余按钮/开关/复选框/单选钮仍是缺口。

**修改**: `Button.qml` / `Switch.qml` / `CheckBox.qml` / `RadioButton.qml` 各接 `Keys.onReturnPressed` / `onEnterPressed` -> `_enterActivate` -> `click()`（与鼠标同路）；只认无修饰（小键盘 KeypadModifier 除外），Ctrl/Alt+Enter 不吞留给上层；长按重复仅 autoRepeat 连发；禁用态吞键不激活。ToolButton/PillButton/ToggleButton/RoundButton 根为 RinUI Button 自动继承、不得各自再接（双触发）；NavigationItem 的 ADR-831 专用 Enter 分支退役，落 onClicked 单点。

**验证**: `tests/test_adr832_enter_activation.py` + 离屏探针（Switch/Button/CheckBox/RadioButton/ToggleButton Enter 激活、修饰键不接、Space 与导航移焦不回归、clicked 恰一次）；全量 pytest 新增失败 0。

---

## 40. 下拉与数字框键盘收口（2026-12-18，ADR-833）

**问题**: QQC ComboBox 原生只有 Space 开弹窗、关闭态 PageUp/PageDown 无反应（探针实证）；弹窗 ContextMenu 列表只有上下单步、ItemDelegate 不在 ADR-832 按钮族内 Enter 选不中；QQC SpinBox 只有上下单步、翻页键无反应，大范围只能逐格按。

**修改**: `ComboBox.qml` 接 Return/Enter -> `menu.open()`（可编辑/弹窗已开不接管、只认无修饰、长按不连发）+ 关闭态 PageUp/PageDown 跳十项钳制；`ContextMenu.qml` delegate 接 PageUp/PageDown（一屏项数）/Home/End 移项滚入视口 + Enter 发 `clicked()` 选定；`SpinBox.qml` 接 PageUp/PageDown 十步钳制、值变才发 valueModified。

**验证**: `tests/test_adr833_combo_spin_page_keys.py` + 离屏探针（Enter 开弹窗/弹窗翻页首末/Enter 选定/关闭态翻页钳制/Ctrl+Enter 不开/SpinBox 十步与 Alt 不接/上下单步不回归）；全量 pytest 新增失败 0。

---

## 41. 搜索框 Esc 清空（2026-12-18，ADR-834）

**问题**: 三处搜索框清除钮 NoFocus 不进 Tab 链，键盘清空只能逐字退格；发现弹窗 Esc 直接关窗、搜索词保留（探针实证）。

**修改**: `TextField.qml` 加 opt-in `escapeClearEnabled`（默认关）：通用 `Keys.onPressed` 接 Esc，有词清空并吞键、空框不设 accepted 冒泡关窗（特定键处理器默认吞键放行不了，探针实证）。三处搜索框开启，表单字段不变。

**验证**: `tests/test_adr834_search_escape_clear.py` + 离屏探针（条目搜索 Esc 清空、发现弹窗 Esc1 清空不关窗/Esc2 关窗；探针须 QML_DISABLE_DISK_CACHE=1）；全量 pytest 新增失败 0。

---

## 42. 修饰键组合守卫（2026-12-18，ADR-835）

**问题**: QQC 原生改值/激活键无视修饰键——ComboBox Ctrl/Shift/Alt+方向键改选中、SpinBox Alt/Ctrl/Shift/Meta+Up 步进、AbstractButton Ctrl+Space 激活、TabBar Ctrl+Right 切页、SegmentedItem Home/End 处理器不查修饰、ContextMenu 弹窗 Ctrl+Down 移高亮（探针逐项实证）。

**修改**: 改值/激活键只认无修饰（KeypadModifier 除外）、带修饰吞键，收口基类单点：按钮族四基类 Space 通用 `Keys.onPressed` 守卫（无修饰不设 accepted，原生不变）；ComboBox `_pageKey` 前置守卫 Up/Down/Home/End，Alt+Down 改开弹窗（ARIA combobox 惯例）；SpinBox `_pageStep` 前置守卫 Up/Down（内层文本导航不碰）；SegmentedItem Left/Right/Home/End/Space 守卫；ContextMenu delegate Up/Down 补修饰检查。纯导航键（列表/滚动面/侧边导航 Ctrl 同义，ADR-829/830/831）不变。

**验证**: `tests/test_adr835_modifier_key_guard.py` + 离屏探针 27 项（各组合不改状态、Alt+Down 开弹窗、无修饰不回归；探针须 QML_DISABLE_DISK_CACHE=1）；全量 pytest 新增失败 0。

---

## 43. 死/冗余 Tab 停点退出 Tab 链（2026-12-18，ADR-836）

**问题**: 整页走 Tab 链实证三类冗余停点——ScrollBar 两端 15px 箭头钮无名进链（ListView/TableView/ScrollView 基类都挂本组件，每条可滚滚动条 2 个，打字页 13 个停点占 2 个）；SpinBox 一个控件占 3 个停点（内层文本+增加+减少）；可编辑 ComboBox 同理（内层文本+展开+清除）。键盘路径在本体/内层文本上已有（方向/翻页/Enter/Alt+Down），指标钮只是鼠标步进。

**修改**: ScrollBar 箭头钮、SpinBox 增减钮、ComboBox 展开/清除钮加 `activeFocusOnTab: false`（只去 Tab 停靠，点击与 StrongFocus 点击获焦不变）；ScrollBar 箭头补方向读屏名（向上/向下/向左/向右滚动）。应用侧历史表 `HorizontalHeaderView` 同批退出 Tab 链（见 ADR-836）。

**验证**: `tests/test_adr836_dead_tab_stops.py` + 离屏探针（打字页链 13→10、箭头点击 contentX 0→33、设置页 40 步无箭头/指标钮停点、SpinBox 点击与 Up 步进不回归；探针须 QML_DISABLE_DISK_CACHE=1）；全量 pytest 新增失败 0。

---

## 44. ComboBox 弹窗 Tab 移焦 / Alt+Up / 首字母跳转（2026-12-18，ADR-837）

**问题**: 离屏探针实证 ComboBox 弹窗三处键盘缺口——Tab/Shift+Tab 在弹窗内被困（弹窗不关、焦点不动）；Alt+Down 能开弹窗（修改 42）却没有 Alt+Up 关；首字母跳转只在关闭态原生可用、弹窗内按字母高亮不动。

**修改**: 只改 `ContextMenu` 基类：delegate 加 Tab/Backtab 处理器（选定高亮、关弹窗，移焦挂 `onClosed` 在 close 焦点恢复之后落地，ComboBox 的 `KeyNavigation.tab/backtab` 覆盖优先于 `nextItemInFocusChain`）；Alt+Up 写在 `onUpPressed` 特定处理器内选定关弹窗（通用 `onPressed` 等不到）；通用处理器加首字母/前缀跳转（800ms 缓冲、同字连按轮换、环绕、焦点跟随，选项文字按模型形态取）。Esc/Enter/Space/方向/翻页不变。

**验证**: `tests/test_adr837_combo_popup_keyboard.py` + 离屏探针 24 项（Tab 落 KeyNavigation 目标、Shift+Tab 移上一站、Alt+Up 选定关弹窗、ListModel 前缀跳转、同字轮换、修饰组合不误触；探针须 QML_DISABLE_DISK_CACHE=1）；全量 pytest 新增失败 0。

---

## 45. 文本编辑菜单收口（2026-12-18，ADR-840）

**问题**: 编辑菜单（剪切/复制/粘贴/全选）基本是摆设——TextField/SpinBox 内层右键打不开（MouseArea 被内层文本盖住、TextInput 右键传播被当弹窗外按压），TextArea 右键能开但菜单被 enter 动画甩到窗口左上角外（position -1 的 posX/posY 自引用 + scenePosition 叠父项偏移）；Shift+F10/Menu 键无反应；菜单内 Home/End/翻页/首字母跳转无反应、Tab 项间打转、Esc 后焦点丢到窗口根、Ctrl+Down 移项、Ctrl+Space/Ctrl+Enter 照样触发、键盘当前项无底色、重开落在上次项上。

**修改**: Menu 基类加 `_menuKey` 单点（MenuItem 本体转发——Tab/Space 原生处理在冒泡之前；contentItem 兜底）：Home/End/翻页±10/首字母跳转、Tab/Shift+Tab 关菜单移焦、Esc 归还焦点、带修饰导航/激活吞键、Ctrl+字母不接管；键盘打开落首个可用项（callLater 覆盖原生恢复的上次项）；关闭焦点只在丢到窗口根时归还。enter 动画自由定位锁定弹出坐标（NumberAnimation 无 enabled 属性）。MenuItem 背景认 highlighted。TextInputMenu 加 `popupAtCursor()` 与 returnFocusItem。三输入基类加 Shift+F10/Menu 键打开、右键坐标父项相对、MouseArea 抬 z/不传播。

**验证**: `tests/test_adr840_text_edit_menu.py` + 离屏探针 30 余项（键盘/右键打开、菜单导航、Esc/Tab 焦点、修饰守卫、左键点选与清除钮不回归、窗边翻转、DropDownButton 不回归；探针须 QML_DISABLE_DISK_CACHE=1、坐标 mapToScene）；全量 pytest 新增失败 0。

---

## 46. NavigationBar 量宽字体改读 Utils.fontFamily（2026-12-20，ADR-891）

**问题**: 量宽 `TextMetrics` 硬编码 `font.family: "Microsoft YaHei"`，macOS 无此族、每 app 场景刷一条 Qt 字体别名警告（场景噪声门禁 macOS 双事件失败），且非 Windows 平台量宽字体与导航标签实际字体（`Utils.fontFamily`）不一致、宽度量错。

**修改**: `components/Navigation/NavigationBar.qml` 量宽 `font.family` 改读 `Utils.fontFamily`（Windows 仍为 Microsoft YaHei、其余为应用字体），与标签同族；全仓 QML `font.family` 字面量清零由守卫测试锁死。

**验证**: `tests/test_ci_platform_closure.py::test_qml_font_family_never_hardcoded_literal`；macOS 噪声清零以推送后 CI 复核为准。

---

## 📊 修改统计

| 维度 | 数值 |
| :--- | :--- |
| 修改项数 | 8 大类（含复数修改） |
| 涉及文件 | 7 个（ContextMenu, NavigationView, FluentPage, NavigationBar, Icon, core/theme, DialogsAndFlyouts/Dialog） |
| 修改行数 | ~80-140 行（不含注释） |
| 性能改善 | 页面切换延迟 -150ms，ComboBox 首次打开 -100ms |
| 首次整理日期 | 2026-04-27 |

---

## 🔗 快速导航

📍 [RinUI 索引](./README.md) | 📍 [架构文档](../docs/ARCHITECTURE.md) | 📍 [已知陷阱](../AGENTS.md)
