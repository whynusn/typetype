# ADR-043: OTT SDK 抽取第二十二批——桥接 generic-http 响应归一化纯核心（Phase 3b-part22）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-042 收尾时留给下一批的归属评估仍未终结（联邦装饰段与
解释器执行层残段），但复查 `ott_federation_provider.py` 发现一块更
小、更干净的纯字符串段先行可抽：
`_BridgeClient._normalize_bridge_response`。它只做 dict/字符串/
字节运算——单条与 `entries` 列表契约分派、空内容丢弃、UTF-8
字节截断、entry_id 派生与字段缺省定型，不碰 httpx 请求、
authority 注入与日志；与 script_entries（ADR-039）“纯核心只算、
执行与日志由调用方留”的模式一致。

## 决策

- `ott_sdk/federation.py` 新增（判定逻辑、容错口径与返回形状零改动）：
  - `normalize_bridge_response(data, max_content_bytes=0)`：原
    `_BridgeClient._normalize_bridge_response` 原样上移，调用方
    以 `self._max_content_bytes` 作第二参数薄转发。
- `integration/ott_federation_provider.py` 的
  `_BridgeClient._normalize_bridge_response` 改为薄转发：只保留
  方法签名与调用，归一化实现全部在 ott_sdk。
- `tests/test_ott_sdk_federation.py` 新增 3 组纯函数测试
  （不引 integration、不做网络）：单条缺省文案与 content hash
  派生 entry_id、entries 列表丢弃非 dict/空内容条目与显式字段
  保留、UTF-8 字节截断边界（“a中b”上限 4 字节截为“a中”）与
  `max_content_bytes=0` 不限。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- content 先 strip 再截断；`max_content_bytes` 为 0 表示不限；
  超限截断按 UTF-8 字节切、`errors="ignore"` 解码，避免切片
  落在多字节字符中间。
- entry_id hash、char_count 与 preview 回退均按截断后 content
  算：preview 缺省为截断后 content 的前 80 字符（字符数，非字节数）。
- title / source_key 缺省文案分别为“桥接文本”/“bridge”；
  tags 非 list 时为空 list，不保留原值。
- 纯核心不做网络、不注入 authority：`authority` / `_authority` /
  `source_label` 注入仍由 `_BridgeClient.list_entries` 按原口径做。

## 不做

- 网络与协议未动：endpoint http(s) 校验、GET 请求、JSON object
  校验与未知 bridge_kind 跳过仍在 `_BridgeClient`。
- 联邦装饰段与解释器执行层残段的归属评估仍留给后续批次；
  本批只完成桥接响应归一化的纯核心抽取。

## 验证

- ruff format 通过；新增文件 ruff check 通过，薄转发文件
  剩余 12 项与 HEAD 基线同一集合（均在未动区域）。
- 定向测试 25 通过（含新 SDK 测试 3 条与 bridge 集成回归）。
- 全量测试：1434 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part21 的 1431 增加
  3 条新测试。
- 环境说明：本轮开始时 Qt 测试曾因系统 libEGL 缺失无法收集
  （qtlibs 仅存断链符号链接）；已用 apt 恢复 libegl1 等系统库
  后重跑，上述全量结果为恢复后的结果，与本批改动无关。
