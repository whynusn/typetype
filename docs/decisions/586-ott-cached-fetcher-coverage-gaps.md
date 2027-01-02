# ADR-586: ott_cached_fetcher.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`ott_cached_fetcher.py` 剩余单点盲区目标测试收口（`tests/test_adr586_src_gaps.py` 新增 52 则）；生产代码零改动；QML 一字未动
> 前置：ADR-585（其“下轮候选”点名按全量覆盖报告另行点名缺失最多的模块）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-585 轮）显示 `src/backend/integration/ott_cached_fetcher.py` 67%（272 句 / 82 缺失 / 20 未走完弧），为 bridge.py 100% 之后全仓缺失最多的可测模块（global_key_listener.py 151 行多为平台相关，需先区分可测与平台残留，故本轮先收本模块）。
- 既有 `tests/test_ott_text_provider_cache.py` 只覆盖基础缓存决策树（命中 / 过期同步刷新 / 镜像 failover / force 成功 / 声明超限 JSON 面）；`tests/test_ott_ipfs_mirror.py` 覆盖 JSON 面 IPFS 降级与选路派生；其余分支均无直接驱动。
- 本轮缺口逐项（ADR-585 轮全量报告），按函数分组：
- `fetch_json_with_cache`：63->65（force 拉取失败一路：不写缓存、返回 None）。
- `fetch_text_with_cache`：94–99（整个 force 分支）、102–105（缓存命中新鲜返回 / 过期后台刷新后返旧文）、113（miss 且拉取失败返回 None）；101 行的 `isinstance(content, str)` 假分支（缓存 content 非 str 时跌落到网络拉取）。
- `_maybe_refresh_json`：125（执行器为空拿不到锁直接返回）；`_maybe_refresh_text`：150–167（整个函数：拿不到锁返回、刷新成功写回 + 成功日志、刷新失败日志、finally 释放锁）。
- `_submit_refresh`：171（执行器为空直接返回）。
- `_acquire_refresh_lock`：176（执行器为空返回 None）、179->182（字典里已有锁时复用）、183（锁被持有时拿不到返回 None）。
- `_fetch_json` 智能选路：253（候选全部失败返回 None）；242–252 的成功一路已有覆盖。
- `_fetch_json_once`：263–264（content-length 声明非法时 declared=-1 继续解析）、271–274（响应体超限返回 None）、279–281（`response.json()` 抛 ValueError/TypeError/OSError 返回 None）、282 假分支（非 dict JSON 返回 None）。
- `_fetch_text`：294（file:// 走本地文本读取）、304->299（候选无 jsDelivr 派生时直接下一候选）、310->299（jsDelivr 降级也失败时下一候选）、312–332（IPFS 网关循环 + 智能选路成功 / 全失败）。
- `_fetch_text_once`：340–348（声明超限）、350–353（响应体超限）；354–356 HTTPError 一路已有覆盖。
- `_read_local_json`：364（文件不存在）、369–370（解析失败兜底）；`_read_local_text`：375–384（整个函数：读取 / 超限截断 / OSError 或 ValueError 兜底）。
- `clear_cache`：390–397（整个函数：删目录重建 / 目录不存在静默 / rmtree 失败警告）。
- `write_cache`：418–419（落盘 OSError 静默吞掉）。
- `is_cache_expired`：425（缓存文件不存在视为过期）、427–428（stat 失败视为过期）。

## 决定

1. **新测试 `tests/test_adr586_src_gaps.py` +52 则**，分 23 组：
- A `fetch_json_with_cache` force 失败 ×2：无缓存时返回 None 且不建缓存文件、有新鲜缓存时仍返回 None 且磁盘旧缓存原样保留（失败不读旧缓存）。
- B `fetch_text_with_cache` force ×3：成功时写回 `{"content": ...}`、失败时返回 None 且不建缓存、有新鲜缓存时失败仍返回 None 且旧缓存保留。
- C 文本新鲜命中 ×1：第二次读取不碰网络（`client.get` 未被调用）。
- D 文本过期刷新 ×2：同步执行器下成功时返旧文且缓存写回新文、失败时返旧文且缓存保持旧文。
- E 缓存 content 非 str ×4（parametrize：123 / None / 列表 / dict）：跌落网络拉取并写回。
- F 文本 miss 且网络失败 ×1：返回 None。
- G/H 过期 + 无执行器 ×2（JSON / 文本）：返旧值、不刷新、不多一次网络请求（`client.get` 调用次数不变）。
- I `_submit_refresh` ×2：执行器为空时回调不执行、在时同步执行。
- J 刷新锁 ×3：同 key 第二把拿不到、不同 key 不受影响、释放后可再拿；执行器为空时 `_acquire_refresh_lock` 返回 None。
- K `_fetch_json` 智能选路 ×2：第二候选成功（`record` 先 False 后 True）、全部失败返回 None（`record` 两次 False）。
- L `_fetch_json_once` ×4：content-length 非数字时仍解析、响应体超限返回 None 且 `json()` 未被调用、解析抛 ValueError 返回 None、非 dict JSON 返回 None。
- M 文本 file:// ×5：本地文件读取并写缓存、超限截断、缺失文件返回 None；JSON file:// ×2：本地 JSON 读取并写缓存、缺失返回 None（215 行即 JSON file:// 分支）。
- N 文本固定 failover ×2：普通 URL 无 jsDelivr 候选时直接下一候选、raw 失败 → jsDelivr 失败 → 显式镜像成功（请求顺序断言）。
- O 文本 IPFS ×2：网关首候选成功（请求顺序断言）、全部候选失败返回 None（三个网关均被尝试）。
- P `_fetch_text` 智能选路 ×2：第二候选成功（`record` 先 False 后 True）、全部失败返回 None。
- Q `_fetch_text_once` ×3：声明超限返回 None、响应体超限返回 None、声明非数字时仍读取。
- R `_read_local_json` ×4：缺失 / 无效 JSON / 非 dict 返回 None、合法 dict 返回。
- S `_read_local_text` ×2：读取与截断、非 UTF-8 返回 None。
- T `clear_cache` ×3：清文件但保留目录、目录缺失不报错、rmtree 抛 OSError 不报错且文件保留（monkeypatch `shutil.rmtree`）。
- U `write_cache` ×1：缓存目录被文件占位时静默不报错。
- V `is_cache_expired` ×2：缺失返回 True、stat 抛 OSError 返回 True（monkeypatch `Path.exists` / `Path.stat`）。
- W 文本后台刷新失败后锁释放 ×1：第一次刷新失败返旧文且缓存不变、第二次过期读取再次刷新成功并写回（证明 `finally` 释放了锁）。
2. **测试夹具**：沿用 `test_ott_text_provider_cache.py` 的 `OttConfig(cache_ttl_seconds=…)` + `MagicMock(spec=httpx.Client)` 构造；新增 `_FakeHttp` 按 URL 分发表（值 None = 该地址 ConnectError，dict = JSON 响应，str = 文本响应）与 `_FakeResponse`（`headers` / `content` / `text` / `json()` 可控），用于 failover / IPFS / 选路的请求顺序断言；`_SyncExecutor` 同既有文件；过期用 `os.utime` 回拨缓存文件 mtime；IPFS 用 `ott_sdk.normalize.ipfs_gateway_urls` 与既有测试同款 CIDv1。
3. **覆盖率**：`ott_cached_fetcher.py` 67%→100%（272 句 / 0 缺失 / 0 未走完弧），其中 215 行（JSON file:// 分支）由首轮覆盖后补的两则 JSON 本地文件测试收口。

## 验证

- 目标测试 52 passed（0.56s；首版 50 则一次全过，补 215 行两则后 52 则全过）；ruff check 与 format --check 全过。
- 变异探针 `hidden_files/probe_adr586_src_gaps.py`：21 个，抓获 20，预期无操作 1，问题 0（日志 `hidden_files/probe_adr586_src_gaps.log`）。
- 全量（覆盖跑，641.62s）：10014 passed / 0 failed / 1 warning（上轮 9962，+52 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：ott_cached_fetcher.py 67%→100%（82→0 缺失、20→0 未走完弧）；src/ 整体 94%→95%（998→916 缺失、220→200 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-585 轮相同）。

## 已知局限

- 各测试只锁 `OttCachedFetcher` 本身的缓存决策、failover 顺序、选路记账与磁盘兜底，不覆盖真实网络、`SmartRouteSelector` 的探测排序（见 `test_smart_router.py`）、`ipfs_gateway_urls` 的 CID 校验（见 `test_ott_ipfs_mirror.py`）；`_maybe_refresh_json` 的后台刷新成功 / 失败分支由既有 `test_ott_text_provider_cache.py`（同步执行器过期重取）覆盖，本文件只补其拿不到锁的早退一路。
- P12 变异（`_read_local_json` 缺失文件守卫丢掉）为预期无操作：缺失文件在 `read_text` 处报 `FileNotFoundError`，仍由 `except (OSError, ValueError, TypeError)` 兜底返回 None；该守卫只是快路径，不改变可观测行为。`_acquire_refresh_lock` 在执行器为空时返回 None 的早退，与 `_submit_refresh` 的空执行器守卫在可观测行为上重叠（两者任一存在都保证无执行器时不刷新），探针未对前者单独设变异。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（本轮：global_key_listener.py 151 平台相关、ott_federation_provider.py 84、ott_repo_manifest.py 62——global_key_listener 的 151 行多为平台相关，需先区分可测与平台残留再定段）；或 _color_text 注释修正与 _evaluate 遗留包装删除（另立清理 ADR，ADR-558 已提）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`ott_cached_fetcher.py` 的 82 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 探针 P12 的“预期无操作”不是测试漏网：变异前后可观测行为一致（同一兜底返回 None），删除该守卫不会改变任何调用方的行为，故记为预期无操作而非缺口。
