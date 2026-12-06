# ADR-598: file_font_repository.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`file_font_repository.py` 剩余单点盲区目标测试收口（`tests/test_adr598_src_gaps.py` 新增 23 则）；生产代码零改动；QML 一字未动
> 前置：ADR-597（其“下轮候选”点名 source_status_store.py / smart_router.py / wenlai_gateway.py；本轮按 ADR-597 轮全量报告重排，file_font_repository.py 以 32 行缺失居全仓之首，先收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-597 轮）显示 `src/backend/integration/file_font_repository.py` 27%（51 句 / 32 缺失 / 2 未走完弧），为全仓 src/ 缺失最多。既有测试从未直接驱动该模块（`font_adapter` 层只以构造时传入真实 bundled_dir 的方式走过 `__init__` 的真值分支）；`list_fonts` / `_scan_dir` 整方法、`get_font_path` 整方法、`add_font` 整方法、`remove_font` 整方法从未被调用。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。`FileFontRepository` 只依赖 `pathlib` / `shutil.copy2` 与注入的目录路径（`log_info` 写 `~/.typetype/app.log`，既有测试已常态触发），全部以 `tmp_path` 真实文件系统驱动，无真实网络、无 Qt 调用、无平台分支。定向覆盖跑（仅本文件 + 目标测试）复现了与全量报告完全一致的缺失清单（32 行，含 29->exit、31->exit 两条未走完弧），无报告外追加行。
- 本轮缺口逐项（ADR-597 轮全量报告），按函数分组：
- `__init__`：29->exit（`bundled_dir` 缺省的未走完弧）、31->exit（`bundled_dir` 不存在的未走完弧）。
- `list_fonts`：39（整方法）。
- `get_font_path`：42-45（整方法）。
- `add_font`：48-61（整方法，含三类拒绝与复制成功）。
- `remove_font`：71-78（整方法）。
- `_scan_dir`：81-94（整方法，含目录不存在、非字体跳过、子目录跳过、大小写后缀、bundled 标记）。
- 另补一条报告未列为缺失、但分支未锁死的默认：`remove_font` 的 `path.exists()` 假一侧（扫描与 unlink 之间文件已消失的守卫），以 E3 锁死。

## 决定

1. **新测试 `tests/test_adr598_src_gaps.py` +23 则**，分 5 组：
- A `__init__` 与 bundled 扫描 ×4：无 bundled_dir（A1，29->exit）；bundled_dir 不存在（A2，31->exit）；bundled_dir 只收 `.ttf`/`.otf`（大小写不敏感）、跳过 `.txt` 与子目录（A3，32-36）；bundled_dir 传字符串亦可、命中条目标记 `is_bundled`（A4，91）。
- B `_scan_dir` / `list_fonts` ×5：用户目录不存在（B1，81-82）；空目录（B2）；混合目录按名排序、跳过 `.txt`/无后缀/子目录、字段齐全（B3，84-94）；大写 `.TTF`（B4，85）；`.otf`（B5，85）。
- C `get_font_path` ×3：命中第二条（C1，42-44）；未知名（C2，45）；空目录（C3，42->45）。
- D `add_font` ×7：复制成功并自动建用户目录、内容与返回字段齐全（D1，48-66）；源不存在（D2，49-50）；源是目录（D3，49-50）；`.txt`（D4，51-52）；无后缀（D5，51-52）；目标已存在（D6，56-57）；大写 `.TTF` 接受（D7，51）。
- E `remove_font` ×4：删除成功、他文件不受影响（E1，71-77）；未知名（E2，78）；扫描后文件已消失的守卫（E3，74 假一侧）；空目录（E4，78）。
2. **测试夹具**：`_make_font()` 在 `tmp_path` 下写真实字体文件（内容为 `fake-font` 标记字节）；`_repo()` 构造仓储；E3 以 `pathlib.Path` 的子类替身覆盖模块内 `Path` 名、仅对字体后缀的 `exists()` 报 False，模拟扫描与 unlink 之间的文件消失（`_scan_dir` 的 `directory.exists()` 与 `is_file()` 不受影响，因目录无字体后缀）。
3. **覆盖率**：`file_font_repository.py` 27%→100%（51 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 23 passed（0.41s）；定向覆盖跑实测 0 缺失，与全量报告一致，无报告外追加行。
- ruff check 与 format --check 全仓通过（目标测试文件一次成型，无需整理）。
- 变异探针 `hidden_files/probe_adr598_src_gaps.py`：28 个，抓获 28，预期无操作 0，问题 0（日志 `hidden_files/probe_adr598_src_gaps.log`）。首轮 28/28 中 P26 以 exit=2 抓获：替换在集合推导式过滤条件后多带了一个冒号导致 SyntaxError，属语法级抓获而非行为级；修正锚点（去掉冒号）后复跑 28/28 均为 exit=1 行为级抓获；探针全程恢复校验哈希一致。探针脚本本身无反斜杠（`py_compile` + 反斜杠计数 0 校验，AGENTS.md 教训）。
- 全量（覆盖跑，656.51s）：10447 passed / 2 failed / 1 warning（上轮 10426 passed / 0 failed；总数 10449 = 10426 + 23 新增，吻合）。2 failed 均为 `tests/test_adr480_adr_index_generator.py` 的索引时效性检查（`test_generator_derives_repo_from_own_location`、`test_real_repo_index_is_current`）：该两则在全量早期执行时 ADR 索引尚未 `--apply`（本轮先启全量、后补 `--apply` 的排序失误），`--check` 当时报新行 1 条；`--apply` 后 `--check` 0 差异、该文件复跑 10 passed。compare_full_run.py 新增失败 2，均为已证伪的时序 artifact，非回归；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：file_font_repository.py 27%→100%（32→0 缺失、2→0 未走完弧）；src/ 整体 99%（231→199 缺失、74→72 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-597 轮相同）。

## 已知局限

- 各测试只锁 `file_font_repository.py` 的分支逻辑，不覆盖真实字体在 Qt 侧的注册与 family name 解析（按模块 docstring，那是上层 Adapter 在主线程的职责，不在本轮口径内）。
- `log_info` 的日志落盘（`~/.typetype/app.log`）不在断言口径内；既有测试已常态触发，无新增写操作。
- E3 的“文件已消失”守卫以 `Path` 子类替身模拟竞态窗口，不是真实并发删除；真实竞态仍由 `exists()` 检查本身兜底。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（ADR-597 轮报告：secure_storage.py 23 行、source_status_store.py 22 行、api_client.py 21 行、smart_router.py 20 行、file_segment_provider.py 18 行、wenlai_gateway.py 17 行，均需先分类可测与平台/网络残留）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`file_font_repository.py` 的 32 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——E3 锁死的 `path.exists()` 假一侧除外，已记入决定。
- 缺失清单以实测为准、不以报告清单为限（ADR-592 H2 同款结论）：本轮定向覆盖跑（仅本文件 + 目标测试）实测 32 行缺失，与全量报告一致，无报告外追加行；E3 是报告清单之外、人工走查发现的未锁死分支，同样收口。
- 变异锚点在推导式过滤条件内不得带冒号（P26 教训）：集合推导式的 `if` 过滤条件没有冒号，`if False:` 替换会把文件改成 SyntaxError、探针以 exit=2 抓获；行为级探针的替换文本必须保持原语法形态。
- 候选排序以最新全量报告为准（ADR-597“下轮候选”点名的三文件仍在榜上，但本轮实测 file_font_repository.py 缺失更多，优先收口）；候选仍需先分类可测与平台/网络残留。
- 索引 `--apply` 必须在全量跑之前完成（本轮教训）：先启全量、后补 `--apply`，导致 `test_adr480` 两则在全量早期因索引滞后而失败，虽事后证伪，仍多花一次复跑；下轮先 `--apply` 再启全量。
