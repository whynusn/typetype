# ADR-888: ruff format CI 修复——两处长断言行格式化

<!-- 状态: accepted | 决策日期: 2026-12-20 | 最后验证: 2026-12-20 -->

> 日期：2026-12-20 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，仅两个测试文件格式化，
> 无产品代码、无界面变化。

## 背景

ADR-786–887 共 102 条提交推送后 PR #55
第三轮 CI 启动，`代码格式检查`
（`ruff format --check .`）双事件均失败。
本地复现：`tests/test_adr843_font_drop_import.py`
与 `tests/test_adr848_ttc_font_import.py`
各有一条字体对话框过滤器长断言行未按
ruff format 折行（ADR-867/868 扩过滤器
后缀时写入，历轮只跑了 ruff check 未跑
全仓 format --check）。

## 决策

对两文件跑 `ruff format`，仅断言折行，
语义不变。本地验证：全仓
`ruff format --check .` 1151 文件全过；
两测试文件 10 passed。
