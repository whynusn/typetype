# ADR-601: api_client.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`api_client.py` 剩余单点盲区目标测试收口（`tests/test_adr601_src_gaps.py` 新增 14 则）；生产代码零改动；QML 一字未动
> 前置：ADR-600（其“下轮候选”点名 api_client.py；本轮按 ADR-600 轮全量报告重排，api_client.py 以 21 行缺失居全仓之首，先收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-600 轮）显示 `src/backend/infrastructure/api_client.py` 57%（60 句 / 21 缺失 / 0 未走完弧），为全仓 src/ 缺失最多。缺失行 103-125 恰好是 `stream()` 整方法；既有测试（`tests/test_api_client.py` 8 则）只覆盖 `request()` / `clear_last_error()` / `close()` 与代理隔离，`stream()` 从未被驱动。
- 缺口成因（本轮实测确认）：`stream()` 的唯一生产调用方是 `llm_text_provider.py` 的三路 LLM 流式生成（`_stream_openai_chat` / `_stream_openai_response` / `_stream_anthropic`，均 `for raw in self._api_client.stream(...)`）；`test_llm_text_provider.py` 以 mock 的 `ApiClient` 替身驱动提供方逻辑，从不进入真实 `stream()`。`stream()` 本身只依赖 `httpx` / `time` / `log_warning`，无真实网络、无 Qt 调用、无平台分支，全部可测。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。底层 `httpx.Client` 以 `__new__` 注入假客户端替身（沿用 `test_api_client.py` 的 `_build_api_client_with_dummy` 模式）；流式响应以上下文管理器替身 + `iter_lines` 生成器驱动；`HTTPStatusError` 需真实 `httpx.Request`/`httpx.Response` 构造（其 `request`/`response` 为必填关键字参数）。
- 本轮缺口逐项（ADR-600 轮全量报告），按分支分组：
- 成功路：103-114（`with self._client.stream(...)` 建连 / `raise_for_status` / `iter_lines` 循环 / `data: ` 前缀过滤 / `[DONE]` 截断 / `yield payload` / 成功清错）。
- 超时路：115-117（`httpx.TimeoutException` → `NetworkTimeoutError` + `AiStreamError`）。
- 请求异常路：118-120（`httpx.RequestError` → `NetworkRequestError` + `AiStreamError`）。
- 通用异常路：121-125（非 `AiStreamError` → `NetworkError` + 新 `AiStreamError`；已是 `AiStreamError` 原样重抛、不改写 `last_error`）。
- 另补两条报告未列为缺失、但分支未锁死的行为：空 payload（`data: ` 后无内容）yield 空串（S3）、空流仍走成功清错路（S6）。

## 决定

1. **新测试 `tests/test_adr601_src_gaps.py` +14 则**，分 2 组：
- S 成功 ×6：data 行按序 yield、非 data 行跳过、`[DONE]` 截断其后行（S1，109-113；含无空格 `data:xxx` 被跳过）；`[DONE]` 两侧空白时 strip 后仍截断（S2，111）；空 payload yield 空串（S3，110）；成功清除此前残留错误（S4，114）；POST 透传 url/json/headers（S5，104-106）；空流仍清错（S6，108/114）。
- E 异常 ×8：建连超时（E1，115-117）、建连请求异常（E2，118-120，`ConnectError`）、块内 `raise_for_status` 超时（E3）、`HTTPStatusError` 走通用路（E4，121-124；断言 `type(last_error) is NetworkError` 以区别于 `NetworkRequestError` 子类映射）、迭代中途通用异常（E5，已 yield 的照常收到、随后 `AiStreamError`）、块内 `AiStreamError` 原样重抛且不改写旧错（E6，122/125，`excinfo.value is sentinel` 同一对象断言）、建连通用异常（E7）、块内 `raise_for_status` 请求异常（E8）。
2. **测试夹具**：`_FakeStreamResponse`（上下文管理器 + `iter_lines` 生成器，可注 `status_error`/`iter_error`）与 `_FakeStreamClient`（`stream()` 记录调用、可注 `stream_error`）；`ApiClient.__new__` 注入替身，与 `test_api_client.py` 同款模式。`stream()` 是生成器函数——异常只在消费时浮现，异常组一律以 `list(...)` 或分步 `next(...)` 驱动。
3. **覆盖率**：`api_client.py` 57%→100%（60 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 14 passed（0.33s）；定向覆盖跑（本文件 + `test_api_client.py`）实测 0 缺失、0 未走完弧，与全量报告一致，无报告外追加行。
- ruff check 全仓通过；ruff format --check 通过（目标测试文件经一次 format 整理；文件数 871→872）。
- 变异探针 `hidden_files/probe_adr601_src_gaps.py`：23 个，抓获 23，预期无操作 0，问题 0（日志 `hidden_files/probe_adr601_src_gaps.log`）。首轮即 23/23 均为 exit=1 行为级抓获；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑，665.17s）：10497 passed / 0 failed / 1 warning（上轮 10483 passed / 0 failed；总数 10497 = 10483 + 14 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：api_client.py 57%→100%（21→0 缺失、0 未走完弧）；src/ 整体 99%（154→133 缺失、63 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-598/599/600 轮相同）。

## 已知局限

- 各测试只锁 `stream()` 的分支逻辑，不覆盖真实 SSE 服务器（分块传输、半行缓冲、心跳注释 `: ping` 的长连接保活）与真实网络故障（连接重置、TLS 握手失败、DNS 失败）。
- `HTTPStatusError` 在本轮被归入通用异常路（`NetworkError` + `AiStreamError`）：`stream()` 不像 `request()` 那样区分状态码，调用方 `llm_text_provider.py` 只认 `AiStreamError`；是否应映射为 `NetworkHttpStatusError` 需单独决策，不在本轮口径内。
- `stream()` 的 `data:` 前缀判定是硬编码 `"data: "`（6 字符切片）：SSE 规范允许 `data:` 后无空格（`data:xxx` 本轮按跳过锁定）；是否放宽前缀判定需单独决策，不在本轮口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：smart_router.py 20 行 + 6 未走完弧、file_segment_provider.py 18 行 + 10 未走完弧、wenlai_gateway.py 17 行、ott_client.py 10 行 + 17 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`api_client.py` 的 21 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——`HTTPStatusError` 映射与 `data:` 前缀放宽除外，已记入已知局限。
- 生成器函数的异常断言须消费驱动（E 组教训的预防）：`client.stream(...)` 只建生成器、不执行体；`pytest.raises` 必须包住 `list(...)`，否则异常永不浮现、测试空过。E5 分步 `next()` 既验已 yield 值、又验随后异常。
- `type(...) is NetworkError` 断言不可换成 `isinstance`（E4/E5/E7 教训的预防）：`NetworkTimeoutError`/`NetworkRequestError`/`NetworkDecodeError` 均继承 `NetworkError`，`isinstance` 分辨不出通用路与映射路；通用路必须断言精确类型。
- 探针锚点须带足上下文防同名误判（ADR-599 P28 教训的续集）：`self.clear_last_error()` 在 `request()` 与 `stream()` 各出现一次，P06 锚点带上一行 `yield payload`；三处 `raise AiStreamError(str(e)) from e` 各带所属分支的赋值行作锚点；两处 `except httpx.RequestError` / `except Exception` 各带后续两行作锚点。
- 索引 `--apply` 必须在全量跑之前完成（ADR-598 教训）：先写 ADR 文档、跑 `--apply`，再启全量。
