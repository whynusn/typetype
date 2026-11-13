# ADR-420: D4-part1 L1 文本投稿客户端接入（零生产代码改动）

<!-- 状态: accepted | 决策日期: 2026-11-13 | 最后验证: 2026-11-13 -->

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`tests/test_ott_sdk_texts_library.py` / `tests/fixtures/hub/ott-repo.json` / `tests/test_ott_hub_integration.py` / `tests/test_phase22_closure.py` / `docs/ARCHITECTURE.md`

## 背景

hub 仓 D4-part1 落了 L1 文本投稿闭环（见该仓 ADR-004）：`texts/*.txt` 投稿 +
`texts_check` 门禁 + `hub.py build` 生成 Static Profile + `texts-library`
（`ott-instance` 源，三通道 Pages / jsDelivr / raw）进 manifest。
客户端侧的问题是：要不要为“社区文本库”写新代码？

答案是不用。Static Profile 消费路径早已存在且被联邦层复用：
`ott_sdk.hub_client.InstanceClient`（`list_entries` / `get_entry` /
`get_segment`）+ `integration/ott_federation_provider.py` 的 `_InstanceClient`。
`texts-library` 进 manifest 后，联邦 `_build_clients` 按 authority
`texts.ott-source-hub` 自动建客户端，开源文库按源分组展示——与内置静态源
同一条路。本轮只做三件事：证明这条路走得通、把 hub 产物同步进测试夹具、
把口径钉死。

## 决定

### 1. 客户端零生产代码改动，消费证明进测试

新增 `tests/test_ott_sdk_texts_library.py`：订阅 live hub manifest
（`file://`，兄弟仓在场时才跑），抓取用替身注入——三通道基 URL 映射到
兄弟仓本地 `texts/` 目录，读真实生成的 profile 文件，断言：
- manifest 里有且仅有一个 `ott-instance` 源，authority 为
  `texts.ott-source-hub`，三端点 priority 1/2/3、profile 全为 static；
- `instances()` 建出该 authority 的客户端，`list_entries` 返回两篇试点
  文本（静夜思 / 登鹳雀楼），标题、字数、content_mode、revision 与本地
  `entries.json` 一致；
- `get_entry("jingyesi")` 的 `content` 与正文一致，`content_hash` 等于
  正文 sha256，`author` / `license` / `source` 随详情透传；
- 首通道失效时自动 failover 到第二通道，条目仍可列出。

### 2. 无签名 manifest 仍可订阅，信任判定为 unverified，不静默当作已验证

D4 加源后 manifest 旧签名按 hub 既有流程丢弃（维护者发布时用
`tools/hub.py sign` 统一重签，见 hub `docs/adding-a-source.md`）。
测试显式钉死该状态：`signature_valid is False`，`trust_decision.verdict`
为 `unverified` / `pending`，订阅本身仍成功、instance 仍可列出。
这是 `trust.required=false` 的既有语义（签名是徽章，不是门槛），
不是本轮放宽的口径；L3 脚本仍须 verified 仓库才能执行，不受影响。

### 3. vendored fixture 从 live 产物同步，类型集合断言加 `ott-instance`

`tests/fixtures/hub/ott-repo.json` 从 live 产物同步更新（两处
live==fixture 断言的既有要求：fixture 过期须同步更新，而不是放宽断言）。
`test_ott_hub_integration.py` 与 `test_phase22_closure.py` 里四处
源类型集合断言由 `{"ott-rule", "ott-bridge", "ott-script"}` 改为
加 `"ott-instance"`；`test_hub_all_four_sources_build_clients` 更名为
`test_hub_all_sources_build_clients`，并断言 `texts.ott-source-hub`
authority 建出客户端。

### 4. 未决：详情里的作者 / 许可暂不进列表摘要

`normalize_summary` 只保留固定字段，`entries.json` 摘要里的
`author` / `license` / `source` 不进联邦列表项；详情 JSON 里有，
`get_entry` 可取。条目“关于此源 / 许可”展示留 D4-part2（收口轮），
本轮不动 QML、不动联邦装饰逻辑。

## 验证

- 新增 `tests/test_ott_sdk_texts_library.py`：6 项全过
  （订阅 + 列出 + 详情哈希 + 镜像 failover + 未签名状态 + 权威 schema 校验）。
- `tests/test_ott_hub_integration.py` + `tests/test_phase22_closure.py`：
  15 项全过（含 4 项随本轮更新的断言）。
- ruff check / format：改动文件通过。
- 全量测试与基线比对：见本轮小结（`hidden_files/d4_part1_summary.md`）。
