# ADR-592: hub_client.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`hub_client.py` 剩余单点盲区目标测试收口（`tests/test_adr592_src_gaps.py` 新增 42 则）；生产代码零改动；QML 一字未动
> 前置：ADR-591（其“下轮候选”点名 hub_client.py 60 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-591 轮）显示 `src/backend/ott_sdk/hub_client.py` 70%（215 句 / 60 缺失 / 7 未走完弧），与 ott_script_client.py 并列全仓缺失最多。既有测试（`tests/test_ott_sdk_hub_client.py`）只覆盖了订阅主干（file:// 验签、信任判定、不兼容仓库）、静态实例的条目/详情/分段主干、Service 分页中断回退静态、抓取异常兜底；默认 urllib 抓取函数、`name` 属性、`instances()` 的跳过分支、`list_sources()` 整组、Service 条目分页的正常收尾与非法 entries、Service/Static 两路 sources 与 Service 条目/分段入口、静态分段空内容、`_load_raw_manifest` 的抓取异常从未被驱动。
- 分类结论（本轮实测）：**60 句全部可测，无平台残留**。其中三处须注意：`default_fetch_json` / `default_fetch_text` 的 urlopen 故障注入用替身响应对象（`__enter__` / `read()`），不碰真实网络；`_list_service_entries` 的 20 页上限弧（262->277）须让循环跑满 20 页才走完；`instances()` 的跳过分支经直接构造 `HubSubscription`（不走 `subscribe` 归一化）锁定。
- 本轮缺口逐项（ADR-591 轮全量报告），按函数分组：
- `default_fetch_json`：69-80（urlopen 异常返 None、超限返 None、JSON 解析失败返 None、非 dict 返 None——整段从未被调用）。
- `default_fetch_text`：87-97（同款四路——整段从未被调用）。
- `name`：128（`name` 属性从未被读）。
- `instances()`：144（`default_enabled=False` 跳过）、148（无 authority / 无 endpoints 跳过）。
- `list_sources()`：201-213（整方法从未被调用）。
- `get_entry()`：224-225（抓取抛异常兜底分支）。
- `_list_service_entries`：269（entries 非列表返 None）、275（`page >= pages or not raw` break）、277（正常返回结果）。
- `_list_static_entries`：285（entries 非列表返 None）；282（fetch 返 None——ADR-591 轮全量报告的缺失清单未列出它，定向覆盖跑（仅本文件 + 既有 hub_client 测试）实测仍缺失；全量中或有其他测试偶然覆盖，本轮以 H2 在本文件内锁定该分支为准，见“验证”）。
- `_list_service_sources`：291-297（整方法从未被调用）。
- `_list_static_sources`：300-306（整方法从未被调用）。
- `_get_service_entry`：309（整方法从未被调用）。
- `_get_service_segment`：317（整方法从未被调用）。
- `_get_static_segment`：333（内容为空返 None）。
- `_load_raw_manifest`：349-350（注入抓取函数抛异常返 None）。
- 未走完弧 7 处：74（限额判断两侧）、80（isinstance 两侧）、147（`not authority or not endpoints` 两侧）、211（sources 非空判断两侧）、273-274（`page >= pages or not raw` 两侧）、262->277（循环跑满 20 页才退出的弧）等。

## 决定

1. **新测试 `tests/test_adr592_src_gaps.py` +42 则**，分 14 组：
- A `default_fetch_json` ×8：成功取 dict（A1）；urlopen 抛 OSError / URLError / ValueError 各返 None（A2-A4）；超限返 None、限额内仍可取（A5）；非法 JSON 返 None（A6）；非 dict JSON 返 None（A7）；非 UTF-8 字节返 None（A8）。
- B `default_fetch_text` ×4：成功取文本（B1）；OSError 返 None（B2）；超限返 None（B3）；非 UTF-8 返 None（B4）。
- C `name` 属性 ×1：订阅签名 manifest 后 `sub.name == "Test Hub"`（C1）。
- D `sources()` / `instances()` 跳过分支 ×5：sources 非列表返空（D0）；非 ott-instance 源跳过（D1）；`default_enabled=False` 跳过（D2）；空 authority 跳过（D3）；空 endpoints 跳过（D4）。
- E `list_sources()` ×6：Service 成功（E1）；Service 返 None 回退静态（E2）；全部失败返 None（E3）；Service 抛异常回退静态（E4，224-225 同款兜底在 list_sources 路径）；Service sources 非列表回退静态（E5）；静态 sources 非列表返 None（E6）。
- F `get_entry()` 抓取异常 ×1：Service 抓取抛错返 None（F1）。
- G `_list_service_entries` ×5：entries 非列表返 None（G1）；单页正常返回（G2，`page >= pages` break）；多页合并返回（G3，`page += 1` 弧）；空页 break 返空列表（G4，`not raw` 侧）；20 页跑满、循环条件退出（G5，262->277 弧）。
- H `_list_static_entries` ×2：entries 非列表返 None（H1）；fetch 返 None 返 None（H2）。
- I `_list_service_sources` ×3：fetch 返 None 返 None（I1）；sources 非列表返 None（I2）；混合条目（非 dict 被过滤）正常返回（I3）。
- J `_list_static_sources` ×3：fetch 返 None（J1）；sources 非列表（J2）；成功返回（J3）。
- K `_get_service_entry` ×1：Service 详情直返（K1）。
- L `_get_service_segment` ×1：Service 分段直返（L1）。
- M `_get_static_segment` ×1：内容为空返 None（M1）。
- N `_load_raw_manifest` ×1：注入抓取函数抛异常，订阅返 None（N1）。
2. **测试夹具**：`_FakeResponse`（urlopen 替身：`read()` + 上下文协议，不碰真实网络）、`_patch_urlopen`（`monkeypatch.setattr("urllib.request.urlopen", …)`）、`_signed_manifest`（复用 `test_ott_sdk_hub_client.py` 同款现场 Ed25519 签名）、`_subscription`（直接构造 `HubSubscription`，绕开 `subscribe` 归一化以锁定跳过分支）、`_service_client` / `_static_client` / `_unprofiled_client`（三路 profile 的 `InstanceClient` 构造）。
3. **覆盖率**：`hub_client.py` 70%→100%（215 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 42 passed（0.40s；`test_ott_sdk_hub_client.py` 既有 9 则同跑 51 passed）。
- ruff check 与 format --check 全过（首版 unused import `pytest` 已删）。
- 变异探针 `hidden_files/probe_adr592_src_gaps.py`：29 个，抓获 29，预期无操作 0，问题 0（日志 `hidden_files/probe_adr592_src_gaps.log`）。首轮 28/28 + P04 锚点撞车（`return data if isinstance(data, dict) else None` 在 `_load_raw_manifest` 也出现，锚点计数 2 被跳过记问题；扩为含 `json.loads` 上下文的五行锚点后复跑 29/29）。探针全程恢复校验：文件哈希与变异前一致，生产代码零改动。
- 全量（覆盖跑，665.11s）：10268 passed / 0 failed / 1 warning（上轮 10226，+42 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：hub_client.py 70%→100%（215→0 缺失、7→0 未走完弧）；src/ 整体 97%（498→438 缺失、124→117 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-591 轮相同）。

## 已知局限

- `default_fetch_*` 的故障注入锁定的是“替身 urlopen 抛错 / 返回特定字节”的接缝语义，不覆盖真实网络超时、DNS 失败、TLS 握手失败的时序；`max_content_bytes` 的边界只在 4/5/100 三档验证，未逐字节扫边界。
- `_list_service_entries` 的 20 页上限弧（G5）用“每页固定返回 1 条、pages=25”的剧本锁定循环条件退出，不覆盖真实服务端的翻页时序与 `pages` 字段缺失/非法时的 `safe_int` 回退（`safe_int` 自身由 `test_ott_sdk_normalize.py` 覆盖）。
- `instances()` 跳过分支经直接构造 `HubSubscription` 锁定：绕开了 `validate_repo_manifest` 的源归一化，归一化后“非 ott-instance 源是否保留”由 `test_ott_sdk_manifest.py` 的口径决定，不在本轮断言内。
- 各测试只锁 `hub_client.py` 的分支逻辑，不覆盖真实网络延迟、真实仓库订阅的端到端时序、QML 侧开源文库的实际渲染；多 endpoint 的 priority 排序由 `sort_endpoints_by_priority` 自身测试覆盖，不在本文件口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-591 轮：hub_client.py 60 行缺失最多，本轮收口后需重新点名）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`hub_client.py` 的 60 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 探针 29 个全部抓获、无预期无操作：每一处变异都改变了可观测行为（返回值、回退路径、跳过与否、分页合并结果），测试逐一锁定；P04 锚点撞车是探针纪律的一次提醒——同款单行在两函数出现时必须用多行上下文锚点，已写入探针文件头注释与本 ADR“验证”段。
- H2（`_list_static_entries` fetch 返 None，282 行）是 ADR-591 轮全量报告的缺失清单未列出、定向覆盖跑（仅本文件 + 既有 hub_client 测试）实测仍缺失的一行：全量报告的缺失清单以行为单位合并展示时可能漏掉单行，或全量中其他测试偶然覆盖；本轮以 H2 在本文件内锁定该分支，不依赖偶然覆盖。缺失清单以实测为准、不以报告清单为限。
