# ADR-042: OTT SDK 抽取第二十一批——ott-script 下载流式字节累计纯核心（Phase 3b-part21）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-041 收尾时留给下一批的归属评估仍未终结（联邦装饰段与
解释器执行层残段），但复查 `ott_script_client.py` 发现一块更
小、更干净的纯字符串段先行可抽：
`ScriptCache._download_once` 的流式累计循环。它只做字符串/
字节运算——逐块按 UTF-8 编码后字节数累计、超限即拒绝整次
下载，不碰 httpx 流、缓存读写与 AST 检查；与 script_output
（ADR-041）“纯核心只算、日志与 I/O 由调用方留”的模式一致。

## 决策

- `ott_sdk/script_download.py` 新增（判定逻辑、容错口径与
  返回形状零改动）：
  - `ScriptTooLargeError(ValueError)`：原 integration 的同名
    超限异常上移，integration 改用导入别名，调用点
    `except _ScriptTooLargeError` 零改动。
  - `accumulate_script_text(chunks, max_bytes)`：逐块按 UTF-8
    编码后字节数累计（text 模式下 `len()` 是字符数，非 ASCII
    内容按字符数算会绕过上限，原实现特意按字节数算）；
    累计超过上限立即抛 `ScriptTooLargeError`（不返回已累积
    的部分块）；恰等于上限放行；空块序列返回空串。
- `integration/ott_script_client.py` 的 `_download_once` 改为
  薄转发：只保留 httpx 流式请求本身（`stream` + `raise_for_status`），
  累计循环改为调用 `accumulate_script_text(response.iter_text(), max_bytes)`。
- `tests/test_ott_sdk_script_download.py` 新增 3 组纯函数测试
  （不引 integration、不做网络）：上限内与恰等于上限放行、
  空序列与生成器输入、超限拒绝整次下载且异常为 ValueError
  子类、UTF-8 字节计数边界（“é”按 2 字节、“中”按 3 字节）。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 超限拒绝整次下载，不返回部分块：与 part14 流式响应截断
  （`accumulate_response_text`，超限截断保留）语义相反——
  脚本下载超限是拒绝执行，不是截断后执行；两处不得互相
  “统一”为同一语义。
- 字节计数只看 UTF-8 编码后长度，不看字符数；恰等于上限
  放行（`total > max_bytes` 才抛，不是 `>=`）。
- 异常消息逐字保留：`响应体超过 {max_bytes} 字节上限`。
- 纯核心不写日志、不做网络：超限日志（`[ScriptCache] 脚本
  超过 N 字节上限`）仍由调用方 `_fetch_and_cache` 按原口径记。

## 不做

- 缓存与下载未动：TTL、原子写、离线回退、智能路由选路与
  jsDelivr 降级仍在 `ScriptCache`。
- 子进程执行未动：临时脚本落盘、凭据 pipe 注入、超时与
  退出码判定仍在 `ScriptSandbox`。
- 联邦装饰段与解释器执行层残段的归属评估仍留给后续批次；
  本批只完成 ott-script 下载流式字节累计纯核心的抽取。

## 验证

- ruff format 通过；新增文件 ruff check 通过，薄转发文件
  剩余 3 项均在未动区域（与 HEAD 基线同一集合：
  UP037 引用注解、SIM102 嵌套 if 两处）。
- 定向测试 25 通过（含新 SDK 测试 3 条与 script_output /
  script_gate / script_entries 回归 22 条）。
- 全量测试：1431 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part20 的 1428 增加
  3 条新测试。
