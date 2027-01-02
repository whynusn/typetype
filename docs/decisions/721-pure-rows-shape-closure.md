# ADR-721: 纯函数 rows 直达面形状收口——报告过滤自愈、载体整包拒绝、指纹不漂移

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `domain/services/` 纯函数五模块（char_daily_report /
> char_stats_report / char_daily_transfer / char_stats_sync /
> char_daily_export_ledger）。承接 ADR-720 已知局限（纯函数
> rows 面为直达面系列下一候选）。

## 背景

探针实测（`hidden_files/adr721_probe.py` + 两路审计探针，
字段毒化为构造后直写赋值绕过实体 `__post_init__` 清洗）：

- 容器/元素形状全线裸崩：rows=None/int → TypeError，
  str/dict/bytes → 逐元素 AttributeError；错实体互喂
  （DailyCharStat 进累计报告）不崩、条目错形冒充；鸭子
  `to_dict()` 返回共享 dict/str 原样进三榜别名驻留。
- generator 多遍消费静默错位：区间榜单 totals 与三榜
  口径分叉、双区间对比 compare 全 0 谎报 delta；merge
  两函数 incoming=generator 干完活在 `len()` 裸崩。
- 字段毒化照单全收：count="5"/True/-5/5.5/NaN/inf/10**30
  进 totals 与榜单（错误率 -40%/200%/500%、avg nan/inf、
  10**400 OverflowError）；char 多字/十万字/list、day
  假日期/十万字原样驻留输出，假日期使
  days_without_records=-1 自相矛盾；last_seen 十万字驻留。
- 导出侧产出自家导入拒绝的载体：to_dict 两函数对毒化行、
  重复行、超 MAX 条目、区间外行、exported_at=int/十万字
  全部原样进 payload，from_dict 往返一律 ValueError。
- 导入侧冒充：schema_version=True/1.0 靠 `==` 冒充 1；
  exported_at 已知键零校验；异常文案十万字回显，巨数
  （10**5000）回显触发 int-max-str-digits 掩盖真错误。
- fingerprint 无校验非规范化：NaN/毒化行照常出指纹、孤立
  代理 UnicodeEncodeError 裸崩；int 1000 与 float 1000.0、
  -0.0 与 0.0 指纹不等，同一批数据重导出指纹漂移，
  回执/账本去重可被绕。
- merge 两路径清洗不对称：新行经构造器自愈，合并到既有
  行把 incoming 原始字段直喂 add()/merge()——count=NaN
  放大到上限、err>count 不变量破裂、负数减总数、last_seen
  int 裸崩；existing 重复键静默 last-wins 丢行，incoming
  重复行日合并批内 double-count。
- receipt_overlap_days：单日期字符串逐字拆假阴性、区间
  "ab" 拆包假重叠、非法日字典序报重叠、毒化元素裸崩。
- ledger 零校验：entry 全字段毒化可构造、to_dict 原样
  透传、find 对 None/str/非账本行裸崩。
- distinct_chars 实为行数：重复行虚增，与文档“字数”不符；
  top_n/min_count 巨数放行；rows 无行数上限，无限迭代器
  永不返回。

## 决策

沿用 ADR-715~720 口径，按语义分两档：只读报告过滤自愈，
持久化载体/指纹/合并整包拒绝。合法数据逐字不变（聚合
跨行超单行上限、区间外/他日行过滤、两区间重叠、空集
非错误、未知键前向兼容、kind 缺失视为 full 均保留）。

1. **清洗单点**：`clean_daily_rows` / `clean_char_rows`
   （报告模块各一，transfer/sync 复用）。容器只认可迭代
   对象（str/bytes/dict/None/不可迭代不是行集）、generator
   只物化一遍、行数封顶 100 万响亮 ValueError 不静默截断；
   每行须为对应实体且 day/char 身份合法，字段读一次后
   重构基类拷贝（子类覆写属性/to_dict 不再驻留、与入参
   断别名）。非 strict：非法行丢弃、容器非法回空集、数值
   毒化经实体钳制自愈；strict：任一非法 ValueError 整包
   拒绝，含原始数值冒充（"5"/True/NaN/error>total/
   min>max/last_seen 毒化）不被静默改写后写盘。
2. **报告面**：七个 build 函数全走清洗单点（区间榜单/
   对比先清洗一次再多路聚合，generator 不再错位）；
   distinct_chars 改为字数不是行数；top_n 钳行数上限、
   min_count 钳 MAX_STAT_COUNT+1（语义不变挡巨数）；
   history char 孤立代理拒绝。
3. **载体面**：daily_detail_to_dict / snapshot_to_dict
   strict 清洗 + 条目上限（与导入 MAX 同口径）+ 重复键
   拒绝 + 日行区间外拒绝，不再产出自家 from_dict 会拒
   的载体；exported_at 校验单点 check_exported_at
   （None/空串回当前时间既有口径，其余须 ≤64 字无代理）；
   from_dict 的 schema_version 只认真 int 1、exported_at
   出现时校验、全部异常回显有界（repr 截 64，巨数不掩盖
   真错误）。
4. **指纹与合并**：fingerprint strict 清洗 + 重复键拒绝，
   重构拷贝使 int/float/-0.0 规范化、指纹不漂移；
   merge_daily_rows / merge_stats 两边 strict 清洗、
   重复键整包拒绝（不再 last-wins 丢行 / 批内
   double-count）、generator 物化后计数。
5. **预警与账本**：receipt_overlap_days 只认合法 day 与
   合法闭区间，空串/毒化/倒置区间按未知跳过不裸崩；
   find_overlapping_ranges 容器/条目形状响亮 ValueError
   （数据损坏不静默跳过既有承诺）、generator 物化封顶；
   ledger_entry_to_dict 身份字段（fingerprint/区间）整串
   拒绝不截断，展示字段（row_count/exported_at）清洗钳界。

## 验证

- 收口测试 70 则
  （`tests/test_adr721_pure_rows_shape_closure.py`，
  参数化覆盖每个确认缺陷的毒化与合法两路；旧
  test_char_stats_sync 一处重复 existing 构造按新口径
  修正）。
- ruff/分层/动态执行/ADR 索引与全量测试结果见提交
  信息。无界面变化。

## 已知局限

- 报告面重复行仍按行聚合（totals 双计、三榜同字两条），
  只有 distinct_chars 改为字数口径；range/history 的
  加法聚合是既有合并语义。行集唯一性由 DB 主键与载体/
  合并 strict 面保证，报告面不发明去重语义。
- DailyExportLedgerEntry 构造本身仍不校验（服务层以空
  fingerprint 构造后过滤的既有路径），校验在
  find/to_dict 出口；from_dict 的 lastSeen 垃圾串（≤64
  字）与 min>max 的 0 界组合仍放行，与既有导入口径一致。
- 直达面系列至此覆盖 adapter + gateway/usecase +
  domain service + 纯函数 rows；下一候选为 QML 侧参数
  形状复查，或回到「布局自己会说话」主线未尽项
  （父级定方向）。
