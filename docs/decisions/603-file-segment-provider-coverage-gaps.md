# ADR-603: file_segment_provider.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`file_segment_provider.py` 剩余单点盲区目标测试收口（`tests/test_adr603_src_gaps.py` 新增 16 则）；生产代码零改动；QML 一字未动
> 前置：ADR-602（其“下轮候选”点名 file_segment_provider.py；本轮按 ADR-602 轮全量报告重排，file_segment_provider.py 以 18 行缺失居全仓之首，先收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-602 轮）显示 `src/backend/integration/file_segment_provider.py` 83%（139 句 / 18 缺失 / 10 未走完弧），为全仓 src/ 缺失最多。定向覆盖跑（`test_adr484_segment_provider_factory.py` + `test_adr489_ai_text_llm_port.py` + `test_adr556_src_gaps.py` + `test_ott_client.py` + `test_ott_text_provider_segments.py` + `test_ott_text_provider_entries.py`）复现完全一致的缺失清单：42, 46, 99-106, 113, 117->119, 132, 135-136, 138-139, 158, 180-181, 184。
- 缺口成因（本轮实测确认）：既有测试只走到小文件路径与 250 字大文件路径（ADR-484 工厂测试，阈值 100）：`_build_index` 从未跨越 10000 字间隔（99-106）、`_read_segment_from_file` 从未走到索引点之后（117->119、138-139）、从未读到 EOF（132、135-136）、从未走到缓存失败路（158、180-181、184）；`get_segment` 的两处守卫（42、46）从未被非法入参触发。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。全部缺失均为纯文件 I/O + 纯逻辑：tmp_path 真实文件 + 调小阈值（100）驱动大文件路径；`user_indexes_dir` 经 monkeypatch 隔离到 tmp_path；空索引早退直接调私有方法。
- 本轮缺口逐项（ADR-602 轮全量报告），按分支分组：
- get_segment 守卫：42（`start < 0 or length <= 0` 的 `return ""`）；46（小文件 `start >= len(self._text)` 的 `return ""`）。
- 索引构建：99-106（`_build_index` 跨越间隔时逐点记录估计字节偏移）。
- 文件取片：113（`_read_segment_from_file` 空索引早退）；117->119（`idx < 0` 钳制弧的假路，即 `idx >= 0`）；132（读到 EOF 的 `break`）；135-136（整块跳过）；138-139（部分跳过）。
- 索引缓存：158（`save_index_cache` 空索引早退）；180-181（`load_index_cache` 损坏 JSON 的 except）；184（`load_index_cache` 尺寸/mtime 不符的 `return False`）。

## 决定

1. **新测试 `tests/test_adr603_src_gaps.py` +16 则**，分 4 组：
- G get_segment 守卫 ×4：负 start（G1，42；变异 `or`→`and` 由此抓获）；length 为 0/负（G2，42）；start 取到/越过小文件尾（G3，46）；对照：start 在文件内、length 越界只截断（G4，47 的假路）。
- B 索引构建 ×3：25k ASCII 单块跨越两个间隔，索引点精确断言 `[(0,0),(10000,10000),(20000,20000)]`（B1，99-106）；150k ASCII 跨 64 KiB 原始块，16 个索引点精确断言、跨块取片正确（B2，99-106 多块路）；12000 字自然混合文本，锁定估计式当前输出 `(10000, 21666)` 与索引点上取片正确（B3，99-106 混合宽度路）。
- R 文件取片 ×5：空索引直接调私有方法（R1，113）；start 严格大于索引点，`idx >= 0` 弧 + 部分跳过（R2，117->119、138-139）；读到 EOF 只返尾部（R3，132）；start 取到/越过 total，整块跳过后 EOF（R4，135-136、132）；150k 文件带跳过跨块读取（R5，137、140-141）。
- C 索引缓存 ×4：空索引保存不写盘（C1，158）；损坏 JSON 载入 False（C2，180-181）；尺寸/mtime 不符载入 False（C3，184）；有效缓存往返恢复索引/编码/总字数与取片（C4，对照）。
2. **测试夹具**：`_cycling_text`（位置决定字符的 ASCII 文本，任意偏移可校验）；`_write` / `_large`（写 tmp 文件）；`_seed_cache`（隔离索引目录里留一份有效缓存，返回源文件/种子 provider/缓存文件）。
3. **覆盖率**：`file_segment_provider.py` 83%→100%（139 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 16 passed（0.58s，repo .venv）；venv-typetype 下同样 16 passed——两 venv 的 charset_normalizer 版本不同（3.4.7 / 3.5.2），B3 用自然混合文本规避了版本检测差异（见决策记录）。
- 定向覆盖跑（上述 6 个既有测试文件 + 本文件）实测 0 缺失、0 未走完弧，与全量报告一致。
- ruff check 全仓通过；ruff format --check 通过（目标测试文件经一次 format 整理）。
- 变异探针 `hidden_files/probe_adr603_src_gaps.py`：34 个，抓获 30，预期无操作 4，问题 0（日志 `hidden_files/probe_adr603_src_gaps.log`）。首轮 29/30，P22 漏网后补强 R5（取 70000 字迫使第二块续读，`remaining_skip` 未清零即多跳一字），复跑 30/30；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑）：10532 passed / 0 failed / 1 warning（上轮 10516 passed / 0 failed；总数 10532 = 10516 + 16 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：file_segment_provider.py 83%→100%（18→0 缺失、10→0 未走完弧）；src/ 整体 99%（113→95 缺失、57→47 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-602 轮相同）。

## 已知局限

- **混合宽度大文件的索引估计漂移（本轮实测发现，未修，另立修复轮次）**：`_build_index` 按块内均匀密度估算间隔点的字节偏移（`ratio = (chars_at_interval - char_count) / len(text)`），混合宽度内容下估计值与真实字节偏移有偏差，`_read_segment_from_file` 按估计值解码并按字符数跳过，取片内容随之平移。实测（12000 字自然混合文本，单块，真实 10000 字处字节偏移 21674，估计 21666，欠 8 字节）：`get_segment(10500, 5)` 返回 `text[10496:10501]`（平移 -4 字）；`get_segment(11995, 5)` 返回 `text[11991:11996]`（平移 -4 字）。更极端时估计值越过真实位置，跳过量耗尽末块，尾部内容直接读不到：合成文本 `"a"*10000 + "测"*2000`（12000 字）下 `get_segment(11995, 5)` 返回 `""`，而真实内容是 `"测"*5`（11111–11999 共 889 字不可达）。start 恰在索引点上时不受影响（二分用 1 元组键取到前一点，从文件头跳过）。默认阈值 100000 字，触发需大文件 + 混合宽度内容；纯 ASCII 文件估计精确，不受影响。修复方向（二选一，需另立 ADR 定夺）：建索引时按字符精确换算字节偏移（块内逐字编码长度求和），或取片时估计值只用作下界、解码后向前校准；本轮按 ADR-532 模式只加测试、不动生产代码，B3 只锁定估计式当前输出，不把漂移行为锁进测试。
- 各测试只锁分支逻辑，不覆盖真实大文件在磁盘上的读写性能（150k 字文件建索引与取片的耗时、64 KiB 块读的 I/O 次数）。
- `load_index_cache` 的尺寸/mtime 比对只以复制旧缓存到新哈希路径的方式驱动：缓存文件名本身由（路径，尺寸，mtime）哈希，单纯改源文件只会换一个缓存路径、命中“不存在”早退；本轮 C3 的复制法是唯一能走到 184 的路径。
- `_detect_encoding` 的 `result is None → "utf-8"` 回退（64 行）已由既有测试覆盖，本轮不重复锁定；不同 charset_normalizer 版本对同一文件的检测结果可能不同（B3 教训）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`file_segment_provider.py` 的 18 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。混合宽度估计漂移是本轮分类时新发现的真实行为偏差，另立修复轮次，不在本轮顺手改——修法涉及建索引算法取舍，需单独决策与回归测试。
- B2 教训（测试初版 15/16）：`get_total_chars()` 只计数、不建索引，断言 `_index` 前必须先调一次 `get_segment` 触发 `_ensure_loaded`。修正后 16/16。
- C3 教训（定向覆盖首轮 1 行残留）：缓存文件名由（路径，尺寸，mtime）哈希，种子缓存后直接改源文件尺寸，fresh provider 算出的是新哈希路径，`load_index_cache` 在 177 行“不存在”早退、根本走不到 184 行的尺寸比对。修正：把旧缓存文件复制到新哈希路径上再载入，才走到 184。凡缓存键含被测字段本身的测试，改被测字段前须先把缓存搬到新键上，否则测的是另一条早退路。
- `idx < 0` 钳制弧的成因（二分键的元组比较）：`bisect_right(self._index, (start,))` 用 1 元组键与 2 元组索引点比较，`(start,)` 恒小于 `(start, 任意)`，start 恰在索引点上时恒落到前一点、idx 恒为 -1；只有 start 严格大于某索引点才走 117->119 弧。R2 取 start=15000（索引点 10000 与 20000 之间）锁定本弧；B1 的 `get_segment(0, 5)` 锁定钳制真路（P12 `if False:` 由此抓获）。
- 预期无操作 4 项的论证（探针逐项核实为行为不可观测，非测试不足）：P13 `if idx < 0:`→`if True:`——钳制到 0 后从文件头解码并跳过 start 字恒得正确内容，只损失索引加速；P18 `remaining_skip -= len(text)`→`-= 0`——整块跳过只在解码块短于跳过量时触发，常规文件上短块恒为 EOF，下一读即停、返回值恒为空；P32 `length <= 0`→`length < 0`——length 为 0 时守卫与切片恒为空；P33 `start >= len`→`start > len`——仅在 start 等于 len 时分叉，两路恒为空。
- B3 文本选型教训（探针 venv 下初版 15/16）：合成文本 `"a"*10000 + "测"*2000` 在 venv-typetype 的 charset_normalizer 3.5.2 下被误判为 cp869（repo .venv 的 3.4.7 下判为 UTF-8），取片内容全错。修正：改用自然混合句重复文本，两版本均判为 UTF-8。凡依赖编码检测的测试，文本须取检测器版本间稳定的自然文本，不取高度均匀的合成文本。
- 探针锚点须带足上下文防同名误判（ADR-599/602 教训的续集）：`if not self._index:` 在 `_read_segment_from_file` 与 `save_index_cache` 各出现一次，锚点须带到下一行（`return ""` vs `return`）才唯一；`if not raw:` + `break` 在 `_build_index` 与 `_read_segment_from_file` 完全相同，锚点须带到 `if remaining_skip >= len(text):` 才唯一；`return ""` 全文件三处，锚点须带到上一行守卫条件。
- 下轮候选：优先修混合宽度估计漂移（本轮已知局限，取片正确性问题）；其后按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：wenlai_gateway.py 17 行、ott_client.py 10 行 + 17 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。
