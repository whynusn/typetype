# ADR-147: 错一罚五（默认关 + 设置开关）

<!-- 状态: accepted | 决策日期: 2026-11-01 -->

## 背景

fork b2caded（m205k9b）把速度公式改为有效字数：已打字数 -
错字数 × 5，最低为 0（例 240 字错 10 个，速度 240 → 190）。
用户已批准“做”，但默认开还是开关未明定。

## 决策

- 默认关：开启会改变现有速度体验、旧分数不可比，按用户规则
  （会改体验的才加开关）做成设置开关，不无声替换口径。
- 速度单点在 SessionStat.speed：penalized_char_count 属性恒可算，
  speed 按 penalized_speed_enabled 字段分支；实时、峰值、历史、
  成绩文本均读 .speed，故一处改动全链路一致。
- 开关全链路：TypingConfig.penalized_speed_enabled（_from_dict /
  _to_dict / update_typing_config）→ container 以 provider 可调用
  注入 TypingService（仿 ADR-144 clock 注入，领域层不直引配置）
  → 服务在 _record 后与 reset 后同步标志进 score_data → Bridge
  属性/槽 + TypingSection 开关，切换时 Adapter 立即同步并重发
  速度信号（无需等下一个事件；峰值只取最大，切换不回落）。
- 回放等价：罚五是会话级设置而非事件，replay() 以参数传入并
  作用于每次换新的状态（含 SessionReset 后），verify_replay 以
  同一参数重建；states_equal 增加该字段比对，否则峰值在开/关时分叉。

## 测试

tests/test_penalized_speed.py：钳制、默认关旧口径、开启口径、
服务同步 + 回放等价、配置往返、桥接/QML 开关断言。
