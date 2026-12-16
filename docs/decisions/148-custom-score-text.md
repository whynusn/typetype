# ADR-148: 自定义成绩文本

<!-- 状态: accepted | 决策日期: 2026-11-01 -->

## 背景

fork a732bb1 让打完后复制/分享的成绩文本可自定义：配置
score_text.enabled_optional_items + slow_chars_limit（默认 10）。
用户已批准“做”，默认包含项未逐项细定。

## 决策

- 默认全开：未配置时全部可选项开启，旧文本逐字不变；用户
  关掉某项后，复制文本与成绩消息（HTML/纯文本）均不再含该项。
- 必需项恒显：速度、击键、码长三项不在可选项列表中。
- 可选项（11 项）：错字、回改、退格、键准、字数、用时、键数、
  打词率、标顶、峰值、慢字词；fork 的 selections（选重）因 dev
  无选重统计字段而去掉，不填 0 占位。
- 慢字词：按耗时降序取 slow_chars_limit 条，上限钳制 1–10，
  默认 10；非法/重复键在配置层清洗。
- 落点：ScoreTextConfig（_from_dict/_to_dict/update_score_text_config）
  → ScoreGateway 持 runtime_config 并透传给 DTO 渲染
  （container 接线）→ TypingAdapter/Bridge 选项与开关接口
  → settings/ScoreTextSection.qml（qmldir + SettingsPage 编排）。

## 页面预算

SettingsPage 预算 70 → 74 行：新增成绩文本区块实例化（2 行注释
+ 3 行组件 + 1 空行），页面仍只做实例化，未写回布局本体，
属正当预算调整（测试用例本身允许 ADR 说明后调预算）。

## 测试

tests/test_score_text.py：默认文本不变、可选项隐藏、慢字取最慢
优先、dev 无 selections 键、配置清洗与钳制、桥接/QML 断言。
