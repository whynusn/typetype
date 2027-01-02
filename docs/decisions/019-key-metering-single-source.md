# ADR-019: 按键计量单一来源与平台分工

<!-- 状态: accepted | 决策日期: 2026-10-24 | 最后验证: 2026-10-24 -->

## 背景

Phase 2 路线图原定“四平台物理键计量统一，Windows 补 WH_KEYBOARD_LL”。
核查代码后， premise 不成立，需以证据纠正。

## 核查结论

- 计量早已统一：QML 路径（Windows / Linux X11）与全局监听器路径
  （Wayland evdev / macOS）最终都汇入 TypingAdapter 同一组方法——
  handlePressed 计键数、handleBackspace 计退格、recordPunctKey 计标点；
  文本提交 handleCommittedText 本身不计键数（只发信号）。
  QML 侧以 `isSpecialPlatform` 分流：特殊平台下 onTextChanged 不调
  handlePressed（首键启动分支除外），避免两路重复计数。
- Windows 不需要全局钩子：Windows 上 QML Keys 可用，挂 WH_KEYBOARD_LL
  后同一物理键会同时走 QML 与监听器两条路，键数翻倍；且本机无 Windows
  环境可验证钩子行为。X11 同理。
- 残留的唯一 race：特殊平台首键，QML 启动分支与监听器事件竞态时可能
  多计 1 键（会话数百键中可忽略）；QML 首键分支是监听器缺席时的兜底，
  不宜删除。

## 决策

- 不实现 Windows WH_KEYBOARD_LL；工厂的 Windows / X11 返回 None 是刻意
  设计，在 `key_listener_factory.py` 与 `ports/key_listener.py` 中写明原因，
  防止后人“补齐”。
- 以测试锁死计量不变式（tests/test_key_counting.py）：监听器按键恰好
  +1 键、提交不计键、退格 +1 退格 +1 键、修饰键忽略。
- 物理键事件已随 2a 进入事件日志（KeyCounted / BackspaceCounted /
  PunctKeyRecorded），来源归因（QML vs 监听器）如需审计可后续在事件上
  加 source 字段，不改计数语义。
