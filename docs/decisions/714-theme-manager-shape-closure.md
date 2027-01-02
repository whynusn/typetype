# ADR-714: ThemeManager / RinUI 主题直达面形状收口——非法色不落盘、未知效果不发信号、系统主题异常不裸崩

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `RinUI/core/theme.py`（本地修改 11）+
> `RinUI/core/config.py` + `RinUI/core/launcher.py` +
> `RinUI/themes/theme.qml`。承接 ADR-713 列出的
> ThemeManager Slot 入参候选。开轮查 CI：typetype
> PR #55 远端仍 75e2d28，Linux/macOS 红为已知（修复在
> 未推积压）；voyager SSH 连接关闭，待推不变。

## 背景

探针实测（ThemeManager 是 QML context property，Slot 为
QML 直达面；darkdetect 是系统回调面；平台版本字符串是
import 期输入）：

- `set_theme_color("not-a-color"/"#12")` 照样落盘
  （ADR-713 只查非空 ≤64 字），QML `Qt.color()` 解析
  失败回透明、主色静默失效且无自愈；theme.qml 先把
  非法 hex 写进 `Utils.primaryColor` 才调 Slot。
- `apply_backdrop_effect` 未知效果在 Windows 上先 emit
  `backdropChanged` 再回 -1，QML 据信号把
  `backdropEnabled` 置真而效果并未应用；十万字入参整串
  print 刷屏。
- `set_window(None)`/无 `winId` 对象 AttributeError
  裸崩；同句柄重复 `load()` 无界重复登记；`windows`
  是类属性跨实例共享。
- darkdetect 抛异常（D-Bus 断开）让 `get_theme` Slot
  裸崩、监听线程静默死亡；回怪值（"Purple"）让
  `_update_window_theme` 查 `theme_dict` KeyError、
  QML `load_qml` 拿怪值拼类型名。
- `is_win10/is_win11` 对 `platform.version()` 少段/
  非数字 `int()` 裸崩，而 DEFAULT_CONFIG 在 import 期
  就调用——解析失败等于打崩启动；`check_darkdetect_
  support` mac_ver 空串同款裸崩，Windows release
  词典序比较让 "8.1" >= "10" 为真。
- launcher `setTheme/setBackdropEffect` 传字符串
  `.value` 裸崩，`setIcon(None)` `Path()` 裸崩；
  `toggle_theme` 嵌套赋值不触发保存，要等退出
  `clean_up` 才落盘，崩溃/强杀丢主题选择。

## 决策

1. **主题色值域单点**：`is_valid_theme_color`
   （config.py）与 QML 同口径走 `QColor.fromString`
   （hex #RGB/#RRGGBB/#AARRGGBB、命名色、transparent
   合法逐字保留），Qt 不可用回退 hex/transparent
   形状；`clean_ui_config` 与 `set/get_theme_color`
   共用，非法色拒绝不落盘、读回回默认。Slot 带
   `result=bool`，theme.qml 据返回值才写
   `primaryColor`。
2. **backdrop 先校验后动作**：效果不在四枚举回 -1
   不发信号不写配置不刷屏；平台不支持同款；成功后
   写配置再 emit。`get_backdrop_effect` 毒化回默认。
3. **窗口句柄登记收口**：`set_window` 只认正 int
   句柄、去重、封顶 64，非法回 False 不裸崩；
   `windows` 改实例级。`_apply_win10_effect` 效果与
   backdrop 颜色双校验回默认。
4. **系统主题安全读取**：`_system_theme` 只认
   Light/Dark，异常/怪值回 None；监听线程与
   `_actual_theme` 共用，后者恒回 Light/Dark；
   `current_theme` 载入与读回均三枚举校验。
   `toggle_theme` 切换即落盘。
5. **平台解析不裸崩**：Windows 只认 build 号
   （10240/22000），version 解析不了回不支持；
   mac_ver/release 数字解析失败回不支持。
6. **launcher 入口收口**：`setTheme/setBackdropEffect`
   枚举与等值字符串都认，其余 `ValueError`（消息
   截断）；`setIcon` 只认非空 str/Path ≤4096 字。

合法数据逐字不变：正常主题/颜色（含命名色）/背景、
枚举与字符串两种 launcher 调用行为与改前一致；
非 Windows 合法 backdrop 仍回 -2 不落盘（既有语义）。

## 验证

- 收口测试 76 则
  （`tests/test_adr714_theme_manager_shape_closure.py`）：
  合法/非法颜色清洗与落盘、backdrop 非法/不支持/
  成功三路信号与配置、set_window 非法/去重/封顶、
  toggle 非法/即时落盘、系统主题怪值/异常、平台
  版本解析、launcher 枚举/字符串/非法入参。
- ruff（launcher/config format 与 launcher 未用导入
  为既有未格式化状态，未全文件重排）/分层/动态执行/
  ADR 索引与全量测试结果见提交信息。无界面变化
  （theme.qml 仅返回值守卫，合法路径几何/文案不变）。

## 已知局限

- 非 Windows 上 backdrop 偏好仍不落盘（既有语义，
  设置页当前不暴露该选项）；若将来 Linux/macOS
  暴露背景效果设置，需另行决策持久化口径。
- bridge 其余 Slot 入参形状抽查仍为下一候选。
