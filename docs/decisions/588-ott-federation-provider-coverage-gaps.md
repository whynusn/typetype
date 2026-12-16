# ADR-588: ott_federation_provider.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`ott_federation_provider.py` 剩余单点盲区目标测试收口（`tests/test_adr588_src_gaps.py` 新增 47 则）；生产代码零改动；QML 一字未动
> 前置：ADR-587（其“下轮候选”点名 ott_federation_provider.py 84 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-587 轮）显示 `src/backend/integration/ott_federation_provider.py` 79%（466 句 / 84 缺失 / 24 未走完弧），为全仓缺失最多的模块。既有测试覆盖了 `_InstanceClient` 的成功主路、rule/script/bridge 客户端的正常物化与 `_build_clients` 的常规分支，但四路 failover 的异常/None 态、`_build_*_client` 的拒绝分支、taken-down 键推导、provider 级 get/materialize 的守卫分支从未被驱动。
- 分类结论（本轮实测）：**84 句全部可测，无平台残留**。`_InstanceClient` 的四路方法用桩 OttClient 驱动（`_client_for` monkeypatch）；`_build_clients` 的分支用真实 `RepoManifestCache` + mock HTTP 喂 manifest（test_ott_ipfs_mirror / test_ott_federation_rights_unmaintained 同款 harness）；`_build_*_client` 的拒绝分支直接调静态方法；provider 级守卫用桩客户端注入 `_build_clients`。
- 本轮缺口逐项（ADR-587 轮全量报告），按函数分组：
- `_record_failure`：127–128（整个函数体：失败计数 +1）。
- `_make_fetch_text`：149（闭包内 `fetch_text_with_cache` 转发）。
- `_InstanceClient.list_entries`：183–188（异常记失败继续）、192–193（全 None 记失败返 None）。
- `_InstanceClient.list_sources`：196–210（整个函数：成功/异常/None 三态）。
- `_InstanceClient.get_entry`：217–222（异常记失败继续）、226–227（全 None 返 None）。
- `_InstanceClient.get_segment`：236–255（整个函数：成功/异常/None 三态）。
- `_SourceClientBase.get_segment`：289（条目缺失返 None）。
- `_ScriptClient.list_entries`：389–391（沙箱执行异常返 None）。
- `OttFederationProvider.__init__`：516->522（executor 非空时跳过未注入警告）。
- `last_list_ok` / `last_list_failed`：541、546（属性体从未被读）。
- `_build_clients`：588（manifest 拉取失败跳过该订阅）、654->656（taken-down 源 key 为空时不记入集合）、686->692 与 692->603（重复 rule 构建失败后 authority 为空、沿 elif 链落回循环）。
- `close`：710–712（共享 client 非空时关闭并置空）。
- `_build_instance_client`：763（无 authority / 无端点返 None）、766–775（同 authority 端点合并 + profiles 更新）。
- `_taken_down_key`：813–823（script / bridge 指纹分支与未知类型返空）。
- `_build_rule_client`：835（无 rule_id / rule 非 dict 返 None）、840（同名 rule 已存在返 None）。
- `_build_script_client`：858（无 url 返 None）、863（同 key 已存在返 None）。
- `_build_bridge_client`：887（无 kind / 无 endpoint 返 None）、892（同 key 已存在返 None）。
- `materialize`：947–949（客户端 list_entries 抛错返 None）。
- `authority_repo_urls`：1026–1027（整个方法）。
- `get_entry`：1053（详情缺失返 None）。
- `get_segment`：1071（分段缺失返 None）、1074（屏蔽命中返 None）。
- `preview_manifest`：1090（空地址返错）、1094–1096（拉取抛错返错）。
- `list_repos`：1115（空 url 跳过）。

## 决定

1. **新测试 `tests/test_adr588_src_gaps.py` +47 则**，分 13 组：
- A `_InstanceClient` 四路 failover ×15：list_entries（首端成功 / 异常 failover + 健康排序 / 成功清除失败计数 / 全 None / 全抛错）、list_sources（成功 / 异常 failover / 全 None）、get_entry（成功 / 异常 failover / 全 None）、get_segment（成功 / 异常 failover / 全 None）、`_make_fetch_json`/`_make_fetch_text` 闭包转发 force 与 ipfs_cid。
- B `_SourceClientBase.get_segment` ×2：解释器产出 None 时 get_entry 与 get_segment 均返 None；有内容条目时分段正常产出、缺失条目返 None。
- C `_ScriptClient` ×3：沙箱执行异常返 None；成功时装饰 authority 并按 checksum 取脚本；下载失败返 None。
- D provider 构造与记账 ×4：executor 非空跳过警告（caplog 锁定无警告；无 executor 时警告确有）；`last_list_ok`/`last_list_failed` 返副本；`refresh_source` 成功记 ok、失败记 failed。
- E `_build_clients` 分支 ×6：manifest 校验失败（mock HTTP 喂 `{}`）跳过订阅；taken-down repository-ref（空 key）不记入集合；未知类型源沿 elif 链落回（686->692 弧，经 `_manifest_for` 接缝喂原始 manifest）；重复 rule 触发 692->603 弧且先构建者胜出（marker 断言）；`close()` 关闭一次且幂等、无共享 client 时无操作。
- F `_build_instance_client` ×3：无 authority / 无端点返 None；同 authority 端点合并且 profiles 更新；rule 客户端先占同名 authority 时类型冲突返 None。
- G `_taken_down_key` ×2：五类直接推导全表（instance/rule/script/bridge/未知类型，含非字符串与空值）；taken-down script + bridge 的 key 经 `_build_clients` 记入集合。
- H `_build_*_client` 直接调用 ×3：rule（缺 rule_id / rule 非 dict / 重复）、script（缺 url / 重复）、bridge（缺 kind / 缺 endpoint / 重复）。
- I `materialize` ×2：客户端抛错返 None；未知 authority 返 None。
- J `authority_repo_urls` ×1：authority→订阅 url 映射，附 `authorities_of_repo` 与 `repo_id_of_url` 正向对照。
- K provider `get_entry`/`get_segment` ×2：详情/分段缺失返 None、未知 authority 返 None；屏蔽命中的分段返 None、未屏蔽的分段正常返回。
- L `preview_manifest` ×3：空地址返错；拉取抛错返错；校验失败返错。
- M `list_repos` ×1：空 url 跳过、禁用订阅不拉取 manifest 且上报 `enabled=false`。
2. **测试夹具**：桩 OttClient（按方法名返固定值或抛错，`_client_for` monkeypatch 接线）；内存版 `_FakeCache`（记录 fetch 转发参数）；`_FakeInterpreter` / `_FakeScriptCache` / `_FakeSandbox`；provider harness 复用真实 `RepoManifestCache` + mock HTTP（test_ott_ipfs_mirror 同款），并把 `registry_cache_dir` monkeypatch 到 tmp_path，使 instance/script 缓存目录不写真实用户数据目录。
3. **覆盖率**：`ott_federation_provider.py` 79%→100%（466 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 47 passed（0.9s；首版 45 则 1 失败后修正测试侧编排——失败计数清除用例须让失败端点本身被重试成功，见下“已知局限”）。
- ruff check 与 format --check 全过。
- 变异探针 `hidden_files/probe_adr588_src_gaps.py`：25 个，抓获 25，预期无操作 0，问题 0（日志 `hidden_files/probe_adr588_src_gaps.log`）。
- 全量（覆盖跑）：；compare_full_run.py 新增失败 0（基线节点 0）。
- 覆盖率：ott_federation_provider.py 79%→100%（84→0 缺失、24→0 未走完弧）；src/ 整体 96%→。
- verify-framework.sh：。

## 已知局限

- 各测试只锁 `OttFederationProvider` 及其四个客户端类的分支逻辑，不覆盖真实端点上的 HTTP failover、真实 `RepoManifestCache` 的落盘/TTL（由 ott_repo_manifest 既有测试覆盖）、真实脚本沙箱执行（由 ott_script_client 既有测试覆盖）；`_InstanceClient` 的 `_client_for` 真实构造（OttClient 接线）由既有联邦集成测试覆盖，本文件只补 failover 决策。
- 归一化层会先行剔除非法源：未知类型源、无 authority/端点的 instance 源、无 rule_id 的 rule 源、无 url 的 script 源、无 kind/endpoint 的 bridge 源在 `validate_repo_manifest` 即被丢弃，永远到不了 `_build_clients`；因此 `_build_instance_client` 的 763、`_build_*_client` 的 835/858/887 拒绝分支只能直接调用收口（非经 manifest 路径），686->692 弧则由未知类型源经 `_manifest_for` 接缝喂原始 manifest 触发（真实 manifest 路径到不了该弧——elif 链上只有未知类型能走到 bridge 分支的 False 边），692->603 弧由重复 rule 源经真实 manifest 路径触发。
- `test_list_entries_success_clears_failure_count` 首版失败系测试侧编排错误：第二轮健康端点 B 仍会先成功，失败端点 A 没机会被重试；改为 A 恢复、B 故障后，A 被重试成功、失败计数清除，断言通过。生产代码行为与既有测试一致，未改生产代码。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（本轮：ott_repo_manifest.py 62、local_article_adapter.py 61、ott_script_client.py 60、hub_client.py 60）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`ott_federation_provider.py` 的 84 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 探针 25 个全部抓获、无预期无操作：每一处变异都改变了可观测行为（失败计数、健康排序、合并结果、taken-down 集合、屏蔽判定、错误文案），测试逐一锁定。
