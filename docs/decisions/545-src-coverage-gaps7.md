# ADR-545: src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口（`tests/test_adr545_src_gaps.py` 新增 51 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-544（src/ 五处叶模块收口，其摘要点名下一处缺口即本轮五处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-544 轮，`hidden_files/coverage_adr544_src.txt`）显示 `src/` 整体 81%（19780 句、3376 缺失、5950 分支、710 未走完），其中 src/ 五处 90%+ 叶模块各剩若干行/弧缺失：
- `snapshot_catalog_service.py` 93%（207 句 / 76 分支）：`_policy_for` 的用户覆盖分支（98 行）、`_taken_down_authorities` 的无方法回空集（167 行）、`list_source_statuses` 的有存储返回（185 行）、`_purge_dropped_sources` 的删状态（267 行）、`_materialize_authority` 的非 dict 条目跳过（320 行）与无 entry_id 跳 live_ids（323->325 弧）、`_snapshot_unchanged` 整体（372-377 行）、`scheduled_tick` 的异步执行器分支（468 行）、`_relative_time` 转发（489 行）未走过——既有测试只覆盖物化/载入/刷新主路径与 taken-down 正常方法，覆盖分支、状态存储、异步调度、相对时间四类语义从未验证。
- `typing_service.py` 90%（249 句 / 38 分支）：`_penalized_speed_enabled` 的提供方抛错回 False（175-176 行）、`sync_penalized_speed` 公开同步（185 行）、成绩读属性十一处（220/224/228/232/236/240/244/258/262/266/274/278/282 行）、`typing_progress` 的零总数字段与除法（252-254 行）、`start` 的已运行不重锚（304->exit 弧）、`_count_non_punct`（423 行）、只读拒收的 debug 日志（444 行）、`flush_char_stats` 的无服务空操作（454->exit 弧）、`capture_slow_chars` 的无服务空操作（463->exit 弧）与无 fastest_getter 回退（477->479 弧）、`_compute_word_typing_rate` 的 debug 日志（539 行）未走过——既有测试只覆盖会话驱动/回放/峰值主路径，读属性、开关同步、空操作回退、日志守卫四类语义从未验证。
- `ai_text_adapter.py` 92%（102 句 / 14 分支）：`base_url`/`model`/`max_chars` 三读属性（53/57/65 行）、`_on_success` 的过期代际丢弃（106 行）、`_on_finished` 的过期代际丢弃（121 行）、`updateApiKey` 的保存抛错回 False（131-132 行）未走过——既有测试只覆盖入队/成功/失败主路径，配置读属性与过期回调丢弃语义从未验证。
- `update_adapter.py` 95%（281 句 / 80 分支）：`_resolve_app_version` 的版本模块导入抛错（67-68 行）、`_probe_progress_support` 的不可签名回 False（107-108 行）、`_on_check_finished` 的自动检查失败静默（162-163 行）、`_validate_archive_member` 的符号链接 stage 越界（369-370 行）、`_install_dir` 的 darwin 无 .app 回退（377->380 弧）、`_run_updater` 的 win32 DETACHED_PROCESS（404 行）、`_updater_script_path` 的重复根跳过（437 行）与循环回边（440->434 弧）及兜底返回（442 行）未走过——既有测试只覆盖检查/下载/解压主路径与三个版本回退中的两个，平台分支与归档越界语义从未验证。
- `text_load_coordinator.py` 96%（413 句 / 122 分支）：`current_request_source`（129 行）、`complete_request`/`fail_request` 的无活动空操作（155->exit、159->exit 弧）、`prepare_for_trainer_load` 的练单器清理（209-211 行）与本地文章加载态清理、`prepare_for_local_article_load` 的两处清理（223-225 行）、`on_standard_text_loaded` 的剪贴板不回写（244->252 弧）与空内容不回写（250->252 弧）、`on_local_article_segment_loaded` 的发文回写（362-364 行）、`load_next_slice`/`load_random_slice`/`load_prev_slice`/`handle_slice_retype` 的 ott 后端（413/456/481-482/518 行）未走过——既有测试只覆盖请求代际/清理主路径与 trainer/local_article 后端分片导航，ott 后端导航与清理缺省分支语义从未验证。
- 选取理由：五处均为 90%+ 近失叶模块，每处缺口都是钳制/回退/过滤/跳过/平台分支语义盲区——用户覆盖、状态删、非 dict 跳过、无 id 跳过、异步调度、相对时间、开关同步、读属性、零除守卫、不重锚、非标点计数、只读拒收、空操作、过期丢弃、配置读属性、版本回退、进度探测、静默失败、归档越界、平台回退、请求代际、清理缺省、剪贴板回写、ott 导航，全部可在进程内无网络收口；一次收口五处，符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr545_src_gaps.py` +51 则**，分五组：
- 快照目录服务 ×11：
- 用户覆盖 dict → 落盘快照 `refresh_policy` 为 `{"mode": "interval", "interval_seconds": 60}`（98 行）。
- 联邦替身无 `taken_down_authorities` 方法时 `list_cached` 不过滤、返回已存快照（167 行）。
- 配置状态存储时 `list_source_statuses` 返回其全部记录（185 行）。
- 掉线源清理同时删快照与删状态（267 行；种子 `gone` 快照 `_repo_url` 与 live 源同仓）。
- 物化列表含非 dict 条目时跳过、有效条目照常落盘（320 行）。
- 无 entry_id 条目不进 live_ids、刷新仍成功且无落盘（323->325 弧）。
- `_snapshot_unchanged`：无旧快照 → False、指纹与归属一致 → True、existing 直接传入跳过补读（372-377 行、372->377 弧）。
- `scheduled_tick` 配异步执行器时走 submit、不走同步刷新（468 行）。
- `_relative_time` 四档位：30→“刚刚”、90→“1 分钟前”、3600→“1 小时前”、90000→“1 天前”（489 行）。
- 打字服务 ×13：
- 罚速开关提供方抛错 → `_penalized_speed_enabled` 为 False（175-176 行）。
- `sync_penalized_speed` 把 True 开关同步进 score_data（185 行）。
- 成绩读属性十一处逐一等于对应 state 字段（220/224/228/232/236/240/244/258/262/266/274/278/282 行；另含 `char_num`/`text_title` 同款锁定）。
- `typing_progress`：总字数 0 → 0.0、有总数 → char_count/total_chars（252-254 行）。
- 计数时钟 `start()` 两次，`_run_start` 保持首锚 102.0（304->exit 弧）。
- `_count_non_punct("你好，。ab")` → 4、“，。…” → 0、"" → 0（423 行）。
- 只读态拒收：`([], False)`、`rejected_commits` 1、caplog 含 `rejected: read-only`（444 行）。
- `flush_char_stats`：无服务为空操作、有服务调 `flush_async`（454->exit 弧）。
- `capture_slow_chars`：无服务不记事件；有 fastest_getter 时慢字与最快字同记；无 fastest_getter 时只记慢字（463->exit 弧、477->479 弧）。
- `_compute_word_typing_rate` 在 debug 开启时记日志、返回 0.0（539 行）。
- AI 文本适配器 ×4：
- `base_url`/`model`/`max_chars` 透传 `runtime_config.ai`（53/57/65 行）。
- 过期代际 `_on_success(…, 999)` 不发信号、不清 loading（106 行）。
- 过期代际 `_on_finished(999)` 不清 loading（121 行）。
- `save_token` 抛错时 `updateApiKey` 返回 False、不发 `configChanged`（131-132 行）。
- 更新适配器 ×7：
- `src.backend.version` 导入抛 ImportError 且元数据亦失败 → `"0.1.0"`（67-68 行；与既有 `test_resolve_app_version_defaults_when_all_fail` 的区别：该测试只置空 `APP_VERSION`、导入本身成功，走不到 ImportError 分支）。
- `download` 不可签名（`= 42`）时 `_download_supports_progress` 为 False（107-108 行）。
- 自动检查失败静默：`checkFinished` 发 `(False, "", "")`（162-163 行）。
- stage 根含符号链接分量时 `_validate_archive_member("a.txt", link/stage)` 抛 `归档路径越界`（369-370 行）。
- darwin frozen 且可执行文件不在 `.app` 内时 `_install_dir` 回退到父目录（377->380 弧）。
- win32 `_run_updater`：`cmd.exe /d /c call …`、creationflags 为 `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`、脚本已复制（404 行）。
- frozen 根目录可执行文件致 roots 重复时跳过重复项、兜底返回首选路径（437 行、440->434 弧、442 行）。
- 载文协调器 ×16：
- `current_request_source`：无活动 → None、有活动 → 来源（129 行）。
- 无活动请求时 `complete_request`/`fail_request` 均为空操作（155->exit、159->exit 弧）。
- `prepare_for_trainer_load` 清练单器与加载态本地文章、无练单器时跳过其清理（209-211 行、209->211 弧）。
- `prepare_for_local_article_load` 清本地文章与练单器、无本地文章时跳过其清理（223-225 行、223->225 弧）。
- `on_standard_text_loaded`：剪贴板来源不回写、空内容不回写、非剪贴板正常回写（244->252 弧、250->252 弧）。
- `on_local_article_segment_loaded`：有内容回写发文格式、空内容不回写（362-364 行、362->364 弧）。
- ott 后端分片导航四处：下一段、随机段、上一段、重打当前段均调 `bridge.loadOttCurrentSessionSegment`（413/456/481-482/518 行）。
2. **生产代码一字不动**：五处钳制/回退/过滤/跳过/平台分支语义均未改；只加测试锁定。ARCHITECTURE.md 未动——五模块的事实（快照策略与调度口径、打字服务成绩口径、AI 适配器口径、更新适配器口径、载文协调器口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 545 行）。

## 验证

- 目标测试：`tests/test_adr545_src_gaps.py` **51 passed**（首轮 45 passed / 1 failed——`capture_slow_chars` 无服务测试的断言 bug：`set_plain_doc` 本身记一个事件，改断言为事件集不变后复核 51 passed；定向覆盖后补 5 则假分支弧，复核 51 passed）。
- 覆盖率：定向覆盖跑（312 则：新测试 51 则 + 五模块既有测试文件 261 则）后五模块的目标行/弧全部命中——定向缺失清单里不再出现本轮目标行/弧（`ai_text_adapter.py` 100%、`update_adapter.py` 100%；`snapshot_catalog_service.py` 余 101/452 行、`typing_service.py` 余他处行、`text_load_coordinator.py` 余 152 行，均属他处口径、由全量其他测试文件覆盖）；全量 `coverage --branch`（`hidden_files/coverage_adr545_full_run.log`，8300 passed / 0 failed）后五模块四处 100%、一处 99%：snapshot_catalog_service.py 207 句 / 76 分支、typing_service.py 249 句 / 38 分支、ai_text_adapter.py 102 句 / 14 分支、update_adapter.py 281 句 / 80 分支全部 100%，text_load_coordinator.py 413 句 / 122 分支 99%（仅余 436 行，见“已知局限”）；`src/` 整体 81%（19780 句、3318 缺失、5950 分支、677 未走完，见 `hidden_files/coverage_adr545_src.txt`）。与 ADR-544 轮相比行缺失 −58（3376→3318）、未走完弧 −33（710→677）；本轮缺口清单的目标行/弧除 436 行外已全部消除。
- 变异探针（`hidden_files/probe_adr545_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr545_src_gaps.log`）：
- 变异 M1：`_policy_for` 覆盖判改 `if False`→1 则失败。
- 变异 M2：`_taken_down_authorities` 无方法回空集改回 `{"auth"}`→1 则失败。
- 变异 M3：`list_source_statuses` 有存储返回改回 `{}`→1 则失败。
- 变异 M4：`_purge_dropped_sources` 删状态守卫改 `if False`→1 则失败。
- 变异 M5：`_materialize_authority` 非 dict 跳过改 `if False`→1 则失败（AttributeError）。
- 变异 M6：`_materialize_authority` 无 entry_id 跳 live_ids 改 `if True`→**预期无操作**（51 全过）：`""` 进 live_ids 不影响 prune（见“已知局限”）。
- 变异 M7：`_snapshot_unchanged` 返回改恒 True→1 则失败。
- 变异 M8：`scheduled_tick` 异步分支改 `if False`→1 则失败。
- 变异 M9：`_relative_time` 转发改回 `"probe"`→1 则失败。
- 变异 M10：`_penalized_speed_enabled` 抛错回 False 改重抛→1 则失败。
- 变异 M11：`sync_penalized_speed` 同步改取反→2 则失败（开关 True 测试与抛错测试同走该同步点）。
- 变异 M12：`type_speed` 读属性改回 0.0→1 则失败。
- 变异 M13：`typing_progress` 零总守卫改 `if False`→1 则失败（ZeroDivisionError）。
- 变异 M14：`start` 不重锚改恒重锚→1 则失败。
- 变异 M15：`_count_non_punct` 标点排除改 `if True`→1 则失败。
- 变异 M16：`handle_committed_text` 只读拒收改 `if False`→1 则失败。
- 变异 M17：`flush_char_stats` 有服务分支改 `if False`→1 则失败。
- 变异 M18：`capture_slow_chars` fastest 记录改 `if False`→1 则失败。
- 变异 M19：`max_chars` 读属性改回 0→1 则失败。
- 变异 M20：`_on_success` 过期丢弃改 `if False`→1 则失败。
- 变异 M21：`updateApiKey` 保存抛错回 False 改重抛→1 则失败。
- 变异 M22：`_probe_progress_support` 不可签名回 False 改回 True→1 则失败。
- 变异 M23：`_on_check_finished` 自动失败静默改 `if False`→1 则失败。
- 变异 M24：`_validate_archive_member` 越界重抛改 pass→1 则失败。
- 变异 M25：`_install_dir` darwin 回退改回固定路径→1 则失败。
- 变异 M26：`_run_updater` win32 creationflags 改 0→1 则失败。
- 变异 M27：`_updater_script_path` 兜底返回改固定路径→1 则失败。
- 变异 M28：`current_request_source` 改恒 None→1 则失败。
- 变异 M29：`complete_request` 有活动判改 `if True`→1 则失败。
- 变异 M30：`prepare_for_trainer_load` 练单器清理改 `if False`→1 则失败。
- 变异 M31：`on_standard_text_loaded` 剪贴板不回写改 `if True`→1 则失败。
- 变异 M32：`on_standard_text_loaded` 空内容不回写改 `if True`→1 则失败。
- 变异 M33：`on_local_article_segment_loaded` 发文回写改 pass→1 则失败。
- 变异 M34：`load_next_slice` ott 调用改 pass→1 则失败。
- 变异 M35：`load_prev_slice` ott 调用改 pass→1 则失败。
- 变异 M36：`handle_slice_retype` ott 调用改 pass→1 则失败。
- 变异 M37：`load_random_slice` 二次空集返回改抛错→**预期无操作**（51 全过）：该返回不可达（见“已知局限”）。
- 变异 M38：`_updater_script_path` 重复根跳过改 `if False`→**预期无操作**（51 全过）：去重只是省重复活，结果不变。
- 38 变异 35 抓获、3 预期无操作（M6/M37/M38）；恢复后 51 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（545 行）；编号 001–545 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr545.txt`）：**8300 passed / 0 failed**（上轮 8249/0，+51 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8300 passed，1 warning）与无覆盖跑（8300 passed，1 warning）结果一致，唯一 warning 为既有 tarfile DeprecationWarning，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `_materialize_authority` 的无 entry_id 跳 live_ids 守卫（323-325 弧）不可达（可观测意义上）：`""` 进 live_ids 后，`prune_stale` 只拿它与真实 entry_id 比对、永不命中，掏空守卫后行为不变；变异探针 M6 已证实。守卫是纵深防御（防后人把 live_ids 用于别的比对），本轮不删该守卫、不改生产代码。
- `load_random_slice` 的二次空集返回（436 行）不可达：第一次空集重置后 `unvisited` 为除 current 外的全部段号，`total >= 2` 时恒非空；`total <= 1` 又在函数入口提前返回。变异探针 M37（把该返回改抛错）51 全过，已证实在测试套件里从未执行。本轮不删该返回、不改生产代码。
- `_updater_script_path` 的重复根跳过（437 行）是纯去重优化：掏空后同一根被多算一次、结果不变；变异探针 M38 已证实。`roots` 含重复项只在可执行文件位于文件系统根目录时出现（frozen + `/typetype`），属边界构造。
- `src/` 整体仍约 81%（缺失与未走完数见 `hidden_files/coverage_adr545_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区：`typing_history_gateway.py` 98% 13 行 / 9 弧、`ott_sdk/pinning.py` 98% 2 行、`char_stats_adapter.py` 90% 65 行；或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
- M11 一变抓 2 则：同一同步点被开关 True 测试与抛错测试共享，属同一语义点的多重锁定，不是误报。
