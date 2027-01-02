# ADR-041: OTT SDK 抽取第二十批——ott-script 子进程输出整形纯核心（Phase 3b-part20）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-040 收尾时留给下一批的归属评估仍未终结（联邦装饰段与
解释器执行层残段），但复查 `ott_script_client.py` 发现一块更
小、更干净的纯字符串段先行可抽：
`ScriptSandbox._execute_in_subprocess` 的输出处理三段——stderr
摘要、stdout 字节上限、stdout JSON 解析。它们只做字符串/字节
运算与一次 `json.loads`，不碰子进程、文件与日志；日志口径
（哪种情况记哪条日志）仍由调用方保留，与 script_gate（ADR-040）
“纯核心返回原因、日志由调用方记”的模式一致。

## 决策

- 新增 `ott_sdk/script_output.py`，原样迁移以下内容（判定
  逻辑、容错口径与返回形状零改动）：
  - `summarize_script_stderr(stderr)`：取最后一行非空行（strip
    后）作异常摘要；空/全空白 → `stderr 空（N 字节）`（N 为原串
    字符数）；超 400 字符截断并补 `…`。
  - `stdout_within_limit(stdout, max_bytes)`：按 UTF-8 编码后
    字节数对比上限（text 模式下 `len()` 是字符数，多字节文本
    会绕过上限，原实现特意按字节数算）。
  - `parse_script_stdout(stdout)`：返回 `(状态, 列表)` 三态——
    `ok`（合法 JSON 且为列表）、`bad_json`（解析失败）、
    `not_list`（合法 JSON 但不是列表）。三态而非简单的
    `list | None`，是为了让调用方保留原日志口径：原实现仅
    `bad_json` 记“脚本 stdout 不是合法 JSON”，`not_list` 静默
    返回 None；若折叠为一值，两路日志口径将无法区分。
- `integration/ott_script_client.py` 的 `_execute_in_subprocess`
  输出处理段改为薄转发：非零退出时摘要来自纯核心并按原口径
  记“脚本退出码 N: 摘要”；stdout 超限记原口径日志；`bad_json`
  记原口径日志，`not_list` 静默返回 None。调用点零改动。
- 新增测试 `tests/test_ott_sdk_script_output.py`（5 组纯函数
  测试，不引 integration、不做网络）：stderr 末行选取与
  strip、全空白/空串的 `stderr 空（N 字节）`、400 字符截断
  边界、UTF-8 字节计数边界（“中”按 3 字节）、JSON 解析三态。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 空 stderr 的 `N 字节` 按原串字符数算：全空白 stderr（如
  `"  \n\t\n"`）报 5 字节而非 0——原实现用 `len(stderr)`，不是
  strip 后长度。
- 摘要截断只看字符数（`len(summary) > 400`），不按字节数；
  截断后补 `…`，总长 401 字符，与原实现一致。
- stdout 上限按 UTF-8 字节数，不按字符数；`parse` 捕获
  `(JSONDecodeError, ValueError)`，与原实现一致（前者本就是
  后者的子类，保留双项只为与原文逐字对应）。
- 纯核心不写日志：`bad_json` 与 `not_list` 的日志差异由
  调用方按原口径处理，纯核心只返回状态。

## 不做

- 子进程执行未动：临时脚本落盘、凭据 pipe 注入、超时与退出
  码判定仍在 `ScriptSandbox`。
- 缓存与下载未动：TTL、原子写、离线回退与流式下载仍在
  `ScriptCache`。
- 联邦装饰段与解释器执行层残段的归属评估仍留给后续批次；
  本批只完成 ott-script 子进程输出整形纯核心的抽取。

## 验证

- ruff format 通过；新增文件 ruff check 通过，薄转发文件
  剩余 3 项均在未动区域（与 HEAD 基线同一集合：
  UP037 引用注解、SIM102 嵌套 if 两处）。
- 定向测试 22 通过（含新 SDK 测试 5 条与 script_gate /
  script_entries / script_download 回归 17 条）。
- 全量测试：1428 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part19 的 1423 增加
  5 条新测试。
