# ADR-544: src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口（`tests/test_adr544_src_gaps.py` 新增 29 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-543（src/ 五处叶模块收口，其摘要点名下一处缺口即本轮五处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-543 轮，`hidden_files/coverage_adr543_src.txt`）显示 `src/` 整体 80%（19780 句、3407 缺失、5950 分支、729 未走完），其中 src/ 五处 90%+ 叶模块各剩 4-8 处行缺失：
- `trainer_service.py` 91%（68 句 / 10 分支）：`set_segment` 整体（92-95 行）、`shuffle_current_group` 空组一臂（99->101）、`_save_progress` 的 OSError 吞掉（115-116 行）未走过——既有测试只覆盖加载/前进/后退/洗牌非空组与进度保存成功路径，跳转钳制、空组跳过、保存失败吞掉语义从未验证。
- `char_daily_transfer.py` 92%（123 句 / 54 分支）：`daily_detail_from_dict` 的严格校验拒收分支（136/159/168/175-176/183/192/204 行）未走过——既有测试只覆盖往返、区间外条目与部分非法整包，顶层非 dict、条目超限、条目非 dict、非法日期、多字 ch、负错误数、非有限毫秒数七处拒收语义从未验证。
- `file_trainer_repository.py` 91%（91 句 / 28 分支）：`list_trainers` 的不可解码文件跳过（29-30 行）、`load_current_segment` 的非 int 值回 None（76 行）、`_trainer_paths` 的缺目录回空（80 行）、`_path_for_trainer` 的循环回边（90->89）、`_build_groups` 的空行回空组（111 行）、`_read_progress` 的非 dict 进度回空（133 行）未走过——既有测试只覆盖正常列举/加载/进度读写，六处容错与回退语义从未验证。
- `sqlite_char_stats_repository.py` 96%（186 句 / 42 分支）：`close` 的未建连接空操作（102->exit）、`get_chars_by_sort` 的未知排序回退（181 行）与 recent_days 过滤（186-192 行）、`save_batch` 的空列表提前返回（237 行）未走过——既有测试只覆盖建表/保存/查询/排序三模式，关闭空操作、未知模式回退、日期窗口过滤、空批量无副作用语义从未验证。
- `llm_text_provider.py` 93%（87 句 / 34 分支）：`max_chars` 属性（57 行）、`update_config` 的 max_chars 更新（74 行）、`_stream_openai_response` 的非 delta 跳过（140->135）与非法 JSON 跳过（142-143 行）、`_stream_anthropic` 的非 text_delta 跳过（171->164）与非法 JSON 跳过（173-174 行）未走过——既有测试只覆盖三路流式正常出块与 thinking 开关，配置读写与两路流式的跳块语义从未验证。
- 选取理由：五处均为 90%+ 近失叶模块，每处缺口都是钳制/回退/过滤/跳块语义盲区——段落跳转钳制、保存失败吞掉、严格校验拒收、列表容错回退、关闭空操作、未知排序回退、日期窗口过滤、空批量无副作用、配置读写、流式跳块，全部可在进程内无网络收口；一次收口五处，符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr544_src_gaps.py` +29 则**，分五组：
- 练单器服务 ×4：
- `set_segment(2)` → index 2、content `"三四"`（92-95 行）。
- `set_segment(99)` → 钳制为 3、`set_segment(0)` → 钳制为 1（92-95 行）。
- 空词库 `shuffle_current_group()` → content `""`、total 1（99->101：空组一臂；非空洗牌臂既有测试已覆盖）。
- 保存进度抛 OSError 时 `load_trainer` 仍正常返回（115-116 行；假仓储 `save_current_segment` 抛错）。
- 按日明细严格校验拒收 ×7：
- 顶层非 dict → ValueError `must be a JSON object`（136 行）。
- entries 100001 条（上限 100000 + 1）→ ValueError `exceeding the limit`（159 行）。
- 条目非 dict → ValueError `must be an object`（168 行）。
- 条目 day `"2026-13-01"` → ValueError `has invalid day`（175-176 行）。
- 条目 ch `"ab"`（多字）→ ValueError `has invalid ch`（183 行）。
- 条目 errorCharCount `-1` → ValueError `has invalid errorCharCount`（192 行）。
- 条目 totalMs `inf`（非有限）→ ValueError `has invalid totalMs`（204 行）。
- 练单器文件仓储容错与回退 ×6：
- `list_trainers` 跳过不可解码文件（`b'\xff'`：utf-8-sig 与 gb18030 双双解码失败 → `continue`，29-30 行）。
- 进度文件 `current_segment` 为字符串 `"2"` 时 `load_current_segment` → None（76 行）。
- 缺目录时 `list_trainers` → `[]`（80 行；glob 本就返回空，见“已知局限”）。
- 两文件按排序取第二个：`load_lexicon("b")` 取到 b.txt 内容（90->89：循环回边）。
- 仅空白行文件 `load_lexicon` → groups `((), "fixed")`（111 行）。
- 进度文件为 JSON 数组 `[1, 2]` 时 `load_current_segment` → None（133 行）。
- 字符统计 SQLite 仓储 ×4：
- 未建连接时 `close()` 无操作、`_conn` 仍为 None（102->exit）。
- 未知排序模式 `"bogus"` → 按错误率排序（甲 50% 在前、乙 1% 在后；181 行）。
- `recent_days=1` 时仅返回当日 last_seen 的字、10 天前的字被滤掉（186-192 行）。
- `save_batch([])` 不建库文件（db_path 在不存在的父目录下、调用后文件仍不存在；237 行）。
- LLM 文本提供方 ×8：
- `max_chars` 属性 → 200（57 行）。
- `update_config(max_chars=500)` → `max_chars` 为 500（74 行）。
- Responses 流：非 delta 事件跳过、非法 JSON 块跳过、空 delta `""` 不出块（140->135、142-143 行；空 delta 测试为 `["", "你"] → ["你"]`）。
- Anthropic 流：非 text_delta（thinking_delta）跳过、非法 JSON 块跳过、空 text `""` 不出块（171->164、173-174 行；空 text 测试为 `["", "好"] → ["好"]`）。
2. **生产代码一字不动**：五处钳制/回退/过滤/跳块语义（段落跳转钳制、保存失败吞掉、严格校验拒收、列表容错回退、关闭空操作、未知排序回退、日期窗口过滤、空批量无副作用、配置读写、流式跳块）均未改；只加测试锁定。ARCHITECTURE.md 未动——五模块的事实（练单器段落口径、按日明细校验口径、练单器仓储口径、字符统计仓储口径、LLM 提供方口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 544 行）。

## 验证

- 目标测试：`tests/test_adr544_src_gaps.py` **29 passed**（一次写对；`ruff format` 修了一处格式后复核 29 passed）。
- 覆盖率：定向覆盖跑（98 则：新测试 29 则 + 五模块既有测试文件 69 则）后五模块的目标行全部命中——定向缺失清单里不再出现本轮 31 处目标行（其余缺失分属他处口径，由全量其他测试文件覆盖）；全量 `coverage --branch`（`hidden_files/coverage_adr544_full_run.log`，8249 passed / 0 failed）后五模块**全部 100%**：trainer_service.py 68 句 / 10 分支、char_daily_transfer.py 123 句 / 54 分支、file_trainer_repository.py 91 句 / 28 分支、sqlite_char_stats_repository.py 186 句 / 42 分支、llm_text_provider.py 87 句 / 34 分支，0 缺失、0 未走完；`src/` 整体 81%（19780 句、3376 缺失 −31、5950 分支、710 未走完 −19，见 `hidden_files/coverage_adr544_src.txt`）。行缺失 −31 与未走完弧 −19 与五模块缺口清单逐项相符（6+8+6+5+6=31；1+6+5+4+3=19）。
- 变异探针（`hidden_files/probe_adr544_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr544_src_gaps.log`）：
- 变异 M1：`set_segment` 钳制改直接赋值→1 则失败。
- 变异 M2：`shuffle_current_group` 空组守卫改 `if True`→1 则失败（IndexError）。
- 变异 M3：`_save_progress` 的 OSError 吞掉改重抛→1 则失败。
- 变异 M4：`from_dict` 非 dict 拒收改 `if False`→1 则失败（AttributeError 非 ValueError）。
- 变异 M5：`from_dict` 条目上限改 `10**9`→1 则失败（走到逐条校验、文案不符）。
- 变异 M6：`from_dict` 条目非 dict 拒收改 `if False`→1 则失败（文案不符）。
- 变异 M7：`from_dict` 条目日期校验改跳过 `check_day`→1 则失败（文案不符）。
- 变异 M8：`from_dict` 多字 ch 拒收改 `if False`→1 则失败（DID NOT RAISE）。
- 变异 M9：`from_dict` 负 errorCharCount 拒收改 `if False`→1 则失败（DID NOT RAISE）。
- 变异 M10：`from_dict` 非有限毫秒数拒收改 `if False`→1 则失败（DID NOT RAISE）。
- 变异 M11：`list_trainers` 不可解码跳过改重抛→1 则失败。
- 变异 M12：`load_current_segment` 非 int 回 None 改回原值→1 则失败。
- 变异 M13：`_trainer_paths` 缺目录守卫改 `if False`→**预期无操作**（29 全过）：glob 对缺目录本就返回空，守卫是纵深防御（与 ADR-542 M5、ADR-543 M21 同款）。
- 变异 M14：`_path_for_trainer` 的 stem 匹配改 `if True`→1 则失败（取到 a.txt）。
- 变异 M15：`_build_groups` 空行回空组改 `if False`→1 则失败（max() 空序列）。
- 变异 M16：`_read_progress` 非 dict 回 `{}` 改回原值→1 则失败（AttributeError）。
- 变异 M17：`close` 未建连接跳过改 `if True`→1 则失败（None.close）。
- 变异 M18：`get_chars_by_sort` 未知模式回退改按 char_count 排序→1 则失败（乙 100 条在前）。
- 变异 M19：`get_chars_by_sort` 的 recent_days 过滤改 `if False`→1 则失败（旧字混入）。
- 变异 M20：`save_batch` 空列表提前返回改 `if False`→1 则失败（建库文件）。
- 变异 M21：`max_chars` 属性改 `+1`→2 则失败（两属性读取测试同走该属性）。
- 变异 M22：`update_config` 的 max_chars 更新改 `+1`→1 则失败。
- 变异 M23：`_stream_openai_response` 的 delta 类型判改 `"nope"`→3 则失败（三则 Responses 测试同走该判据）。
- 变异 M24：`_stream_openai_response` 的非法 JSON 跳过改重抛→1 则失败。
- 变异 M25：`_stream_anthropic` 的 text_delta 判改 `if False`→3 则失败（三则 Anthropic 测试同走该判据）。
- 变异 M26：`_stream_anthropic` 的非法 JSON 跳过改重抛→1 则失败。
- 变异 M27：`_stream_openai_response` 的空 delta 跳过改 `if True`→1 则失败（多出空串）。
- 变异 M28：`_stream_anthropic` 的空 text 跳过改 `if True`→1 则失败（多出空串）。
- 28 变异 27 抓获、1 预期无操作（M13）；恢复后 29 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过（`ruff format` 修了一处格式后复核 29 passed）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（544 行）；编号 001–544 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr544.txt`）：**8249 passed / 0 failed**（上轮 8220/0，+29 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8249 passed，1 warning）与无覆盖跑（8249 passed，1 warning）结果一致，唯一 warning 为既有 tarfile DeprecationWarning，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `_trainer_paths` 的缺目录守卫（80 行）不可达（可观测意义上）：`Path.glob` 对不存在的目录返回空迭代器，无论守卫在不在 `list_trainers` 都返回 `[]`；变异探针 M13 已证实掏空后行为不变。守卫是纵深防御（防后人把 glob 改成 iterdir 后缺目录抛错），本轮不删该守卫、不改生产代码。另：本轮写测试时发现两处同款可观测性陷阱——`get_chars_by_sort` 未知模式回退测试若两字 char_count 相同，`char_count DESC` 变异与错误率排序结果恰好一致、抓不住变异（首轮探针 M18 漏抓）；已把乙字 char_count 改成 100（错误率 1% 在后、条数 100 条在前），使回退语义可观测，探针 M18 抓 1 则。`_read_text` 的不可解码文件测试用 `b'\xff'`：utf-8-sig 与 gb18030 双双解码失败才触发跳过（已实测验证）。
- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr544_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区：`update_adapter.py` 95%、`text_load_coordinator.py` 96%、`ai_text_adapter.py` 92%、`snapshot_catalog_service.py` 93%、`typing_service.py` 90%；或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
- M21 一变抓 2 则、M23/M25 各一变抓 3 则：同一校验点/同一属性被多则测试共享，属同一语义点的多重锁定，不是误报。
