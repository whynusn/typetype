# ADR-708: runtime_config 读回值域收口——配置毒化不再反转开关与解除封顶

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/config/runtime_config.py`（各子 Config
> `__post_init__` + `_from_dict` + 加载自愈）+
> `src/backend/config/text_source_config.py`
> （TextSourceEntry `__post_init__`）。承接 ADR-698–707
> 读回/远端形状收口链：各 JSON store 与远端面已收口，
> 唯一运行时配置文件 config.json 的读回值域此前只做
> 类型转换与下限校验。开轮查 CI：typetype PR #55 远端仍
> 75e2d28，Linux/macOS 红为已知（修复在未推积压），
> Copilot 评审无新增；voyager SSH 连接关闭，待推不变。

## 背景

探针实测（config.json 单字段毒化，经 `_from_dict` 与
dataclass 直构两路）：

- `wenlai.strict_length="false"` 经 `bool()` 反转成
  True；容器形态同理按真值判定。
- 巨数无界：`cache_ttl_seconds` / `max_content_bytes` /
  `check_interval_hours` / 载文阈值 / 历史条数上限 /
  `ai.timeout=1e308` / `max_chars` / 晴发文 length /
  订阅 refresh_ttl / 弱练习 seed（10**5000）全部原样
  入内存——其中 `max_content_bytes=10**30` 使单条目
  内容封顶形同虚设，`typing_history_max_records=-5`
  与写入侧 [100, 100000] 值域不一致。
- 十万字字符串无界：各 base_url、订阅 url、
  pinned_pubkey、username、override authority；
  五千条订阅/镜像/屏蔽哈希列表无界入内存并写回驻留。
- `default_text_source_key` 与文本源 label 为容器时
  原样直达 QML；override interval 巨数、authority
  十万字照单全收。
- 直构崩点：`AiConfig(provider=[...])` /
  `api_format={}` / `SourceRepoEntry(trust_state=[...])`
  对 dict/frozenset 做 `in` 判定抛 unhashable
  TypeError；`AiConfig(base_url=[...])` 容器原样保留；
  `SourceReposConfig(repos=[dict])` 使 enabled_repos 崩。

## 决策

1. **封顶单点**（runtime_config 模块级）：URL/身份
   ≤4096 字、标签/名称 ≤512 字、TTL ≤一年、列表
   ≤1000 项；`_bounded_str` / `_capped_int` 两小 helper
   供各 `__post_init__` 共用。封顶取合法量级数十倍
   以上，正常配置逐字不变。
2. **枚举先认 str**：AiConfig provider/api_format、
   SourceRepoEntry trust_state 容器回缺省，不再崩；
   AiConfig base_url/model 非 str 回空串后由 provider
   缺省填充。
3. **开关不反转**：strict_length 改走 `_safe_bool`
   （"false"/"0" 回 False），`__post_init__` 非 bool
   回 False；check_interval/refresh_ttl 拒绝 bool
   冒充 int。
4. **数值封顶**：TTL 一年、max_content_bytes 64MiB、
   更新间隔一年、载文阈值 10^10、历史条数与写入侧
   同值域 [100, 100000]、ai timeout [5, 600]、
   max_chars [50, 100000]、晴发文 length ≤10^6 /
   user_id ±10^15、seed 钳 int64（更新原 docstring
   「上限不钳制」口径）。
5. **字符串与列表有界**：订阅 url 超 4096 丢弃为
   空（不截断成另一地址）；pinned_pubkey/
   last_snapshot_hash 截断保留（校验必失败，
   fail-closed，不清空降级为未验证）；镜像各 ≤100
   条且单条 ≤4096；屏蔽哈希 ≤10000 条、单条 ≤256；
   override 清洗收敛到 `__post_init__` 权威一处
   （authority ≤4096、interval 钳一年、≤1000 条）；
   文本源 key/label/default_key 只认有界 str，
   label 非法回 key。
6. **毒化自愈落盘**：default_key 被清洗时 baseline
   记磁盘原值并强制保存，清洗结果写回文件而非被
   三方合并当外部改动保留（既有测试
   test_empty_text_sources_clears_invalid_default_key
   锁定的自愈语义在清洗前移后保持）。

## 验证

- 收口测试 12 则
  （`tests/test_adr708_runtime_config_shape_closure.py`）：
  容器枚举不崩、开关不反转、巨数钳制、长串/长列表
  有界、超长订阅丢弃、override 清洗、合法配置不变。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- `ui` 段仍原样透传（RinUI AppUIConfigManager 所有，
  字段集由其定义）；毒化 ui 值由 RinUI 侧兜底，
  不在本 ADR 口径内。
- 除 default_key 外，其余清洗只在读出口：毒化值在
  文件里驻留、每次加载重清洗，下一次正常保存时
  被清洗值覆盖自愈；不做启动全文件扫描（同
  ADR-698–701 口径）。
- 各封顶为防毒化口径而非业务配额；合法配置若真
  超限会被钳制，届时上调常量即可。
