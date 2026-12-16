# ADR-614: mock bridge 生成链目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`tests/test_adr614_mock_bridge_chain.py` 新增 31 则；生产代码一字未动，QML 一字未动
> 前置：ADR-613（src/ 100% 收口线终点，下轮候选“按全量报告重排、可转向其他自找工作”）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=tools,scripts`（本轮）显示 scripts/ 八脚本仍全部 100%（ADR-532 结论保持），tools/ 整体 76%（4256 句 / 1013 缺失 / 1802 分支 / 43 未走完）。缺失集中在 ui_probe：`scenario.py` 12%（334 缺失）、`app_run.py` / `suite.py` 0%（各 66 缺失）、`loader.py` 23%、`mock_bridge.py` 18%、`bridge_introspect.py` 14%、`snapshot.py` 26%、`smoke.py` 28%、`message_capture.py` 28%、`fixtures.py` 32%、`interact.py` 46%、`selector.py` 58%、`env.py` 64%、`report.py` 76%、`lint.py` 97%。
- 缺失的性质分两类：(1) 子进程执行——scenario / app_run / suite / smoke / snapshot 的主体在独立子进程里跑（场景隔离、冒烟 CLI），本进程 coverage 计不到，行为本身已被 tests/ui_probe 的子进程断言锁定（ADR-529 对 layering_runtime_guard 的同款定性）；(2) 进程内可测但无直接测试——mock bridge 生成链（bridge_introspect 解析 bridge.py API 面 → mock_bridge 渲染 mock QML → loader 写入离屏替身）只在子进程冒烟里被间接执行：若有人把类型映射、默认返回值或信号去重改错（如 QVariantList 不再归一为 list、str slot 返回 undefined、属性 Changed 信号重复声明），mock bridge 仍能生成、冒烟仍能加载，但 QML 侧会在运行时报 "Cannot assign [undefined] to ..." 或 "Duplicate signal name"——失效静默到真机才显形。
- 本轮收口第二类中最小、最纯的一环：mock bridge 生成链三文件合计 105 句（bridge_introspect 58 / mock_bridge 39 / `__init__` 8），全部是纯函数 + 包初始化，无 Qt 应用依赖，可在进程内直接测到 100%。其余 tools/ 缺失（loader / scenario / interact / selector 等）须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr614_mock_bridge_chain.py` +31 则**，分五组——只加测试锁定，生产代码一字未动：
- `_decorator_name` ×4：Call 递归取函数名（`@Property(str)`）、裸名（`@Slot`）、Attribute 取 attr（`@QtCore.Slot`）、其他节点（`@42` 常量）返回 ""。
- `_annotation_name` ×6：None、Name（`-> str`）、字符串常量（`from __future__ import annotations` 下的 `-> "QVariantList"`）、Subscript 取基名（`list[str]` / `dict[str, int]`）、Attribute 取 attr（`QtCore.QObject`）、其他节点（`int | str` 的 BinOp）返回 ""。
- `_property_qml_type` ×5：Name 参数映射（`@Property(str)` → string）、字符串参数映射（`@Property("QVariantList")` → list）、未知类型回落 var、无参数 Call 回落 var、裸名装饰器回落 var。
- `parse_bridge_api` / `parse_bridge_file` ×9：合成桥源码分组锁定——7 个属性的全部映射形态（含 `@Property()` / 裸 `@Property` / `QObject` → var）、5 个 slot（含裸 `@Slot` / `@QtCore.Slot` / async def）、信号 4 条（含多目标赋值 `a = b = Signal(bool)` 各记 1 条）、非名字目标（元组解包）、非 Signal 调用赋值、非调用赋值、顶层函数与顶层信号均忽略、嵌套类成员同样解析；`parse_bridge_file` 与源码解析结果一致；真实 bridge.py 计数锁定（78 属性 / 191 slot / 156 信号，类型与返回值取值的全集断言）。
- `render_mock_bridge` / `write_mock_bridge` ×5 + `__init__` ×2：7 种属性类型的默认值全覆盖（含未知类型按原名渲染、默认 null）；9 种 slot 返回形态全覆盖（含无注解与未知返回走空函数体）；信号去重三条（属性隐式 Changed、objectNameChanged、destroyed 均不渲染；其余按 arity 生成 `var p0…`）；排序与首尾断言（属性/slot 按名字排序、文件头 AUTO-GENERATED、末尾 `}`）；真实桥渲染无重复信号且属性行数与解析一致；`write_mock_bridge` 建嵌套目录、内容与渲染一致、返回路径正确；`__init__` 两条未走完分支（无 reconfigure 的流走 hasattr False、reconfigure 抛 ValueError 走 except pass）以 reload + 桩流锁定，reload 后 `__version__` 仍为 0.1.0。
2. **变异探针 `hidden_files/probe_adr614_mock_bridge.py`**：8 个，抓获 8，预期无操作 0，问题 0（日志 `hidden_files/probe_adr614_mock_bridge.log`）；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。探针后目标测试重跑 31 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 31 passed（首轮 30 则一次写对，1 则测试写法问题：属性行 `property int count: 0` 的名字带冒号，`split()[2]` 取到 `count:` 而非 `count`；改 `rstrip(":")` 后重过）。
- 覆盖率：定向覆盖跑（31 则 + test_qml_pages/test_qml_shortcuts + tests/ui_probe）后三文件全部 100%（bridge_introspect 58 句 / 40 分支、mock_bridge 39 句 / 10 分支、`__init__` 8 句 / 4 分支，合计 105 句、0 缺失、54 分支、0 未走完）。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已格式化后目标测试重跑 31 passed）。
- 变异探针 `hidden_files/probe_adr614_mock_bridge.py`：8 个，抓获 8，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 31 passed。探针初版两个脚本 bug 已修：REPO 路径算错（hidden_files 的 parents[2] 是 goals 不是仓根，改绝对路径）与用了系统 python（无 pytest，改仓内 .venv）。
- 全量（覆盖跑）：**10764 passed / 0 failed / 1 warning**（上轮 10733 passed / 0 failed；总数 +31 恰为本轮新增测试）。compare_full_run.py 对空基线报新增失败 0。唯一 warning 为既有 tarfile DeprecationWarning。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613 轮相同；初版 13 通过 / 1 错误是 ADR 索引未重生成，`regen_adr_index.py --apply` 后复验通过）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr614_full_run.log`）：**10764 passed / 0 failed**（上轮 10733/0，+31 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍 76%：剩余缺失分两类——子进程执行（scenario/app_run/suite/smoke/snapshot 主体）与需 QML 引擎的模块（loader/interact/selector/message_capture/fixtures/env/report/suite），留待后续轮次按同一模式逐个收口；本轮只锁了 mock bridge 生成链。
- `__init__` 的流重配只在 reload 时验证：reload 替换模块对象但不影响已导入的子模块；子模块持有的 `ui_probe` 包引用不变，无行为影响。
- 真实 bridge.py 的计数断言（78/191/156）是快照式锁定：bridge API 面增减成员时测试会先失败，属有意的回归网，需随 API 变化同步更新。

## 决策记录

- **为什么先收 mock bridge 生成链而不是 scenario.py**：缺口最大的是 scenario.py（334 缺失），但其主体是场景执行引擎，分支多与 QML 引擎、真机 bootstrap、子进程隔离纠缠，一轮收不完；生成链三文件纯函数、无 Qt 依赖，一轮可到 100%，且失效模式（类型映射错、默认返回值错、信号重复声明）此前全无进程内测试锁定，性价比最高。
- **为什么不用子进程覆盖率**：coverage 只计量本进程执行；子进程跑的分不计入（ADR-529 同款定性）。进程内目标测试是唯一能让计量诚实的办法，子进程行为仍由既有 tests/ui_probe 断言锁定，两者互补。
- **为什么真实桥计数要锁死**：mock bridge 由 bridge.py API 面自动生成，API 面增减时 mock 随之变化；计数断言是 API 面变化的显形器——改 API 的提交必须同步看到这则测试的变化，而不是静默通过。
