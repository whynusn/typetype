# ADR-606: wenlai_gateway.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`wenlai_gateway.py` 剩余单点盲区目标测试收口（`tests/test_adr606_src_gaps.py` 新增 15 则）；生产代码零改动；QML 一字未动
> 前置：ADR-605（其全量报告点名 wenlai_gateway.py 17 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-605 轮）显示 `src/backend/application/gateways/wenlai_gateway.py` 55%（38 句 / 17 缺失 / 0 未走完弧），为全仓 src/ 缺失最多。既有测试只以 `MagicMock` 替身驱动网关（`test_wenlai_usecase.py`），真实 `WenlaiGateway` 的任何方法从未被调用：`config` 属性、`is_logged_in`、`login` 整方法、`logout` 整方法、`update_config` 整方法、`fetch_random_text` / `fetch_adjacent_text` 转发、`get_difficulties` / `get_categories` 从未被驱动。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。网关是纯转发层，只依赖注入的三端口（`RuntimeConfig` / `WenlaiProvider` / `TokenStore`），全部以 `MagicMock` 替身驱动，无真实网络、无文件写盘、无平台分支。定向覆盖跑（仅本文件 + 既有 wenlai 三文件）复现了与全量报告完全一致的缺失清单（17 行），无报告外追加行；不含本文件时同跑实测 17 行缺失，与全量报告逐行一致。
- 本轮缺口逐项（ADR-605 轮全量报告），按方法分组：
- `config`：30（整属性）。
- `is_logged_in`：33（整方法）。
- `login`：38-45（整方法）。
- `logout`：48-52（整方法，含 except 告警分支）。
- `update_config`：64-72（整方法）。
- `fetch_random_text`：82（转发返回）。
- `fetch_adjacent_text`：102（转发返回）。
- `get_difficulties`：115（转发返回）。
- `get_categories`：118（转发返回）。

## 决定

1. **新测试 `tests/test_adr606_src_gaps.py` +15 则**，分 8 组：
- A config 属性 ×1：`config` 返回 `runtime_config.wenlai` 同一对象（A1，30）。
- B `is_logged_in` ×4：token 与用户名双真值返回 True 并断言 `get_token` 以 `TOKEN_KEY` 调用一次（B1，33）；token 为 None（B2）、空串（B3）、用户名为空串（B4）均返回 False——`and` 的三路假值分支全锁。
- C `login` ×2：成功时原样返回 provider 结果、`save_token(TOKEN_KEY, token)` 与 `update_wenlai_user(username/display_name/user_id)` 各调用一次（C1，38-45）；provider 抛错时原样重抛且不存 token、不写用户（C2，38-45 的失败弧）。
- D `logout` ×2：成功时 `delete_token(TOKEN_KEY)` 与 `clear_wenlai_user()` 各一次（D1，48-52）；删 token 抛错时 `log_warning` 被调一次且消息含异常文本、随后仍清用户（D2，50-52 的 except 分支；`log_warning` 以 monkeypatch 替模块级名字）。
- E `update_config` ×2：全量关键字原样转发给 `update_wenlai_config`、随后 `provider.update_base_url(config.base_url)` 被调一次（E1，64-72）；无参调用时六个 None 同样转发、仍刷新 provider 地址（E2，64-72 的默认弧）。
- F `fetch_random_text` ×1：四关键字原样转发、返回 provider 对象同一性（F1，82）。
- G `fetch_adjacent_text` ×1：九关键字原样转发、返回同一性（G1，102）。
- H 列表转发 ×2：`get_difficulties`（H1，115）与 `get_categories`（H2，118）返回 provider 列表同一对象、各调用一次。
2. **测试夹具**：`_gateway()` 以 `MagicMock` 替三端口，`runtime_config.wenlai` 置真实 `WenlaiConfig`（`username` 可配）——`is_logged_in` 读 `.username`、E 组断言 `update_base_url` 入参与真实默认 base_url 同值；`RuntimeConfig` 本身是替身，`update_wenlai_*` 不触 `_save_to_file`，无写盘副作用。`token_store.get_token` 默认返回 `"tok-1"`。
3. **覆盖率**：`wenlai_gateway.py` 55%→100%（38 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 15 passed（0.35s；与既有 wenlai 三文件同跑 75 passed）；定向覆盖跑实测 0 缺失；不含本文件时同跑实测 17 行缺失，与 ADR-605 轮全量报告逐行一致。
- ruff check 全仓通过；ruff format --check 通过（目标测试文件经一次 format 整理后复跑仍 15 passed）。
- 变异探针 `hidden_files/probe_adr606_src_gaps.py`：15 个，抓获 15，预期无操作 0，问题 0（日志 `hidden_files/probe_adr606_src_gaps.log`）。探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑）：10567 passed / 0 failed / 1 warning（上轮 10552 passed / 0 failed；总数 10567 = 10552 + 15 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：wenlai_gateway.py 55%→100%（17→0 缺失）；src/ 整体 99%（78 缺失、47 未走完弧，上轮 95 缺失、47 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-605 轮相同）。

## 已知局限

- 各测试只锁 `WenlaiGateway` 的转发与接线逻辑，不覆盖真实晴发文服务的联通（provider 与 token_store 均为替身）；`RuntimeConfig.update_wenlai_*` 本身的持久化行为由 runtime_config 自身测试覆盖，不在本轮口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：ott_client.py 10 行 + 17 未走完弧、ziti_adapter.py 10 行、logger.py 9 行 + 6 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`wenlai_gateway.py` 的 17 行缺失全部是“从未被驱动的转发方法”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——C2 锁死的失败弧与 D2 锁死的 except 告警弧除外，已记入决定。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 既有 wenlai 三文件）实测 17 行缺失，与全量报告逐行一致，无报告外追加行；B2/B3/B4 是同一行 `and` 的三路假值分支，按方法分组一次收口。
- `MagicMock` 的 `runtime_config.wenlai` 必须置真实 `WenlaiConfig`：默认属性是替身，`is_logged_in` 的用户名假值分支与 E 组 `update_base_url` 入参断言都需要真实值——替身默认值的陷阱，写进夹具注释（ADR-597 B1 同款教训）。
