# ADR-717: text/upload/char_stats 直达面形状收口——假 bool 不推进水位、不绕守卫、不写文件

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `presentation/adapters/text_adapter.py` +
> `presentation/adapters/upload_text_adapter.py` +
> `presentation/adapters/char_stats_adapter.py` +
> `presentation/bridge.py` 转发层。承接 ADR-716 已知局限
> （text/upload/char_stats 探针已确认缺陷）。

## 背景

探针实测（adapter 公开方法是 QML/程序化直达面、worker 回包
是程序化直达面、Bridge Slot 是 QML 直达面）：

- bool 误触发：`exportSnapshot(delta="false")` 走增量并
  confirm 推进水位；`exportDailyDetailGuarded(
  allow_overlap="false")` 绕过重叠守卫写盘记账；
  `importSnapshot(dry_run="false")` 反向误判为干跑；
  `upload(to_local="false")` 照样写文件更新配置；
  Bridge `generateWeakPractice(weighted_repetitions="false")`
  经 `bool()` 误开加权，`seed=True` 冒充固定种子 1。
- weights 裸崩：`loadWeakChars(weights="abc"/[1]/123)` 在
  `sorted(weights.keys())` AttributeError；键/值十万字、
  五千条目直达签名与 worker；n/sort_mode/repetitions/
  line_length/seed 毒化原样驻留 `_pending_args` 或直达 worker。
- path 家族先派发后崩：char_stats 全部带 path 入口对
  None/list/巨数/十万字路径先占在飞守卫派发 worker，再在
  worker 里崩；`buildDailyTrend(days=十万字)` 把整串 repr
  进失败信号（100025 字）；日期/单字/top_n/min_count 毒化
  同样先派发、靠服务层 repr 报错。
- text 面：`requestLoadText("")` 经 `get_text_source` 回退
  冒充默认源载文，None/list/十万字 key 直达 plan_load；
  `buildFileTextSession(slice_size=None/"10"/[])` 在
  `<= 0` 比较裸崩，True/3.7/巨数直达会话；回包
  text_id=10**30 emit 溢出 Qt int、source_label/segment_no
  十万字驻留、非对象回包被 `str(result)` 冒充正文、失败
  消息十万字整串 emit，失败回包还先写 segment_no。
- upload 面：title 十万字整串落盘 config label；title/
  content/source_key/file_path 非 str 靠下游异常兜底成
  泛化失败文案。
- Bridge 会话入口：`startFileTextSession(slice_size=None)`
  与 `setupSliceMode(slice_size=None)` 在 `<= 0` 裸崩，
  未知 kind 让 `TextKind(kind)` ValueError 裸崩且先清状态。

## 决策

沿用 ADR-715/716 口径：身份整串拒绝不截断、展示截断、
bool 只认真 bool、fail-closed、计数钳 Qt 界。

1. **CharStatsAdapter 入口收口**：全部公开方法派发前校验，
   非法发本方法专用失败信号（有界文案）、不派发 worker、
   不调服务。path 身份 ≤4096（空/NUL 拒绝，backup_path
   允许空/None 放弃备份）；delta/dry_run/allow_overlap/
   weighted_repetitions 非真 bool 整动作拒绝（不降级猜测，
   防 dry_run 反向误判）；days 1–365、top_n/min_count
   1–MAX_QT_INT、n 1–100000、repetitions 1–1000、
   line_length 1–10000、seed None 或 0–2^63-1，只认非
   bool int；日期按 check_day 同口径预校验（空/None 仍为
   今天语义）、区间起止有序、char 只认单字；sort_mode
   只认三枚举。weights 清洗单点：非 dict/超 64 条拒绝，
   键 ≤64 字 str、值有限非 bool 数值，其余条目丢弃，
   清洗后才进签名/worker；`_normalized_weights` 同步防御。
   回包守卫：弱字列表非 list/练习非 dict/守卫结果畸形回
   失败信号，失败消息截断 512。
2. **TextAdapter 收口**：source_key 身份 ≤512，空键拒绝
   不冒充默认源；slice_size/start_slice/index 只认非 bool
   正 int（≤MAX_QT_INT），attach 非法不替换当前会话；
   file_path/identifier 身份 ≤4096、version ≤128、
   kind 只认 TextKind、title 展示截断 512；回包只认带
   str text 的对象，text_id 经 clean_text_id（非法回 -1）、
   source_label 截断 512、segment_no 截断 128 且失败回包
   不写状态；失败消息截断 512。
3. **UploadTextAdapter 收口**：to_local/to_cloud 非真
   bool 拒绝不写文件；title 只认 str 并截断 512 再落盘，
   source_key 身份 ≤512、content 只认 str、file_path
   身份 ≤4096，非法回失败信号不更新配置。
4. **Bridge 转发层**：requestLoadText 空键在清状态前
   拒绝；weights 空 dict 归一 None 的既有契约保留、其余
   原样交 Adapter（`[]` 不再被真值吞掉）；seed 排除
   bool；weighted_repetitions 只认 True/1（既有 1/0
   契约保留）；startFileTextSession/setupSliceMode 的
   slice 参数与 kind 先校验后清状态。

合法数据逐字不变：正常载文/上传/快照/守卫/弱字行为与改前
一致。旧测试一处断言按新口径更新（失败回包不再写
segment_no，test_adr552）。

## 验证

- 收口测试 216 则
  （`tests/test_adr717_text_upload_char_stats_shape_closure.py`，
  参数化覆盖每个确认缺陷的毒化与合法两路）。
- ruff/分层/动态执行/ADR 索引与全量测试结果见提交信息。
  无界面变化。

## 已知局限

- ai_text / wenlai / ziti / font / trainer / local_article
  adapter 直达面未收口（updateBaseUrl/updateModel 十万字
  落盘、ziti setEnabled("false") 驻留、wenlai updateConfig
  strict_length 假 bool 等形态可见），下一轮 ADR-718 候选。
- QML 侧 bool 参数传 `"false"` 在 Qt 转换层已变 True，
  Python 收口防程序化直达（与 ADR-716 同款说明）。
