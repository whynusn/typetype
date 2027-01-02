# ADR-611: qt_async_executor.py / noop_char_stats_repository.py / load_trainer_segment_usecase.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：三文件剩余单点盲区目标测试收口（`tests/test_adr611_src_gaps.py` 新增 20 则）；生产代码零改动；QML 一字未动
> 前置：ADR-610（其全量报告点名三文件并列缺失最多，各 6 行）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-610 轮）显示三文件并列全仓 src/ 缺失最多（各 6 行）：
- `src/backend/integration/qt_async_executor.py` 60%（15 句 / 6 缺失 / 0 未走完弧）：16-17 `submit` 方法体、24-26 `_TaskRunnable.__init__`、29 `run` 方法体。
- `src/backend/integration/noop_char_stats_repository.py` 79%（29 句 / 6 缺失 / 0 未走完弧）：16 `get_batch`、24 `get_chars_by_sort`、27 `get_weakest_chars`、39 `get_dirty`、42 `mark_synced`、45 `replace_all`。
- `src/backend/application/usecases/load_trainer_segment_usecase.py` 65%（17 句 / 6 缺失 / 0 未走完弧）：20 `load_segment`、29 `current_segment`、32 `next_segment`、35 `previous_segment`、39 `set_segment`、42 `shuffle_current_group`。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。执行器走真实 `QThreadPool`（`test_worker_signal_delivery.py` 同款 `QCoreApplication` + `waitForDone`，`__init__` 的全局池早已被既有测试覆盖）；占位仓储是纯返回/无操作；用例是纯转发（假 service 记录调用、返回固定 `TrainerSegment`）。定向覆盖跑（三文件子集）实测三文件 0 缺失、0 未走完弧，与全量报告逐行一致。
- 本轮缺口逐项（ADR-610 轮全量报告），按文件分组：
- `qt_async_executor.py`：16-17（`submit` 内 `_TaskRunnable` 构造 + `start`）、24（`super().__init__()`）、25（`self._task = task`）、26（`setAutoDelete(True)`）、29（`run` 内 `self._task()`）。
- `noop_char_stats_repository.py`：16（`get_batch` 的 `return []`）、24（`get_chars_by_sort` 的 `return []`）、27（`get_weakest_chars` 的 `return []`）、39（`get_dirty` 的 `return []`）、42（`mark_synced` 的 `pass`）、45（`replace_all` 的 `pass`）。
- `load_trainer_segment_usecase.py`：20（`load_segment` 的 `load_trainer` 转发）、29/32/35（`current/next/previous_segment` 转发）、39（`set_segment` 转发）、42（`shuffle_current_group` 转发）。
- 附带（非报告缺口，子集自闭合所需直接锁）：执行器 `__init__` 持有全局池（A5）；占位仓储其余 8 个已覆盖方法（B8：`init_db`/`get`/`save`/`save_batch`/`get_all`/`add_daily_batch`/`get_daily_range`）；用例 `load_segment` 默认值 `full_shuffle=False`、`seed=None`（C2）。

## 决定

1. **新测试 `tests/test_adr611_src_gaps.py` +20 则**，分 3 组：
- A 执行器 ×5：A1 `_TaskRunnable` 直调 `run`（任务执行 + `autoDelete()` 为 True，24-26、29）；A2 `submit` 经真实全局池执行任务（`threading.Event` + `waitForDone` 双重等待，16-17）；A3 任务不在主线程执行（线程 id 与主线程不同，16-17 的异步语义）；A4 三次 `submit` 各执行一次（16-17）；A5 执行器持有 `QThreadPool.globalInstance()`（`__init__` 12 行直锁）。
- B 占位仓储 ×8：B1 `get_batch` → `[]`（16）；B2 `get_chars_by_sort` 默认参数 → `[]`（24）；B3 `get_chars_by_sort` 显式参数（`weighted` + 权重 + `n=5`）→ `[]`（24）；B4 `get_weakest_chars` → `[]`（27）；B5 `get_dirty` → `[]`（39）；B6 `mark_synced` 无操作返回 None（42）；B7 `replace_all` 无操作返回 None（45）；B8 其余已覆盖表面直锁（子集自闭合）。
- C 用例转发 ×7：C1 `load_segment` 全量转发（位置参数 `trainer_id` + `group_size`/`segment_index`/`full_shuffle`/`seed` 四关键字，原样返回同一对象，20）；C2 `load_segment` 默认值（`full_shuffle=False`、`seed=None`，20）；C3–C7 `current/next/previous_segment`、`set_segment(index)`、`shuffle_current_group` 各转发并原样返回（29/32/35/39/42）。
2. **测试夹具**：`_ensure_app`（`test_worker_signal_delivery.py` 同款，`QCoreApplication.instance()` 复用、缺失时新建）；`_FakeTrainerService` 记录 `(方法名, args, kwargs)` 三元组并返回固定 `TrainerSegment`；`_segment` 构造真实冻结 DTO。
3. **覆盖率**：`qt_async_executor.py` 60%→100%（15 句 / 0 缺失 / 0 未走完弧）；`noop_char_stats_repository.py` 79%→100%（29 句 / 0 缺失 / 0 未走完弧）；`load_trainer_segment_usecase.py` 65%→100%（17 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 20 passed；定向覆盖跑实测三文件 0 缺失、0 未走完弧；`--source` 用 `src`（ADR-608 教训：模块级 `--source` 不计量，须先删 `.coverage`）。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已按 `ruff format` 修后复查通过）。
- 变异探针 `hidden_files/probe_adr611_src_gaps.py`：20 个，抓获 20，预期无操作 0，问题 0（日志 `hidden_files/probe_adr611_src_gaps.log`）；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。初版 P07 锚点计数 0（漏了 `self,` 行），修正锚点后重跑 20/20。
- 探针后导入验证通过（`QtAsyncExecutor` / `NoopCharStatsRepository` / `LoadTrainerSegmentUseCase` 均可正常导入）；探针后目标测试重跑 20 passed（防 stale.pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。
- 全量（覆盖跑）：10703 passed / 0 failed / 1 warning（上轮 10683 passed / 0 failed；总数 10703 = 10683 + 20 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：qt_async_executor.py 60%→100%（6→0 缺失）；noop_char_stats_repository.py 79%→100%（6→0 缺失）；load_trainer_segment_usecase.py 65%→100%（6→0 缺失）；src/ 整体 99%（35→17 缺失、8→8 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-610 轮相同）。

## 已知局限

- 各测试只锁三文件自身的转发/返回/执行语义，不覆盖 `TrainerService` 的真实加载逻辑（既有 `test_trainer_service.py` 覆盖）与 QML 展示（既有 ui_probe 场景覆盖）。
- A2–A4 依赖真实线程池：任务用 `threading.Event`（5 秒超时）+ `waitForDone(5000)` 双重等待；超时即测试失败，不静默通过。
- `submit` 的任务若抛异常，异常发生在池线程内、不会回传到测试线程：本轮只断言正常执行路径；异常路径由 `BaseWorker` 的信号机制覆盖（`test_worker_signal_delivery.py`）。
- 下轮候选：按本轮全量报告 src/ 缺失最多者点名（ADR-610 轮报告的其余缺失：`text_load_worker.py` 4 行、`exception_handler.py` 3 行；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：三文件的缺失全部是“从未被驱动的方法体”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 三文件并列缺失最多（各 6 行）且同属“薄转发/占位”形态（执行器包装、空仓储、纯转发用例），本轮合并为一个 ADR 收口；下轮仍按全量报告缺失最多者点名。
- 探针 P07 初版锚点漏 `self,` 行（计数 0 被跳过、记问题 1）：多行签名的锚点必须逐行核对源码，不可凭记忆拼写；修正后重跑 20/20，问题归零。
- A3 的线程归属断言只锁“任务线程 ≠ 主线程”，不定序、不锁具体线程号；A4 的多任务断言用 `sorted` 比较，不锁执行顺序（池内并发无序）。
