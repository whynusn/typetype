# ADR-071: OTT SDK 组装订阅客户端与 mini-client 验收，Phase 3b 宣告完成（Phase 3b-part50）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

ADR-022 立下的 3b 验收标准是“约 50 行第三方 mini-client 可订阅 hub
仓库并拉取条目”。part1–part49 按纯度分批绞杀后，SDK 已有 manifest、
信任状态机、规则、执行管线、快照、联邦、DSL 全部纯核心，却仍缺
最后一块：把散件组装成可直接用的客户端——第三方 import ott_sdk 后
仍需自己复写订阅、验签、端点试探、分页与归一化，验收标准此前未达成。

## 决策

- 新增 `ott_sdk/hub_client.py`（组装层，标准库 urllib 默认传输 +
  cryptography 验签，无 Qt、无 httpx、无应用配置、无日志、无缓存）：
  `subscribe(repo_url, ...)`（file:// 直读本地文件、其余走可注入的
  fetch_json；失败返回 None）与 `HubSubscription`（归一化 manifest、
  `trust_decision`、源枚举、`instances()` / `instance(authority)`）
  及 `InstanceClient`（OTT Core v1：Service / Static 双 profile 路由、
  分页、详情、分段，口径与 `integration/ott_client.py` 与联邦层
  `_InstanceClient` 一致）。
- 新增可运行的 mini-client：`docs/examples/ott-sdk-mini-client/main.py`
  + README（默认订阅 fixture hub 清单、拉取 fixture 静态实例条目与
  分段；实测输出见 README）。
- 验签口径重申（AGENTS.md 已有陷阱）：验签对象必须是网络原始
  manifest dict——归一化会补默认字段、改 canonical 字节，实测对真实
  hub 清单：原始验签 True、归一化验签 False；本模块内部同时保留
  原始与归一化两份，验签只用原始。

## 验收口径的诚实收窄（本 ADR 的关键结论）

“订阅 hub 仓库并拉取条目”是两段拼接，不是同一仓库的两步：真实
ott-source-hub 清单的 4 个源全是动态源（ott-rule ×2、ott-bridge、
ott-script），没有 ott-instance 源、没有 entries.json——任何声称
“从 hub 直接拉到静态条目”的验收都是虚构。本轮验收因此分两段实测：

1. 订阅段：订阅真实形态的 hub 清单（fixture 为其逐字副本），验签
   True、信任判定为 `pending_new_key`（首次固定公钥，TOFU 绝不自动
   verified，属正常流程）、4 个源按类型与 label 枚举无误；
2. 条目段：对 OTT Core v1 静态实例拉取条目列表、详情与分段
   （分段偏移 / 字符数 / sha256 哈希与 `ott_sdk.client` 口径一致）。

动态源（rule / bridge / script）仍只枚举、不执行：执行面（解释器、
桥接抓取、脚本沙箱）留在应用层联邦，本模块不复制；L3 脚本仅
verified 仓库可执行的应用层口径不变。

## Phase 3b 宣告完成

至此 3b 全部收尾：manifest、信任状态机、规则、执行管线、快照、
联邦、DSL 等纯核心抽取（part1–part49）+ 组装订阅客户端与验收
（part50）。后续不再以“3b-partN”续号；integration 剩余的 OTT 模块
（federation / script_runner / script_client / repo_manifest /
rule_interpreter / cached_fetcher / dsl / client）均为薄壳或效应 /
传输 / 缓存层，按 SDK 边界本就应留在调用方。下一阶段为 Phase 4
（UI 组件化、跟打页重做、分发瘦身），不在本 ADR 展开。

## 有意保留的边界口径（勿“修正”）

- 信任判定不阻塞订阅：签名 failed / pending 时订阅仍返回，调用方凭
  verdict 决定展示与 L3 执行门；requires 不兼容时订阅仍返回但
  `instances()` 为空并载明原因。
- Service 分页任一页失败即该次尝试返回 None（不得把半截列表当完整
  结果），随后按 profile / 端点顺序继续尝试；抓取函数抛异常一律按
  候选失败计、不向上传播。
- 本模块不写盘：pinned_pubkey / trust_state 的持久化在调用方；
  pending 粘性时不得多一次写盘（见 ott_sdk.trust）。
- 默认抓取函数 `default_fetch_json` / `default_fetch_text` 公开供
  mini-client 复用；`max_content_bytes=0` 表示不限（调用方注入的
  抓取函数自行负责上限口径）。

## 验证

- 新增 `tests/test_ott_sdk_hub_client.py`（注入替身抓取，不做真实
  网络）：原始签名验证与 pending_new_key、篡改签名 failed、无签名
  unverified、非法 / 缺失 manifest 返回 None、不兼容仓库无实例、
  静态条目 / 详情 / 分段、分页中断后 static 回退、抓取异常不崩溃、
  mini-client 子进程实测 fixture 输出。
- 目标测试 36 过；全量测试与基线比对见提交信息。
