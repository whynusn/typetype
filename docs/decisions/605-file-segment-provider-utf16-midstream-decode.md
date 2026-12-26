# ADR-605: 修复 file_segment_provider.py UTF-16/32 大文件取片崩溃与首块 BOM 索引偏移

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`file_segment_provider.py` UTF-16/32 大文件取片修复（`_midstream_codec` 按 BOM 定端序 + `_build_index` 首块跨度起点补 BOM + 索引缓存 version=3）；`tests/test_adr605_utf16_segment.py` 新增 10 则；`tests/test_adr604_mixed_width_drift.py` U1 断言与 V1 断言随行为修正更新（索引点 20000→20002、缓存版本 2→3）；QML 一字未动
> 前置：ADR-604（其“已知局限”点名 UTF-16 中途 seek 崩溃为下轮候选）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- ADR-604 已知局限：`_read_segment_from_file` 对检测为 utf-16 的大文件做中途 seek 后用 `utf-16` 流解码器解码，流首无 BOM 即抛错。本轮复现（旧代码，tmp 真实文件，12000 字自然混合文本 `这是中文句子，带数字123和English单词。`×500，`utf-16` 编码）：
  - `get_segment(10500, 5)` 抛 `UnicodeError: UTF-16 stream does not start with BOM`；`get_segment(0, 5)` 因 seek(0) 从 BOM 起解而不崩。触发条件：大文件（≥ small_file_threshold）+ 检测为裸 utf-16/utf-32 + 取片起点落在首索引点之后。
  - 同根第二处：只修解码器不够——`_build_index` 首块索引点偏小 bom_len 字节。首块解码文本的字节跨度自流首 BOM（utf-16 下 2 字节）之后起，旧公式按 `byte_pos - pending_len`（首块为 0）起算；utf-16 下索引点 (10000, 20000) 实为错值，正确值 20002（取片平移 1 字）。ADR-604 的 U1 断言锁的正是这个错值，本轮随行为修正同步更新。utf-32 同款（正确值 40004）。后续块的跨度起点不受流首 BOM 影响，公式不变。
- 分类结论（本轮实测）：**全部可修，无平台/网络残留**。两处缺陷均在 `_build_index` / `_read_segment_from_file` 内部；取片路径的二分查索引点 + 字符跳过逻辑本身正确，索引值一正、解码器一换即全对。

## 决定

1. **新增 `_midstream_codec()`：中途 seek 用显式端序解码器**。`_read_segment_from_file` 不再直接用检测编码建流解码器，改调本方法取 `(codec, bom_len)`：
   - 检测编码归一化（小写、`_`→`-`）后查 `_MIDSTREAM_BOM_CODECS` 表：`utf-16` → `((b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"))`；`utf-32` → `((b"\xff\xfe\x00\x00", "utf-32-le"), (b"\x00\x00\xfe\xff", "utf-32-be"))`；读文件首 4 字节，按 BOM 定端序，返回对应变体与 BOM 长度。
   - 显式端序编码（`utf-16-le/be`、`utf-32-le/be`，检测器对无 BOM 文件即报此类）不依赖 BOM，原样直通，`bom_len` 为 0；其余编码（utf-8 等）同样直通。
   - 无 BOM 的防御分支：检测为裸 utf-16/32 但文件无 BOM 时默认小端、`bom_len` 0（Python 的 `text.encode("utf-16")` 写 LE BOM，LE 是常见默认）。实际检测器对无 BOM 文件报显式端序编码，此分支正常走不到；裸 utf-16 无 BOM 的文件在 `_count_chars` 一侧就会因流解码器要求 BOM 而失败，到不了取片侧。
2. **首段 seek 手动跳过 BOM**：`byte_offset == 0` 时 `f.seek(byte_offset + bom_len)`，否则显式端序解码器不吃 BOM，解出的首字符会多一个 U+FEFF；`byte_offset > 0` 的索引点已越过 BOM，照旧 `f.seek(byte_offset)`。
3. **`_build_index` 首块跨度起点补 BOM**：引入 `span_start = byte_pos - pending_len + (bom_len if byte_pos == 0 else 0)`，`exact_byte = span_start + len(text[:prefix_chars].encode(...)) - bom_len`。首块（`byte_pos == 0`）解码器在流首吃掉 BOM（bom_len 字节，不产字符），跨度起点须再加 bom_len；后续块无此项，公式与 ADR-604 一致。utf-8（`bom_len` 0）与 utf-8-sig 均不受影响——后者检测器判为 `utf_8` 而非 `utf-8-sig`，BOM 留作首字符 U+FEFF，索引与取片在解码空间内自洽（ADR-604 已记录）。
4. **索引缓存升版至 v3**：工厂在 `create_file` 时自动载入并保存索引缓存（`segment_provider_factory.py:26-28`），v2 缓存里 BOM 文件的首块索引点是错值（(10000, 20000)），载入会静默取错片；不升版等于留一个静默错源。`save_index_cache` 写 `version: 3`；`load_index_cache` 的版本校验（`!= _INDEX_CACHE_VERSION` 拒载）不改，旧版一律拒载重建，旧缓存文件仍在磁盘上但永不再被载入。
5. **测试 `tests/test_adr605_utf16_segment.py` +10 则**，分 4 组：
   - L UTF-16 LE + BOM ×2：L1 12k 文本索引点 (10000, 20002) + 首段/中段/尾部取片正确（旧代码 `get_segment(10500, 5)` 必崩）；L2 约 149000 字自然混合大文本（含 astral 字符 😀🎉）全部索引点逐点精确 + 8 处定点取片（含 64 KiB 原始块边界 32767/32768 字处与跨块取片）。
   - B UTF-16 BE + BOM ×1：BOM 定端序为 utf-16-be，索引点同样 (10000, 20002)，取片正确。
   - E 无 BOM 显式端序 ×1：utf-16-be/le 无 BOM 文件直通原编码、`bom_len` 0，索引点 (10000, 20000)，取片正确。
   - T UTF-32 + BOM ×2：LE/BE 各一，索引点 (10000, 40004)，取片正确。
   - C `_midstream_codec` ×2：C1 五种编码/文件组合的返回值（LE/BE 的 utf-16/32 + utf-8 直通）；C2 猴补 `_detect_encoding` 返回裸 utf-16 的无 BOM 文件，回退值为 ("utf-16-le", 0)。
   - V 索引缓存升版 ×2：V1 改写 version=2 的缓存拒载、索引不恢复；V2 工厂遇 v2 缓存拒载后现场重建精确索引、取片正确。
   - 同步更新 `tests/test_adr604_mixed_width_drift.py`：U1 断言索引点 20000→20002（附 ADR-605 纠正说明）；V1 断言缓存版本 2→3（附升版说明）；其余 14 则不动。
6. **覆盖率**：`file_segment_provider.py` 保持 100%（新增的 BOM 表查表、`_midstream_codec` 三路返回、首段 seek 条件两路均有测试覆盖）。

## 验证

- 目标测试 10 passed（repo .venv）；ADR-604 文件 16 passed、ADR-603 文件与 ADR-484 文件合计 44 passed（四文件联跑）。
- 复现脚本（tmp 真实文件，修前/修后对照）：修前 `get_segment(10500, 5)` 抛 `UnicodeError: UTF-16 stream does not start with BOM`；修后 UTF-16 LE/BE + BOM、UTF-32 LE/BE + BOM、无 BOM 显式端序、UTF-8 七种文件全部取片正确；约 149000 字大文件索引点逐点精确（除 (0, 0) 哨兵点外均 == BOM 长度 + 前缀显式端序编码长度），64 KiB 边界与跨块取片正确。
- 定向覆盖跑（test_adr484 + test_adr603 + test_adr604 + 本文件，44 passed）实测 file_segment_provider.py 0 缺失、0 未走完弧，100%。
- ruff check 全仓通过；ruff format --check 通过（生产文件与新测试文件经一次 format 整理，含注释 `#` 后空格一处）。
- 变异探针 `hidden_files/probe_adr605_utf16_segment.py`：14 个，抓获 14，预期无操作 0，问题 0（日志 `hidden_files/probe_adr605_utf16_segment.log`）。探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验——锚点内字节转义用 `chr(92)` 拼接；P07/P08 初版锚点变量名误写 `byte_offset`，锚点计数 0 被探针自检拦下后纠正为 `byte_pos`）。
- 全量（覆盖跑，642.00s）：10552 passed / 0 failed / 1 warning（上轮 10542 passed / 0 failed；总数 10552 = 10542 + 10 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：file_segment_provider.py 100%（0 缺失、0 未走完弧）；src/ 整体 99%。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-603/604 轮相同）。

## 已知局限

- **BOM UTF-8 文件首字为 U+FEFF（既有，未修）**：检测器判为 `utf_8` 而非 `utf-8-sig`，解码器把 BOM 留作首字符；索引与取片在解码空间内自洽（公式含 BOM 字节），行为与修前一致，不属本轮口径（ADR-604 已记录）。
- **含非法字节的文件仍可能漂移（既有，未修）**：前缀重编码与原始字节互逆的前提是解码无损；`errors="replace"` 下非法字节解出的 U+FFFD 重编码为 3 字节（UTF-8），与原始 1 字节不等，索引点仍可能偏大。文件本身已损坏，属降级情形；合法文本（打字练习语料的正常情况）精确（ADR-604 已记录）。
- **裸 utf-16/32 无 BOM 文件在 `_count_chars` 一侧即失败（既有，未修）**：流解码器要求 BOM，`_count_chars` / `_build_index` 用裸编码从流首解码会抛 UnicodeError；实际检测器对无 BOM 文件报显式端序编码，走不到这条路。`_midstream_codec` 的无 BOM 回退分支只覆盖取片侧。
- 各测试只锁取片正确性，不覆盖真实大文件在磁盘上的读写性能。

## 决策记录

- 修法二选一（ADR-604 提出）：选“按文件首字节 BOM 定 endianness，用 utf-16-le/be 解码”——与 ADR-604 的决策记录一致；未选“取片时估计值只用作下界”类方案（本轮无估计值可言，崩溃点在解码器选型）。
- 首块 BOM 偏移与解码器崩溃同轮修：只换解码器不补索引，取片由崩溃变静默错位（实测 `get_segment(10500, 5)` 返回 `text[10499:10504]`，平移 -1 字）；两处同根（都源于流首 BOM 在“流”与“文件”两种坐标系里的双重身份），分开提交等于留一个静默错源。
- 索引缓存升版而非换哈希键：与 ADR-604 同款理由——缓存文件名由（路径，尺寸，mtime）哈希，同一文件改算法不换键；升版是最轻的失效方式，旧缓存拒载后现场重建即恢复，不删用户磁盘文件。
- ADR-604 U1 断言纠正：ADR-604 的 U1 只锁定了建索引一侧的输出值，未断言真实文件字节偏移，故测试本身在当时口径内无错，只有正文“精确”之说与数值 (10000, 20000) 是错的；本轮以 `2 + len(text[:10000].encode("utf-16-le"))` = 20002 为准，ADR-604 文件本身不改（历史记录），纠正在本 ADR 与更新后的 U1 断言里。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（ADR-604 轮全量报告：wenlai_gateway.py 17 行、ott_client.py 10 行 + 17 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。
