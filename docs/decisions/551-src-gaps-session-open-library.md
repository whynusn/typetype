# ADR-551: 两处近失模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：两处近失模块剩余单点盲区目标测试收口（`tests/test_adr551_src_gaps.py` 新增 66 则）+ 两处严格不可达定性 + 一处弧抖动锁定 + 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-550（其“已知局限”点名下一处缺口为 85% 的 `session_context.py` 与 85% 的 `open_library_model.py`，本轮收口这两处）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-550 轮，`hidden_files/coverage_adr550_src.txt`）显示 `src/` 整体 83%（19780 句、3078 缺失、5950 分支、559 未走完弧），其中两处模块各剩数十行缺失行，全部可在进程内无网络收口：
- `application/session_context.py` 85%（317 句 / 34 缺失 / 18 未走完弧）：setup_custom / clipboard / shuffle 三个 setup（109-111、114-116、119-121 行）、setup_slice_mode 空文本 / 非正片长早退（205 行）、get_current_slice_text 越界回空（246 行）、get_shuffled_slice_text 空内容（264 行）、collect_slice_result 空入参（281 行）与片索引越界（285 行）、check_slice_result 无成绩（328 行）与当前片为 None（332 行）、降击属性三 getter（352、356、360 行）、decrease_metrics_on_fail 三守卫假弧（365->369、369->371、371->373）、save / restore 越界静默（413->exit、419->exit）、get_slice_metrics 整方法（424-427 行）、get_slice_status 非分片回空（436 行）与推进后回退分支（454-460 行）、get_aggregate_data 无成绩回 None（476 行）、get_slice_pass_count 越界回 0（492 行）、reset_slice_pass_count 越界静默（554->exit）、back_slice 整方法（566-568 行）。212 行严格不可达，见“不可达定性”。
- `presentation/models/open_library_model.py` 85%（225 句 / 27 缺失 / 20 未走完弧）：data() 非法索引（136 行）与未知 role（139 行）、12 个 role 分支（143、145、147、152、154、156、158、160、162、164、166、170 行）、setEntries 槽（202 行）、setSourceFilter / setSearch 相同值早退（208、216 行）、setSearch 活跃态不变不发信号（220->222 弧）、isExpanded 槽（243 行）、toggleGroup 搜索态取消收起（249 行）与保存失败吞错（259-260 行）、toggleHistory 取消展开（266 行）、四个只读属性 getter（283、288、293、298 行）。179 行严格不可达，见“不可达定性”。
- 选取理由：两处均为 ADR-550 已知局限点名的下一处缺口，缺口行数 34 + 27、语义成组（会话 setup 与分片状态机 / 模型 data() role 表与槽），一次收口两处，符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr551_src_gaps.py` +66 则**，分九组（session_context 29 个测试函数、36 个 case；open_library_model 16 个测试函数、29 个 case；char_stats_service 抖动锁定 1 则）：
- setup 三族 ×3：`setup_custom_session` / `setup_clipboard_session` / `setup_shuffle_session` 各断言 source_mode、text_id 为 None、phase 为 READY（109-111、114-116、119-121 行）。
- setup_slice_mode 非法输入 ×3（一个 parametrize 测试）：空文本、片长 0、片长负数均回 0 且 phase 仍 IDLE、source_mode 仍 None（205 行）。
- 取片 / 乱序 ×3：`get_current_slice_text` 在 set_slice_index(3)（start == len）与 set_slice_index(5)（start > len）时均回空串（246 行）；`get_shuffled_slice_text` 空内容回空串（264 行），非空内容返回同字符多重集的排列（阳性对照）。
- 收集 ×2：`collect_slice_result(None)` 与片索引为 0 时收集均静默无操作，`_slice_stats` 仍为空、`get_aggregate_data()` 仍为 None（281、285 行）。
- check_slice_result 两路 fail ×2：无成绩时回 "fail" 且 `should_retype()` 为真（328 行）；第 2 片已收集、第 1 片留空位时回第 1 片查到 None 回 "fail"（332 行）。
- 降击属性 + decrease ×7：三 getter 缺省值 0.0 / 0 / 0 与 setup 后取值（352、356、360 行）；三守卫全真时三项同降且 key_stroke 按 round(…, 2) 取整、降后写回当前片指标（get_slice_metrics(1) 复核）；round 专项（6.05 − 0.07 → 5.98）；三守卫各假其一的弧测试——击键下限小于降幅时只不降击键（365->369 弧）、速度下限为 0 时只不降速度（369->371 弧）、键准下限为 0 时只不降键准（371->373 弧），其余两项照降。
- 指标存取越界 / 状态摘要 / 聚合 / 计数 / 回退 ×9：`save_current_slice_metrics` 在空表与片索引 99 时静默无操作（413->exit 弧，含 setup 后白盒改索引的变体）；`restore_slice_metrics` 越界静默（419->exit 弧）与片内恢复（白盒把 `_key_stroke_min` 改为 9.0 后恢复为 6.0，420 行）；`get_slice_metrics` 片内回字典、0 与 99 回 None（424-427 行）；`get_slice_status` 非分片回空串（436 行）；推进后回退分支——第 2 片无成绩时显示第 1 片成绩（454-460 行）与两片都无成绩时落到纯进度行（455->465 弧）；`get_aggregate_data` 无成绩回 None（476 行）；`get_slice_pass_count` 越界回 0（492 行）；`reset_slice_pass_count` 越界静默（554->exit 弧）；`back_slice` 前进后退回第 1 片且 phase 为 READY、第 1 片再回退不动（566-568 行）。
- data() role 表 ×3（一个 24 case 的 parametrize 测试 + 非法索引 + 未知 role）：非法索引（QModelIndex()、index(99)、index(4)）回 None，且带合法 role 时非法索引同样回 None——136 行守卫独立于 role 校验，探针 O1 靠此区分；未知 role（999999）回 None（139 行）；kind / groupKey / name / repoId / repoUrl / sourceType / trustState / onDemand / count / maxEntries / expanded / entryId 十二分支在组头行与条目行上逐项断言具体值（143、145、147、152、154、156、158、160、162、164、166、170 行；注入 `_repo_trust_state` verified/untrusted 与 `_repo_max_entries` 7/3 使断言非平凡）。
- 槽 / 搜索 / 切换 ×7：`setEntries` 接受列表与 None（202 行）；`setSourceFilter` / `setSearch` 相同值第二次调用不重建（208、216 行，以 countsChanged 信号计数锁定）；`setSearch` 活跃态不变不发 searchActiveChanged（220->222 弧：唐诗→宋词不发信号、清词再发，且断言 `_search` 确实换了词、行数确实变了，排除“槽整体静默”的空洞）；`isExpanded` 槽（243 行）；`toggleGroup` 搜索态第二次切换丢掉收起态、重新展开（249 行）；`toggleGroup` 保存抛 OSError 时吞错、收起照常生效（259-260 行）；`toggleHistory` 第二次切换丢掉展开态、回到仅首条 + 历史行（266 行）。
- 只读属性 ×1：`totalEntryCount` / `matchedEntryCount` / `groupCount` / `searchActive` 四 getter 在空表与三条目两组上的取值，含搜索态 matchedEntryCount 收窄（283、288、293、298 行）。
- 附带 ×1：`char_stats_service.get_fastest_char_time` 1076->1072 弧——顺序受控列表 `["a", "b"]`（先快 0.1s 后慢 0.2s），确定性走“不比最快更快、跳过更新”的假分支，返回 0.1。
2. **不可达定性（两处，ADR-548 同款标准：前置条件在同一执行流内排除了该分支）**：
- `session_context.py` 212 行（`setup_slice_mode` 中 `if self._slice_total <= 0: return 0`）：204 行守卫保证执行到 209 行时 text 非空（len ≥ 1）且 slice_size ≥ 1，故 `(len(text) + slice_size - 1) // slice_size ≥ 1`，211 行的 `<= 0` 恒为假。故 212 行在任何输入、任何前置状态下都不可能执行。定性：恒不可达，纵深防御，不删、不改生产代码、不写测试。
- `open_library_model.py` 179 行（`data()` 末尾 `return None`）：`name` 取自 `_ROLES.get(role)`，非 None 时必为 `_ROLE_NAMES` 的 18 个名字之一；而 142–178 行的 if 链恰好穷尽这 18 个名字（kind、groupKey、name、subtitle、repoId、repoUrl、sourceType、trustState、onDemand、count、maxEntries、expanded、entry、entryId、historyCount、historyExpanded、rightsStatus、claimedBy），每条分支都返回。故控制流永远到不了 179 行。定性：恒不可达，纵深防御，不删、不改生产代码、不写测试。
- 另记一处行为等价（非不可达，不定性）：`get_current_slice_text` 的 246 行守卫 `if start >= len(self._slice_text): return ""` 在行为上是冗余的——越界切片本身也回空串；因此探针 S5 改的是被守卫的返回值（`return ""` → `return "x"`）而非条件，条件本身经返回值不可观测。守卫保留（可读性），不删生产代码。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr551_src_gaps.py` **66 passed**（首轮 63 passed 一次全过；定向覆盖表显示 455->465 弧未走完后补 1 则；探针设计补 restore 片内 1 则；全量表抖动补 fastest 弧 1 则；复核 66 passed；ruff check / format --check 过）。测试文件体例与 ADR-550 同款。
- 覆盖率：定向覆盖跑（173 则：新测试 66 则 + 三模块既有测试文件）后本轮目标行/弧已全部消除——`session_context.py` 91%（仅余 212 行定性不可达；其余 29 句缺失为子集外测试覆盖的行，全量表为准）、`open_library_model.py` 99%（仅余 179 行定性不可达）、`char_stats_service.py` 68%（子集不含其余测试文件；1076->1072 弧已走完，仅余 1164->1162 定性不可达弧）；全量 `coverage --branch`（`hidden_files/coverage_adr551_full_run.log`，8548 passed / 0 failed）后三模块：`session_context.py` 99%（仅余 212 行定性不可达）、`open_library_model.py` 99%（仅余 179 行定性不可达）、`char_stats_service.py` 99%（仅余 1164->1162 定性不可达弧）；`src/` 整体 83%（19780 句、3019 缺失、5950 分支、523 未走完）。与 ADR-550 轮相比：缺失行 3078→3019（−59：两模块目标行 34+27，减去两行定性不可达残留）、未走完弧 559→523（−36：两模块 18+20→1+1；char_stats 1076->1072 弧本轮已锁定、不再抖动）。
- 变异探针（`hidden_files/probe_adr551_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr551_src_gaps.log`）：
- 变异 **57 个：抓获 57，预期无操作 0，问题 0**。
- 探针修过的两处测试空洞（修后重跑 56/56）：`get_current_slice_text` 越界守卫初版变异 `if False:` 未被抓获——越界切片本身也回空串，条件不可观测，改为变异被守卫的返回值并补 start > len 的 case；`data()` 非法索引守卫初版变异 `if False:` 未被抓获——默认 DisplayRole 下 `_ROLES.get` 回 None、仍走 139 行回 None，改为测试带合法 role 的非法索引（`_rows[-1]` 会被取到）。随后补 fastest 弧测试 1 则、探针补变异 C1 1 个，重跑 57/57。
- 全量：**8548 passed / 0 failed**（上轮 8482/0，+66 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑（8548 passed）与无覆盖跑（8548 passed）结果一致；唯一 warning 为既有 tarfile DeprecationWarning。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `src/` 整体仍约 83%：下一处缺口须以本轮全量覆盖表再选（如 80% 的 `text_adapter.py` 30 行缺失、86% 的 `wenlai_adapter.py` 29 行缺失、63% 的 `upload_text_adapter.py` 21 行缺失、62% 的 `app_paths.py` 42 行缺失）。
- 246 行守卫行为冗余（见“决定”第 2 条）：若后续重构删掉该守卫，越界取片行为不变，但本轮测试仍会通过（断言的是返回值）；守卫的存在与否不在测试口径内。
- 179 行与既有测试的返回值相同：非法索引与未知 role 两路都回 None，仅凭返回值无法区分；本轮非法索引测试加了带合法 role 的变体，探针 O1 已证覆盖的是 136 行。
