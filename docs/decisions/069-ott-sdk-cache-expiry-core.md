# ADR-069: OTT SDK 抽取第四十八批——缓存过期判定纯核心（Phase 3b-part48）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

三处调用方各自重复同一段过期判定：`OttCachedFetcher.is_cache_expired`
（通用 OTT 缓存）、`RepoManifestCache._is_expired`（manifest 缓存）
与 `ScriptCache._is_expired`（脚本缓存），另加
`RepoManifestCache._manifest_expired`（TUF-lite manifest 自身
`expires_at` 判定）。四段都是纯比较（mtime/now/ttl、ISO8601
解析），不碰网络与缓存读写，符合 ott_sdk 收敛口径；抽成纯核心后，
“缓存何时算过期”口径由一处承载，且三处历史遗留的边界差异被
显式化而非悄悄统一。

## 决策

- `ott_sdk/cache_expiry.py` 新增纯核心：`is_cache_expired(mtime, now,
  ttl_seconds, *, inclusive=False)` 与 `manifest_expired(manifest,
  now=None)`；仅标准库（`datetime`），无 Qt、无网络。
- `is_cache_expired` 以 `inclusive` 显式区分两处历史口径，不得统一：
  默认 `>`（fetcher / repo manifest）；脚本缓存 `inclusive=True`
  保留原 `>=`（ttl=0 表示“总是刷新”，Windows 时钟粒度粗时刚写入
  文件 age 恰为 0 也算过期）。时钟回拨致 age 为负时两种口径均不过期。
- `manifest_expired` 保留原口径：缺失/空白 `expires_at` → 无过期
  （老 manifest 兼容）；ISO8601 解析失败 → 无过期（不崩溃、不硬失败）；
  无时区按 UTC 解释；恰到期（now == expires）不算过期，只有
  `now > expires` 才算。`now` 可注入仅供测试，生产调用方仍传当前时间。
- 三处调用方改为薄壳：文件不存在 / stat 失败时视为过期的磁盘兜底
  仍在调用方（属磁盘 I/O，不进纯核心）；`RepoManifestCache` 的
  `_manifest_expired` 保留静态方法名供旧调用方直引。
- `tests/test_ott_sdk_cache_expiry.py` 新增纯函数测试（不引解释器、
  不做磁盘/网络）：严格边界与含入边界对照、ttl=0 两口径对照、
  时钟回拨不过期、manifest 缺失/空白/非法/None、过去/未来/恰到期、
  无时区按 UTC 解释。
- 调用方另以目标测试验证（未入仓）：
  `test_ott_repo_manifest.py` / `test_ott_script_client.py`
  共 116 过、3 跳过，与改动前基线一致；新增纯函数测试与
  `test_ott_sdk_script_download.py` 共 15 过。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 脚本缓存 `>=` 与其余 `>` 的差异是历史行为，不是笔误：统一成
  任一口径都会改变 ttl=0 或恰到期时的刷新行为。
- manifest 解析失败视为无过期而非过期：过期即拒绝新 manifest
  并保留旧缓存，把非法日期判过期会放大投毒面（伪造 expires_at
  即可冻结更新）。
- 文件不存在 / stat 失败一律视为过期（调用方兜底），与纯函数
  的 mtime 比较无关：纯核心收不到 mtime 时不替调用方做决定。
