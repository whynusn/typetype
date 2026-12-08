# ADR-553: 两处近失适配器剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：两处近失适配器剩余单点盲区目标测试收口（`tests/test_adr553_src_gaps.py` 新增 18 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-552（其“已知局限”点名下一处缺口为 63% 的 `upload_text_adapter.py` 与 40% 的 `font_adapter.py`，本轮收口这两处）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-552 轮，`hidden_files/coverage_adr552_src.txt`）显示 `src/` 整体 83%（19780 句、2960 缺失、5950 分支、510 未走完弧），其中两处适配器模块各剩数十行缺失行，全部可在进程内无网络收口：
- `presentation/adapters/upload_text_adapter.py` 63%（61 句 / 21 缺失 / 4 分支 / 1 未走完弧）：`upload` 的 to_local=False 弧（42->48）、`upload` 的 except（45-47 行）、`upload_from_file` 整方法（59-65 行）、`_do_upload_local_from_file` 整方法（95-109 行）。
- `presentation/adapters/font_adapter.py` 40%（44 句 / 25 缺失 / 4 分支）：`list_fonts`（28 行）、`_on_fonts_scoped`（32-42 行）、`loadFonts`（46-50 行）、`addFont`（54-59 行）、`removeFont`（63-74 行）。
- 选取理由：两处均为 ADR-552 已知局限点名的下一处缺口，缺口行数 21 + 25、语义成组（上传与字体两条本地 I/O 适配层），一次收口两处，符合 ADR-532 的做法。`font_adapter.py` 此前无任何直接测试（既有测试只在 QML 设置页场景中间接提及 FontAdapter），本文件为其首份直接测试；`upload_text_adapter.py` 既有 `tests/test_upload_text_adapter.py` 4 则只覆盖 `_do_upload_local` 与 `_safe_filename_part` 主路，本文件补齐其余三路。

## 决定

1. **新测试 `tests/test_adr553_src_gaps.py` +18 则**，分两组（upload_text_adapter 7 个测试函数；font_adapter 11 个测试函数）：
- upload to_local=False ×1：`upload(..., to_local=False, to_cloud=True)` 直接报 `(True, "上传成功", 0)`，不写文件、不改配置——to_cloud=True 入参锁定“云端参数已废弃、不触发任何云端行为”（42->48 弧）。
- upload 阳性对照 ×1：to_local=True 写文件、更新配置、发 configUpdated、报成功（43-44 行）；本文件自足的正对照，使探针 U3（`if to_local:` 改 `if False:`）可由本文件单独抓获，不依赖既有测试文件。
- upload 失败 ×1：monkeypatch `_do_upload_local` 抛 `RuntimeError("磁盘满了")`，报 `(False, "本地上传失败: 磁盘满了", 0)` 且仅此一条信号、不写文件（45-47 行）。
- upload_from_file 成功 ×1：源文件原样复制（中文 + 换行内容逐字比对）、配置项 key/label/local_path 三项断言、configUpdated 恰发一次、报成功（59-61、95-109 行；`update_text_source` 落盘由从磁盘重读配置验证）。
- upload_from_file to_local=False ×1：直接报成功，不复制（59->65 弧）。
- upload_from_file 失败 ×1：源文件不存在时 `shutil.copy2` 抛 FileNotFoundError，报失败且消息以 `"本地上传失败: "` 开头并含缺失路径、不写文件（62-64 行）。
- 回落文件名 ×1：标题 `"///"` 与 source_key `"..."` 清洗后均为空，回落 `untitled` / `custom`，文件名为 `custom_untitled.txt`（89 行 `or fallback`）。
- font list 直通 ×1：`list_fonts` 直返网关列表并计一次调用（28 行）。
- _on_fonts_scoped 映射 ×1：两条目（bundled 与非 bundled 各一）映射为 QML 字典，键 `name` / `filePath` / `fileName` / `isBundled` 逐项断言（32-42 行）。
- loadFonts 成功 ×1：调网关、映射并发 fontsLoaded，无失败信号（46-48 行）。
- loadFonts 空列表 ×1：发出 `[[]]`，不报错（空 comprehension 弧）。
- loadFonts 失败 ×1：网关抛错时发 fontsLoadFailed 并带异常原文（49-50 行）。
- addFont 成功 ×1：调网关 `add_font`、发 `(True, "字体添加成功")`、重载列表恰发一次 fontsLoaded（54-57 行）。
- addFont 失败 ×1：网关抛错时发 `(False, "不是字体文件")`，不重载（58-59 行）。
- removeFont 空名 ×1：直接发 `(False, "字体名称不能为空")`，网关 `remove_font` 一次不调（63-65 行）。
- removeFont 成功 ×1：网关回 True，发 `(True, "已删除字体: A")`、重载列表（67-70 行）。
- removeFont 不存在 ×1：网关回 False，发 `(False, "字体不存在: 不存在")`，不重载（71-72 行）。
- removeFont 失败 ×1：网关抛错时发 `(False, "删除失败")`（73-74 行）。
2. **桩网关**：`_StubFontGateway`（可控 list/add/remove 行为 + 调用记录），FontAdapter 构造不做类型校验，鸭子类型桩即可；QApp 沿用 ADR-552 同款模块级 autouse fixture。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr553_src_gaps.py` **18 passed**（首轮一次全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（22 则：新测试 18 则 + 既有 `test_upload_text_adapter.py` 4 则）后两模块全部 100%——`upload_text_adapter.py` 100%（61 句、0 缺失、0 未走完弧）、`font_adapter.py` 100%（44 句、0 缺失、0 未走完弧）；全量 `coverage --branch`（`hidden_files/coverage_adr553_full_run.log`，8610 passed / 0 failed）后两模块同样 100%；`src/` 整体 84%（19780 句、2914 缺失、5950 分支、509 未走完弧）。与 ADR-552 轮相比：缺失行 2960→2914（−46，恰为本轮收口的 21 + 25 行）、未走完弧 510→509（−1，42->48 弧）。
- 变异探针（`hidden_files/probe_adr553_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr553_src_gaps.log`）：
- 变异 **18 个：抓获 18，预期无操作 0，问题 0**。首轮即 18/18，无需补测试（与 ADR-552 首轮 44/46 需补两则不同：本轮的守卫均无重叠遮挡——`upload` 与 `upload_from_file` 的 `if to_local:` 各自由独立测试覆盖，`removeFont` 的空名守卫与网关调用由“网关零调用”断言直接区分）。
- 全量：**8610 passed / 0 failed**（上轮 8592/0，+18 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑（8610 passed）与无覆盖跑（8610 passed）结果一致；唯一 warning 为既有 tarfile DeprecationWarning（`tests/test_update_adapter.py::test_extract_tar_gz_happy_path`）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `src/` 整体仍约 84%：下一处缺口须以本轮全量覆盖表再选（如 62% 的 `app_paths.py` 42 行缺失、30% 的 `json_typing_history_store.py` 25 行缺失，另 `container.py` 62% 78 行缺失、`font_setup.py` 18% 40 行缺失）。
- `font_adapter.py` 的 `FontGateway` 桩为鸭子类型：若后续 `FontAdapter.__init__` 增加 `isinstance` 校验，桩需改为 `FontGateway` 子类或 MagicMock(spec=...)，测试文件内已用独立桩类，改动面限于本文件。
- `_safe_filename_part` 的 `or fallback` 分支只由回落文件名一则锁定：清洗链本身（`/`、`\`、`..`、非法字符、连续下划线、首尾剥离）已有既有测试覆盖，本文件不再重复。
