# ADR-720: domain service 公开直达面形状收口——毒化不驻留、假 bool 不冒充、校验先于落盘

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `domain/services/`（trainer/weak_practice/typing/
> char_stats）+ `domain/typing_events.py` +
> `domain/metrics.py`；char_daily_report/char_stats_report
> 异常文案有界化。承接 ADR-719 已知局限（直达面系列下一
> 候选 domain services）。

## 背景

探针实测（`hidden_files/adr720_probe.py` + 两路审计探针，
毒化输入 None/list/dict/bool/"false"/NaN/inf/10**30/
十万字/unhashable）：

- trainer：group_size 字符串裸崩、True/2.5/巨数派发仓储；
  trainer_id None 派发；full_shuffle="false" 真值乱序；
  seed 容器在 Random 裸崩；仓储回包 groups=str 逐字拆段、
  dict 取键成段、条目非 str 先写 session 后 join 裸崩；
  set_segment 毒化裸崩、True 冒充段号落盘。
- weak：遍数/行长 "5" 裸崩、True 冒充、10**9 造无界材料
  池；weighted="false" 真值加权；stats 非 list/元素毒化
  裸崩；多字/十万字 char 驻留材料；错误率 inf/str 加权
  裸崩；Material 毒化字段使 text/total_chars 裸崩。
- typing：事件先记日志后 apply，毒事件驻留且回放再崩；
  清洗只覆盖 6 个事件，LogicalKey/Time/Punct/Slow/Fastest/
  Peaks 字段零校验直写（count=inf、time=nan 毒穿回放
  等价、key_code 十万字驻留）；set_read_only 假 bool 谎报
  已变化并刷毒事件；penalized provider "false" 冒充开；
  clock 返回 "x" 字符串重复 1000 驻留 timestamp；plain_doc
  短于 total_chars 时提交中途 IndexError 先写后崩；
  capture/history 回包 entries="abc" 拆字驻留、fastest
  毒化先写 score_data 后崩。
- metrics：_render 只认 precision，precision=None 透传
  一切毒值、非 None 时 str/list 裸崩、nan/inf/bool 放行，
  history 与 slice 口径不一致；date/slowChars 原样驻留且
  别名引用；registry 键碰撞静默覆盖。
- char_stats：accumulate char 毒化裸崩或先派发仓储、
  is_error="false" 记错误罚时；warm 容器冒充字集、元素
  毒化部分驻留、NBSP 与 accumulate 键分叉；get_weakest
  参数原样派发；build_report/daily top_n/char 校验在
  flush 落盘之后；allow_overlap/mark_synced="false" 绕
  守卫/推进水位；仓储 bool 回包 bool() 强转冒充；
  confirm_delta 身份不验/重复计/条目无上限/exported_at
  十万字直达水位；ledger/receipts 回包 str()/int() 强转
  冒充、毒化裸崩；slow limit=0 heap 裸崩、无命中路径
  绕过 limit；repo.get 异字/毒化回包驻留缓存。

## 决策

沿用 ADR-715~719 口径：身份整串拒绝不截断、展示截断、
bool 只认真 bool、计数钳界、校验在派发/落盘/写状态
之前、失败不写状态、回包非预期形状不冒充。界限与
usecase/adapter 值域对齐（id/标题 ≤512、group_size
≤100000、遍数 ≤1000、行长 ≤10000、条目 ≤100000/
1000000）。

1. **trainer**：id/group_size/段参数/seed/full_shuffle
   派发前清洗（≤0 组大小保持抛错）；仓储回包形状校验
   （TrainerLexicon、groups 只认 list/tuple、条目只认
   str、总数封顶、标题/mode 截断）后才写 session/落盘
   进度；saved progress/set_segment 钳界；randomizer
   无 shuffle 时回退 Random。
2. **weak**：Options 构造归一（遍数/行长只认整数钳
   usecase 值域、≤0 保持抛错、seed 只认生成口径、
   weighted 只认真 True）；generate 只认 list/tuple
   stats（封顶 100000）、合法单字、错误率有限钳
   0–100；Material 构造归一容器/计数/错误率。
3. **typing 事件**：事件 dataclass 构造即清洗，日志
   不再驻留原始毒值；total 只认真整数（"5"/3.7 不
   冒充）、logical count 钳 Qt 界、interval/指标有限
   钳界且负 interval 归 0、key_code 钳 Qt 界、慢字
   条目清洗单点 clean_slow_entries（条数封顶 100）；
   apply 侧同口径复核，plain_doc 边界防 IndexError，
   exclude_puncts/char_stats 形状门，replay 只认
   list/tuple 且 penalized 只认真 True，states_equal
   非状态回 False。
4. **typing service**：set_read_only 非 bool 整动作
   拒绝不谎报；penalized provider 只认 is True；
   clock 读数有限校验、毒化回退 monotonic；capture/
   history 回包先清洗再写 score_data、getter 异常
   回中性值；MAX_EVENTS 毒化钳界；标量/容器冒充
   char_stats 服务归 None。
5. **metrics**：_render 单点清洗（bool/str/容器/非
   有限回 0、计数钳 MAX_SAFE_COUNT、指标钳
   MAX_SAFE_METRIC，precision 只决定取整）；派生属性
   裸崩该指标回 0；PeakValues/MetricContext/Metric
   构造归一；registry 只认 Metric 条目、键碰撞
   first-wins 且不冒充 date/slowChars；date 截断
   64、slowChars 清洗复制断别名。
6. **char_stats**：accumulate char normalize+折叠后
   验单字（NUL 拒绝、孤立代理经 normalize 成 U+FFFD
   既有口径保留）、is_error 只认真 True、repo.get
   回包须同字 CharStat；warm 整包清洗去重封顶、
   与 accumulate 同口径折叠；get_weakest 参数清洗
   与回包过滤；build_report/daily 的 top_n/min_count/
   char/跨度校验在 flush 前；allow_overlap 只认真
   True、mark_synced 非 bool 抛错、仓储 bool 回包
   只认 is True；confirm_delta 身份验单字去重、
   条目封顶、exported_at ≤64、kind 异常不回显；
   ledger/receipts 回包逐行清洗不强转；slow
   threshold/limit/phrase_positions 清洗、limit=0
   回空、无命中路径同样排序+limit；get_all 返回
   拷贝防别名毒化；daily/累计仓储回包行形状过滤
   后才聚合；check_day/_check_int 异常文案有界。

合法数据逐字不变（grow_length 与文本长度不一致的
组合输入语义保留、plain_doc/提交正文不设长度上限、
total_chars 上限维持 MAX_SAFE_COUNT）。

## 验证

- 收口测试 101 则
  （`tests/test_adr720_domain_service_shape_closure.py`，
  参数化覆盖每个确认缺陷的毒化与合法两路）。
- ruff/分层/动态执行/ADR 索引与全量测试结果见提交
  信息。无界面变化。

## 已知局限

- 纯函数 rows 直达面（char_daily_report/transfer/
  sync/report/ledger 的 build/merge/to_dict/fingerprint
  入参 rows 形状、generator 多遍、重复行、exported_at/
  schema_version 冒充）本轮只在 service 层过滤仓储
  回包，纯函数本体未收口——下一候选。
- TypingState/score_data 活对象暴露为受信内部面，
  外部直写仍可绕过事件日志；plain_doc/typed_text
  正文无长度上限（合法长文），total=0 时提交字数
  按已打文本计的既有语义保留。
- 直达面系列至此覆盖 adapter + gateway/usecase +
  domain service；下一候选为纯函数 rows 面或 QML
  侧参数形状复查，或回到「布局自己会说话」主线
  未尽项（父级定方向）。
