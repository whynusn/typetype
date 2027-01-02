# ADR-595: file_local_article_repository.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`file_local_article_repository.py` 剩余单点盲区目标测试收口（`tests/test_adr595_src_gaps.py` 新增 34 则）；生产代码零改动；QML 一字未动
> 前置：ADR-594（其“下轮候选”点名 file_local_article_repository.py 38 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-594 轮）显示 `src/backend/integration/file_local_article_repository.py` 72%（168 句 / 38 缺失 / 14 未走完弧），为全仓 src/ 缺失最多。既有测试（`tests/test_local_article_repository.py`，11 则）只覆盖了列表扫描/符号链接过滤/损坏文件跳过/UTF-8 与 GB18030 解码/单块分片/进度保存与损坏进度忽略；`delete_article` 与 `rename_article` 两个整方法从未被调用，`_read_article_segment` 的多块分片路径、`resolve_article_path`、未知 id 守卫与 `_read_progress` 的非 dict JSON 从未被驱动。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。多块分片用 200_000 字 ASCII 长文驱动（`_iter_text_file` 每块 65_536 字，位置可验证：`content[i] == str(i % 10)`）；查无此文件一侧经 `monkeypatch` 替换 `_path_for_article_id` 返回幽灵路径锁定；`_read_article_segment` 的防御性 break（`remaining_take <= 0`，私有方法 length=0）只能直接调用私有方法才走到，见“已知局限”。
- 本轮缺口逐项（ADR-594 轮全量报告），按函数分组：
- `__init__`：29->exit（`bundled_source_dir` 存在但 `src.exists()` 为假一侧）。
- `get_article`：44（未知 id 抛 `FileNotFoundError`）。
- `load_article_segment`：56（未知 id 抛错）、58（`start < 0 or length <= 0` 返回 `""`）。
- `count_article_chars`：64（未知 id 抛错）。
- `load_current_segment`：83（`current_segment` 非 int 返回 `None`）。
- `make_article_id`：91（slug 为空回退 `"article"`）。
- `_article_paths`：96（目录不存在返回 `[]`）。
- `resolve_article_path`：128-131（未知 id / 文件已删返回 `None`，成功返回解析路径）。
- `_read_article_segment`：143->156（零块循环：空文件）、145-146（整块跳过）、147->150（`remaining_skip` 为假一侧：恰在块边界）、151（`remaining_take <= 0` 的防御性 break）、154->143（take 跨块未耗尽）。
- `delete_article`：185-196（整方法从未被调用）。
- `rename_article`：199-217（整方法从未被调用）。
- `_read_progress`：228（进度文件 JSON 非 dict 返回 `{}`）。
- 定向覆盖跑（仅本文件 + 既有本地文库测试）实测 0 缺失，与全量报告一致，无报告外追加行。

## 决定

1. **新测试 `tests/test_adr595_src_gaps.py` +34 则**，分 10 组：
- A `__init__ bundled` ×2：不存在的 bundled 目录留空且列表正常（A1，29->exit）；存在的 bundled 目录按名打 `is_bundled`（A2）。
- B 未知 id 抛错 ×3：`get_article`（B1，44）、`load_article_segment`（B2，56）、`count_article_chars`（B3，64）；`load_article_content` 的同款守卫既有测试已覆盖，不重复。
- C 分片守卫与空文件/越界 ×4：`start < 0`（C1）、`length <= 0` 两路（C2，58）、空文件零块循环（C3，143->156）、`start` 越过 EOF（C4，全部块跳过后返回 `""`）。
- D 多块分片 ×5：`start=70_000` 整块跳过 + 块内偏置（D1，145-146/147-149）；`length=100_000` 跨块耗尽（D2，154->143 与 154-155 break）；`start=65_536` 恰在块边界（D3，147->150）；私有方法 `length=0` 走防御性 break（D4，151）；尾段跨最后一块边界、take 未耗尽即循环结束（D5）。
- E `resolve_article_path` ×3：未知 id（E1）、成功返回解析路径（E2）、`_path_for_article_id` 替身返回幽灵路径（E3，`not path.exists()` 一侧）。
- F `load_current_segment` ×3：保存后读回 int 正向对照（F0）；`current_segment` 为字符串返回 `None`（F1，83）；进度文件 JSON 为数组返回 `None`（F2，228）。
- G `make_article_id` ×2：`"!!!.txt"` 空 slug 回退 `article-<12 位摘要>`（G1，91）；大小写与空格 slug 归一化 + 摘要精确值（G2）。
- H `_article_paths` ×2：目录不存在返回 `[]` 且列表为空（H1，96）；深度优先排序（子目录文件排在顶层文件之后，H2）。
- I `delete_article` ×4：未知 id（I1）；无进度删文件（I2）；有进度删条目并重写进度文件为空对象（I3）；幽灵路径返回 `False`（I4）。
- J `rename_article` ×6：未知 id（J1）；目标已存在拒绝且两文件完好（J2）；同名改名成功（J3，`new_path != path` 为假一侧）；无进度改名移文件（J4）；有进度改名迁移条目（J5，见“已知局限”）；幽灵路径返回 `False`（J6）。
2. **测试夹具**：`_big_content()` 生成 200_000 字位置可验证长文；`_write_article()` 写文件并建父目录；幽灵路径三处（E3/I4/J6）经 `monkeypatch.setattr` 替换 `_path_for_article_id`；D4 直接调用私有方法 `_read_article_segment`（公共入口的 `length <= 0` 守卫会提前返回，见“已知局限”）。
3. **覆盖率**：`file_local_article_repository.py` 72%→100%（168 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 34 passed（0.49s；`test_local_article_repository.py` 既有 11 则同跑 45 passed）。
- ruff check 与 format --check 全过（目标测试文件经 `ruff format` 一次整理后复跑仍 34 passed）。
- 变异探针 `hidden_files/probe_adr595_src_gaps.py`：32 个，抓获 30，预期无操作 2，问题 0（日志 `hidden_files/probe_adr595_src_gaps.log`）。P28/P29（`_read_article_segment` 两处 `remaining_take <= 0` 的 break）为防御性等价变异：take 耗尽后继续循环只会追加空串，下一轮必在另一处 break 停下，返回值恒等，测试理应不抓获——探针脚本以 `EXPECTED_NOOP` 显式登记，复跑 30/30 + 2/2。首轮 29/30 + 1 问题：P03 锚点漏了 `load_article_segment` 守卫与返回之间的 `start/length` 守卫行（`count=0`），补全锚点后复跑 30/30。探针全程恢复校验：文件哈希与变异前一致，生产代码零改动。
- 探针脚本本身的教训：首版 P06/P30/L323-324 的反斜杠转义写错导致 `SyntaxError`（`\"\"` 在三引号串尾多出一个悬空引号；`\u` 与 `\n` 的字面量被多写了一层转义）；已改为无反斜杠写法（`chr(10)`/`chr(34)` 拼接、P30 改锚 `.strip("-").lower()`、日志 join 走 `chr(10)`），并以 `py_compile` + 全文件反斜杠计数 0 校验。
- 全量（覆盖跑）：10357 passed / 0 failed（上轮 10323，+34 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：file_local_article_repository.py 72%→100%（38→0 缺失、14→0 未走完弧）；src/ 整体 98%（338→300 缺失、110→96 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-594 轮相同；14 警告为既有 skills 缺状态标记等）。

## 已知局限

- `rename_article` 改名后进度值丢失是既有行为（J5 锁定）：先 `del progress[article_id]` 再 `progress.get(article_id, {})`，新 id 的进度值恒为 `{}`，原保存的段落号在改名后丢失；本轮只锁行为、不改实现，修复留后续轮次。
- `_read_article_segment` 的 `remaining_take <= 0` 防御性 break（151 行）只能直接调用私有方法（`length=0`）才走到：公共入口 `load_article_segment` 的 `length <= 0` 守卫会提前返回 `""`；真实文件迭代器永不产出空块，故该 break 在公共路径上不可达（探针 P28/P29 同款等价性已验证）。
- `delete_article`/`rename_article` 的 `not path.exists()` 一侧以 `_path_for_article_id` 替身返回幽灵路径锁定；真实“查到后文件被外部删除”的竞态时序不在本文件口径内。
- 各测试只锁 `file_local_article_repository.py` 的分支逻辑，不覆盖真实大文件的磁盘 I/O 性能（200_000 字长文在 tmpfs 上驱动，64 KiB 分块路径与真实文件一致）与 GB18030 大文件的多块分片（编码检测路径由既有 GB18030 测试覆盖）。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-595 轮：regex_worker.py 37 行、wenlai_provider.py 32 行，均需先分类可测与平台/网络残留）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`file_local_article_repository.py` 的 38 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——J5 锁死的改名进度丢失除外，已记入已知局限。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 既有本地文库测试）实测 0 缺失，与全量报告一致，无报告外追加行。
- 多块分片不用 `monkeypatch` 伪造块大小：200_000 字真实文件天然产出 4 块（65_536/65_536/65_536/3_392），块边界、跨块 take、块内偏置三路一次覆盖；`_iter_text_file` 的 64 KiB 读块是实现常量，测试只依赖“块数 ≥ 3”这一公开行为，不锁具体块大小数值。
