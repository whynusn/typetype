# ADR-664: 本地文件有界读取收口——file:// 不再是无上限后门

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：新建
> `utils/file_read.py`、JSON 解析单点体量上限（`safe_json` +
> `ott_sdk.json_guard` 同口径）、配置 / 历史 / 状态 / 快照 /
> 缓存 JSON store、字统计导入、练单器 / 字提示、本地长文
> 全文与分段阈值、本地文本来源、脚本缓存、file:// 订阅
> （缓存抓取 + manifest + hub 客户端）、正则 / 脚本 worker
> stdin 载荷
> 前置：ADR-663 已知局限（本地文件面仍全量读）；开轮查 CI：
> typetype PR #55 远端仍 75e2d28，Linux/macOS/Windows 红为
> 已知（ADR-648 已修、ADR-640–663 未推）；voyager SSH
> Connection closed，待推积压不变（typetype
> 75e2d28..7d5f14f + 本轮、hub c525c27..f2fb7b6）。
> texts/hub PR 未查（PAT 无权限，如实记录）。

## 背景

ADR-663 收了远程响应体的体量，但本地文件面仍全量读，且
本地文件并不全是可信自有文件：导入文件可来自他人分享、
缓存文件源于远程内容、订阅可指向任意 `file://` 路径、
目录里混入一个大文件即可拖死列表页。探针实证：

1. **目录列表放大**：40 MiB 练单器文件仅做 `list_trainers`
   数条目，峰值内存 574 MiB（`read_bytes` + decode +
   `splitlines` + 分组物化逐级放大）。字提示列表同形态，
   且无异常吸收——单个不可读 / 超限方案拖死整表（练单器
   列表早已跳过坏文件，字提示没有）。
2. **file:// 是无上限后门**：缓存抓取 `_read_local_json`
   在调用方未给上限（`max_bytes=0`）时无上限全量读，32 MiB
   合法 JSON 全进内存；远程同口径有 16 MiB 兜底。
   `_read_local_text` 先全量读再按字符截断，截断只省下游。
   hub 客户端 `file://` manifest 同样无上限（集成层
   manifest 本地路径 ADR-663 已 stat 拦截，SDK 层没有）。
3. **缓存与下载口径分裂**：脚本缓存 `_read_cache` 无上限，
   超过下载上限 256 KB 的缓存源仍返回，runner 再按
   256 KB 截断执行——执行的不是校验过的那份。
4. **配置可把分段读打回全量读**：`small_file_threshold`
   来自配置且无上界钳制，写成天文数字时任意大文件都走
   `_read_all` 全量物化，稀疏索引分段形同虚设。本地长文
   预览同理：全文进预览缓存（最多 50 份），无上限。
5. **JSON store 全量读**：配置 / 历史 / 状态 / 快照 / 缓存
   经 `bounded_json_load(fp)` 时 `fp.read()` 无参全量；
   字统计导入 7 处 `read_text` 全量后再解析，条目上限
   （10 万）是解析后的事后检查。worker stdin 载荷
   （正则 / 脚本配置）同样无参全量，正则 `repl` 还不在
   输入上限口径内。

## 决定

1. **单点**（`utils/file_read.py`，`ott_sdk` 零依赖内联
   同口径）：
   - `read_bytes_limited` / `read_text_limited`：普通文件
     先 fstat 快速拒绝，仍边读边累计（读期间变大、特殊
     文件 stat 尺寸为 0 都兜得住），超限抛
     `FileTooLargeError`，内存上限 ≈ 上限 + 一个 chunk。
   - `FileTooLargeError` 双继承 `OSError` 与 `ValueError`：
     各调用方既有的损坏文件处理（`except (OSError,
     JSONDecodeError)` / `except ValueError`）原样吸收，
     不新增失败形态。`max_bytes <= 0` 回落默认上限。
   - `read_text_prefix`：截断语义面增量解码读够即停，
     截断点不产半个字符，非法编码仍抛错。
   - `read_stream_limited`：已打开流有界读，供 JSON 单点。
2. **上限口径**：JSON 面 64 MiB（历史 2000 条、快照条目
   内容上限 10 MiB、字统计导入条目上限 10 万，正常体量
   数 MiB 量级）；纯文本物化面 32 MiB（练单器 / 字提示 /
   本地长文全文 / 本地文本来源，物化后还要分组 / 进预览
   缓存，放大倍数更高；超限长文仍可分段读）；file:// 与
   远程同口径（JSON 未给上限回落 16 MiB、manifest 8 MiB、
   脚本缓存与下载同为 256 KB）；分段全量物化封顶 800 万
   字符，以上一律走稀疏索引（功能不变）；worker stdin
   载荷封顶 1 MiB（脚本配置截断走空 secrets/allowlist，
   deny-by-default 不放行）。
3. **JSON 单点加体量上限**：`bounded_json_loads` 输入超
   64 MiB 抛 `JSONDecodeError`（`ott_sdk.json_guard` 同
   值内联），`bounded_json_load` 改有界读——全部 JSON
   store 与 `scripts/char_stats_sync.py` 自动收口，不逐个
   改调用方。
4. **列表面跳过坏文件**：字提示 `list_schemes` 与练单器
   同口径，单个超限 / 不可读方案跳过；导入超限仍明确
   报错（`ValueError`，用户可见「文件过大」）。
5. **盘点锁死**：AST 测试断言 `src/backend` 内不再出现
   `read_text` / `read_bytes` / `readAll` 全量读，worker
   stdin 不再无参 `read()`。

## 已知局限

- 本地长文 / 文件分段的**分段读**本身不设总量上限：那是
  大文件的正确形态（按需窗口），计数扫描是流式的。
  全文物化面已封顶，超限走分段或明确失败。
- 上限均为内存保护口径，不做内容合法性判定；超限一律
  按既有失败路径吸收（跳过 / 返回 None / 损坏文件降级 /
  导入报错），不新增用户可见错误形态，无界面变化。
- `scripts/` 下读仓库自身文件的工具（分层检查、ADR 索引）
  不在口径内：输入是本仓源码，非外部文件。
