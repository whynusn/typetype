# ADR-722: presentation 层直达面形状收口——校验在清状态之前、pending 单点清洗、别名全断

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `presentation/text_load_coordinator.py` +
> `presentation/bridge.py` 残余 Slot +
> `presentation/adapters/typing_adapter.py` +
> `presentation/models/open_library_model.py` 与
> text/registry/local_article/wenlai/font adapter 收尾 +
> `utils/slice_snapshot.py` pending 清洗单点。承接
> ADR-715~721 直达面系列（presentation 层此前只有
> Bridge 部分 Slot 与 adapter 家族收口，coordinator
> 全线未收口）。

## 背景

探针实测（`/tmp/probe_pres.py`，QML/程序化直达面与
adapter 回包面）：

- coordinator 全线未收口：begin_request `str()`/`int()`
  强转毒化驻留，segment_index=NaN/inf/generator 裸崩
  且崩前 generation 已 +1（旧请求被误杀）；
  is_current_request bool/str 冒充段号假匹配、NaN
  裸崩；八个 property setter 裸赋值（pending=None/
  'abc'、segment_size='false'、group_size=NaN、十万字
  score 文本驻留），getter 返回内部 dict 别名；
  load_next_slice 毒化 .get 裸崩、pending 缺键先写
  title/backend 后 KeyError；段回包 payload 非 dict
  .get 裸崩、字段容器 str() 垃圾化、title 十万字整串
  emit、payload 别名 emit；standard 回包 text_id=None
  裸崩、10**30 先派发后崩；wenlai title 容器原样、
  pending score 先清后崩；load_random_slice total
  巨数全量物化挂死、str 比较裸崩、trainer=None
  assert 裸崩；clear_text_id(None) 先清状态后
  AttributeError。
- bridge 残余 Slot：loadFederatedEntrySegment 零校验
  （容器/None/NaN/十万字先清状态再派发、segmentSize=
  None 会话构建后裸崩、title 十万字驻留）；
  loadFederatedInlineEntry detail 非 dict 裸崩不发
  失败信号、content 容器先 prepare 后崩、sliceOptions
  非 dict 裸崩；_FederationSegmentAdapter 参数全量
  派发、回包容器 str() 垃圾化；setSliceCriteria/
  setupSliceMode criteria 原样驻留 pending；三个开关
  setter `bool('false')=True` 派发落盘；
  setKeyboardDevices None 裸崩/'abc' 逐字拆/容器
  str() 垃圾化；setTrendRange(['day']) unhashable
  裸崩；shuffleText/copyToClipboard 非 str 裸崩；
  进度恢复 progressKey 非 str 日志切片裸崩、
  restore='false' 假 bool 误删；queueTextSession
  容器 str() 垃圾化、十万字回显；weak practice
  weighted='false' 驻留落盘、get 毒化回 QML；
  previewRepoManifest 无 adapter 十万字回显；
  source refresh override 毒化派发/下游 unhashable；
  getRepos 等返回别名；typingHistory* 回包非 dict/
  缺键裸崩、NaN 进 Property；listAvailableInputDevices
  缓存行毒化裸崩、返回别名。
- typing_adapter：set_slice_index/setup_sourced_
  slice_mode 先写自有字段再派发、slice_total=NaN
  先写后崩、criteria 全毒化驻留；setup_network_
  session text_id 容器驻留；collect_slice_result
  先驻留后崩；set_current_slice_content/
  set_session_slice_size 直写 session 私有字段绕
  清洗；handleLoadedText(['doc']) 裸崩；
  recordPunctKey 毒化派发；get_slice_criteria_text
  metrics 毒化格式化裸崩；stats/score/options 别名。
- 收尾：open_library_model data 嵌套别名、toggleGroup
  传别名给 store、ctor store 抛错裸崩；text_adapter
  attachTextSession 非对象驻留、get_source_options
  毒化回显；registry source_statuses 嵌套别名；
  local_article flush 'false' 假 bool；wenlai
  current_text 别名/logged_in 假 bool；font
  list_fonts 别名。

## 决策

沿用 ADR-715~721 口径：身份整串拒绝不截断、展示
截断 512、bool 只认真 bool、计数钳 Qt 界、校验在
清状态/派发/写字段/落盘之前、失败不写状态、回包
非 dict/list 不冒充、getter 深拷贝断别名。合法语义
逐字保留（正文不设长度上限、text_id=-1 哨兵、
queue segmentIndex 0→1、trend 非法回退 day 等）。

1. **pending 单点**：`slice_snapshot.
   clean_pending_slice_params(value, base=None)` 复用
   sanitize_slice_metrics 叠加指标，再 advance_mode
   枚举、full_shuffle 真 bool；非 dict 回底副本、
   未知键丢弃。coordinator setter/getter/
   update_pending_slice_params、bridge setSliceCriteria/
   setupSliceMode/进度恢复、typing criteria 共用此
   单点，pending 缺键/毒化读时自愈不再 KeyError。
2. **coordinator**：begin_request 全量校验在
   generation+1 之前，非法不推进不改 active；
   is_current/is_active 只认真类型匹配，
   TextSessionRequest 构造清洗。八个 setter 清洗
   （非法保留原值）、getter 拷贝，新增
   source_slice_title property（bridge 不再直写
   私有字段）。段/standard/wenlai 回包先全量校验
   再写状态/emit，emit 清洗后新 dict 断别名，
   pending score 失败不丢。导航读时清洗自愈；
   随机选片改算术选第 k 个未访问，巨数 total 不
   物化、无死循环；trainer/bridge 缺失静默返回
   不 assert、不先清后崩。
3. **bridge 残余 Slot**：联邦载文两入口与
   _FederationSegmentAdapter 参数先校验再清状态
   派发，非法发既有 textLoadFailed 有界文案不回显
   输入；criteria 清洗后驻留；开关只认真 bool，
   毒化发 changed 回滚控件不落盘；键盘设备只认
   身份 str 列表；trend/shuffle/clipboard/进度恢复/
   queue/weak practice/preview/refresh override
   同口径；getRepos/getRegistryIndex/
   loadSliceMetricsPrefs/getFederatedSourceStatuses
   深拷贝、非 dict/list 回空形状；typingHistory*
   行清洗、NaN 不进 Property、maxRecords 钳
   config 值域；input devices 缓存清洗后驻留、
   返回拷贝。pending 别名 mutate 全改
   update_pending_slice_params/赋值回写。
4. **typing_adapter**：slice index/total/size 与
   criteria 先清洗再写字段/派发，非法整动作拒绝；
   network session 身份校验在派发前；
   collect_slice_result 非 dict 不派发、dict 清洗
   断别名；content 走 session 公开 setter、size
   本层清洗后写（session 无公开 setter）；loaded
   text/标点键码/criteria 文本同口径；stats/
   score_data/options 深拷贝。
5. **收尾小节**：model data/set_entries/toggleGroup
   深拷贝、ctor store 抛错降级空状态；text
   attachTextSession 鸭子校验、source options 清洗
   拷贝；registry source_statuses 深拷贝+展示
   截断；local flush/wenlai logged_in 只认真 True；
   wenlai current_text 返回清洗拷贝；font
   list_fonts 条目重建拷贝。

## 验证

- 收口测试 70 则
  （`tests/test_adr722_presentation_shape_closure.py`，
  参数化覆盖每类确认缺陷的毒化与合法两路）。
- 旧断言按新口径更新：coordinator 随机 helper 改
  randrange 口径、prepare 假 bool、typing 只读属性
  identity 改值断言（adr545/564）；bridge queue/
  segmentSize/on_fail 清洗、开关无 updater 回滚、
  别名 is 改相等+非同一、keyboard 不再 str() 强转、
  maxRecords 值域、weak practice 静态断言
  （adr580/581/583/584/585、weak_practice）。
- ruff/分层/动态执行/ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- setup_sourced_slice_mode total 钳 MAX_QT_INT 后
  派发，SessionContext 仍按 total 分配 per-slice
  列表——分配在 session 层，巨数 total 的内存面
  未在本轮收口；payload index>total 只钳界不拒绝。
- 设备路径 ≤512 整动作拒绝（listener 侧 ≤4096）；
  authority/entryId ≤512、revisionId ≤128 与下游
  既有口径一致，超限提前失败不清状态。
  progress_id 超 512 时 usecase 身份校验清空
  identifier 的 key 碰撞为既有口径，未改。
- 深拷贝只复制 plain 容器，非 plain 对象原样
  返回；条目/statuses 为 JSON 形数据，嵌套
  dict/list 已断别名。score_data 深拷贝每次访问
  有成本，调用频率低未缓存。
- 直达面系列至此覆盖 presentation 全层；下一
  候选为 QML 侧参数形状复查，或回到「布局自己
  会说话」主线未尽项（父级定方向）。
