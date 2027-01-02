# ADR-573: bridge.py 分段一目标测试收口（构造辅助 + 联邦分段适配器 + 打字信号与成绩文本）

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段一（行 52–507：`_FederationSegmentAdapter` + `Bridge.__init__` 外围的打字信号处理与成绩文本段）剩余单点盲区目标测试收口（`tests/test_adr573_src_gaps.py` 新增 43 则）；生产代码零改动；QML 一字未动
> 前置：ADR-572（其“下轮候选”点名 `bridge.py` 975 缺失需分段；本轮收分段一）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-572 轮，`hidden_files/coverage_adr572_src.txt`）显示 `src/` 整体 89%（19783 句、1973 缺失、305 未走完弧），其中 `src/backend/presentation/bridge.py` 54%（2423 句 / 975 缺失 / 85 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段一（行 52–507），即构造辅助 + 联邦分段适配器 + 打字信号处理与成绩文本段；其余段（行 508 起：载文/统计/上传/注册表/晴发文/AI/本地长文/字帖/练单器/字体/更新信号连接段、属性代理段、Slot 段）留待后续分段。
- 本轮缺口逐项（ADR-572 轮全量报告），按方法分组：
- `_FederationSegmentAdapter.__init__`：本体两行（61-62）从未直接驱动。
- `fetch_ott_segment`：整段本体（71-83）从未直接驱动——`get_segment` 转发、data 为 None、content 非字符串、归一化返回 dict。
- `_on_char_num_changed`：本体两行（416-417）从未直接驱动。
- `_on_history_record`：两条弧（422->424 段号待填为空、424->426 成绩待填为空）与历史网关分支（433-435）从未走过。
- `_on_typing_ended`：分片模式分支（440-442）与 else 分支（448-453，剪贴板段号 / 文本 ID / “1”兜底）从未走过。
- `_build_current_score_plain_text`：空成绩/空前缀短路（468）与已带前缀原样返回（470）从未走过。
- `_current_score_segment_prefix`：整段（481-500）从未走过——晴发文 sort_num / progress 回退、分片段号、剪贴板段号、文本 ID、"第1段"兜底。
- `_safe_record_char_count`：异常分支（506-507）从未走过。

## 决定

1. **新测试 `tests/test_adr573_src_gaps.py` +43 则**，分 7 组：
- A 联邦分段适配器 ×7：构造存 federation 与 authority（A1）、data 为 None 返回 None 且默认 size 1000 透传（A2）、content 非字符串返回 None（A3）、全字段归一化返回（A4）、缺省键走默认值（entry/revision/index 回退、start 0、end/char_count 取 len(content)、content_hash ""）（A5）、显式 size 透传（A6）、空字符串 content 仍归一化返回（A7）。
- B `_on_char_num_changed` ×1：同时发出 charNumChanged 与 windowTitleChanged（B1）。
- C `_on_history_record` ×8：无待填无网关原样透传（C1）、仅段号待填（C2）、仅成绩待填（C3）、两者待填且事后清空（C4）、totals 网关记 session 并发 typingTotalsChanged（C5）、charNum 非法记 0（C6，`_safe_record_char_count` 异常口径）、history 网关追加并连发两信号（C7）、原始 record 不被污染（待填键只进 emitted 副本）（C8）。
- D `_on_typing_ended` ×6：分片模式取 "idx/total"（D1）、晴发文取 wenlaiSegmentLabel（D2）、剪贴板段号优先（D3）、文本 ID 回退（D4）、"1"兜底（D5）、typingEnded 发出且待填成绩文本已拼前缀（D6，随 D1 断言）。
- E `_build_current_score_plain_text` ×4：空成绩返回 ""（E1）、前缀为空返回原成绩（E2，实例级 monkeypatch 前缀方法返回 ""）、已带前缀原样返回（E3）、否则拼前缀（E4）。
- F `_current_score_segment_prefix` ×10：晴发文 mark（F1）、sort_num（F2）、progress（F3）、三者皆无返回 ""（F4）、晴发文 current_text 为 None 时落到分片段号（F5）、分片 idx 为 0 时落到剪贴板段号（F6）、剪贴板段号（F7）、文本 ID（F8）、"第1段"兜底（F9）、wenlai 未激活落到分片段号（F10）。
- G `_safe_record_char_count` ×7：正常 int（G1）、缺键 0（G2）、None 0（G3）、负数钳 0（G4）、非法字符串 0（G5，ValueError）、不可转类型 0（G6，TypeError）、数字字符串转 int（G7）。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 `tests/test_bridge_registry_signals.py` 的做法；只 `__new__` 不初始化时信号连接报 "Signal source has been deleted"）；adapters 一律 `MagicMock`，`is_slice_mode` / `slice_index` / `slice_total` / `segment_no` / `get_score_plain_text` / `is_active` / `current_text` 逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；晴发文 current_text 用 `SimpleNamespace(mark, sort_num, progress_text)`；字面值断言纪律（ADR-567 B5 教训）——期望值一律用字面值。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。`_current_score_segment_prefix` 的“前缀为空”分支（E2）在真实装配下不可达（方法恒返回非空兜底 "第1段"），E2 以实例级 monkeypatch 锁定该防御分支；`_on_typing_ended` 的晴发文分支经真实 `wenlaiSegmentLabel` Property 驱动（非 monkeypatch），行为与文档一致。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr573_src_gaps.py` **43 passed**（首轮即全过；ruff check 全过，ruff format 后复跑仍 43 全过）。
- 变异探针（`hidden_files/probe_adr573_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr573_src_gaps.log`）：
- 变异 **41 个：抓获 41，预期无操作 0，问题 0**。首轮 41 个抓获 40：C4 锚点出现 2 次（`__init__` 341-342 行与 `_on_history_record` 426-427 行为同一对赋值）被跳过；已修复：C4 锚点补上前一行 `record["scoreText"]` 赋值，复跑 41/41 全抓获。E2 与 E1 共用同一短路变异；G1 由 G7 的 int→str 变异覆盖。
- 全量：**9291 passed / 2 failed**（上轮 9250 passed / 0 failed；总数 9293 = 9250 + 43 新增）；2 个失败均为 `test_adr480_adr_index_generator.py`（`test_generator_derives_repo_from_own_location`、`test_real_repo_index_is_current`），原因为新增 ADR-573 后索引未重生成——属预期内的索引过期，非代码回归；`scripts/regen_adr_index.py --apply` 重生成后复跑 53 passed（含 10 则索引测试 + 43 则新增），compare_full_run.py 新增失败 0（基线为空）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段一缺失 61-62、71-83、416-417、422->424、424->426、433-435、440-442、448-453、468、470、481-500、506-507 全部落袋；`bridge.py` 54%→**56%**（975→933 缺失、85→75 未走完弧）；`src/` 整体仍 89%（19783 句、1973→1931 缺失、305→295 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- E2 的“前缀为空”分支在真实装配下不可达（`_current_score_segment_prefix` 恒返回非空兜底）；该则测试以实例级 monkeypatch 锁定防御分支，若未来前缀方法改为空可返回，E2 即为回归锁。
- D2 的晴发文分支经真实 `wenlaiSegmentLabel` Property 驱动：其内部 `current_text.progress_text` 由测试夹具的 SimpleNamespace 提供，真实 WenlaiText 的 progress_text 计算不在本轮断言内，由 wenlai_adapter 自身测试覆盖。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段二（行 508 起：`_connect_text_load_signals` / `_connect_char_stats_signals` / `_connect_upload_signals` / `_connect_registry_signals` / `_connect_wenlai_signals` 等信号连接段与各 `_on_*` 回调，缺失 712-713、716-718、790-794、798-799、803-804、807-808、870-873、882、889-896、905、912-919、937-939、942-943、956-958、963-965、970-971、976-977、982-986、991、995-1002、1006、1010、1014-1015、1024）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-572 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
