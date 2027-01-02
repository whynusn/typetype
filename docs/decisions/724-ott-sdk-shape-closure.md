# ADR-724: ott_sdk 直达面形状收口——内联副本与 utils 同口径、信任/脚本安全门 fail-closed

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/ott_sdk/` 全 35 个模块（零依赖纯核心）。
> 承接 ADR-715~723 直达面系列：此前各层按外部数据
> 收口、utils 按 ADR-723 收口，但 ott_sdk 的零依赖
> 内联副本（http_body/json_guard 等）落后，且公开
> 函数/类被毒化参数直达的面未系统收口。

## 背景

四路探针实测确认（改前）：

- 内联落后：`ott_sdk.http_body.resolve_deadline_s("5")`
  强转、`10**30` 不钳界、`FetchDeadline(clock=NaN)`
  remaining=NaN 绕守卫；`json_guard.json_depth_exceeds`
  limit=NaN 绕深检、bytes 输入裸崩、钩子注入孤立
  代理驻留——utils 版 ADR-723 已修，内联版未同步。
- 信任门 fail-open：`decide_manifest_trust` 三开关
  传 `"false"` truthy 直达 pending_revoked；
  TrustDecision 可拼装 verified+failed 自相矛盾。
  `manifest_hash` 对 list/NaN/int 键照常出 hash
  （int/str 键碰撞）、verify 非 dict 裸崩（文档
  声称不抛）。
- 脚本安全门 fail-open：`classify_script_api_level`
  True/1.9/"1" 放行、client_level=NaN 时 min=999
  仍放行；`validate_script_url` 放行 inet_aton
  数值 IP 形式（2130706433/0x7f000001/127.1 等
  等价 127.0.0.1 的 SSRF 绕过）、foo.localhost、
  非法端口；permissions 畸形声明按未声明放行；
  RuleExecutionPlan(permissions_ok="false") 冒充。
- DSL：EngineLimits 任一限额 NaN/inf 整组绕守卫、
  CallBudget(NaN) 永不超限、run_pipeline 第一步
  已派发后才发现后续步畸形、bit_shift(max=NaN)
  物化千万位整数、字面量/原语回包 NaN/环/set
  驻留别名直通。
- federation/snapshot：enabled/default_enabled/
  signature_valid="false" 冒充、blocked str 子串
  命中、is_cache_expired NaN 永不过期、
  snapshot_file_name("../evil") 路径逃逸、
  entry_id 未 quote 直拼 URL、prune limit=-1
  几乎删光、manifest/endpoints/preview 别名驻留。
- registry/endorsements/pinning/url/limits：
  tags="abc" 逐字拆、include_suspended="false"
  列出除名 hub、repo_id 填充双身份绕去重、背书
  超限全量物化、verified_endorsers="abcd" 逐字
  计数、ref "a#b"/"%2e%2e" 合法、dns_results
  整串逐字迭代判允许、build_pinned_url 把
  "evil.com" 原样钉进 URL、truncate 负数反向
  切片、replace max=NaN 绕膨胀守卫。

## 决策

沿用 ADR-719~723 口径：bool 只认真 bool、数字串/
浮点不截断冒充、身份字段整串拒绝不截断、展示
字段截断、计数钳界、NaN/inf/巨数不绕守卫、校验
在派发/落盘/写状态之前、失败不写状态、回包形状
过滤不冒充、拷贝断别名、毒化不驻留、generator
只消费一遍、异常回显有界。合法语义逐字保留
（含指纹 canonical、签名/背书真密钥往返、ttl
inclusive、segment 切片口径）；签名/信任/脚本
安全门只收紧不放宽，判定毒化一律 fail-closed。

具体收紧（旧断言 10 处按新口径修正）：api_level
数字串/浮点由放行改 invalid；裸 IPv6 URL 拒绝
（合法方括号形保留）；network 畸形声明拒绝；
parse_page_int 浮点不截断；rights 非 dict 拒绝；
merge/transform 返回拷贝断别名。另：manifest_hash/
repo_cache_key/endorsement_message_bytes 毒化抛
ValueError（不回固定键防撞缓存）；ref 拒 #/%；
未知 hub status 降级 unmaintained；snapshot
逃逸形文件名改哈希形（存读同函数往返一致）；
prepare_pin 非 http(s) rejected；dns_failure_host
不 strip 与原注释意图一致。

## 验证

- 新增 320 则收口测试（四文件：http_json 141、
  manifest_registry 87、federation_snapshot 31、
  dsl_script 61）。
- ruff check/format 全过；旧断言冲突 10 处逐条
  判定为锁死毒化行为后按新口径修正。
- 全量测试与空基线比对见提交信息。
- 无界面变化。
