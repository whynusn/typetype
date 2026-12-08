# ADR-574: bridge.py 分段二目标测试收口（信号连接段与各 _on_* 回调）

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段二（行 508–1024：上传/AI/字体/练单器/本地长文/晴发文/更新信号连接段与各 `_on_*` 回调、更新属性代理、`on_key_received` 导航键分支）剩余单点盲区目标测试收口（`tests/test_adr574_src_gaps.py` 新增 45 则）；生产代码零改动；QML 一字未动
> 前置：ADR-573（其“下轮候选”点名分段二）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-573 轮）显示 `src/backend/presentation/bridge.py` 56%（2423 句 / 933 缺失 / 75 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段二（行 508–1024），即信号连接段与各 `_on_*` 回调、更新属性代理、`on_key_received` 导航键分支；其余段（行 1025 起：属性代理段、Slot 段、载文协调段）留待后续分段。
- 本轮缺口逐项（ADR-573 轮全量报告），按方法分组：
- `_connect_upload_signals`：适配器在位分支（712-713）从未走过。
- `_on_config_updated`：整段本体（716-718）从未直接驱动。
- `_connect_ai_text_signals`：适配器在位分支（790-794）从未走过。
- `_on_ai_text_chunk` / `_on_ai_text_generated` / `_on_ai_text_failed`：整段本体（798-799、803-804、807-808）从未直接驱动。
- `_connect_font_signals`：适配器在位分支（870-873）从未走过。
- `_on_trainer_segment_loaded`：过期请求守卫的 return（882）从未走过。
- `_on_trainer_segment_load_failed`：整段本体（889-896）从未直接驱动。
- `_on_local_article_segment_loaded`：过期请求守卫的 return（905）从未走过。
- `_on_local_article_segment_load_failed`：整段本体（912-919）从未直接驱动。
- `_on_wenlai_config_changed` / `_on_wenlai_load_failed`：整段本体（937-939、942-943）从未直接驱动。
- `_connect_update_signals`：适配器在位分支（956-958）从未走过。
- `_on_update_check_finished`：整段本体（963-965）从未直接驱动。
- `checkForUpdate` / `downloadAndInstallUpdate`：适配器在位分支（970-971、976-977）从未走过。
- `dismissUpdate`：整段本体（982-986）从未直接驱动。
- `openLibraryModel`：return（991）从未直接驱动。
- `currentVersion`：整段本体（995-1002）从未直接驱动——含适配器在位、回退 `APP_VERSION`、ImportError 兜底三条分支。
- `updateAvailable` / `updateVersion`：return（1006、1010）从未直接驱动。
- `trigger_auto_update_check`：适配器在位分支（1014-1015）从未走过。
- `on_key_received`：导航键守卫的 return（1024）从未走过。

## 决定

1. **新测试 `tests/test_adr574_src_gaps.py` +45 则**，分 23 组：
- A `_connect_upload_signals` ×2：适配器在位连 `uploadFinished`→`uploadResult.emit` 与 `configUpdated`→`_on_config_updated`（A1）、适配器为 None 静默（A2）。
- B `_on_config_updated` ×1：调 `refresh_runtime_config` 并连发 `textSourceOptionsChanged` 与 `defaultTextSourceKeyChanged`（B1）。
- C `_connect_ai_text_signals` ×2：适配器在位连 5 路（`textChunk`/`textGenerated`/`generationFailed`/`loadingChanged`/`configChanged`）（C1）、为 None 静默（C2）。
- D `_on_ai_text_chunk` ×2：首块即发（D1）、多块累积后发全文（D2）。
- E `_on_ai_text_generated` ×2：清流式缓冲并以 `"ai_recommend"` 调 `loadFullText`（E1，`loadFullText` 实例级 monkeypatch 只断言委托）；生成后下一块从头累积（E2）。
- F `_on_ai_text_failed` ×1：清流式缓冲并发失败消息（F1）。
- G `_connect_font_signals` ×2：适配器在位连 4 路（G1）、为 None 静默（G2）。
- H `_on_trainer_segment_loaded` ×3：过期请求直接 return 且不 complete（H1）、当前请求 complete 并委托 coordinator 且恢复待填进度（H2，`restore_slice_progress` 可观测）、缺 index 时传 None（H3）。
- I `_on_trainer_segment_load_failed` ×3：idle 守卫 return（I1）、active 但来源非 trainer 守卫 return（I2）、active trainer 请求 fail_request + 清待恢复进度 + 发信号（I3）。
- J `_on_local_article_segment_loaded` ×2：过期 return（J1）、当前请求 complete + 委托 + 恢复进度（J2）。
- K `_on_local_article_segment_load_failed` ×3：与 I 组镜像（K1/K2/K3）。
- L `_on_wenlai_config_changed` ×1：连发三个信号（L1）。
- M `_on_wenlai_load_failed` ×1：清 coordinator 待填成绩文本并发信号（M1）。
- N `_connect_update_signals` ×2：适配器在位连 3 路（N1）、为 None 静默（N2）。
- O `_on_update_check_finished` ×2：可用时保留版本号并发原参数（O1）、不可用时版本号清 "" 但发射参数原样（O2）。
- P `checkForUpdate` ×2：适配器在位调 `check_now`（P1）、为 None 静默（P2）。
- Q `downloadAndInstallUpdate` ×2：适配器在位调 `download_and_install(version)`（Q1）、为 None 静默（Q2）。
- R `dismissUpdate` ×2：适配器在位清标志 + 调 `dismiss` + 发 `updateStatusChanged("")`（R1）、适配器为 None 仍清标志并发信号（R2）。
- S `openLibraryModel` ×1：返回注入的模型本体（S1）。
- T `currentVersion` ×3：适配器在位返回适配器版本（T1）、无适配器返回 `APP_VERSION`（T2）、无适配器且导入失败返回 `"0.1.0"`（T3，以 `sys.modules["src.backend.version"] = None` 触发 ImportError）。
- U 更新属性 ×2：`updateAvailable` / `updateVersion` 反映标志（U1/U2）。
- V `trigger_auto_update_check` ×2：适配器在位调 `start_auto_check`（V1）、为 None 静默（V2）。
- W `on_key_received` 导航键 ×2：evdev 方向键忽略（W1）、macOS 方向键忽略（W2），均不启动会话、不计击键。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573；只 `__new__` 不初始化时信号连接报 "Signal source has been deleted"）；adapters 一律 `MagicMock`，`is_started` / `text_read_only` / `request_state` / `current_request_source` / `_update_available` / `_update_version` / `_lower_pane_focused` / `_pending_restored_progress` / `_slice_progress_usecase` 逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；字面值断言纪律（ADR-567 B5 教训）——期望值一律用字面值。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。`_on_ai_text_generated` 的 `loadFullText` 真实路径不在本轮断言内（实例级 monkeypatch 只锁委托契约 `("ai_recommend", title)`；`loadFullText` 本体由其自身测试覆盖）。`currentVersion` 的 ImportError 兜底以 `sys.modules` 注入 None 触发，monkeypatch  fixture 自动恢复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr574_src_gaps.py` **45 passed**（首轮 40 通过；5 处失败均为 Qt `@Property`（`currentVersion` / `updateAvailable` / `updateVersion`）不可调用——实例属性直接返回值，修正为属性访问后 45 全过；ruff check 全过，ruff format 后复跑仍 45 全过）。
- 变异探针（`hidden_files/probe_adr574_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr574_src_gaps.log`）：
- 变异 **49 个：抓获 49，预期无操作 0，问题 0**。首轮 49 个抓获 46：K2/K3/K4 锚点出现 2 次（`_on_local_file_session_failed` 2851-2853 行有同款三行尾）被跳过；已修复：K2/K3/K4 锚点扩展到含 `"local"` 守卫行去重，复跑 49/49 全抓获。
- 全量：覆盖跑 **9338 passed / 0 failed**（上轮 9291 passed / 2 failed；总数 9338 = 9293 + 45 新增；2 则索引失败已随 ADR 索引重生成修复）；compare_full_run.py 新增失败 0（基线为空）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段二缺失 712-713、716-718、790-794、798-799、803-804、807-808、870-873、882、889-896、905、912-919、937-939、942-943、956-958、963-965、970-971、976-977、982-986、991、995-1002、1006、1010、1014-1015、1024 全部落袋；`bridge.py` 56%→**59%**（933→868 缺失、75→68 未走完弧）；`src/` 整体仍 89%（19783 句、1931→1866 缺失、295→288 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- E1 的 `loadFullText` 以实例级 monkeypatch 锁定委托契约，未驱动真实载文路径；若未来 `loadFullText` 改签名或 AI 来源标签变化，E1 即为回归锁，真实路径由 `loadFullText` 自身测试覆盖。
- T3 的 ImportError 兜底以 `sys.modules` 注入 None 触发，是测试侧的导入失败模拟，不是真实缺模块场景；若未来版本模块改名，T3 的 monkeypatch 目标需同步改。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段三（行 1025 起：属性代理段、Slot 段、载文协调段，缺失 1044、1048、1052、1056、1060、1064、1068、1072、1076、1080、1084、1088、1092、1096、1100、1104、1108、1120-1122、1126-1128、1133-1135、1140-1142、1147-1149、1158、1163-1165、1170-1172、1182、1188、1198、1199->1201、1202->1204、1206-1214、1218、1222、1226、1234、1251、1255、1259、1263、1267、1271-1273、1279、1291、1297、1301、1305、1313、1317、1325、1330、1335、1340-1342、1362-1388、1393、1407、1423-1426、1433-1436、1442、1446、1450、1454、1458-1459、1463、1467、1471、1475、1479-1480、1484、1488-1489、1500、1515-1525、1551-1563、1588-1589……）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-573 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
