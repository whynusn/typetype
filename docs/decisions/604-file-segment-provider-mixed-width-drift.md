# ADR-604: 修复 file_segment_provider.py 混合宽度索引估计漂移

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`file_segment_provider.py` 混合宽度索引估计漂移修复（`_build_index` 精确换算 + 索引缓存 version=2）；`tests/test_adr604_mixed_width_drift.py` 新增 10 则；`tests/test_adr603_src_gaps.py` B3 断言随行为修正更新（21666→21670）；QML 一字未动
> 前置：ADR-603（其“已知局限”点名本问题为下轮候选）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- ADR-603 实测发现：`_build_index` 按块内均匀密度估算间隔点字节偏移（`ratio = (chars_at_interval - char_count) / len(text)`），混合宽度内容下估计值与真实值有偏差，`_read_segment_from_file` 按估计值解码并按字符数跳过，取片内容随之平移；极端时估计值越过真实位置，跳过量耗尽末块，尾部内容直接读不到。
- 本轮复现（旧代码，tmp 真实文件）：
  - 自然混合 12k 文本（`这是中文句子，带数字123和English单词。`×500）：索引点 (10000, 21666)，真实字节偏移 21670（ADR-603 正文写的“真实 21674”系笔误，本轮以 `len(text[:10000].encode("utf-8"))` 实测 21670 为准）；`get_segment(10500, 5)` 返回 `text[10496:10501]`（平移 -4 字），`get_segment(11995, 5)` 返回 `text[11991:11996]`。
  - 双区自然文本（英文区 10400 字 + 中文区 2016 字）：索引点 (10000, 11894)，真实 10000；`get_segment(11995, 5)` 返回 `""`，尾部不可达；`get_segment(10500, 5)` / `(11000, 5)` 内容错位。
  - CJK 均匀 150k 文本：索引点 (30000, 90001)，真实 90000——估计偏大恰为跨块待决字节数（64 KiB 边界切在 3 字节字符中间，待决 1 字节）；取片恰因跳过计数含替代字符而自纠，内容未错，但索引值本身是错的。
  - 纯 ASCII 文件估计精确，不受影响；默认阈值 100000 字，触发需大文件 + 混合宽度内容。
- 分类结论（本轮实测）：**全部可修，无平台/网络残留**。漂移全部源于 `_build_index` 的估计式；取片路径本身按索引点 + 字符跳过是正确的，索引值一正则全对。

## 决定

1. **`_build_index` 估计式改为精确换算**：对每个跨越的间隔点，字节偏移 = `byte_pos - pending_len + len(text[:prefix_chars].encode(encoding, errors="replace")) - bom_len`，其中：
   - `text[:prefix_chars].encode(...)` 是“块内逐字编码长度求和”的等价实现（C 层批量编码，不逐字循环）：合法文本下解码与编码互逆，前缀字节长度即真实字节偏移。
   - `pending_len = len(decoder.getstate()[0])`：块首字符可能补全上一块末尾未完成的字符，其字节起于上一块尾部（`byte_pos` 之前）；不扣这部分，索引点恒偏大待决字节数（CJK 文本 64 KiB 边界恒切字，几乎每块都中）。
   - `bom_len = len("".encode(encoding, errors="replace"))`：`utf-16` / `utf-32` / `utf-8-sig` 的编码器在流首写一个 BOM，解码器在流首吃掉它；逐块前缀重编码各含一个 BOM，须扣除才与文件字节偏移对齐（`utf-8` / `ascii` 等为 0，无影响）。
   - 删除 `ratio` / `estimated_byte` 估计式；其余结构（64 KiB 原始块、增量解码器、逐间隔记录）不动。
2. **索引缓存升版**：`save_index_cache` 写 `version: 2`；`load_index_cache` 在 JSON 解析后先校验 `isinstance(data, dict) and data.get("version") == 2`，缺失/不符/非 dict 一律 `return False` 拒载重建。旧缓存（无 version）对同一文件会继续返回漂移索引，不升版等于留一个静默错源；升版后旧缓存文件仍在磁盘上，但永不再被载入（同路径重建后被 v2 覆盖）。
3. **测试 `tests/test_adr604_mixed_width_drift.py` +10 则**，分 4 组：
   - M 混合宽度精确取片 ×4：M1 自然混合 12k 索引点 (10000, 21670) + 索引点后取片正确；M2 双区文本索引点 (10000, 10000) + 尾部可达；M3 约 147600 字自然混合大文本全部索引点逐点精确 + 9 处定点取片（含 64 KiB 边界 65536/131072、间隔点 ±1）；M4 纯 ASCII 回归（索引点 == 字符偏移）。
   - U UTF-16 建索引 ×1：检测器判为 `utf_16` 的文件，`_ensure_loaded` 建出 (10000, 20000)（BOM 扣除的覆盖面；不走取片，见已知局限）。
   - V 索引缓存版本 ×5：V1 保存写 version=2；V2 无 version 旧格式拒载；V3 version=1 拒载；V4 合法 JSON 非 dict 拒载且不抛异常；V5 工厂遇旧缓存拒载后现场重建精确索引、取片正确。
   - 同步更新 `tests/test_adr603_src_gaps.py` B3 断言：索引点期望值 21666→21670（该断言锁的是旧估计式输出，行为修正后随之更新；其余 15 则不动）。
4. **覆盖率**：`file_segment_provider.py` 保持 100%（新增的 version 校验两路均有测试覆盖；`bom_len` / `pending_len` 为直行表达式，无新增分支）。

## 验证

- 目标测试 10 passed（0.81s，repo .venv）；venv-typetype 下同样 10 passed；更新后的 ADR-603 文件 16 passed，两文件合计 26 passed。
- 定向覆盖跑（test_adr484 + test_adr489 + test_adr556 + test_ott_client + test_ott_text_provider_segments/entries + test_adr603 + 本文件，107 passed）实测 file_segment_provider.py 0 缺失、0 未走完弧，100%。
- ruff check 全仓通过；ruff format --check 通过（生产文件与新测试文件经一次 format 整理）。
- 变异探针 `hidden_files/probe_adr604_mixed_width_drift.py`：20 个，抓获 20，预期无操作 0，问题 0（日志 `hidden_files/probe_adr604_mixed_width_drift.log`）。探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑，804.91s）：10542 passed / 0 failed / 1 warning（上轮 10532 passed / 0 failed；总数 10542 = 10532 + 10 新增，吻合）。首轮全量为 10540 passed / 2 failed，两处均为 ADR-480 索引生成器测试：手写的 README 604 行标题（“……漂移修复”）与生成器从 ADR 文件 H1 派生的标题（“修复……漂移”）措辞不一致；按生成器口径改回 H1 原标题后 ADR-480 单测 10 passed，复跑全量即全绿。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：file_segment_provider.py 100%（0 缺失、0 未走完弧）；src/ 整体 99%。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-603 轮相同）。
- 性能：147600 字自然混合文本 `_build_index` 中位数 1.28ms（旧估计式 0.76ms），+0.5ms，建索引一次、分摊可忽略。

## 已知局限

- **UTF-16 大文件取片崩溃（既有，未修，另立修复轮次）**：`_read_segment_from_file` 每次新建增量解码器并 `seek` 到索引点中途解码；`utf-16` 解码器要求流首有 BOM，中途 seek 的流没有 BOM，`decode` 抛 `UnicodeError: UTF-16 stream does not start with BOM`。本轮只修建索引一侧（U1 锁定索引值精确）；取片侧修法（按文件首字节 BOM 定 endianness，用 `utf-16-le` / `utf-16-be` 解码）需单独决策与回归测试。UTF-8 / GBK 等无 BOM 编码不受影响。
- **含非法字节的文件仍可能漂移**：前缀重编码与原始字节互逆的前提是解码无损；`errors="replace"` 下非法字节解出的 U+FFFD 重编码为 3 字节（UTF-8），与原始 1 字节不等，索引点仍可能偏大。文件本身已损坏，属降级情形；合法文本（打字练习语料的正常情况）精确。
- **BOM UTF-8 文件首字为 U+FEFF**：检测器判为 `utf_8` 而非 `utf-8-sig`，解码器把 BOM 留作首字符；索引与取片在解码空间内自洽（公式含 BOM 字节），行为与修前一致，不属本轮口径。
- 各测试只锁取片正确性，不覆盖真实大文件在磁盘上的读写性能。

## 决策记录

- 修法二选一（ADR-603 提出）：选“建索引时按字符精确换算字节偏移”（逐字编码长度求和），不用“取片时估计值只用作下界、解码后向前校准”——后者须在取片侧为每个估计值找下界保证（待决字节使下界证明变复杂），且每次取片都要多解码、难断言；前者一次算对、处处受益，索引值本身可逐点断言。
- 前缀重编码 vs 逐字求和：逐字 `sum(len(ch.encode(...)))` 是 O(字符数) Python 层循环，150k 字文件建索引要多跑约 15 次 × 10000 字循环；前缀 `len(text[:k].encode(...))` 是 C 层批量编码，同值、快得多。块内每间隔点一次编码，64 KiB 块内最多约 7 次（CJK 密度），开销可忽略。
- 待决字节修正不是“可有可无的 1 字节”：CJK 文本 64 KiB 边界恒切字（65536 % 3 = 1），不修正时几乎每个跨块间隔点都偏大；均匀 CJK 文本虽因跳过计数自纠未错内容，但索引值错，且混合宽度下偏大的索引点与密度漂移叠加即成 M2 式不可达。修正后逐点精确断言（M3）覆盖此路。
- BOM 扣除的触发条件：仅 `utf-16` / `utf-32` / `utf-8-sig` 三类编码的编码器写 BOM；其余编码 `len("".encode(...))` 为 0，公式退化为无 BOM 情形，不引入回归面。UTF-16 取片崩溃另立轮次，不在本轮顺手修——修法涉及解码器选型（endianness 感知），与索引修复正交。
- 缓存升版而非换哈希键：缓存文件名由（路径，尺寸，mtime）哈希，同一文件改算法不换键；升版是最轻的失效方式，旧缓存拒载后现场重建即恢复，不删用户磁盘文件。
- ADR-603“真实 21674”笔误纠正：`len(text[:10000].encode("utf-8"))` 实测 21670；ADR-603 的 B3 测试只锁定了估计输出 21666，未断言真实值，故测试本身无错，只有正文数字误写。
- 下轮候选：UTF-16 中途 seek 崩溃修复；其后按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：wenlai_gateway.py 17 行、ott_client.py 10 行 + 17 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。
