# ADR-602: smart_router.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`smart_router.py` 剩余单点盲区目标测试收口（`tests/test_adr602_src_gaps.py` 新增 19 则）；生产代码零改动；QML 一字未动
> 前置：ADR-601（其“下轮候选”点名 smart_router.py；本轮按 ADR-601 轮全量报告重排，smart_router.py 以 20 行缺失居全仓之首，先收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-601 轮）显示 `src/backend/integration/smart_router.py` 84%（140 句 / 20 缺失 / 6 未走完弧），为全仓 src/ 缺失最多。定向覆盖跑（`test_smart_router.py` + `test_ott_ipfs_mirror.py` + `test_adr556_src_gaps.py` + `test_ott_ipfs_subscribe_carry.py` + `test_adr535/586/589/591_src_gaps*.py`）复现完全一致的缺失清单：61-62, 98-100, 152, 199->202, 228, 236, 249-264, 283。
- 缺口成因（本轮实测确认）：既有测试一律把 `_probe_url` 整个 monkeypatch 掉（`no_probe` 夹具与各排序测试），`_probe_url` 真身（249-264，16 行）从未被驱动；其余缺失均为“从未被走到的守卫分支”——`__init__` 的 config is None（98-100，既有测试恒传 `OttConfig`）、无 host 早退（152/228/236）、`_host_of` 的 except（61-62）、IPFS 路径 None 弧（199->202）、`_sort_key` 的延迟 None 路（283）。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。`_probe_url` 只依赖 `httpx.Client` + 时钟 + `log_warning`，以假 `httpx.Client`（HEAD/GET 脚本 + 假时钟）驱动，不碰真实网络；其余分支均为纯逻辑，直接断言或经公开行为驱动。
- 本轮缺口逐项（ADR-601 轮全量报告），按分支分组：
- host 解析守卫：61-62（`_host_of` 的 `except (ValueError, OSError)`；`urlparse("http://[::1").hostname` 抛 ValueError，实测）；152（`record` 无 host 早退）。
- 默认构造：98-100（`__init__` 的 config is None → 内部新建 `OttConfig`）。
- 探测守卫：228（`_record_probe` 无 host 早退）、236（`_probe_due_locked` 空 host 返回 False）。
- IPFS 弧：199->202（`ipfs_cid` 已给但 `ipfs_path_from_github_url` 返回 None；非 GitHub URL 实测为 None）。
- 探测整方法：249-264（`_probe_url`：HEAD 优先、任意状态码即连通、HEAD 网络错误再 GET、仅网络层错误视为失败）。
- 排序键：283（`_sort_key` 的延迟 None 路 → 组 2，组内值 0.0）。

## 决定

1. **新测试 `tests/test_adr602_src_gaps.py` +19 则**，分 6 组：
- H host 守卫 ×4：非法 IPv6 URL 经 except 返回空串（H1，61-62）；正常 host 与无 host 对照（H2）；`record` 无 host 不建统计（H3，152）；非法 IPv6 URL 经 `record` 联动早退（H4，61-62 + 152）。
- C 默认构造 ×1：无参构造取默认路由参数（C1，98-100；`_prefix_mirrors == []`、`_probe_ttl == 300.0`、`_probe_timeout == 2.0`、`_probe_workers == 4`）。
- P 探测守卫 ×3：`_probe_due_locked` 空 host 返回 False（P0，236）；`_record_probe` 无 host 不建统计（P1，228）；未知 host 与 `last_probe<=0` 初值应探测（P2，对照锁死 242-243）。
- K 排序键 ×5：四组直接断言（K1 无统计 → 组 1；K2 冷却中 → 组 2 按剩余冷却；K3 延迟未知无冷却 → 组 2 值 0.0，即 283；K4 已知延迟 → 组 0）+ 假时钟公开行为（K5：失败冷却过期后排在未知候选之后，探测抛错时静默退化、未知 host 保持组 1）。
- I IPFS ×1：非 GitHub URL + 合法 ipfs_cid 时不追加网关（I1，199->202）。
- D 探测 ×5：假 `httpx.Client` + 假时钟驱动 `_probe_url`——HEAD 即成功（D1，249-258；断言 client 入参 `timeout`/`trust_env=False`/`follow_redirects=False` 与耗时）；HEAD 网络错误 → GET 成功（D2，259-261 HEAD 路；HEAD 失败不记警告）；两路均网络错误 → `(False, 0.0)` 且仅 GET 记一条警告（D3，259-261 GET 路）；两路均 OSError → `(False, 0.0)` 各记一条警告（D4，262-263）；HEAD OSError → GET 成功（D5，262-263 HEAD 路）。
2. **测试夹具**：`_FakeClock`（按序返回预设时刻，耗尽后停在末值）；`_FakeStreamContext`（`client.stream()` 的上下文管理器）；`_make_fake_probe_client`（`httpx.Client` 替身：按脚本逐次返回 stream 结果，记录构造 kwargs 与每次 stream 的 `(method, url)`）；`probe_env` 夹具（装配假 Client + `log_warning` 记录器）。
3. **覆盖率**：`smart_router.py` 84%→100%（140 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 19 passed（0.35s）；定向覆盖跑（上述 8 个测试文件 + 本文件）实测 0 缺失、0 未走完弧，与全量报告一致。
- ruff check 全仓通过；ruff format --check 通过（目标测试文件经一次 format 整理）。
- 变异探针 `hidden_files/probe_adr602_src_gaps.py`：23 个，抓获 23，预期无操作 0，问题 0（日志 `hidden_files/probe_adr602_src_gaps.log`）。首轮 22/23，P11 漏网后补强 I1（见决策记录），复跑 23/23；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑，677.47s）：10516 passed / 0 failed / 1 warning（上轮 10497 passed / 0 failed；总数 10516 = 10497 + 19 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：smart_router.py 84%→100%（20→0 缺失、6→0 未走完弧）；src/ 整体 99%（133→113 缺失、63→57 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-598/599/600/601 轮相同）。

## 已知局限

- 各测试只锁 `_probe_url` 的分支逻辑，不覆盖真实网络探测（真实 HEAD/GET 往返、DNS 失败、TLS 握手失败、代理环境变量 `trust_env=False` 的实际隔离效果）。
- `_probe_url` 的 HEAD-then-GET 回退只以假客户端脚本驱动：真实 `httpx.Client` 的连接复用、超时计时（`timeout` 是否按 2s 生效）与 `client.stream()` 上下文管理器的真实关闭语义不在口径内。
- `record` 的 EWMA 平滑与 `_backoff` 指数退避已由既有测试覆盖，本轮不重复锁定；`_probe_if_stale` 的线程池并发（多候选并行探测）只由既有测试经单线程替身覆盖，并发竞态不在口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：file_segment_provider.py 18 行 + 10 未走完弧、wenlai_gateway.py 17 行、ott_client.py 10 行 + 17 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`smart_router.py` 的 20 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- K5 公开行为测试的初版期望写错（教训）：两 host 都有统计时同为组 2、按派生序号决胜，期望 `[JSDELIVR, RAW]` 与真实语义不符——种子统计把 jsDelivr 也变成了组 2。修正为探测抛错静默退化、未知 host 保持组 1，期望才与 `_sort_key` 的分组语义一致。直接断言（K1–K4）与公开行为（K5）各锁一层，缺一不可。
- P11 漏网教训（探针首轮 22/23）：I1 初版用了非法 CID `"bafytest"`，`ipfs_gateway_urls` 对非法 CID 本就返回 `[]`，`if path is not None:` → `if True:` 的变异在路径为 None 时仍追加 0 个网关、不可观测。修正：I1 改用合法 CID（`bafybeigdyrzt5sfp7udm7hu76uh7y26nf3efuylqabf3oclgtqy55fbzdi`，`is_valid_ipfs_cid` 实测 True），此时 `ipfs_gateway_urls(cid, None)` 返回网关 URL，变异即被抓获。凡依赖下游校验函数返回非空的分支，测试输入必须取下游校验通过的值，否则变异探针形同虚设。
- 探针锚点须带足上下文防同名误判（ADR-599 P28 教训的续集）：`record` 与 `_record_probe` 的 `host = _host_of(url) / if not host: / return / with self._lock: / setdefault` 五行完全相同，锚点须带到第六行（`if ok:` vs `stat.last_probe = self._clock()`）才唯一；`return False` 在 `_probe_due_locked` 出现两次（236 空 host 与 240 冷却中），锚点带上 `if not host:` 才唯一。
- 索引 `--apply` 必须在全量跑之前完成（ADR-598 教训）：先写 ADR 文档、跑 `--apply`，再启全量。
