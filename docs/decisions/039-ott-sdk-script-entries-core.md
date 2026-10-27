# ADR-039: OTT SDK 抽取第十八批——ott-script 执行结果整形纯核心（Phase 3b-part18）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-038 收尾时留给下一批的归属评估仍未终结（联邦装饰段与
解释器执行层残段），但复查 `ott_script_client.py` 发现一块更
小、更干净的纯计算段先行可抽：`ScriptSandbox` 把子进程
stdout JSON 整形为 entry 列表的 `_normalize_entries`——全部
只读输入参数、只做类型判定、字符串/数值处理与哈希回退，
不碰网络、缓存读写、子进程与凭据注入。它与下载校验
（ADR-038）的性质不同：不是准入校验，而是执行结果的形状
归一，理应进 ott_sdk；其最终定型复用的
`normalize_summary` 本就已在 ott_sdk.normalize（ADR-032），
抽取不引入新的跨层依赖。

## 决策

- 新增 `ott_sdk/script_entries.py`，原样迁移以下内容（判定
  逻辑、容错口径与返回形状零改动）：
  - `build_script_entry`（单条整形：字符串条目先包成
    `{"content": ...}`；非 dict、无 `content` 键的条目返回
    None；单条 `content` 按 UTF-8 字节数计超上限返回 None；
    `entry_id` 缺省回退为内容 UTF-8 sha256 前 16 位 hex；
    字段缺省值——标题 `""`、`revision_id` 缺省 `"v1"`、
    `source_key` 缺省 `"script"`、`source_label` 缺省
    `"脚本源"`、非 list 的 `tags` 归 `[]`、`content_mode`
    固定 `"inline"`、`char_count` / `charCount` 均为字符数；
    最终形状由 `normalize_summary` 定型后把 `content` 贴回，
    因 `normalize_summary` 不保留 content）；
  - `normalize_script_entries`（列表整形：按原顺序逐条
    整形，被丢弃的条目不计入条目数上限，达到
    `max_entries` 即停）。
- `integration/ott_script_client.py` 原定义删除，改为薄转发：
  `ScriptSandbox._normalize_entries` 委托给 ott_sdk 实现，
  上限常量仍由调用方传入（`MAX_ENTRIES_PER_SCRIPT` /
  `ENTRY_CONTENT_MAX_BYTES`），调用点零改动；原实现逐条
  记超限 WARNING 日志，纯核心不写日志，改为可选的
  `on_oversize` 回调，薄转发层以同一文案记日志，日志口径
  不变。
- `ott_script_client.py` 因此删去已无他用的
  `normalize_summary` 导入（定型调用随实现迁入 ott_sdk）；
  `hashlib` 仍被文件内其余位置使用，予以保留。
- 新增测试 `tests/test_ott_sdk_script_entries.py`（6 组纯函数
  测试，不引 integration、不做网络）：字符串条目包 dict 与
  entry_id 哈希回退、完整字段保留、非 dict/无 content 条目
  丢弃、空 entry_id 回退与非 list tags 归空、UTF-8 字节上限
  与回调逐条触发、条目数上限且被丢弃条目不计数。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 上限按 UTF-8 字节数计，不是字符数：多字节文本不得绕过
  上限，与原 `_download_once` 的字节口径一致。
- `entry_id` 用 `or` 回退：空字符串等 falsy 值同样回退为
  内容哈希，与原实现一致。
- `normalize_summary` 定型后 `content` 贴回：定型字典本身
  不含 content，贴回顺序保证 content 不被定型覆盖。
- 超限条目在纯核心内静默丢弃、仅经回调通知：日志仍由
  调用方写，纯核心保持无 I/O、无日志。

## 不做

- 子进程执行未动：临时脚本落盘、凭据 pipe 注入、stdout
  JSON 解析与退出码判定仍在 `ScriptSandbox`。
- 缓存与下载未动：TTL、原子写、离线回退与流式下载仍在
  `ScriptCache`。
- 联邦装饰段与解释器执行层残段的归属评估仍留给后续批次；
  本批只完成 ott-script 执行结果整形纯核心的抽取。

## 验证

- ruff format 通过；新增文件 ruff check 通过，薄转发文件
  剩余 3 项均在未动区域（与 HEAD 基线同一集合：
  UP037 引用注解、SIM102 嵌套 if 两处）。
- 定向测试 6 通过（新 SDK 测试）。
- 全量测试：1418 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part17 的 1412 增加
  6 条新测试。
