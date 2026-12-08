# ADR-550: 两处近失模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：两处近失模块剩余单点盲区目标测试收口（`tests/test_adr550_src_gaps.py` 新增 57 则）+ 三处严格不可达定性 + 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-549（其“已知局限”点名下一处缺口为 87% 的 `char_stats_service.py` 与 86% 的 `registry.py`，本轮收口这两处）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-549 轮，`hidden_files/coverage_adr549_src.txt`）显示 `src/` 整体 82%（19780 句、3141 缺失、5950 分支、605 未走完），其中两处模块各剩数十行缺失行，全部可在进程内无网络收口：
- `domain/services/char_stats_service.py` 87%（454 句 / 34 缺失 / 32 未走完弧）：`__init__` 显式日仓（111 行）、`accumulate` / `get_slow_entries` 日志守卫（167、1121 行）、`warm_chars` 整方法（175-182 行）、`flush` / `flush_async` 路径（203->207、212、220–223、227->229、229->exit）、直通 `get_weakest_chars`（238 行）与无日仓退化（348、428、456、632、744、783、816 行）、守卫导出 / 记账退化（543->553、591 行）、预览 / 导入退化（684->669、707->716、709->708、760–761 行）、增量确认非法输入（917、921、926 行）、空快照导入（962->966 行）、慢字堆（1049->1048、1051->1048、1055–1056、1073->1072、1102->1101、1174–1175 行）。1164->1162 弧严格不可达，见“不可达定性”。
- `ott_sdk/registry.py` 86%（226 句 / 29 缺失 / 15 未走完弧）：`_parse_hub` 形状校验（155、158、172、182、189、198 行）、`signature_status` 验签异常（234–235 行）、claims 日期非规范形式（291 行）、`parse_registry_index` 根与枚举校验（316、329、331、333 行）、trust 形状校验（382、385、388 行）、默认抓取（465–476 行）、`fetch_registry_index` 的 trust-required 拒收坏签名（500 行）。
- 选取理由：两处均为 ADR-549 已知局限点名的下一处缺口，缺口行数 34 + 29、语义成组（日仓退化 / 守卫导出 / 预览导入 / 形状校验 / 签名与抓取），一次收口两处，符合 ADR-532 的做法。`manifest.py` 382 行与 `normalize.py` 155 行各剩 1 行缺失，见“不可达定性”——两者均已证严格不可达，不写测试。

## 决定

1. **新测试 `tests/test_adr550_src_gaps.py` +57 则**，分十一组（char_stats 31 个测试函数、33 个 case；registry 9 个测试函数、24 个 case；另 manifest 1 则已随不可达定性删除，见下）：
- 显式日仓 ×1：`CharStatsService(repository=<sqlite 仓>, daily_repository=<日协议替身>)` 直接采用传入的日仓（111 行），并断言 `accumulate` + `flush` 的日行经该替身落库。
- 日志守卫 ×2：`monkeypatch` 把模块的 `log_debug_enabled` 置真、把 `log_debug` 换成记录替身，调 `accumulate`（167 行）与 `get_slow_entries`（1121 行）；断言记录到调用——1121 行的断言特意只认 `slow_positions=`（只有守卫内那条日志含它，其余无守卫调用不含），否则变异探针抓不住守卫本身。
- `warm_chars` ×3：空列表早退（175–176 行）；未命中补空白（180–182 行）；同一 db 文件第二个 service 命中已持久化行（177–179 行）。
- flush 路径 ×7：全新 service `flush_async` 空闲早退（212 行）；白盒往 `_daily_pending` 里 seeding 一行后 `flush()`（203->207 弧）与无执行器 `flush_async()`（227->229 弧）只写日行；带同步执行器替身（复用 ADR-545 的 `_FakeExecutor`）的 `flush_async()` 两路提交（220–223 行）；有执行器、日待落库行独占时跳过累计提交（220->222 弧）；有执行器、日仓缺失时跳过日行提交（222->exit 弧）；`_daily_repo` 置空后 `flush_async()` 有累计脏行、无日行时直接退出（229->exit 弧）。
- 直通与无日仓退化 ×4：`get_weakest_chars` 三种排序模式与仓库调用逐项相等（238 行；先落库再比对，空库时两边都是 `[]`、断言会空洞）；日仓置空后 `daily_range_comparison` 返回空对比结构、`list_daily_export_ledger` / `list_daily_import_receipts` 返回不支持结构（348、428、456 行）；置空后 `preview_daily_import` / `preview_daily_restore` 报告 `daily_repository is False`（632、783 行）；置空后 `import_daily_detail` / `restore_daily_detail` 抛 `ValueError`（744、816 行）。
- 守卫导出 / 记账退化 ×2：新写最小日仓替身 `_DailyOnlyRepo`（只实现日协议 + 账本读，刻意不实现记账 / 回执 / 恢复方法；sqlite 与 Noop 都不满足“有账本读、无记账写”的组合），以 `daily_repository=` 显式传入（顺带覆盖 111 行）；`export_daily_detail_guarded` 产出载体但 `recorded is False`（543->553 弧）；`record_daily_export` 返回 `recorded is False`（591 行；`ledger_supported` 亦为 `False`，是生产代码该分支既有的报告口径，照实断言）。
- 预览 / 导入退化 ×4：sqlite 仓先落一行非零行、再以全零行预览，合并后五字段全等、不进 `changed_rows`（684->669 弧）；`_DailyOnlyRepo`（无 `list_daily_import_receipts`）预览时重叠表为空（707->716 弧）；回执表变体回 `["not-a-dict"]` 时非 dict 行被跳过（709->708 弧）；`_DailyOnlyRepo`（无 `apply_daily_import`）导入退化为直接加法合并、`receipt_guarded is False`（760–761 行）。
- 增量确认非法输入 ×3（一个 parametrize 测试，`match=` 锁定各自的错误消息）：`entries` 非 list（917 行）、条目缺合法 `ch`（921 行）、`chars` 非空但缺 `exported_at`（926 行）。
- 空快照导入 ×1：`import_snapshot` 空 entries 返回全零报告、不写盘（962->966 弧）；阳性对照——非空导入照常写盘，锁定 `if affected` 的真分支。
- 慢字堆 ×6：白盒往 `_session_dirty` 里 seeding 一个幽灵字（不配缓存），`get_slow_chars` / `get_fastest_char_time` / `get_slow_entries` 各调一次（1049->1048、1073->1072、1102->1101 弧）；低于阈值的快字不进堆（1051->1048 弧）；`get_slow_chars` 堆替换（1055–1056 行）与堆满不替换（1055->1048 弧）——遍历的是 set，白盒把 `_session_dirty` 临时换成顺序受控的列表（只做 `in` 判断与迭代），否则测试本身 flaky；`get_slow_entries` 堆替换（1174–1175 行）与堆满不替换（1174->1171 弧）——遍历 `result` 列表、位置升序，公开 API 确定性可达。
- registry ×9 个测试函数（24 个 case）：`_parse_hub` 六种形状（155、158、172、182、189、198 行，一个 parametrize 测试）；根与枚举四种（316、329、331、333 行，一个 parametrize 测试）；trust 三种（382、385、388 行，一个 parametrize 测试）；`signature_status` 验签异常（234–235 行，直接调含不可序列化值 + 经 `parse_registry_index` 带多余 set 键的端到端变体各一则）；claims 日期非规范形式（291 行，`"20260105"` 与 `"2026-W01-1"` 两个 case）；默认抓取（465–476 行，成功回 dict 一则 + 5 种失败回 `None` 的 parametrize 一则，`urlopen` 被 mock，全过程内无网络）；fetch 拒收坏签名（500 行，签发后篡改字段使签名失效，阳性对照 `signature_status == "signed-invalid"`，区分于 497 行的解析失败路径）。
2. **不可达定性（三处，ADR-548 同款标准：前置条件在同一执行流内排除了该分支）**：
- `char_stats_service.py` 1164->1162 弧（`get_slow_entries` 第 3 步循环中 `if ch in slow_data:` 的假分支）：`remaining_slow = sorted(slow_positions - covered_slow)` ⊆ `slow_positions`，而 `slow_positions` 由 1110–1113 行构造为 `text[i] ∈ slow_data` 的位置集；循环内 `ch = text[pos]`，`pos ∈ remaining_slow` ⟹ `text[pos] ∈ slow_data` ⟹ `ch ∈ slow_data` 恒成立。故该 `if` 恒为真，假弧在任何输入、任何前置状态下都不可能执行。定性：恒不可达，纵深防御，不删、不改生产代码、不写测试。
- `manifest.py` 382 行（`_normalize_source` 末尾 `return None`）：271–280 行的 kind 守卫只放行五种 kind（`ott-instance` / `ott-rule` / `ott-bridge` / `ott-script` / `repository-ref`），其余一律提前回 `None`；283 / 296 / 322 / 342 / 368 行的五个 `if kind == ...` 分支恰好穷尽这五种、且每条分支在所有路径上都返回。故控制流永远到不了 382 行。定性：恒不可达，纵深防御，不删、不改生产代码、不写测试。本轮初版曾为它写过一则“未知 kind 回 None”测试，定向覆盖显示 382 行仍缺失——未知 kind 走的是 274–280 行的守卫、不是 382 行，该测试已删除。
- `normalize.py` 155 行（`is_valid_ipfs_cid` 中 `if not raw or raw[0] != 0x01: return False`）：能进该判断须先过 `cid.startswith("baf")`，故 base32 体必以 `af` 开头；base32 首字节 = `(val('a')<<3)|(val('f')>>2) = 1`，且 ≥2 字符的体恒解出 ≥1 字节。实测枚举（长度 2–4 全量 + 长度 5–10 各抽 20000）证实解出首字节恒为 `0x01`、raw 恒非空。故该守卫恒为假。定性：恒不可达，纵深防御，不删、不改生产代码、不写测试。
- 与 ADR-548 的三处不可达（`ott_rule_interpreter.py:396`、`text_load_coordinator.py:436`、`pinning.py:106-107`）同一标准。本轮另有五条弧是“公开 API 不可达、但白盒可达”（203->207、227->229、1049->1048、1073->1072、1102->1101）：其不变式只依赖跨调用的实例可变状态，测试可直接给私有属性赋值（本仓已有先例），故不定性为不可达，已写白盒测试覆盖。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr550_src_gaps.py` **57 passed**（首轮 53 passed 一次全过；全量覆盖表显示 4 条弧未走完后补 4 则，复核 57 passed；ruff check / format --check 过）。测试文件体例与 ADR-549 同款。
- 覆盖率：定向覆盖跑（576 则：新测试 57 则 + 两模块既有测试文件 519 则）后本轮目标行/弧已全部消除——`char_stats_service.py` 88%（定向子集不含全量测试，故其余 48 行缺失为子集外测试覆盖的行，全量表为准）、`registry.py` 98%（仅余 179、227、380->394 三处子集外覆盖）、`manifest.py` 97% 与 `normalize.py` 73%（定向子集不含 CID 校验等测试文件；两模块本轮目标行 382、155 已定性不可达）；全量 `coverage --branch`（`hidden_files/coverage_adr550_full_run.log`，8482 passed / 0 failed）后两模块：`char_stats_service.py` 99%（仅余 1164->1162 定性不可达弧）、`registry.py` 100%；`manifest.py` 与 `normalize.py` 各 99%（仅余定性不可达的 382、155 行）；`src/` 整体 83%（19780 句、3078 缺失、5950 分支、559 未走完）。与 ADR-549 轮相比：缺失行 3141→3078（−63，恰为本轮两模块目标行 34+29）、未走完弧 605→559（−46）。
- 变异探针（`hidden_files/probe_adr550_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr550_src_gaps.log`）：
- 变异 **53 个：抓获 53，预期无操作 0，问题 0**。
- 探针修过的两处测试空洞（修后重跑 53/53）：`get_slow_entries` 日志守卫测试初版断言 `any("get_slow_entries" in call)`，无守卫调用也含该串、变异抓不住，改为只认守卫内独有的 `slow_positions=`；`get_weakest_chars` 初版在空库上比对、两边都是 `[]`，改为先落库再比对并断言非空。
- 全量：**8482 passed / 0 failed**（上轮 8425/0，+57 恰为本轮新增测试），compare_full_run.py 新增失败 0；覆盖跑（8482 passed）与无覆盖跑（8482 passed）结果一致；唯一 warning 为既有 tarfile DeprecationWarning（test_update_adapter.py，与本轮无关）。
- 推送导出已刷新到本轮提交（6 批），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `src/` 整体仍约 82%：下一处缺口须以本轮全量覆盖表再选（如 85% 的 `session_context.py` 34 行缺失、85% 的 `open_library_model.py` 27 行缺失、86% 的 `wenlai_adapter.py` 29 行缺失、80% 的 `text_adapter.py` 30 行缺失）。
- 111 行与守卫导出测试的耦合：111 只在显式传 `daily_repository=` 时覆盖——本轮守卫导出 / 记账退化的两个测试天然满足，但若后续重构把替身改成主仓传入，111 会重新缺失。
- 500 与既有测试的返回值相同：新旧两条拒收路径都返回 `None`，仅凭返回值无法区分；本轮新测试加了 `signature_status == "signed-invalid"` 的阳性对照，探针 R18（`!=` 改 `==`）已证覆盖的是 500 行。
