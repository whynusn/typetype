# ADR-786: CI 二轮残差——字体别名警告真修与信号时序断言

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-785（`bb410b2a`）推送后
> PR #55 CI 二轮结果收口。

## 背景（实证）

ADR-785 推送后 CI 二轮：`ci.yml` 双事件全绿；
Multi-Platform Tests Linux 仅 1 failed、macOS
2 failed（Windows 本轮结果见提交说明）——
ADR-785 的四类根因已清，残差两类：

1. **monospace 别名警告仍在**（macOS 场景噪声
   门禁）：ADR-785 的 `QFont.insertSubstitution`
   替身登记压不掉 Qt 的 "Populating font family
   aliases … missing font family Monospace"
   警告——QML 以通用名请求字体时 Qt 仍先为该
   族名填充别名表。替身登记只改解析结果，
   不改请求本身。
2. **ignored_sigchld 逃生开关时序断言**
   （Linux 1 failed）：ADR-785 把发 SIGTERM
   提前到启动后 1 秒验处置保留，CI 上 bootstrap
   1 秒内装好 handler，信号走优雅退出 143，
   断言 `poll() is None` 失败。处置保留本由
   矩阵单测锁死，launch 层再以时序验是巧合。

另 macOS `app-typing-keyboard-nav` 场景焦点
断言失败为既有间歇抖动（本地与历轮均偶发），
不在本 ADR 改动面。

## 决策

- **回退字体族用真实族名**：`font_setup.
  system_fixed_font_family()` 单点解析系统等宽
  族（解析不到回退通用名）；bootstrap 以上下文
  属性 `systemFixedFontFamily` 注入 QML；
  TypingFontConfig 回退与 TypingMainLayout 默认
  改读该属性，属性缺席（独立预览）回退通用名。
  Linux 上 FixedFont 本就是 monospace，逐字
  不变。替身登记保留，覆盖其它面偶发引用。
- **信号逃生开关 launch 断言去时序**：只验
  无警告、播满、存活；处置保留由矩阵单测锁死。

## 后果

- macOS/Windows 启动不再刷字体别名警告，打字区
  字体未就绪时直接用系统等宽字体渲染。
- launch 测试不再依赖 bootstrap 速度。
