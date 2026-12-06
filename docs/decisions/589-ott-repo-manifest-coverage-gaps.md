# ADR-589: ott_repo_manifest.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`ott_repo_manifest.py` 剩余单点盲区目标测试收口（`tests/test_adr589_src_gaps.py` 新增 48 则）；生产代码零改动；QML 一字未动
> 前置：ADR-588（其“下轮候选”点名 ott_repo_manifest.py 62 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-588 轮）显示 `src/backend/integration/ott_repo_manifest.py` 81%（357 句 / 62 缺失 / 27 未走完弧），为全仓缺失最多的模块。既有测试覆盖了 manifest 校验、TOFU 信任状态机、revocations、TUF-lite（expires_at / snapshot_hash 防回滚）、D2 钉扎、镜像/jsDelivr 降级、304 条件请求等主干，但空 URL 守卫、load_local_manifest 的委托与缺失态、镜像循环的非 dict 条目、IPFS 网关三态、智能路由的镜像收集与全失败态、`_fetch_manifest` 的解析异常、本地 manifest 的异常态、后台刷新闭包与锁争用、缓存读写的磁盘兜底、快照参照的缓存回退、revocations 的非法条目过滤、clear_cache 的异常态、验签异常从未被驱动。
- 分类结论（本轮实测）：**62 句全部可测，无平台残留**。其中两处须注意：归一化层先行剔除非 dict 镜像（`validate_repo_manifest` 只保留 dict 形 mirrors），故镜像循环的非 dict `continue`（238、304）只能经 `_read_validated_cache` 接缝喂原始缓存收口；`Path.exists()` 内部同样走 `stat`，故 `_is_expired` 的 stat 失败分支（490-491）须把 `exists` 钉为 True 才能命中（见“已知局限”）。
- 本轮缺口逐项（ADR-588 轮全量报告），按函数分组：
- `get_manifest`：95（空 URL 返 None）。
- `load_local_manifest`：113（非 file:// 委托 get_manifest）、116（本地读取失败返 None）。
- `refresh_manifest`：122（空 URL 返 None）。
- `_fetch_manifest_with_mirrors`：238（镜像非 dict 条目跳过）。
- `_try_ipfs_gateways`：275（路径不可派生返空）、278（网关与订阅地址相同跳过）、280->276（网关失败继续下一网关）、281-285（网关命中返数据）、286（全部网关失败返空）。
- `_fetch_manifest_routed`：304（路由版镜像非 dict 跳过）、306->302（镜像地址非法或与订阅同地址跳过）、331（候选全部失败返空）。
- `_fetch_manifest`：346（304 且无 cache_key 返空）、352-354（响应解析异常返空）。
- `_fetch_local_manifest`：365-366（本地文件不存在返 None）、368-370（读取/解析异常返 None）、372（非 dict 内容返 None）。
- `_resolve_builtin_paths`：386（相对 base_dir 补前导斜杠）。
- `_maybe_refresh` / `refresh` 闭包：396-415（整个后台刷新函数：接受成功 / 接受被拒 / 网络失败三态 + finally 释锁）。
- `_submit_refresh`：418-420（有 executor 时提交）。
- `_acquire_refresh_lock`：425-432（建锁 / 取已有锁 / 争用返 None）。
- `_release_refresh_lock`：435-437（释锁 + 摘登记）。
- `_read_cache`：449-450（OSError / JSON 解析失败返 None）。
- `_write_cache`：472-473（落盘 OSError 吞掉）。
- `_touch_cache`：478->exit（文件不存在跳过）、481-482（utime OSError 吞掉）。
- `_is_expired`：488（缓存文件不存在视为过期）、490-491（stat OSError 视为过期）。
- `_snapshot_reference_hash`：543（无 last_snapshot_hash 时参照取自本槽缓存）。
- `_apply_revocations`：550（无 RuntimeConfig 时返空）、552->551（非 dict 条目跳过）、554->551（空 / 非字符串 content_hash 跳过）。
- `_manifest_revokes_pubkey`：565（pubkey 为空返 False）。
- `clear_cache`：581->exit（全部清除时目录不存在跳过）、590->588（指定清除时文件不存在跳过）、592-593（unlink OSError 记警告）。
- `_verify_trust`：627-628（验签抛异常记警告、判定 failed）。

## 决定

1. **新测试 `tests/test_adr589_src_gaps.py` +48 则**，分 12 组：
- A 空 URL 守卫与 load_local_manifest ×5：get_manifest / refresh_manifest 空 URL 返 None（客户端挂 RuntimeError 侧效，变异后一旦发请求即炸）；load_local_manifest 非 file:// 委托、缺失文件返 None、有效文件返回校验结果。
- B 镜像循环非 dict 条目 ×1：经 `_read_validated_cache` 接缝喂含非 dict 的 mirrors，主失败后跳过非法条目走有效镜像。
- C IPFS 网关 ×4：路径不可派生不发请求；网关与订阅同地址跳过；三网关逐个失败走完循环；首网关命中即返。
- D 智能路由 ×6：命中主地址（无后缀）/ 命中镜像（有后缀）各一，record 记成功；路由版镜像收集（三类跳过：非 dict、同订阅地址、非 http）+ CID 取自已缓存 manifest；候选全部失败记失败；无缓存时 CID 取订阅携带值；两处皆无 CID 时为 None。
- E `_fetch_manifest` 解析态 ×3：304 且无 cache_key 返空；JSON 解析抛 ValueError 返空；合法非 dict JSON 返空。
- F 本地 manifest ×6：文件不存在 / JSON 非法 / 非 dict 内容各返 None；`__BUILTIN_DIR__` 相对 base_dir 补斜杠、绝对 base_dir 不补、无占位符返回等值深拷贝。
- G 后台刷新闭包 ×6：同步 executor 下 stale 命中先服务旧缓存、刷新成功替换磁盘缓存；刷新被拒（非法 manifest）保留旧缓存；刷新网络全失败保留旧缓存；捕获式 executor 下锁争用不再重复提交、手动放行后释锁且下次 fresh 命中不再发网；无 executor 时 submit / 拿锁均为 no-op。
- H 缓存读写磁盘兜底 ×7：缓存 JSON 损坏 / 非 dict 均视为无缓存走网络；缓存目标被目录占位时落盘 OSError 被吞掉仍服务新内容；touch 不存在文件静默、utime OSError 吞掉；文件不存在视为过期、stat OSError 视为过期。
- I 快照参照取自缓存 ×1：无 last_snapshot_hash 时，防回滚参照取本槽缓存的已接受内容 hash，链不上拒绝且不推进参照。
- J revocations 应用 ×4：无 RuntimeConfig 时 no-op；非法条目（非 dict / 空 hash / 非字符串 hash）只过滤不中断；空 pubkey 不判定撤销；非 dict 条目不误判撤销。
- K clear_cache ×3：全部清除时目录不存在静默（caplog 锁定无“清除缓存失败”警告）；指定清除不存在的文件静默；unlink OSError 吞掉并记警告（caplog 正向锁定警告确能进捕获）。
- L 验签异常 ×2：验签抛 RuntimeError → 记警告、判定 failed；无 RuntimeConfig 时直接返 unverified（不验签）。
2. **测试夹具**：`_valid_manifest` / `_mock_response` / `_sign_manifest` / `_config_with_repo` 复用 test_ott_repo_manifest.py 同款 harness；`_SyncExecutor`（提交即执行）与 `_CaptureExecutor`（只记录不执行）两个 executor 替身驱动后台刷新闭包与锁争用；stale 缓存用 `_write_stale_cache`（写文件 + mtime 回拨）构造；IPFS 用真实有效 CIDv0（`QmYwAPJzv5CZsnA625s3Xf2nemtYgPpHdWEz79ojWnPbdG`）；278 弧用 monkeypatch 把模块级 `ipfs_gateway_urls` 换成含订阅地址的候选表。
3. **覆盖率**：`ott_repo_manifest.py` 81%→100%（357 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 48 passed（0.55s；首版 47 则全过后，针对性覆盖检查发现 281-285 网关命中分支仍缺失，补一则后 48 则全过且模块 100%）。
- ruff check 与 format --check 全过。
- 变异探针 `hidden_files/probe_adr589_src_gaps.py`：25 个，抓获 25，预期无操作 0，问题 0（日志 `hidden_files/probe_adr589_src_gaps.log`）。
- 全量（覆盖跑，656.55s）：10169 passed / 0 failed / 1 warning（上轮 10121，+48 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：ott_repo_manifest.py 81%→100%（357→0 缺失、27→0 未走完弧）；src/ 整体 96%（681→619 缺失、168→141 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-588 轮相同）。

## 已知局限

- 各测试只锁 `RepoManifestCache` 的分支逻辑，不覆盖真实端点 HTTP failover、真实磁盘 TTL 到期（mtime 回拨替身）、真实 IPFS 网关可达性、真实 ed25519 密钥轮换的 UI 确认流；`_verify_trust` 的 decision.changed 持久化分支由既有 TOFU 测试覆盖，本文件只补验签异常弧。
- 归一化层会先行剔除非法镜像：`validate_repo_manifest` 只保留 dict 形 mirrors，真实缓存路径到不了 238/304 的非 dict `continue`；本轮经 `_read_validated_cache` 接缝喂原始缓存触发（与 ADR-588 的 763/835/858/887 直接调用收口同款口径）。`_try_ipfs_gateways` 的 278 弧（网关候选与订阅地址相同）在真实网关表里到不了——网关 host 恒为 ipfs.io/dweb.link/cf-ipfs.com，而 effective URL 须为 GitHub/jsDelivr 形才能派生路径；本轮 monkeypatch 网关表触发，属防御性分支锁定。
- `Path.exists()` 内部走 `stat(follow_symlinks=...)`：`_is_expired` 的 stat 失败分支（490-491）若只 patch `Path.stat`，`exists()` 会先因 OSError 返回 False 而落在 488 缺失分支；本轮同时把 `Path.exists` 钉为 True 才命中目标分支。另：首版 `_boom(self)` 签名漏了 `follow_symlinks` 关键字参数，导致 pytest 在格式化失败时 INTERNALERROR；改为 `*args, **kwargs` 后解决。
- clear_cache 的静默路径（目录/文件不存在）只靠“不抛错”断言是空断言：本轮用 caplog 双向锁定——静默路径断言无“清除缓存失败”警告，unlink 失败路径正向断言警告确能进 caplog。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-588 轮：local_article_adapter.py 61、ott_script_client.py 60、hub_client.py 60）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`ott_repo_manifest.py` 的 62 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 探针 25 个全部抓获、无预期无操作：每一处变异都改变了可观测行为（是否发请求、请求的 URL 序列、缓存替换与否、锁提交次数、屏蔽清单内容、警告日志、信任判定），测试逐一锁定。
