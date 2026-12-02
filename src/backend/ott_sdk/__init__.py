"""OTT SDK：可独立引用的客户端核心（纯 Python，无 Qt、无网络）。

内容见 ott_sdk.manifest（manifest 校验/哈希/验签）、
ott_sdk.trust（TOFU 信任状态机纯决策，Phase 3b-part2；
trust 模块仅标准库，不依赖 cryptography）、ott_sdk.rule
（L1 规则纯核心，Phase 3b-part3：字面量 IP 拦截、permissions
白名单、分页整数、Content-Type 声明、JSON path 提取、变换
管道与 JSON 深度守卫；不含 DNS、正则子进程、bs4 与执行管线）
与 ott_sdk.pipeline（执行管线纯核心，Phase 3b-part4：规则
形态校验、请求归一化、分页规划、响应解析与 entry 纯构件；
不含 DNS、抓取、DSL 求值、正则子进程、bs4 与时间戳拼装）
及 ott_sdk.execution（统一执行门控纯核心，Phase 3b-part5：
形态 → 权限 → Content-Type → 分页四段纯决策串成的
RuleExecutionPlan，调用方按原顺序逐段消费；URL/DNS 与
DSL 求值段仍在调用方）
与 ott_sdk.snapshot（快照目录读取模型纯核心，Phase 3b-part6：
快照排序、视图可见性、freshness 装饰、相对时间文案与孤儿
快照判定；磁盘遍历、物化与策略到期判定仍在调用方）
及 ott_sdk.url（规则请求 URL 纯语法校验，Phase 3b-part7：
scheme / 端口 / host 形态 / localhost / 字面量 IP 拦截；
域名分支的 DNS 解析与解析结果校验仍在调用方）
及 ott_sdk.url 的 part8（Phase 3b-part8：DNS 解析结果校验
与 HTTP DNS pin 纯核心——prepare_pin / dns_results_allowed /
build_pinned_url；DNS 解析本身仍在调用方）
及 ott_sdk.extract（Phase 3b-part9：extract_spec 分派判定
与正则首值选取纯核心——classify_extract_spec /
regex_pattern / first_group_value；正则子进程与 bs4 执行
仍在调用方）
及 ott_sdk.url 的 part10（Phase 3b-part10：DNS 失败归因纯
核心——dns_failure_host；DNS 解析本身仍在调用方）
及 ott_sdk.normalize（Phase 3b-part11：通用归一化 / 脱敏纯
核心——script/bridge authority 指纹、file URI 转本地路径、
GitHub raw → jsDelivr 映射、日志脱敏、safe_int 与
summary/source 固定形状归一化；网络与缓存读写仍在调用方）
及 ott_sdk.pipeline 的 part12（Phase 3b-part12：entry 拼装纯
核心——build_entry，时间戳由调用方注入；DNS、抓取、DSL
求值、正则子进程与 bs4 执行仍在调用方）
及 ott_sdk.script_safety（Phase 3b-part13：ott-script AST
安全检查纯核心——validate_script_source，黑白名单与动态
导入判定；子进程沙箱执行与下载缓存仍在调用方）
及 ott_sdk.pipeline 的 part14（Phase 3b-part14：流式响应
截断纯核心——accumulate_response_text；httpx 请求与 DNS
pin 仍在调用方）
及 ott_sdk.federation（Phase 3b-part15：联邦层纯决策核心——
OTT Core 版本约束满足判定、repo requires 不兼容原因、脚本
声明提取与源刷新策略映射；endpoint priority 排序、健康度
failover、网络与缓存读写仍在调用方）
及 ott_sdk.client（Phase 3b-part16：OTT Core v1 客户端路由纯
核心——profile 试探顺序、primary + mirror 候选 URL 列表与
静态分段拼装；分页循环、归一化与抓取回调仍在调用方）
及 ott_sdk.script_download（Phase 3b-part17：ott-script 下载
校验纯核心——缓存键、下载 URL 最小校验与 checksum 归一化/
比对；流式下载、缓存读写、AST 检查与沙箱执行仍在调用方）
及 ott_sdk.script_entries（Phase 3b-part18：ott-script 执行
结果整形纯核心——字符串条目包 dict、非法条目丢弃、单条内
容 UTF-8 字节上限、entry_id 回退、字段缺省值与条目数上限，
最终形状由 normalize_summary 定型后贴回 content；子进程执
行、凭据注入与 stdout JSON 解析仍在调用方）
及 ott_sdk.script_gate（Phase 3b-part19：ott-script 执行前
API level 门控纯核心——None 放行、int() 高于客户端跳过、
int() 抛 TypeError / ValueError 跳过，两种跳过原因以返回
值区分、日志仍由调用方按原口径记；子进程执行、凭据注
入与 stdout JSON 解析仍在调用方）
及 ott_sdk.script_output（Phase 3b-part20：ott-script 子进程
输出整形纯核心——stderr 最后一行摘要与 400 字符截断、stdout
UTF-8 字节上限判定、stdout JSON 解析三态（ok / bad_json /
not_list）；子进程启动、凭据注入与日志口径仍在调用方）
及 ott_sdk.script_download 的 part21（Phase 3b-part21：ott-script
下载流式字节累计纯核心——按 UTF-8 字节数累计、超限即抛
ScriptTooLargeError 拒绝整次下载，与 part14 的静默截断语义
相反；httpx 流式请求本身、缓存读写与日志口径仍在调用方）
及 ott_sdk.federation 的 part22（Phase 3b-part22：桥接 generic-http
响应归一化纯核心——单条 / entries 列表契约、空内容丢弃、
UTF-8 字节截断、entry_id 缺省时 content hash 派生与字段缺省值；
网络请求与 authority 注入仍在调用方）
及 ott_sdk.federation 的 part23（Phase 3b-part23：联邦 endpoint
排序与 profile 声明纯核心——priority 升序、profile 首现胜出
与非法归 None、健康度排序（失败次数优先、同次数按
priority）；失败计数累积 / 清零、网络请求与缓存读写仍在
调用方）
及 ott_sdk.snapshot_store（Phase 3b-part24：快照存储写路径纯
核心——authority 目录名/快照文件名、保留条数钳制、写盘
payload 组装与 last_checked_at 解析、prune 删除集与
interval 到期判定；磁盘遍历、原子写与目录清理仍在调用方）
及 ott_sdk.snapshot_materialize（Phase 3b-part25：快照物化判定
纯核心——内容指纹、内容未变判定与 captured_at 推进；联邦物化、
快照读写、prune、源状态记录与调度到期判定仍在调用方）
及 ott_sdk.snapshot_schedule（Phase 3b-part26：快照调度纯核心——
后台 revalidate 到期判定与掉线源清理判定；联邦物化、快照读写、
prune、源状态记录、策略解析与静态复查间隔的配置读取仍在调用方）
及 ott_sdk.federation 的 part27（Phase 3b-part27：联邦条目装饰
与终态过滤纯核心——decorate_entries 原地补 authority /
_source_type 与 finalize_entries 屏蔽过滤 + 首次胜出去重；
client 类型查表、屏蔽集读取与 _repo_* 归属注入仍在调用方）
及 ott_sdk.federation 的 part28（Phase 3b-part28：联邦订阅归属
注入纯核心——apply_repo_meta 原地补 _repo_* / _source_label /
_source_type 回退 / _refresh_policy 条件注入；_authority_meta
读取仍在调用方）
及 ott_sdk.federation 的 part29（Phase 3b-part29：manifest 源
authority 收集纯核心——manifest_source_authorities 按 sources
顺序收四类源 authority，rule 经 rule_authority 拼装；manifest
读取与 _build_clients 的客户端构造仍在调用方）
及 ott_sdk.federation 的 part30（Phase 3b-part30：authority 元
信息查询纯核心——authorities_of_repo 按 repo_id 过滤、
authority_repo_urls 映射订阅 url、repo_id_of_url 反查首个匹
配 repo_id；客户端构建与 _authority_meta 缓存失效仍在调用方）
及 ott_sdk.dsl_encode（Phase 3b-part43：DSL 编解码原语纯核心——
base64 / URL / hex / UTF-8 / JSON 编解码与字符串拼接，严格守卫，
错误统一为 DslValueError 由调用方求值器转为 DslError；时间/随机/
正则子进程/哈希/AES/XOR 原语仍在调用方）
及 ott_sdk.dsl_hash（Phase 3b-part44：DSL 哈希与按字节异或原语
纯核心——md5 / sha1 / sha256 / hmac_sha256 / xor，严格 bytes
守卫、输出小写 hexdigest、xor 按 zip 截断，错误统一为
DslValueError 由调用方求值器转为 DslError；时间/随机/
正则子进程/AES 原语仍在调用方）
及 ott_sdk.dsl_collection（Phase 3b-part45：DSL 容器与 URL
拼装原语纯核心——dict_get / list_get / list_len / list_join /
url_join / url_query，严格守卫、缺省值直通、越界与负下标
返回缺省值、拼接项严格 str、查询多值取首个与空值返回空串，
错误统一为 DslValueError 由调用方求值器转为 DslError；
时间/随机/正则子进程/AES 原语仍在调用方）。
及 ott_sdk.dsl_crypto（Phase 3b-part46：DSL AES-CBC 原语纯
核心——aes_cbc_encrypt / aes_cbc_decrypt，AES-128-CBC 零填充，
key/iv 均须恰为 16 字节，解密剥离全部尾部零字节，错误统一为
DslValueError 由调用方求值器转为 DslError；本模块明确允许
cryptography（标准库无 AES，Phase 3c 收敛口径，manifest.py
已有先例），其余 DSL 模块的仅标准库口径不变；时间/随机/
正则子进程原语仍在调用方）。
及 ott_sdk.dsl_engine（Phase 3b-part47：DSL 求值引擎纯核心——
evaluate_with_budget / evaluate_expression / resolve_refs /
run_pipeline，深度/调用次数/步数/值大小/传输量上限与原语表
解耦（调用方注入原语表与上限）；原语任何异常统一转为
DslEngineError 由调用方包装层转为对外 DslError；时间/随机/
正则子进程原语本身与原语表装配仍在调用方）。
及 ott_sdk.cache_expiry（Phase 3b-part48：缓存过期判定纯核心——
is_cache_expired（mtime / now / ttl 纯比较，inclusive 显式区分
脚本缓存 >= 口径与其余 > 口径）与 manifest_expired（TUF-lite
expires_at 判定：缺失/解析失败视为无过期、无时区按 UTC 解释、
恰到期不算过期）；文件缺失 / stat 失败的磁盘兜底与 now 取值
仍在调用方）。
及 ott_sdk.dsl_effects（Phase 3b-part49：DSL 效应原语纯判定核心——
unix_from_epoch / iso_from_datetime（时钟转换段）、random_int
（严格守卫 + 上下界判定，随机源注入）、regex_input_allowed /
regex_extract / regex_replace（长度与嵌套量词守卫、失败折叠：
extract 失败为空串、replace 失败为原文本）；本模块自身不读时钟、
不调随机源、不启动子进程，时钟取值、随机源与子进程通道仍在
调用方注入；至此 DSL 子系统收尾，ott_dsl 只剩效应注入、原语表
装配与求值器包装）。
及 ott_sdk.hub_client（Phase 3b-part50，3b 收尾：组装式订阅客户端——
subscribe / HubSubscription / InstanceClient，把此前各批纯核心组装
为第三方可直接用的客户端：manifest 订阅、原始 manifest 验签 +
TOFU 信任判定、源枚举、ott-instance 的 Service / Static 双 profile
条目 / 详情 / 分段；默认传输为标准库 urllib，可注入抓取函数；
动态源只枚举不执行；至此 Phase 3b 宣告完成，见 ADR-071）。
及 ott_sdk.registry（D1-part2：联邦注册表索引只读客户端——
parse_registry_index / signature_status / list_hubs /
fetch_registry_index / registry_index_to_dict：只读解析、校验、验签、
列出，不订阅、不写盘、不改信任状态；trust.required=true 且签名无效/
缺失时整份拒绝；抓取默认标准库 urllib，可注入抓取函数；见 ADR-415）。
及 ott_sdk.endorsements（D3-part1：注册表背书验签纯核心——
endorsement_message_bytes / verify_endorsement_signature /
verify_endorsement / summarize_endorsements：背书消息为 (repo_id, 指纹)
二元组 canonical JSON，与 hub 仓 registry_endorse 同口径逐字节钉死；
背书人须为已列 hub、不许自背书、去重、目标指纹须与登记一致、签名须验过；
只计验签通过的，伪造的只留计数与原因、不拒绝整份索引；见 ADR-418）。
及 ott_sdk.refresh_policy（ADR-485：刷新策略纯核心——RefreshPolicy
（static / interval / on_demand 三模式 + next_refresh_at / to_dict /
from_dict）、infer_policy（ott-instance → static、其余 → on_demand）
与 source_type_of（条目 _source_type 提取）；磁盘快照读写、策略用户
覆盖与联邦物化仍在调用方）。
"""
