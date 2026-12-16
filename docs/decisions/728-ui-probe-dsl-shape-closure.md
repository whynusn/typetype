# ADR-728: 场景 DSL 形状收口——写错的场景不再绿灯

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> `tools/ui_probe/` 场景引擎。起因：PR #55 CI 三平台测试
> 仍红（远端 head `8d1a345` 未变，本地 ADR-726/727 修复
> 待 voyager 推送后远端重跑，voyager 本轮仍不在线）；
> Copilot 评审仍为 2026-12-08 一条 COMMENTED，无新意见；
> texts PR #2 远端 `52f9bb3` 未变，hub PR #2 远端
> `c525c27` 未变（本地 `f2fb7b6` 已修 schema 待推，
> verify 无签名为既有治理例外）。本轮延续假成功审计，
> 把核实前移到 DSL 形状层。

## 背景

探针实测（改前）同类假成功成组存在，引擎只拦未知
expect 字段与未知选择器字段，步骤层与类型层全靠
truthiness / `int()` 强转：

- 错位字段静默不生效：`click`/`key` 步骤写 `expect`、
  `wait` 写 `expect` 无 `until`、`wait` 的 `until` 与
  `ms` 并存（ms 被忽略）、字段名拼错（`timout_ms`）
  全部照样 pass。
- 假 bool 反转语义：`allow_unreachable: "false"`（带
  引号）truthy 反而豁免落点核实；`exists: "false"` /
  `visible: "false"` 判过；`no_new_messages: "false"`
  反而开启检查。
- 空动作空转：`set` 无 `props`、`type` 无 `text`（打
  空串）、`assert` 无 `find`（匹配根节点）、
  `expect: {}` / `prop_equals: {}` 全部 pass。
- 选择器形状：`index: -1` 静默取最后一个命中、
  `text: ""` 包含匹配恒真、`context` 与其它字段并存
  时其它字段被忽略、`role` 拼错只报定位不到。
- 读回强转：节点无 `visible` 属性时 `read_prop` 返回
  None，`bool(None)=False` 让 `visible: false` 在无此
  属性的节点上假成功；`prop_gt` 的 bool 读回
  `True > 0` 判过；`min_width: NaN` 恒判过。
- 顶层形状：`mode` 拼错落进 component 分支、`seed`
  字段拼错静默不播种、app 场景写 `target` 不生效、
  `steps` 缺失/为空跑 0 步 pass。

## 决策

- 新增三层形状校验（`scenario.py`）：
  `validate_expect` / `validate_step` / `validate_spec`。
  未知或错位字段（每种动作有字段白名单）、错类型
  （bool 只认真 bool、计数/超时只认非负整数、数值界
  只认有限数值）、空断言、空动作一律执行前报错；
  `exists: false` 不许与其它断言并存（求值直接返回，
  并存等于写了不生效的断言，`no_new_messages` 除外）。
- `run()` 装配前整场景预检：形状错误不启动客户端、
  一次性报全，记 `setup_error`。`run_step` /
  `evaluate_expect` / `evaluate_until` 直调同样校验
  （轮询前先验形状，不把形状错误当条件未成立重试）。
- `Selector.from_dict` 补类型校验：字符串字段非空、
  `role` 限已知角色、`path` 限索引路径、`props` 非空
  对象、`index` 非负整数、`context` 不许与其它字段
  并存；`resolve_one` 对直接构造的负 index 同样报错。
- 读回口径收紧：`visible`/`enabled` 读回必须是真
  bool，数值比较（`prop_gt`/`prop_lt`/`min_width`/
  `min_height`）不认 bool 与 NaN/Inf。
- 合法语义保留：`assert` 无 `expect` = 存在断言
  （3 处在用）、`type` 的 `text: ""` 显式空串、
  `text_equals: ""`、裸 `wait`/`pump` 默认泵送、
  `snapshot` 无 `find` 拍根节点。47 条真实场景
  （808 步）全部通过新校验，场景文件零改动。

## 后果

- 产品代码零改动，无界面变化、无截图。旧测试 5 处
  钉的正是假成功口径（visible 读回 1/0 强转、type
  无 text、set 无 props、assert 无 find、选择器
  context 全字段并存），按新口径修正并注明 ADR-728。
- 新增守卫 `tests/test_ui_probe_dsl_shape_adr728.py`
  94 则：非法/合法形状参数化、47 条真实场景全校验、
  预检不装配、无 visible 属性不假成功。
- CI 是否转绿仍要等积压推送（voyager 不在线，本地
  90 提交待 merge 整合）后远端重跑验证；Windows 红
  因 annotation 无节点信息仍未确证同源，不预先猜修。
