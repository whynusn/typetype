# ADR-670: 外部元数据集合上限收口——字节上限挡不住条目洪泛

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `ott_sdk/limits.py`（新增单点）+ `ott_sdk/manifest.py`、
> `ott_sdk/registry.py`、`ott_sdk/endorsements.py`、
> `ott_sdk/hub_client.py`、`ott_sdk/federation.py`（桥接）、
> `ott_sdk/normalize.py`、`integration/ott_client.py`
> 前置：ADR-663/664/666 收了响应体字节、本地文件与总时长；
> 集合条数是同类无界物化面。开轮查 CI：typetype PR #55
> 远端仍 75e2d28，三平台红为已知（ADR-648 已修、
> ADR-640–669 未推）；voyager SSH Connection closed，
> 待推积压不变（typetype 75e2d28..e170eef + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实测：字节上限只决定读多少，不决定物化多少对象。
5.23 MiB 的 manifest（上限 8 MiB 内）塞 100,000 条
ott-rule source，归一化全量保留；单源 50,000 个 endpoint
全量保留，failover 逐个试探即无界试探次数。静态
entries.json 7.33 MiB 塞 200,000 条 entry 全量归一化
（RSS 243 MiB）；service 分页服务端无视 `limit=200` 时
20 页回 1,000,000 条、耗时 5.2s，下游模型/快照/去重
全量承接。注册表 hubs/claims、单 hub 背书（逐条 Ed25519
验签）、桥接 entries、tags 与名称/描述等展示字段同样
无条数与长度上限。规则与脚本条目早有 1000 条截断，
instance/桥接/manifest/注册表面是漏网。

## 决策

- **上限单点** `ott_sdk/limits.py`：全部集合与展示字段
  上限集中定义，`truncate_text` / `capped_tags` 两个
  归一化小函数共用；ott_sdk 零依赖口径不变。
- **信任/安全集合超限整份拒绝**：manifest sources
  10,000 / mirrors 32 / revocations 10,000，注册表
  hubs 10,000 / claims 20,000 / 单 hub mirrors 32。
  截断会静默丢源、丢镜像或丢撤销，失败必须可见；
  检查在归一化之前，超限不付归一化成本。
- **条目集合截断并停抓**：instance entries 20,000
  （容纳大型静态文库；service 分页达上限即停抓后续页，
  不再放大带宽）、instance sources 10,000、桥接
  entries 1,000（与规则/脚本同口径）。生产
  `integration/ott_client.py` 与 SDK `hub_client.py`
  双面同口径，非 dict 条目不占名额。
- **背书超限计无效、不验签**：单 hub 只验前 1,000 条，
  超限部分计入 `endorsements_invalid` 并留一条汇总
  problem；不拒绝整份注册表（伪造背书只拖累自己，
  与既有背书哲学一致），形状检查同样只查上限内。
- **端点按 priority 截断**：单源 endpoints 排序后留
  前 16，保留最高优先级；permissions network/secrets
  各截 256（截断只收紧白名单，安全方向）、
  client_features 截 64。
- **展示字段截断、身份字段不截断**：名称/标签 512、
  描述 4,096、预览 512、分类 128、tags 64 条 × 128
  字符（非字符串/空白 tag 丢弃）；repo_id / authority /
  rule_id / entry_id / URL 不截断——截断身份造碰撞，
  其长度由字节上限兜底。

## 已知局限

- 上限是固定常量，无用户配置面；合法文库若超过
  20,000 条 entry，尾部条目不可见（截断口径与规则/
  脚本先例一致），需先调常量发版。
- open-typing-texts schema 未同步 `maxItems`：客户端
  上限是防御面，生产方契约同步留待跨仓轮次。
- 身份字段与 rule 内嵌对象仍只受字节上限约束；
  rule 执行面已有步数/调用/值大小上限（DSL 引擎）。

## 验证

- 新增 `tests/test_adr670_collection_limits_closure.py`
  13 则：helpers、manifest 三集合超限拒绝/恰达上限
  放行、endpoint 按 priority 截断、展示截断与身份
  保留、注册表三集合拒绝、背书洪泛计无效、hub_client
  service 截断停抓与 static 双截断、生产 OttClient
  双截断、桥接截断、normalize 双面截断。
- 无界面变化（元数据归一化层收口，QML 无改动）。
