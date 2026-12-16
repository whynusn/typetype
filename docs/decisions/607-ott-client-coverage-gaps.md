# ADR-607: ott_client.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`ott_client.py` 剩余单点盲区目标测试收口（`tests/test_adr607_src_gaps.py` 新增 20 则）；生产代码零改动；QML 一字未动
> 前置：ADR-606（其全量报告点名 ott_client.py 10 行缺失 + 17 未走完弧最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-606 轮）显示 `src/backend/integration/ott_client.py` 85%（122 句 / 10 缺失 / 17 未走完弧），为全仓 src/ 缺失最多。`list_entries` 已全覆盖；缺口集中在三处：一是 `list_sources` / `get_entry` / `get_segment` 的多 base 兜底弧（service/static 任一为 None 时走到下一 base、全部耗尽返回 None）从未被驱动；二是 Service 分页的 `max_pages` 上限退出弧与 entries 非列表告警分支；三是三处列表方法的 None / 非列表返回与静态分段无内容返回。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。`OttClient` 是纯路由层，只依赖注入的 `fetch_json` / `fetch_text` 回调与 `profile_base_urls` / `profiles_to_try` 纯函数，全部以按 URL 路由的函数替身驱动，无真实网络、无文件写盘、无平台分支。定向覆盖跑（仅本文件 + 既有 `test_ott_client.py`）复现了与全量报告逐行一致的缺失清单（10 行 + 17 未走完弧），无报告外追加行；不含本文件时同跑实测 39 行缺失——差额是全量套件中其他测试文件（federation 等）已覆盖的部分，本轮新增测试逐项覆盖全量报告的 10 行 + 17 弧。
- 本轮缺口逐项（ADR-606 轮全量报告），按方法分组：
- `list_sources`：74->78（static-only 跳过 service）、78->73（service-only 且首 base 无结果走到下一 base）、80->73（static 为 None 走到下一 base）、82（全部耗尽返回 None）。
- `get_entry`：90->85、92->85、94（同款三弧）。
- `get_segment`：110->103、118->103、120（同款三弧）。
- `_list_service_entries`：130->159（20 页上限退出）、146-149（entries 非列表告警 + 返回 None）。
- `_list_static_entries`：172（entries 非列表返回 None）。
- `_list_service_sources`：188（sources 非列表返回 None）。
- `_list_static_sources`：199（请求失败返回 None）、202（sources 非列表返回 None）。
- `_get_static_segment`：249（内容为 None 返回 None）。

## 决定

1. **新测试 `tests/test_adr607_src_gaps.py` +20 则**，分 8 组：
- A `list_sources` 多 base 兜底 ×4：static-only 只走 static 且不探 service 路径（A1，74->78）；service-only 且首 base 无结果走到 mirror base（A2，78->73）；双 profile 下首 base 两路皆空走到 mirror static（A3，80->73）；双 base 四路皆空返回 None 且恰好 4 次调用（A4，82）。
- B `get_entry` 多 base 兜底 ×3：service-only 走到 mirror（B1，90->85）；双 profile 下首 base 两路皆空走到 mirror static（B2，92->85）；双 base 四路皆空返回 None 且恰好 4 次调用（B3，94）。
- C `get_segment` 多 base 兜底 ×3：service-only 走到 mirror（C1，110->103）；双 profile 下首 base 两路皆空走到 mirror static 文本（C2，118->103）；双 base 四路皆空返回 None 且 service/static 各恰好 2 次调用（C3，120）。
- D Service 分页 ×4：页数恒为 99 时 20 页即停、聚合 20 条且恰好 20 次调用（D1，130->159）；entries 非列表时 `log_warning` 恰好一次且含「分页响应非法」、返回 None（D2，146-149；`log_warning` 以 monkeypatch 替模块级名字）；某页 entries 为空时按 `not raw` 提前结束、恰好 2 次调用（D3，156 的 `not raw` 弧——覆盖率报告不区分 `or` 的两路，本轮单独锁死）；首页面请求失败时告警恰好一次且含「分页中断」、返回 None（D4，138-143 的首页面弧）。
- E 静态条目列表 ×2：entries 非列表返回 None（E1，172）；service 失败后 static 成功返回列表（E2，69、173——全量套件中他处已覆盖，定向跑中补齐使本文件独立达到 100%）。
- F 服务源列表 ×1：sources 非列表返回 None（F1，188）。
- G 静态源列表 ×2：请求失败返回 None（G1，199）；sources 非列表返回 None（G2，202）。
- H 静态分段 ×1：文本为 None 返回 None（H1，249；static-only profile，断言缓存键 `ott/static/segments/e9/r1/0`）。
2. **测试夹具**：`_make_client()` 沿用既有 `test_ott_client.py` 的构造形态（primary `https://example.com`、authority `auth`），加 `mirror_url` 参数造双 base；fetch 替身按 URL 路由（service/static、primary/mirror 各一路），URL 断言逐项锁死调用顺序与次数。
3. **覆盖率**：`ott_client.py` 85%→100%（122 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 20 passed（0.40s；与既有 `test_ott_client.py` 同跑 26 passed）；定向覆盖跑实测 0 缺失、0 未走完弧；不含本文件时同跑实测 39 行缺失，含全量报告的 10 行 + 17 弧全部在内，无报告外追加行。
- ruff check 全仓通过；ruff format --check 通过（目标测试文件经一次 format 整理后复跑仍 20 passed）。
- 变异探针 `hidden_files/probe_adr607_src_gaps.py`：16 个，抓获 16，预期无操作 0，问题 0（日志 `hidden_files/probe_adr607_src_gaps.log`）。探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑）：10587 passed / 0 failed / 1 warning（上轮 10567 passed / 0 failed；总数 10587 = 10567 + 20 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：ott_client.py 85%→100%（10→0 缺失、17→0 未走完弧）；src/ 整体 99%（68 缺失、30 未走完弧，上轮 78 缺失、47 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-606 轮相同）。

## 已知局限

- 各测试只锁 `OttClient` 的协议路由与分页边界逻辑，不覆盖真实 OTT 服务的联通（fetch 回调均为替身）；`normalize_summary` / `normalize_source` / `safe_int` / `build_static_segment` 各自的归一化语义由 ott_sdk 自身测试覆盖，不在本轮口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：ziti_adapter.py 10 行、logger.py 9 行 + 6 未走完弧、char_stat.py 7 行 + 7 未走完弧、char_daily_stat.py 7 行 + 7 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`ott_client.py` 的缺失全部是“从未被驱动的路由弧与防御分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——D2 锁死的告警分支与 D1 锁死的 20 页上限弧除外，已记入决定。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 既有 `test_ott_client.py`）实测 39 行缺失，多于全量报告的 10 行——差额是全量套件中其他测试文件已覆盖的部分（69、173 两行由 E2 在定向跑中补齐，使本文件独立达到 100%）；`not raw` 空页弧（D3）是覆盖率报告不区分 `or` 两路的盲区，单独锁死。
- 双 base 夹具用 `mirror_url` 造出：`profile_base_urls` 的 primary + mirror 去重追加语义由 ott_sdk 自身测试覆盖，本轮只借它造出“下一 base”兜底弧的驱动条件。
