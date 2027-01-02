# ADR-559: runtime_config 第二段剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`runtime_config.py` 第二段（`load_from_file` / 迁移 / `_from_dict` 前段，448–860 行）剩余单点盲区目标测试收口（`tests/test_adr559_src_gaps.py` 新增 28 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-558（其“下轮候选”点名下一处缺口为 `runtime_config.py` 第二段，448–860 行，缺口约 60 行；本轮收口第二段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-558 轮，`hidden_files/coverage_adr558_src.txt`）显示 `src/` 整体 85%（19780 句、2600 缺失、5950 分支、448 未走完弧），其中 `config/runtime_config.py` 87%（911 句 / 105 缺失 / 53 未走完弧），第一段已收口后剩余缺失全部在 448 行之后；本轮只收第二段（448–860 行）。
- 第二段 = `load_from_file` / v1→v2 迁移 / `_merge_font_config` / `_write_migrated` / ensure 辅助 / `_ensure_config_sections` / `_from_dict` 前段，约 60 缺失行 + 5 未走完弧，全部可在进程内无网络收口：
- `load_from_file`（448、454–461、486->488、497->499）：无参走 `user_config_path()`（448 行）；损坏 JSON 回退默认并写回（454–461 行）；迁移后无须补种/修默认键时 elif 为假不再写回（486->488 弧）；干净 v2 占位清理后订阅非空时内层 if 为假直接写回（497->499 弧）。
- `_migrate_legacy_v1` / `_merge_font_config`（587、638–639、642、645）：text_sources 非 dict 条目跳过（587 行）；font_config.json 解析失败 / 不可读直接返回（638–639 行）；reader_font_path 非字符串 / 为空直接返回（642 行）；ui 非 dict 时重建（645 行）。
- `_write_migrated`（660->664、662–663、671–677、674->exit）：fcntl 为 None 时跳过加锁（660->664 弧）；lockf 抛错降级（662–663 行）；写回失败记错并清理 tmp（671–676 行）、清理失败也吞掉（676–677 行）；目标是目录时 tmp 从未创建、exists 假分支直出（674->exit 弧）。
- ensure 辅助（681、768–773）：已有订阅时 `_ensure_builtin_default_repo` 早退（681 行）；`ensure_user_config_exists` 目标不存在时建目录并写全新默认配置（768–773 行）。
- `_ensure_config_sections`（786–799、792->796、794–795、797–798、829–832、834–836、839–845、841->847、851->855、853–854、856–857）：损坏 JSON 用默认配置重建（786–799 行，重建写回时 fcntl 缺失跳锁 792->796 弧、锁失败降级 794–795 行、写失败吞掉 797–798 行）；text_sources 全非法换默认表（829–832 行）、部分非法只留合法条目（834–836 行）、默认键不在表里指向首个来源（839–840 行）、空表且缺默认键置空串（841–845 行）、空表但默认键合法时 elif 为假不写回（841->847 弧）；合并写回时 fcntl 缺失跳锁（851->855 弧）、锁失败降级（853–854 行）、写失败吞掉（856–857 行）。

## 决定

1. **新测试 `tests/test_adr559_src_gaps.py` +28 则**，分六组（load_from_file 4 则；迁移/font 折叠 5 则；_write_migrated 5 则；ensure 辅助 2 则；_ensure_config_sections 12 则）：
- load_from_file ×4：无参加载断言 `_config_path` 绑定的是 `user_config_path()` 返回的路径；损坏 JSON 加载后默认订阅 2 条、内置来源 5 组、默认键 `builtin_demo`，文件被重写为合法 v2；迁移后无补种/修键时断言文件仍是 `_write_migrated` 写回的迁移原文（无 `wenlai` 等全量段，证明不再 `_save_to_file`）；干净 v2 含 1 有效 + 1 example.org 订阅时断言占位被清、有效订阅保留且文件已写回。
- 迁移/font 折叠 ×5：text_sources 非 dict 条目跳过、其余保留；font_config.json 解析失败 / 是目录（OSError）时 `_merge_font_config` 不动 data；reader_font_path 为 123 与 `""` 时不动 data；ui 为非 dict 时重建为空 dict 再合入 `reader_font_path`。
- _write_migrated ×5：`fcntl=None` 时跳锁照常原子写回；`lockf` 抛 OSError 时降级照常写回；`os.replace` 失败时不抛错且 tmp 被清理、目标空文件仍在；`os.replace` 与 `os.unlink` 双双失败时仍不抛错（tmp 残留）；目标是目录时打开即失败、tmp 从未创建、exists 假分支直出。
- ensure 辅助 ×2：已有订阅时 `_ensure_builtin_default_repo` 不追加；目标不存在时 `ensure_user_config_exists` 建父目录并写全新默认配置（schema_version 2、含 builtin_demo）。
- _ensure_config_sections ×12：损坏 JSON 重建为默认配置；损坏且写回失败（目标是目录）两层异常都吞掉；损坏重建时 fcntl 缺失跳锁、锁失败降级；text_sources 全非法换默认表、部分非法只留合法条目并修默认键、默认键不在表里指向首个来源、空表且缺默认键置空串、空表但默认键合法时不写回（mtime 不变）；合并写回时 fcntl 缺失跳锁、锁失败降级、`open("w")` 抛 OSError 时不抛错且文件不动（`Path.open` 桩，只拦截目标文件的写模式；root 下 chmod 不可作写失败手段，见已知局限）。
2. **平台桩**：与 ADR-558 同款——`user_config_path` / `user_config_dir` / 模块级 `fcntl` 走 monkeypatch（用后自动还原）；`fcntl.lockf` / `os.replace` / `os.unlink` 走 monkeypatch 桩（只影响本测试进程内调用）；写失败用 `Path.open` 桩而不用 chmod（本机以 root 运行，444 权限拦不住写）；目录作目标是 OSError 的真实触发器（`read_text` / `open("w")` 在目录上都抛 `IsADirectoryError`）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr559_src_gaps.py` **28 passed**（首轮 24 则全过；定向覆盖补 4 则——674->exit、792->796、794–795、841->847 弧——后 28 则全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（28 则 + 既有 `tests/test_runtime_config.py` 80 则，共 108 则）后第二段 448–860 行 0 缺失；全量覆盖为准——`runtime_config.py` 87%→**93%**（911 句、47 缺失、39 未走完弧），缺失 −58、未走完弧 −14；剩余缺失只剩 fcntl 盲区 10–11 两行与第三段（884 行之后，`_from_dict` 后段 / 写盘与 repo 写操作段，留待后续 ADR 按段收口）。
- 变异探针（`hidden_files/probe_adr559_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr559_src_gaps.log`）：
- 变异 **24 个：抓获 20，预期无操作 4，问题 0**。首轮 20 抓获、1 未抓获（L4），定性为等价变异后重跑 20 抓获、4 预期无操作：L4 的占位清理后内层 if 与 `_ensure_builtin_default_repo` 自身的非空守卫重复，repos 非空时 True 分支进 ensure 也恒早退、与 False 分支结果完全相同（都只写回），该弧仅由覆盖率锁定；L9/L21/L24 的三处 `if fcntl is not None:` 取反在进程内不可观测（加锁 best-effort，except 明确降级，条件取反后写回结果不变），对应弧由覆盖率锁定（见已知局限）。
- 全量：**8844 passed / 0 failed**（上轮 8816/0，+28 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑与无覆盖跑结果一致；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 86%（19780 句、2542 缺失、434 未走完弧）。与 ADR-558 轮相比：缺失行 2600→2542（−58）、未走完弧 448→434（−14）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/344/409/178/147/214 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- 三处 `if fcntl is not None:`（660 / 792 / 851 行）的取反变异不可观测：加锁是 best-effort，`fcntl=None` 时 `None.lockf` 抛 AttributeError 也被同一 except 吞掉，写回结果不变；三处弧（660->664、792->796、851->855）由覆盖率锁定，只锁定、未改生产代码。
- v2 加载占位清理后的内层 if（497 行）与 `_ensure_builtin_default_repo` 的非空守卫重复：repos 非空时两分支结果完全相同；497->499 弧由覆盖率锁定，只锁定、未改生产代码。
- 本机以 root 运行：chmod 444 拦不住写，写失败测试改用 `Path.open` 桩（只拦截目标文件的写模式）与目录作目标两种真实触发器；桩在 monkeypatch 作用域内自动还原，不影响其他测试。

## 下轮候选

- `runtime_config.py` 第三段（`_from_dict` 后段 / 写盘与 repo 写操作段，884–1775 行，缺口约 45 行 + 未走完弧约 25）：`_from_dict` 各段非 dict 回退（884、903、924、950、962、974、986、996、1011、1023 行）与 `_save_to_file` 锁/合并/原子写分支（1400–1509 行）是两块大头，按段收口。
- 或 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
