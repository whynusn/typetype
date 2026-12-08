# ADR-035: OTT SDK 抽取第十四批——流式响应截断纯核心（Phase 3b-part14）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-034 收尾时留下二选一：宣告 3b 完成，或继续绞杀解释器残段。
复查 `integration/ott_rule_interpreter.py` 的 `_fetch` 发现其内循环
（边读边按 `max_bytes` 截断）是纯计算：输入为文本块迭代器与上限，
输出为截断后字符串，不碰网络、DNS、子进程与 bs4——它是解释器
抓取层最后一块可抽的纯循环。把它抽完，`_fetch` 就只剩 httpx
请求与 DNS pin（执行层），解释器残段进一步收敛为：DNS 解析、
httpx 抓取、DSL 求值、正则子进程、bs4 执行与分页抓取循环。

## 决策

- 新增 `ott_sdk.pipeline.accumulate_response_text(chunks, max_bytes)`，
  原样迁移 `_fetch` 内循环的语义，零改动。
- 解释器 `_fetch` 收敛为：pin → httpx 请求 → `raise_for_status` →
  `accumulate_response_text(response.iter_text(), self._max_bytes)`；
  其余调用方（`list_entries` 抓取循环）与全部旧测试零改动。
- 新增测试 `tests/test_ott_sdk_pipeline.py`（3 条纯函数测试，
  不引 integration、不做网络）：多块累积与恰好触顶、块中截断
  即停（后续块不被消费）、空块跳过与零/负上限、空迭代器。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 空块跳过，不计入长度；剩余量 = max_bytes − 已累积长度，
  剩余 ≤ 0 即停——max_bytes 为 0 或负数时结果恒为 `""`。
- 块长超剩余时只取前剩余部分并立即停，后续块不再消费
  （生成器场景下可观测到停消费，与原循环一致）。
- 不依赖 content-length 头：chunked 传输可绕过该检查，
  故上限只按实际读到的字符长度算——不要改成按头截断。
- 原循环仅在整块累积分支更新 total，截断分支直接 break；
  本函数在截断分支同样 break，故 total 口径等价，不要
  “补”截断块的长度进 total。

## 不做

- httpx 请求与 DNS pin 未动：`_pin_url` 的 DNS 解析与请求
  本身属执行层，仍在解释器。
- 分页抓取循环未动：逐页 URL 仍须 `validate_url`（DNS），
  故循环留在解释器；本批只提供循环消费的截断构件。
- 3b 完成宣告仍未做：本批之后，解释器残段已全部是
  非纯层（DNS / httpx / DSL / 正则子进程 / bs4 / 抓取循环）；
  下一批再评估宣告 3b 完成转入 Phase 4。

## 验证

- ruff format 通过；新增文件与薄壳 ruff check 的 3 项问题
  均与干净树逐项相同（I001 / BLE001 / UP017，解释器既有
  问题），非本批引入。
- 定向测试 111 通过 + 2 基线既有失败
  （test_ott_rule_interpreter TestJsonDepthGuard，ADR-034
  同批记录的既有失败）；
- 全量 1396 通过、4 跳过、28 失败 + 6 错误，失败集与
  hidden_files/fail_after.txt 基线逐项一致，无新增失败。
