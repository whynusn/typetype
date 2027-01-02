# ADR-608: ziti_adapter.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`ziti_adapter.py` 剩余单点盲区目标测试收口（`tests/test_adr608_src_gaps.py` 新增 6 则）；生产代码零改动；QML 一字未动
> 前置：ADR-607（其全量报告点名 ziti_adapter.py 10 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-607 轮）显示 `src/backend/presentation/adapters/ziti_adapter.py` 85%（77 句 / 10 缺失 / 2 未走完弧），为全仓 src/ 缺失最多。`loadSchemes` / `loadScheme` 成功路、`_on_scheme_loaded`、`setEnabled` 变值路、`get_hint` 非空路已有既有 `test_ziti_adapter.py` 覆盖；缺口集中在四处：一是 `_import_scheme` 直通（50 行）从未被直接调用；二是 `_on_scheme_imported`（56-58 行）从未被驱动——它是 `importScheme` 成功后的连锁重载入口；三是 `importScheme` 槽本身（85-91 行）成功与失败两路均未被驱动；四是两处防御分支的未走弧：`setEnabled` 同值早退（96 行，95->96）与 `get_hint("")` 空串早退（103 行，102->103）。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。`ZitiAdapter` 是纯 Qt 适配层，只依赖注入的 gateway 与 `ZitiWorker` / `start_worker`；测试沿用既有 `test_ziti_adapter.py` 的 `DummyThreadPool` 形态（worker 同步 `run()`），gateway 一律 `MagicMock`，无真实仓库、无文件写盘、无平台分支。定向覆盖跑（仅本文件 + 既有 `test_ziti_adapter.py`）实测 0 缺失、0 未走完弧，与全量报告逐行一致，无报告外追加行。
- 本轮缺口逐项（ADR-607 轮全量报告），按方法分组：
- `_import_scheme`：50（gateway 直通返回）。
- `_on_scheme_imported`：56-58（发 `schemeImported` + `loadSchemes()` + `loadScheme(name)` 连锁重载）。
- `importScheme`：85-91（建 worker、成功接 `_on_scheme_imported`、失败接 `schemeImportFailed`）。
- `setEnabled`：96（同值早退，95->96 未走完弧）。
- `get_hint`：103（空串早退，102->103 未走完弧）。

## 决定

1. **新测试 `tests/test_adr608_src_gaps.py` +6 则**，分 6 组：
- A `_import_scheme` 直通 ×1：gateway 返回 `"小鹤"` 时原样返回，且恰好以同一路径调用一次（A1，50）。
- B `_on_scheme_imported` ×1：直接调用时 `schemeImported` 恰好发出 `"小鹤"`、恰好入队 2 个 worker；依次跑完后 `schemesLoaded` 得 `[{"name": "小鹤", "entryCount": 2}]`、`schemeLoaded` 得 `[("小鹤", 2)]`、`current_scheme` 为 `"小鹤"`，且 `list_schemes` / `load_scheme("小鹤")` 各恰好调用一次（B1，56-58）。
- C `importScheme` 成功路 ×1：`import_scheme` 返回 `"小鹤"`，跑导入 worker 后 `schemeImported` 发出、`schemeImportFailed` 为空、恰好再入队 2 个连锁 worker；跑完后 `schemeLoaded` 得 `[("小鹤", 2)]`，`import_scheme` 恰好以源路径调用一次（C1，85-91 成功弧）。
- D `importScheme` 失败路 ×1：`import_scheme` 抛 `RuntimeError("boom")`，跑 worker 后 `schemeImportFailed` 恰好收到 `"导入字提示方案失败：boom"`（`BaseWorker.run` 经 `GlobalExceptionHandler.handle` 取 `str(exc)`、前缀拼接），`schemeImported` 为空、无连锁 worker 入队（D1，85-91 失败弧）。
- E `setEnabled` 同值早退 ×1：初值 `False` 时 `setEnabled(False)` 不发信号；`setEnabled(True)` 发一次、再调 `setEnabled(True)` 仍一次；`setEnabled(False)` 后共两次（E1，96）。
- F `get_hint` 空串早退 ×1：载入方案后 `get_hint("")` 返回 `""`，`get_hint("一二")` 取首字返回 `"yi"`（锁死 `char[0]` 语义），`loaded_count` 为 2（F1，103）。
2. **测试夹具**：`_build_adapter()` 与 `_scheme_data()` 沿用既有 `test_ziti_adapter.py` 的构造形态（`DummyThreadPool` 记 `started_workers`，`ZitiScheme("小鹤", 2)` + hints `{"一": "yi", "二": "er"}`）；信号一律用列表收集断言，不依赖 Qt 事件循环。
3. **覆盖率**：`ziti_adapter.py` 85%→100%（77 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 6 passed（与既有 `test_ziti_adapter.py` 同跑 9 passed）；定向覆盖跑实测 0 缺失、0 未走完弧；`--source` 须用 `src`（模块级 `--source=src.backend.presentation.adapters.ziti_adapter` 不计量，系首轮误用、已纠正，见决策记录）。
- ruff check 全仓通过；ruff format --check 通过。
- 变异探针 `hidden_files/probe_adr608_src_gaps.py`：11 个，抓获 11，预期无操作 0，问题 0（日志 `hidden_files/probe_adr608_src_gaps.log`）。探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑，815.67s）：10593 passed / 0 failed / 1 warning（上轮 10587 passed / 0 failed；总数 10593 = 10587 + 6 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：ziti_adapter.py 85%→100%（10→0 缺失、2→0 未走完弧）；src/ 整体 99%（58 缺失、28 未走完弧，上轮 68 缺失、30 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-607 轮相同）。

## 已知局限

- 各测试只锁 `ZitiAdapter` 的信号路由与 worker 连锁逻辑，不覆盖真实字提示仓库的读写（gateway 均为替身）；`ZitiWorker` / `BaseWorker` 的线程投递语义由既有 worker 测试覆盖，本轮只同步 `run()` 驱动。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：logger.py 9 行 + 6 未走完弧、char_stat.py 7 行 + 7 未走完弧、char_daily_stat.py 7 行 + 7 未走完弧，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`ziti_adapter.py` 的缺失全部是“从未被驱动的槽与回调弧”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——D1 锁死的失败消息前缀与 B1/C1 锁死的连锁重载除外，已记入决定。
- 定向覆盖 `--source` 取值教训：首轮用 `--source=src.backend.presentation.adapters.ziti_adapter` 时报告仍显示旧的 10 行缺失（源规格未计量、疑似复用旧 `.coverage`）；删 `.coverage` 后改 `--source=src` 重跑，实测 0 缺失、100%。后轮定向覆盖一律用 `--source=src` + 先删 `.coverage`。
- D1 的失败消息断言取全量 `"导入字提示方案失败：boom"`：`GlobalExceptionHandler.handle(RuntimeError)` 走 `str(exc)` 通路，无映射表项；若后人把 `RuntimeError` 纳入映射表，该断言会第一时间报出。
