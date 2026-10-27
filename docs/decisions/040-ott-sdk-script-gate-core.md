# ADR-040: OTT SDK 抽取第十九批——ott-script 执行前 API level 门控纯核心（Phase 3b-part19）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-039 收尾时留给下一批的归属评估仍未终结（联邦装饰段与
解释器执行层残段），但复查 `ott_script_client.py` 发现一块更
小、更干净的纯判定段先行可抽：`ScriptSandbox.execute_strict`
开头的 `min_api_level` 门控——全部只读输入参数、只做一次
`int()` 转换与数值比较，不碰网络、缓存读写、子进程与凭据
注入。它与下载校验（ADR-038）、执行结果整形（ADR-039）的
性质不同：不是准入校验或结果形状，而是执行前的能力门槛
判定，理应进 ott_sdk；其对照值 `CLIENT_API_LEVEL` 本就已在
ott_sdk.rule（ADR-024），抽取不引入新的跨层依赖。

## 决策

- 新增 `ott_sdk/script_gate.py`，原样迁移以下内容（判定
  逻辑、容错口径与返回形状零改动）：
  - `classify_script_api_level(min_api_level, client_level)`：
    None → 放行（返回 None）；`int()` 高于客户端 level →
    跳过（返回 `"too_high"`）；`int()` 抛 `TypeError` /
    `ValueError` → 跳过（返回 `"invalid"`）。
- `integration/ott_script_client.py` 原门控段删除，改为薄转发：
  `execute_strict` 按纯核心返回的原因记原口径日志并跳过——
  `"too_high"` 记“脚本要求 API level N，客户端仅 M，跳过”
  文案，`"invalid"` 记“非法 min_api_level，跳过”文案，
  两种跳过均返回 `[]`，调用点零改动；`CLIENT_API_LEVEL`
  导入仍被薄转发层使用，予以保留。
- 新增测试 `tests/test_ott_sdk_script_gate.py`（5 组纯函数
  测试，不引 integration、不做网络）：无门槛放行、等于/
  低于客户端放行、高于客户端跳过（含字符串数字）、非法值
  跳过、int() 截断口径。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 门控用 `int()` 而非类型严格校验：字符串数字 `"3"` 照常
  比较，浮点数按截断比较（2.9 放行、3.9 跳过），与原实现
  一致。
- `int()` 只捕获 `TypeError` / `ValueError`：其余异常类型
  不属于原实现容错口径，不在此批扩展。
- 纯核心不写日志：两种跳过原因以返回值区分，日志仍由
  调用方按原口径记，纯核心保持无 I/O、无日志。

## 不做

- 子进程执行未动：临时脚本落盘、凭据 pipe 注入、stdout
  JSON 解析与退出码判定仍在 `ScriptSandbox`。
- 缓存与下载未动：TTL、原子写、离线回退与流式下载仍在
  `ScriptCache`。
- 联邦装饰段与解释器执行层残段的归属评估仍留给后续批次；
  本批只完成 ott-script 执行前 API level 门控纯核心的抽取。

## 验证

- ruff format 通过；新增文件 ruff check 通过，薄转发文件
  剩余 3 项均在未动区域（与 HEAD 基线同一集合：
  UP037 引用注解、SIM102 嵌套 if 两处）。
- 定向测试 5 通过（新 SDK 测试）。
- 全量测试：1423 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part18 的 1418 增加
  5 条新测试。
