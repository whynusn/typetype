# ADR-421: D4-part2 L1 文本投稿收口（摘要权利透传 + 列表行许可展示）

<!-- 状态: accepted | 决策日期: 2026-11-13 | 最后验证: 2026-11-13 -->

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`src/backend/ott_sdk/normalize.py` / `src/backend/ott_sdk/snapshot_materialize.py` / `src/qml/components/RepoEntriesPanel.qml` / `tests/test_ott_sdk_texts_library.py` / `tests/test_ott_sdk_normalize.py` / `tests/test_ott_sdk_snapshot_materialize.py` / `tests/test_qml_repo_entries_rights_caption.py` / `docs/ARCHITECTURE.md`

## 背景

D4-part1（ADR-420 §4）留了一个未决项：hub 的 `entries.json` 摘要自带
`author` / `license` / `source`，但客户端 `normalize_summary` 只保留固定
字段，三字段在联邦列表项里被丢弃，只在 `get_entry` 的详情 JSON 里可取。
用户在列表里看不到“这篇是谁写的、什么许可”，许可信息等于藏起来了。
D4-part2 收口：把三字段透传进摘要、让快照指纹感知权利变化、在列表行
展示“作者 · 许可”，并用第三篇试点（hub ADR-005，《春晓》）把“从零投稿、
CI 通过即发布”的演练在客户端侧也复核一遍。

## 决定

### 1. `normalize_summary` 透传 `author` / `license` / `source`，缺失回空串

三字段为纯字符串透传，与既有字段同一口径（`str(... or "")`）；旧源
（rule / script / bridge / 旧 instance）没有这些字段时回 `""`，不改变
既有形状、不新增必填。透传路径覆盖两处 `normalize_summary` 调用方：
`ott_sdk.hub_client.InstanceClient`（列表与详情）与
`integration/ott_client.py`（薄转发），联邦装饰（`decorate_entries` /
`finalize_entries`）与快照存储原样保留 dict，不截断字段——列表行拿到的
就是带权利字段的摘要。

权利字段是只读展示，不参与信任判定：许可不是信任信号，订阅仍走 manifest
验签 + TOFU + 显式确认；`source`（出处说明）较长，只进摘要字典、不进
列表行，详情页仍可取。

### 2. 权利字段进快照内容指纹，许可/作者一改即重物化

`content_fingerprint` 的 parts 加入 `author` / `license` / `source`：
三者是展示相关字段，许可纠错（如 `public-domain` 改 `CC-BY`）必须让
列表重物化，否则快照一直展示旧许可。旧快照无此三字段，首次比对指纹
即不同、触发一次补写（与 `_repo_*` 归属字段补写同一自愈口径，
`captured_at` 随之推进一次），之后恢复稳定。

### 3. 列表行在预览下方加一行 Caption：“作者 · 许可”

`RepoEntriesPanel.qml` 新增 `_rightsCaption(entry)`：
`author` 与 `license` 任一缺失即只显示有的一方，两者皆无返回 `""`，
对应 Text 行 `visible: text.length > 0`，不占位。许可值映射：
`public-domain` → “公有领域”，`original` → “作者原创”，其余
（`CC0` / `CC-BY` / `CC-BY-SA`）原值展示。不改选中、载入、刷新逻辑，
不新增任何写操作。

### 4. 收口演练：第三篇试点在客户端侧复核通过

hub 侧新增《春晓》（hub ADR-005）后，客户端测试同步更新：
`test_ott_sdk_texts_library.py` 断言三篇（静夜思 / 登鹳雀楼 / 春晓），
摘要权利字段与 `entries.json` 一致，`get_entry("chunxiao")` 的
`content` 与正文一致、`content_hash` 等于正文 sha256；镜像 failover
断言同步为三篇；权威 schema 校验（`test_texts_profile_passes_official_schemas`）
随新文本复核通过。D4 验收第一条“从零投一份公有领域文本，全程不写代码，
CI 通过即发布”至此在 hub 侧（投稿链）与客户端侧（消费链）双侧覆盖。

## 未决 / 后续

- D4 至此收口。合规词表与拒绝清单的扩充、注册表 hub 描述补文本库说明，
  分别留 D6 与下次注册表重签（见 hub ADR-005 未决项）。
- 详情页的完整权利展示（`source` 出处说明全文）未做：列表行已满足
  “一眼看到作者与许可”，详情展示待有明确的详情页改动时再议。

## 验证

- 新增/更新测试：`test_ott_sdk_texts_library.py` 7 项（+1 演练详情）、
  `test_ott_sdk_normalize.py` 权利透传 1 项、
  `test_ott_sdk_snapshot_materialize.py` 指纹权利感知（更新手算 parts +
  三字段变化断言）、`test_qml_repo_entries_rights_caption.py` 2 项；
  目标组 43 passed（含 `test_ott_hub_integration.py` /
  `test_phase22_closure.py`）。
- ruff check / format：改动文件通过。
- 全量测试与基线比对：见本轮小结（`hidden_files/d4_part2_summary.md`）。
