# ADR-145: 和弦模式逻辑击键（重实现）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

和弦输入（多指同时按下组成一个和弦）若按物理按键计数，击键、
码长、键准都会被和弦内多余物理键虚增。fork wllwwa 0c47276 的口径
是对的（提交按字符数计逻辑击键，退格单独计一次，开关实时生效），
但它是旧单体 SettingsPage + 直接改 key_stroke_count 的写法，dev 已
组件化设置页 + 事件源化，须在此重实现。

## 决策

- 配置：RuntimeConfig 新增 typing 段 TypingConfig
  （chord_mode_enabled，默认 False），_from_dict/_to_dict/reload/
  update_typing_config 全链路；非法类型回 False。
- 事件：新增 LogicalKeyCounted(count) 事件，apply_event 按 count
  加到 key_stroke_count（非正数不产生事件，由服务侧守卫）；
  live 与回放同分支，verify_replay 仍通过。
- 服务：TypingService.accumulate_logical_key(count=1)，非正数忽略；
  公式（速度、码长、键准）不变，只换总按键数口径。
- 适配器为唯一计数点：runtime_config 实时读取（未注入视为关闭）；
  和弦模式下 handlePressed 在暂停恢复后直接返回（物理键不计数，
  Wayland/macOS 全局监听亦然）；handleCommittedText 按码点
  grow_length > 0 计逻辑击键（与 char_count 口径一致，非 UTF-16
  长度）；handleBackspace 在退格数之外补计 1 次逻辑击键（普通模式
  的退格物理键本由 handlePressed 计入，和弦模式下该路被抑制）。
- 桥接：Bridge.chordModeEnabled 属性 + chordModeChanged 信号 +
  setChordModeEnabled 槽（等值静默，防 QML 反馈环）；容器把
  runtime_config 注入 TypingAdapter。
- 设置页：新增 settings/TypingSection.qml（和弦模式开关卡片，
  遵循 NetworkSection 的等值守卫写法），qmldir 与 SettingsPage
  编排同步。
- 绝不用延时/时间窗口检测：逻辑击键只在提交/退格这两个明确的
  输入事件边界计数，避免误伤手速快的串行输入用户。
- 开关实时生效（下一次统计事件起），已完成会话不重新换算；
  普通模式行为不变。

## 后果

- 和弦用户击键、码长、键准按逻辑击键重算；历史/分片/完成快照
  使用产生它们时的口径。
- 不改 CHANGELOG 以外：本项为用户可见新开关，CHANGELOG 记一条。
