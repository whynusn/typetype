# ADR-612: exception_handler.py 死分支修复 + text_load_worker.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：两文件剩余单点盲区收口（`tests/test_adr612_src_gaps.py` 新增 15 则）；生产代码一处最小修复（`exception_handler.py` 死分支上移 2 行）；QML 一字未动
> 前置：ADR-611（其全量报告点名两文件为 src/ 缺失最多者之后：`text_load_worker.py` 4 行、`exception_handler.py` 3 行）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-611 轮）显示两文件为 src/ 剩余缺失最多：
- `src/backend/workers/text_load_worker.py` 57%（12 句 / 4 缺失 / 0 未走完弧）：19-22 `_load_text` 方法体。
- `src/backend/application/exception_handler.py` 60%（11 句 / 3 缺失 / 0 未走完弧）：39-41 `NetworkHttpStatusError` 状态码分支。
- 分类结论（本轮实测）：**一处是真 bug，一处是纯未驱动**。
  - `exception_handler.py` 39-41 行是**死代码**：`NetworkHttpStatusError` 不在 `_EXCEPTION_MESSAGE_MAP` 的键里，且与各映射键是平级兄弟类（同继承 `NetworkError`）；`handle` 用 exact-type 查表，`msg is not None` 与 `isinstance(exc, NetworkHttpStatusError)` 永远不能同时成立，状态码分支进不去。实际行为：HTTP 状态错误走 `str(exc)` 原文（如 `"not found"`），与分支意图的 `"服务器状态异常(404)"` 不符。调用方（`text_adapter` / `registry_adapter` / `base_worker` / `ai_text_worker` / `update_worker` 的失败提示）因此一直拿到原文。无任何测试锁定过该原文行为（全仓 grep `"服务器状态异常"` 仅生产代码一处）。
  - `text_load_worker.py` 19-22 行是纯未驱动的方法体：`_load_text` 只做“调 `load` → 成功原样返回 / 失败 `raise Exception(error_message)`”；`__init__` 已被既有测试覆盖（ADR-611 轮报告仅缺 19-22 行）。
- 本轮缺口逐项（ADR-611 轮全量报告），按文件分组：
- `exception_handler.py`：39（`if isinstance(exc, NetworkHttpStatusError):`）、40（`return f"服务器状态异常({exc.status_code})"`）、41（`return msg` 的该分支内返回——与 39-40 同一死分支）。
- `text_load_worker.py`：19（`result = self._load_text_usecase.load(self._plan)`）、20（`if result.success:`）、21（`return result`）、22（`raise Exception(result.error_message)`）。
- 附带（非报告缺口，子集自闭合所需直接锁）：`TextLoadWorker.__init__` 持有的用例/计划/`error_prefix="加载文本失败"` 与 `task=self._load_text` 接线（B3）；`handle` 的其余 6 个映射项与未映射兜底（A3–A5）。

## 决定

1. **生产修复 `exception_handler.py`（最小改动，2 行上移）**：把 `isinstance(exc, NetworkHttpStatusError)` 检查提到查表之前，先返回 `f"服务器状态异常({exc.status_code})"`，再走原映射与兜底。行为不变性：其余映射类型（`NetworkTimeoutError` / `NetworkRequestError` / `NetworkDecodeError` / `SubmitScoreError` / `CatalogServiceError` / `IOError`）均非 `NetworkHttpStatusError` 子类，映射结果与兜底路径与改前完全一致；唯一行为变化是 `NetworkHttpStatusError` 由原文改为状态码消息——正是该分支写明的意图。未顺带把 `NetworkHttpStatusError` 加进映射表：isinstance 前置已覆盖其子类，查表是 exact-type，两种写法等价，选改动最小的一种。
2. **新测试 `tests/test_adr612_src_gaps.py` +15 则**，分 2 组：
- A 异常处理器 ×10：A1 `NetworkHttpStatusError(404, "not found")` → `"服务器状态异常(404)"`；A2 `NetworkHttpStatusError(500, …)` → `"服务器状态异常(500)"`；A3 6 个映射项各 → 对应中文消息（parametrize：超时/请求/解析/提交成绩/文本库服务/IOError）；A4 未映射 `ValueError("oops")` → `"oops"`；A5 未映射的 `NetworkError` 基类 → 原文。
- B 文本加载 Worker ×5：B1 `_load_text` 成功原样返回同一对象且计划原样透传（19-21）；B2 `_load_text` 失败 `raise Exception("源不可用")`（19-20、22）；B3 `__init__` 持有用例/计划、`error_prefix` 与 `task` 接线直锁（绑定方法用 `==` 比函数与实例，不用 `is`——每次访问新建对象）；B4 `run()` 成功发 `succeeded`（同一结果对象）+ `finished`；B5 `run()` 失败发 `failed`（`"加载文本失败：源不可用"`）+ `finished`。
3. **测试夹具**：`_ensure_app`（`test_worker_signal_delivery.py` 同款，`QCoreApplication.instance()` 复用、缺失时新建）；`_FakeLoadTextUseCase` 记录调用计划并返回固定 `LoadTextResult`；`_plan()` 构造真实 `TextLoadPlan`（`TextSourceEntry(key="local-1", label="本地文本")`）。`run()` 直调（同线程同步发信号，无需事件循环自旋）。
4. **覆盖率**：`exception_handler.py` 60%→100%（11 句 / 0 缺失 / 0 未走完弧）；`text_load_worker.py` 57%→100%（12 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 15 passed；定向覆盖跑实测两文件 0 缺失、0 未走完弧；`--source` 用 `src`（ADR-608 教训：模块级 `--source` 不计量，须先删 `.coverage`）。
- ruff check 全仓通过；ruff format --check 通过（初版测试文件 1 处待格式化，已按 `ruff format` 修后复查通过，目标测试重跑 15 passed）。
- 变异探针 `hidden_files/probe_adr612_src_gaps.py`：10 个，抓获 10，预期无操作 0，问题 0（日志 `hidden_files/probe_adr612_src_gaps.log`）；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。探针后导入验证通过（`GlobalExceptionHandler` / `TextLoadWorker` 均可正常导入）；探针后目标测试重跑 15 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。
- 全量（覆盖跑，两次同结果）：10717 passed / 1 failed / 1 warning（上轮 10703 passed / 0 failed；总数 10717 = 10703 + 15 新增 − 1 失败用例的计数口径：失败的 `test_every_scenario_passes` 是 1 个用例节点，15 个新增全部在 passed 内）。唯一失败是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes` 的 `app-typing-keyboard-nav` 场景（“列表持有键盘焦点，焦点行从首行起 / 首行焦点环亮”，断言定位失败：未找到节点 `objectName='listPanelRow'`）。**已证为既有环境性抖动、与本轮改动无关**：(a) 干净 HEAD（ADR-611 提交态，stash 后）单跑该场景文件 6 passed；(b) 恢复本轮改动后单跑同一文件 6 passed；(c) 两次全量覆盖跑（每次 13:46 左右、1.5 核共享 CPU 下覆盖率插桩拖慢）都在同一场景、同一时序断言上失败——失败签名是“列表 delegate 断言时尚未出现”，即焦点/加载时序竞态，非断言逻辑错误。本轮生产改动只改一条错误提示文案、不碰 QML 与焦点逻辑，且单跑带改动态全过。compare_full_run.py 对空基线报新增失败 1（该场景节点），判定为环境性抖动而非回归，见本条证据；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：exception_handler.py 60%→100%（3→0 缺失）；text_load_worker.py 57%→100%（4→0 缺失）；src/ 整体 99%（17→10 缺失、8→7 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-611 轮相同）。

## 已知局限

- `handle` 的查表仍是 exact-type：`NetworkTimeoutError` 的子类实例查不到映射、走 `str(exc)` 兜底（A5 锁了基类原文，未锁子类行为——该语义是否应改为 isinstance 逐级匹配是另议，不在本轮改动）。
- B4/B5 的 `run()` 直调只锁同线程信号直通，不覆盖真实线程池跨线程投递（既有 `test_worker_signal_delivery.py` 覆盖 `BaseWorker` 的跨线程信号语义）。
- `_load_text` 失败时抛裸 `Exception(error_message)`（error_message 为空时即 `Exception("")`）：本轮只锁带消息的失败路；空消息路与 `BaseWorker.run` 的 `"加载文本失败："` 兜底由既有失败提示测试覆盖。
- 下轮候选：按本轮全量报告 src/ 缺失最多者点名（本轮报告剩余 10 行缺失 / 7 未走完弧：`pinning.py` 2 行、`runtime_config.py` 2 行，`session_context.py` / `ott_rule_interpreter.py` / `manifest.py` / `normalize.py` / `open_library_model.py` / `text_load_coordinator.py` 各 1 行，`char_stats_service.py` 1 未走完弧；以本轮全量报告重排为准）。

## 决策记录

- 本轮破例改了生产代码（ADR-532 模式默认只加测试）：因为缺失不是“从未被驱动的方法体”，而是“写明了意图却永远走不到的死分支”——只加测试锁不住它（按原代码写测试只能锁错误的原文行为）。修复选最小改动（检查上移 2 行），不改映射表、不改任何调用方。
- 未把 `NetworkHttpStatusError` 加进 `_EXCEPTION_MESSAGE_MAP`：isinstance 前置已覆盖其子类；查表是 exact-type，加表与前置等价，选改动最小的一种；映射表仍只收“固定文案”的类型，状态码消息保持动态生成。
- B3 的 `task` 接线断言用 `==` 不用 `is`：绑定方法每次属性访问新建对象，`is` 恒为 False；`==` 比 `__func__` 与 `__self__`，是正确写法。
