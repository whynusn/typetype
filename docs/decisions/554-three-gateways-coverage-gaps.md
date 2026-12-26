# ADR-554: 三处近失网关剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：三处近失网关剩余单点盲区目标测试收口（`tests/test_adr554_src_gaps.py` 新增 14 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-553（其“已知局限”点名下一处缺口为 62% 的 `app_paths.py`、30% 的 `json_typing_history_store.py`、62% 的 `container.py`、18% 的 `font_setup.py`；本轮改选三处同构的近失网关——行数更少、语义成组，见“选取理由”）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-553 轮，`hidden_files/coverage_adr553_src.txt`）显示 `src/` 整体 84%（19780 句、2914 缺失、5950 分支、509 未走完弧），其中三处应用层网关各剩 4–5 行缺失行，全部可在进程内无网络收口：
- `application/gateways/ziti_gateway.py` 64%（11 句 / 4 缺失 / 0 分支）：`__init__` 体（9 行）与三方法直通 return（12、15、18 行）全未覆盖。
- `application/gateways/font_gateway.py` 69%（13 句 / 4 缺失 / 0 分支）：四方法直通 return（12、15、18、21 行）全未覆盖；`__init__` 体已由既有测试间接触发。
- `application/gateways/trainer_gateway.py` 62%（13 句 / 5 缺失 / 0 分支）：`__init__` 体（9 行）与四方法直通 return（12、15、18、21 行）全未覆盖。
- 选取理由：三处均为纯转发网关（构造存仓储、方法原样转发参数并原样返回结果），缺口行数 4 + 4 + 5 = 13、语义成组（字提 / 字体 / 练单器三条应用层直通路径），一次收口三处，符合 ADR-532 的做法。三模块此前均无任何直接测试（既有测试只在适配器层用鸭子类型桩绕过网关），本文件为其首份直接测试。ADR-553 已知局限点名的四处（`app_paths.py` 42 行、`json_typing_history_store.py` 25 行、`container.py` 78 行、`font_setup.py` 40 行）缺口更大、语义更杂，留待后续轮次按同款模式逐处收口。

## 决定

1. **新测试 `tests/test_adr554_src_gaps.py` +14 则**，分三组（ziti 3 个测试函数；font 6 个测试函数；trainer 5 个测试函数）：
- ziti list 直通 ×1：`list_schemes` 原样返回桩列表（`is` 同一对象），调用记录恰一次（9、12 行）。
- ziti load 转发 ×1：`load_scheme("wubi")` 返回桩数据（冻结 dataclass 相等断言），调用记录参数恰为 `("load_scheme", "wubi")`（15 行）。
- ziti import 转发 ×1：`import_scheme("/tmp/wubi.txt")` 返回 `"wubi"`，调用记录参数恰为路径（18 行）。
- font list 直通 ×1：`list_fonts` 原样返回桩列表（`is` 同一对象），调用记录恰一次（12 行）。
- font get 路径 ×1：`get_font_path("A")` 返回 `"/fonts/A.ttf"`，调用记录参数恰为 `"A"`（15 行）。
- font get 缺失 ×1：`get_font_path("不存在")` 返回 `None`（桩 `dict.get` 缺省弧），调用记录参数恰为该名。
- font add 转发 ×1：`add_font("/tmp/B.ttf")` 返回桩条目（冻结 dataclass 相等断言），调用记录参数恰为路径（18 行）。
- font remove 真 ×1：桩回 True 时 `remove_font("A")` 返回 `True`（`is True`），调用记录恰一次（21 行）。
- font remove 假 ×1：桩回 False 时 `remove_font("A")` 返回 `False`（`is False`），调用记录恰一次。
- trainer list 直通 ×1：`list_trainers` 原样返回桩列表（`is` 同一对象），调用记录恰一次（9、12 行）。
- trainer load 转发 ×1：`load_lexicon("t1", 5)` 返回桩词库（冻结 dataclass 相等断言），调用记录参数恰为 `("load_lexicon", "t1", 5)`（15 行）。
- trainer save 转发 ×1：`save_current_segment("t1", 2)` 返回 `None`（`is None`），调用记录参数恰为 `("save_current_segment", "t1", 2)`（18 行）。
- trainer load 段号 ×1：`load_current_segment("t1")` 返回 `3`，调用记录参数恰为 `"t1"`（21 行）。
- trainer load 空 ×1：桩段号置 `None` 时 `load_current_segment("t1")` 返回 `None`（`is None`），调用记录参数恰为 `"t1"`。
2. **桩仓储**：`_StubZitiRepository` / `_StubFontRepository` / `_StubTrainerRepository`（可控返回值 + 调用记录列表），网关构造不做类型校验，鸭子类型桩即可；三网关均为纯 Python，无需 QApp。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr554_src_gaps.py` **14 passed**（首轮一次全过；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（14 则）后三模块全部 100%——`ziti_gateway.py` 100%（11 句、0 缺失、0 未走完弧）、`font_gateway.py` 100%（13 句、0 缺失、0 未走完弧）、`trainer_gateway.py` 100%（13 句、0 缺失、0 未走完弧）；全量 `coverage --branch`（`hidden_files/coverage_adr554_full_run.log`，8622 passed / 2 failed）后三模块同样 100%；`src/` 整体 84%（19780 句、2901 缺失、5950 分支、509 未走完弧）。与 ADR-553 轮相比：缺失行 2914→2901（−13，恰为本轮收口的 4 + 4 + 5 行）、未走完弧 509→509（±0，三网关均无分支）。
- 变异探针（`hidden_files/probe_adr554_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr554_src_gaps.log`）：
- 变异 **11 个：抓获 11，预期无操作 0，问题 0**。首轮即 11/11，无需补测试（与 ADR-553 同款：每处直通 return 均由“原样返回 + 调用记录参数”双断言锁定，`get_font_path` 的 None 弧与 `remove_font` 的 False 弧、`load_current_segment` 的 None 弧各自由独立测试覆盖，守卫无重叠遮挡）。
- 全量：**8624 passed / 0 failed**（上轮 8610/0，+14 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑与无覆盖跑结果一致——覆盖跑的 2 failed 均为 `test_adr480_adr_index_generator.py` 的索引测试（ADR 文档已落成、索引 regen 尚未执行时的预期中间态，见下）；唯一 warning 为既有 tarfile DeprecationWarning（`tests/test_update_adapter.py::test_extract_tar_gz_happy_path`）。
- 中途插曲：覆盖跑 2 failed（`test_generator_derives_repo_from_own_location`、`test_real_repo_index_is_current`）——因全量跑在索引 regen 之前，ADR-554 文档已存在而索引仍是 553 行；执行 `scripts/regen_adr_index.py --apply`（+1 行，verify OK）后补跑索引测试（test_adr480 + test_adr531 + 新测试 49 passed：24 + 25）确认索引同步，提交前无红。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/349/401/181/139/212 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `src/` 整体仍约 84%：下一处缺口须以本轮全量覆盖表再选（ADR-553 已知局限点名的四处仍在：62% 的 `app_paths.py` 42 行缺失、30% 的 `json_typing_history_store.py` 25 行缺失、62% 的 `container.py` 78 行缺失、18% 的 `font_setup.py` 40 行缺失）。
- 三网关的桩为鸭子类型：若后续任一网关 `__init__` 增加 `isinstance` 校验，桩需改为对应网关仓储协议的子类或 MagicMock(spec=...)，测试文件内已用独立桩类，改动面限于本文件。
- `font_gateway.py` 的 `__init__` 体（9 行）此前已由既有测试间接触发：本文件三组测试均构造网关，`__init__` 体由全部 14 则共同锁定。
