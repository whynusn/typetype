# ADR-555: 两处近失模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：两处近失模块剩余单点盲区目标测试收口（`tests/test_adr555_src_gaps.py` 新增 58 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-554（其“已知局限”点名下一处缺口为 62% 的 `app_paths.py`、30% 的 `json_typing_history_store.py`、62% 的 `container.py`、18% 的 `font_setup.py`；本轮收口前两处）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-554 轮，`hidden_files/coverage_adr554_src.txt`）显示 `src/` 整体 84%（19780 句、2901 缺失、5950 分支、509 未走完弧），其中两处模块缺口全部可在进程内无网络收口：
- `config/app_paths.py` 62%（129 句 / 42 缺失 / 9 未走完弧）：Windows 平台分支（19–22 行）、四处播种函数的默认源路径与不存在源返回 0（63、65、82、84、101、103、122–125 行）、ziti/trainer 的已存在跳过弧（92、111 行）、字体播种整函数（122–142 行）、四处路径函数（154、158、162、166 行）、高频字加载整函数（200–207 行）全未覆盖；既有 `tests/test_app_paths.py` 只覆盖 Darwin/Linux 主路径与 texts/ziti/trainer 的复制主流程。
- `integration/json_typing_history_store.py` 30%（38 句 / 25 缺失 / 0 未走完弧）：除 `def` 行（导入时执行）外，`__init__` 体（25 行）与 `load`/`save`/`_empty`/`_safe_int` 全部未覆盖——此前没有任何测试实例化过该存储，全仓只在 `file_segment_provider.py` 与 `upload_text_adapter.py` 中引用其类。
- 选取理由：两处均为 ADR-554 已知局限点名的下一处缺口，语义成组（应用路径解析 + 历史记录 JSON 存储），一次收口两处，符合 ADR-532 的做法。`container.py`（62%/78 行）与 `font_setup.py`（18%/40 行）缺口更大、语义更杂，留待后续轮次按同款模式逐处收口。

## 决定

1. **新测试 `tests/test_adr555_src_gaps.py` +58 则**，分两组（app_paths 38 则；json store 20 则）：
- app_paths 平台分支 ×8：Windows 有 APPDATA 时根目录取 `APPDATA/TypeType`（19–21 行）；Windows 无 APPDATA 时回落 `~/AppData/Roaming/TypeType`（22 行）；Windows 的 `user_data_dir` 即根目录（33 行 Windows 弧）；Linux 的 `user_data_dir` 为 `~/.local/share/typetype` 与 `user_config_dir` 为 `~/.config/typetype`（23、34 行）；`typing_history_path` / `slice_metrics_prefs_path` / `open_library_view_state_path` / `text_slice_progress_path` 字面量钉死（154、158、162、166 行）；`user_indexes_dir` / `registry_cache_dir`（170、174 行）；`user_ziti_dir` / `user_trainer_dir` / `user_fonts_dir` 目录名字面量钉死——播种测试只断言“落在 `user_*_dir()` 返回处”，目录名本身被改时测不出来（探针 A8/A9/A10 首轮漏网后补）。
- app_paths 播种函数 ×20：texts/ziti/trainer/fonts 各有“不存在源返回 0”（65、84、103、125 行）与“空源返回 0”（for 循环不进入弧）；texts/ziti/trainer/fonts 各有“默认源路径”测试（63、82、101、122–123 行，断言复制数等于仓库 `resources/` 下真实种子文件数、目标文件与源同名）；ziti/trainer/fonts 各有“已存在文件不覆盖”（92、111、133/139 行 continue 弧，断言用户内容保留、仅复制其余文件）；fonts“只复制 .ttf/.otf、忽略 .txt”（130–141 行）与“仅 .otf 时 .ttf 循环不进入”（空循环弧）。
- app_paths OTT 默认地址与高频字 ×6：`builtin_ott_repo_dir` 为仓库 `resources/ott-repo`（179 行）；`builtin_ott_repo_url` 为其 `ott-repo.json` 的 `file://` URI（184 行）；`default_ott_hub_url` 字面量钉死为 jsDelivr 地址（195 行）；`load_common_chars` 快乐路径返回 500 个不重复高频字（200–205 行，`前五百.txt` 为 GBK 编码）；`load_common_chars` 过滤弧——以桩 `read_text` 返回 `"a一b的c"` 断言只留 `["一", "的"]`（205 行过滤条件的 False 弧，真实文件全是 CJK 字、该弧在快乐路径走不到）；`load_common_chars` 读错返回 `[]`（206–207 行，以桩 `read_text` 抛 `OSError` 触发）。
- json store load ×15：缺文件返回空（28–29、57 行）；有效文件原样返回 version 与 records（30–32、35–43 行）；损坏 JSON 返回空（33–34 行 `JSONDecodeError` 弧）；路径为目录返回空（33–34 行 `OSError` 弧）；非 dict 返回空（35–36 行）；缺 records 返回空（37–39 行）；records 非 list 返回空（38–39 行）；缺 version 归一为 0（41、61–63 行）；字符串 version `"3"` 强制转为 3（61–63 行）；负 version 截断为 0（61–63 行）；浮点 version `2.7` 截断为 2（61–63 行）；`_safe_int` 直接参数化 9 组（61–64 行：None→0、`"bad"`→默认值、`[1]`→默认值、负数→0、整数原样、字符串数字、浮点截断、0、`""`→0）。
- json store save ×5：写 payload 并 round-trip（46–54 行，断言 version 被强制为 1、额外字段丢弃、中文原文写入、`.tmp` 文件不残留）；自动建父目录（46 行）；缺 records 默认 `[]`（49 行）；覆盖写（54 行 `replace`，断言旧内容消失）。
2. **平台桩**：沿用 `tests/test_app_paths.py` 的做法——`monkeypatch.setattr("src.backend.config.app_paths.platform.system", ...)` + `monkeypatch.setattr("src.backend.config.app_paths.Path.home", lambda: tmp_path)`；Windows 分支另以 `monkeypatch.setenv/delenv("APPDATA", ...)` 控制；`load_common_chars` 的两条异常路径以 `monkeypatch.setattr(Path, "read_text", ...)` 桩掉 `pathlib.Path.read_text`（monkeypatch 自动还原）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr555_src_gaps.py` **58 passed**（首轮 57 passed 后补 1 则目录名钉死测试；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（58 则 + 既有 `tests/test_app_paths.py` 10 则）后两模块全部 100%——`app_paths.py` 100%（129 句、0 缺失、0 未走完弧）、`json_typing_history_store.py` 100%（38 句、0 缺失、0 未走完弧）。
- 变异探针（`hidden_files/probe_adr555_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr555_src_gaps.log`）：
- 变异 **27 个：抓获 27，预期无操作 0，问题 0**。首轮 24/27：A8/A9/A10（`user_ziti_dir`/`user_trainer_dir`/`user_fonts_dir` 的目录名改 `"ziti2"`/`"trainer2"`/`"fonts2"`）漏网——播种测试的目标目录取自被测函数自身返回值，目录名改动后测试自洽；补 `test_user_ziti_trainer_fonts_dir_names` 以字面量钉死三处目录名后重跑 27/27（与 ADR-552 同款：探针先抓到测试的自洽盲区，补测试再重跑）。
- 全量：**8682 passed / 0 failed**（上轮 8624/0，+58 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：两模块 100%；`src/` 整体 84%（19780 句、2834 缺失、5950 分支、500 未走完弧）。与 ADR-554 轮相比：缺失行 2901→2834（−67，恰为本轮收口的 42 + 25 行）、未走完弧 509→500（−9，恰为 `app_paths.py` 的 9 条未走完弧）。
- 中途插曲：覆盖跑 2 failed（`test_adr480_adr_index_generator.py` 的 `test_generator_derives_repo_from_own_location`、`test_real_repo_index_is_current`）——因全量跑在索引 regen 之前，ADR-555 文档已存在而索引仍是 554 行的预期中间态；执行 `scripts/regen_adr_index.py --apply`（+1 行，verify OK）后补跑索引测试（test_adr480 + test_adr531 + 新测试 93 passed）确认索引同步，提交前无红。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/347/404/179/141/213 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `src/` 整体仍约 84%：下一处缺口须以本轮全量覆盖表再选（ADR-554 已知局限点名的两处仍在：62% 的 `container.py` 78 行缺失、18% 的 `font_setup.py` 40 行缺失）。
- `JsonTypingHistoryStore.load` 缺 version 时归一为 0 而非 `CURRENT_VERSION`：`_safe_int(None)` 得 `int(None or 0) = 0`，默认值参数只在 `TypeError`/`ValueError` 时生效。本轮只锁定既有语义，未改生产代码；若后续认为缺 version 应为 1，需另起 ADR 改 `_safe_int` 调用处并同步本测试。
- `load_common_chars` 的过滤弧依赖桩 `read_text`：真实 `前五百.txt` 全是 CJK 字，快乐路径走不到过滤 False 弧；`resources/texts` 内容变化时快乐路径的 500 字断言需同步更新。
- 播种默认源测试依赖仓库 `resources/` 真实种子文件：`resources/texts`、`resources/ziti`、`resources/trainer`、`resources/fonts` 增删种子文件时，复制数断言按 glob 实时计算，不会误报；但目标文件清单断言与源文件一一对应，源文件改名即测到。
