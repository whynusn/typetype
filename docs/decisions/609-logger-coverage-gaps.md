# ADR-609: logger.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`logger.py` 剩余单点盲区目标测试收口（`tests/test_adr609_src_gaps.py` 新增 39 则）；生产代码零改动；QML 一字未动
> 前置：ADR-608（其全量报告点名 logger.py 9 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-608 轮）显示 `src/backend/utils/logger.py` 86%（88 句 / 9 缺失 / 6 未走完弧），为全仓 src/ 缺失最多。`_setup_logging` 正常路与 OSError 兜底、`_get_log_level` 具名级别路、`_qt_log_level` 的 Debug/Warning 两路、`_should_suppress_qt_message` 的 keymapper 压制路、`install_qt_message_handler` 首次安装路、`log_warning` 直通已有既有 `test_logger.py` 覆盖；缺口集中在七处：一是 `ColoredFormatter.format` 未着色弧（38->40，从未以 COLORS 之外的 levelname 调过 `format`）；二是 `_get_log_level` 的调试开关真路（47 行，`TYPETYPE_DEBUG` 命中 `{"1","true","yes","on"}` 从未发生）；三是 `_qt_log_level` 的 Info 路（101 行）与兜底 Error 路（104 行，`QtCriticalMsg`/`QtFatalMsg` 从未映射）；四是拦截器警告压制真路（120 行，`"Attempting to set another interceptor on"` 从未出现）；五是 `install_qt_message_handler` 已安装早退（135 行）；六是 `get_log_level()` 整方法（173-180 行）从未被调用；七是 `is_debug_enabled()`（185 行）从未被调用。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。`logger.py` 是纯 stdlib logging + Qt 消息类型映射层：环境变量经 `monkeypatch.setenv/delenv` 注入、`_get_log_level` 直接调用无需重载模块、Qt 消息类型直接构造 `QtMsgType` 枚举、`_qt_message_handler` 经注入的 `DummyLogger` 观测、`install` 已安装路经 `monkeypatch` 把模块内 `qInstallMessageHandler` 换成记录器（不发生真实安装）、全程不调 `_setup_logging`、不写盘、不联网、无平台分支。定向覆盖跑（本文件 + 既有 `test_logger.py`）实测 0 缺失、0 未走完弧，与全量报告逐行一致；另有 4 行（151/156/160/168，`log_debug`/`log_debug_enabled`/`log_info`/`log_error` 直通体）在两文件子集里未覆盖——全量里它们经生产路径被带到，属“无直接测试”而非报告缺口，本轮一并加直接锁。
- 本轮缺口逐项（ADR-608 轮全量报告），按方法分组：
- `ColoredFormatter.format`：38->40（levelname 不在 COLORS 时的直通弧）。
- `_get_log_level`：47（调试开关真路，46->47 未走完弧）。
- `_qt_log_level`：101（QtInfoMsg → INFO）、104（兜底 → ERROR，103->104 未走完弧）。
- `_should_suppress_qt_message`：120（拦截器警告压制真路，119->120 未走完弧）。
- `install_qt_message_handler`：135（已安装早退，134->135 未走完弧）。
- `get_log_level`：173-180（整方法未调用）。
- `is_debug_enabled`：185（未调用）。
- 附带（非报告缺口，无直接测试）：151（`log_debug` 体）、156（`log_debug_enabled` 体）、160（`log_info` 体）、168（`log_error` 体）。

## 决定

1. **新测试 `tests/test_adr609_src_gaps.py` +39 则**，分 8 组：
- A 着色格式器 ×2：A1 自定义级别记录（level 5，levelname `"Level 5"` 不在 COLORS）直通不着色、levelname 原样保留、消息在输出中（38->40）；A2 WARNING 记录着色为 `"\033[33mWARNING\033[0m"`、消息在输出中（锁死真路）。
- B `_get_log_level` ×14：B1 调试开关 6 值参数化（`"1"`/`"true"`/`"yes"`/`"on"`/`"TRUE"`/`" 1 "`，含大小写与空白归一化）均 → DEBUG，且调试开关压过 `TYPETYPE_LOG_LEVEL=error`；B2 具名级别 5 值参数化（debug/info/warning/error/`"INFO"`）映射；B3 未知级别名 `"verbose"` → WARNING 兜底；B4 调试开关胜过级别名；B5 两变量均无 → WARNING。
- C Qt 消息级别映射 ×7：C1 `_qt_log_level` 5 值参数化（Debug/Info/Warning → 对应级别，Critical/Fatal → ERROR 兜底）；C2 handler 接 QtInfoMsg 得 `(INFO, "[Qt:default] info message")`（无 category 上下文走 `"default"`）；C3 handler 接 QtCriticalMsg 得 `(ERROR, "[Qt:default] critical message")`。
- D 消息压制 ×3：D1 handler 接含 `"Attempting to set another interceptor on"` 的警告 → 零日志（120）；D2 `_should_suppress_qt_message` 对该消息真、对普通消息假；D3 handler 接 keymapper Mismatch 消息 → 零日志（与既有 `test_logger.py` 同行为、本文件内再锁一遍）。
- E `install` 已安装早退 ×1：`_qt_message_handler_installed=True` 时返回 `False`、模块内 `qInstallMessageHandler` 记录器零调用、标志位保持 `True`，finally 恢复原标志位（135）。
- F `get_log_level` ×5：真实 `logging.Logger` 按级别参数化（DEBUG/INFO/WARNING/ERROR → 对应名，CRITICAL → `"warning"` 兜底），经 `monkeypatch` 注入模块 `_logger`（173-180）。
- G `is_debug_enabled` ×2：DEBUG 级真实 logger → True、WARNING 级 → False（185）。
- H 向后兼容 `log_*` 直通 ×5：H1/H2/H3 记录器 logger 断言 `log_debug`/`log_info`/`log_error` 原样转发；H4 `log_debug_enabled` 按级别参数化（DEBUG → True、WARNING → False）。
2. **测试夹具**：`_DummyLogger`（记 `(level, message)`）与 `_RecordingLogger`（记 `(kind, message)`）均为本文件内简易替身；真实 `logging.Logger` 用 `adr609-probe-<level>` 命名隔离；`monkeypatch` 负责 `_logger` 与环境变量的恢复；`install` 测试沿用既有 `test_logger.py` 的保存/恢复形态。
3. **覆盖率**：`logger.py` 86%→100%（88 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 39 passed（与既有 `test_logger.py` 同跑 42 passed）；定向覆盖跑实测 0 缺失、0 未走完弧；`--source` 用 `src`（ADR-608 教训：模块级 `--source` 不计量，须先删 `.coverage`）。
- ruff check 全仓通过；ruff format --check 通过（880 files）。
- 变异探针 `hidden_files/probe_adr609_src_gaps.py`：16 个，抓获 16，预期无操作 0，问题 0（日志 `hidden_files/probe_adr609_src_gaps.log`）；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量（覆盖跑，660.31s）：10632 passed / 0 failed / 1 warning（上轮 10593 passed / 0 failed；总数 10632 = 10593 + 39 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：logger.py 86%→100%（9→0 缺失、6→0 未走完弧）；src/ 整体 99%（58→49 缺失、28→22 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-608 轮相同）。

## 已知局限

- 各测试只锁 `logger.py` 自身的路由、映射与格式化行为，不覆盖真实轮转文件写入与轮转（`RotatingFileHandler` 真实落盘只由既有 OSError 兜底测试间接覆盖；`_setup_logging` 本身不重测，属导入时行为）。
- `ColoredFormatter.format` 原地改写 `record.levelname` 是既有行为：同一记录重复格式化会双重着色，本轮只锁单次语义，不改实现。
- `get_log_level` / `is_debug_enabled` 读模块 `_logger` 的 effective level：测试用独立命名 logger 注入，不碰根 logger 级别。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：char_stat.py 7 行 + 7 未走完弧、char_daily_stat.py 7 行 + 7 未走完弧、qt_async_executor.py 6 行、noop_char_stats_repository.py 6 行、load_trainer_segment_usecase.py 6 行，均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`logger.py` 的缺失全部是“从未被驱动的分支与方法”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现——B1 锁死的调试开关拼写集与 D1 锁死的拦截器压制子串除外，已记入决定。
- H 组 4 行（151/156/160/168）不在 ADR-608 全量报告缺口内：全量里它们经生产路径被带到；本轮补直接测试是为让定向覆盖子集自闭合（两文件子集即 100%），并把向后兼容 API 的直通语义钉死，后轮定向覆盖不再依赖全量带到。
- E1 的 `qInstallMessageHandler` 记录器：模块以 `from PySide6.QtCore import ... qInstallMessageHandler` 引入，`monkeypatch.setattr(logger_module, "qInstallMessageHandler", ...)` 只换模块命名空间内的引用，不动 Qt 全局状态；已安装路本身不调用它，记录器零调用即证明无副作用。
- F/G/H4 用真实 `logging.Logger` 而不用 `MagicMock`：`getEffectiveLevel` / `isEnabledFor` 是级别派生行为，替身会把“级别映射”本身也替掉，断言就失去意义。
