# ADR-715: Bridge Slot / 打字身份直达面形状收口——非法身份不驻留、光标不溢出、版本不冒充

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `utils/safe_numbers.py` + `domain/typing_events.py` +
> `application/session_context.py` +
> `application/gateways/score_gateway.py` +
> `presentation/bridge.py` +
> `presentation/adapters/typing_adapter.py` +
> `presentation/adapters/update_adapter.py`。承接
> ADR-714 列出的 bridge Slot 入参候选。开轮查 CI：
> typetype PR #55 远端仍 75e2d28，Linux/macOS 红为
> 已知（修复在未推积压）；voyager SSH 连接关闭，
> 待推不变。

## 背景

探针实测（Bridge Slot 是 QML 直达面、TypingAdapter /
UpdateAdapter / ScoreGateway 是程序化直达面、事件
apply 是回放面）：

- `setTextId(None/list)` 在 `text_id > 0` 裸崩；
  `True/3.7/10**30` 照单驻留进 Bridge、TypingService
  与 SessionContext，`textId` Qt int 属性读回溢出。
- `setCursorPos(None/10**30/True)` 灌入状态，后续
  `cursor_position + 1` 裸崩，`cursorPosChanged`
  emit 巨数 OverflowError。
- `downloadAndInstallUpdate(None/list/十万字)` 直达
  worker 空转联网；`_version_key(["1"])` 把容器
  str() 垃圾化成版本身份，十万字版本整串驻留进
  日志与错误消息。更新检查回包容器/十万字直发 QML。
- `setTextTitle(None/十万字)` 驻留状态；
  `handleCommittedText(None, …)` 让 normalize 裸崩、
  增量为容器时比较裸崩。
- 成绩项 unhashable 键（list）让 `key in set(...)`
  裸崩；无 runtime_config 时 slow limit 非法值
  `int()` 裸崩（与 ScoreTextConfig 钳制口径不一致）。
- `setLowerPaneFocused("false")` /
  `handleStartStatus("false")` 字符串为真，误置
  焦点/误启动计时；`on_key_received(None, …)`
  设备回调毒化键码进统计链。
- 事件回放面同款：TotalCharsSet/PlainDocSet/
  TextIdSet/TextTitleSet/ReadOnlySet/CursorMoved
  毒化载荷原样落状态。

## 决策

1. **身份/位置/展示文本清洗单点**（safe_numbers）：
   `clean_text_id` 只认正 int（整数值 float 认，
   bool 不认）且不超 `MAX_QT_INT`（2**31-1），非法
   回 0——身份不截断不钳制，钳制/截断即冒充另一篇
   文本；`clean_cursor_position` 非法/负数回 0、
   超界饱和（位置是量）；`clean_bounded_text`
   非 str 回空、超长截断，只用于标题等展示文本。
2. **Bridge Slot 入口收口**：setTextId/setCursorPos/
   setTextTitle/loadFullText（text/source/title/id）/
   requestLoadText/handleCommittedText/成绩项/
   bool 类 Slot（只认真 bool）/on_key_received
   （只认 int 键码）/downloadAndInstallUpdate
   （版本非 str/空/超 128 字整串拒绝并回失败状态，
   不截断冒充）/_on_update_check_finished 载荷清洗。
3. **下游同口径**：TypingAdapter 上屏/身份/光标/
   启动、SessionContext.set_text_id、ScoreGateway
   成绩项与 slow limit（clamp_finite_int 与配置同
   口径）、UpdateAdapter 下载入口与 _version_key
   与检查回包、资产条目非 dict 跳过。
4. **事件折叠收口**：apply_event 对总量（钳
   [0, MAX_SAFE_COUNT]、bool 回 0）/正文/身份/标题/
   只读（只认真 True）/光标统一清洗，live 与回放
   同口径，合法事件逐字不变。

合法数据逐字不变：正常 textId/光标/标题/版本/
成绩项/上屏文本行为与改前一致；标题超 512 字截断
为唯一可见收紧（此前十万字标题驻留并进窗口标题）。

## 验证

- 收口测试 53 则
  （`tests/test_adr715_bridge_slot_shape_closure.py`）：
  清洗单点值域、Bridge 各 Slot 毒化/合法两路、
  服务与事件回放毒化、SessionContext/ScoreGateway/
  UpdateAdapter 下游口径。
- ruff/分层/动态执行/ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- Bridge 其余 Slot（分片/练单器/文库等子系统入口）
  此前各 ADR 已分别收口，本轮只覆盖打字身份与
  更新直达面；新增 Slot 应复用 safe_numbers 单点。
