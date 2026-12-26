# ADR-620: snapshot.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr620_snapshot.py` 新增 39 则；生产代码一字未动，QML 一字未动
> 前置：ADR-619（loader.py 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-615（ui_probe 小文件收口）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`tests/test_adr619` + `test_adr615` + `test_adr617` + `test_adr618` + `tests/ui_probe/test_snapshot.py`，148 passed），`--source=tools` 下 snapshot.py 为 26%（129 句 / 88 缺失 / 34 分支 / 1 未走完弧，与 ADR-619 时点全量快照一致）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`snapshot_node` 整函数（对象树递归序列化，此前只在子进程里间接走过）、`snapshot_target` 整函数（加载 + 尺寸化 + 计数）、`build_snapshot_report` 整函数、`main()` 整函数（CLI：--target/--all/--out/--pretty/尺寸选项）、`SnapshotResult.to_dict`、`normalize_type` / `_read_prop` / `_jsonable` / `_scene_bounds` 四个小函数、`__main__` 守卫。
- 本轮收口 snapshot.py 全部进程内可测部分：真实 harness 一次构造覆盖 snapshot_node / snapshot_target 全部路径；纯单元组直测小函数与报告组装；main() 直调覆盖 CLI 全分支；`__main__` 守卫用 runpy 以 `__main__` 名重跑覆盖。其余 tools/ 缺失（scenario / smoke / app_run / suite）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr620_snapshot.py` +39 则**，分五组——只加测试锁定，生产代码一字未动：
- 纯单元 ×15（无需 Qt 应用）：`normalize_type` 去 `_QMLTYPE_n` / `_QML_n` 后缀、原文与空值；`_jsonable` 的 None / 标量直通 / 非标量转 str；`_read_prop` 用鸭子类型替身覆盖正常读回 / 属性不存在（index < 0）/ 读异常三弧；`SnapshotOptions` 默认值；`SnapshotResult.to_dict` 默认与自定义；`build_snapshot_report` 空表与混合表（failed/nodes 求和）。
- snapshot_node ×10（模块级单例真实 harness，ADR-619 同款）：树形/路径/几何（根 100x50、Text 在 (10, 20)、Rectangle 10x20/opacity 0.5、嵌套 Item 路径 `0/2/0`）；文本提升只取 `_TEXT_PROPS` 首个命中（text 优先于 title，title 留在 props）；`extra_props`（width 进 props）；可见/可用/透明度取整（opacity 0.12345 → 0.123、objectName 缺省为空）；非 QQuickItem 走 `obj.children()`（Python QObject 父子）；`max_depth=0` 截断全部子项、`max_depth=1` 截断孙项；`max_nodes=2` 截断下钻（counter 终值 4）；共享 counter 累计（10 + 全树 5 节点）；显式 path 与 depth（`7/3` → `7/3/0`）。
- snapshot_target ×9（真实 harness）：仓库内相对目标名 + 根尺寸化 1280x800 + node_count 5；仓库外绝对目标名；坏 QML（`Expected token `;'`）与缺失文件均 root None、load_errors 非空；`size_root=False` 保持内容尺寸 100x50；`max_nodes=1` 时 truncated、node_count 1、无 children；fixture 注入 label 读回 `"from-fixture"`；QtObject 根跳过尺寸化（无 bounds 键、label 提升为 text、kid 子项在位）；ok 但 `_instances` 为空的防御弧用替身 harness 覆盖。
- main() CLI ×6（直调）：无目标返回 2；--all（`discover_targets` 用 monkeypatch 钉住、免全量扫仓）返回 0、stdout JSON 汇总 total 1 / nodes 5 / 根宽 1280；--target + --out + --pretty + --root-width 640/--root-height 480 写盘、缩进在位、根包围盒 640x480；多目标 total 2 / nodes 10；失败目标返回 1（summary failed 1）；--all 且 discover 为空返回 2。
- `__main__` 守卫 ×1：`runpy.run_module("ui_probe.snapshot", run_name="__main__")`，无目标 argv → SystemExit(2)。
2. **变异探针 `hidden_files/probe_adr620_snapshot.py`**：32 个，抓获 32，预期无操作 0，问题 0（日志 `hidden_files/probe_adr620_snapshot.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 39 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 39 passed（首轮 36 passed，3 则 main() stdout JSON 解析失败——OffscreenHarness 构造时 RinUI 初始化横幅先打到 stdout，见决策记录；修后 39 passed）。
- 覆盖率：定向覆盖跑（39 则 + test_adr615/617/618/619，184 passed）后 snapshot.py 全部 100%（129 句、0 缺失、34 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过。
- 变异探针 `hidden_files/probe_adr620_snapshot.py`：32 个，抓获 32，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 39 passed。
- 全量（覆盖跑，第一遍 `--source=src`）：**10996 passed / 0 failed / 2 warnings**（上轮 10957 passed / 0 failed）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：**10996 passed / 0 failed / 2 warnings**；两条 warning 为既有 tarfile DeprecationWarning 与守卫测试触发的 runpy RuntimeWarning（后者已在提交版测试里用 `warnings.catch_warnings` 屏蔽，目标重跑 184 passed / 0 warning，见决策记录）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615/616/617/618/619 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr620_full_run.log`）：**10996 passed / 0 failed**（上轮 10957/0，总数 10996，+39 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr620_tools.txt`）：snapshot.py 在全量跑里同样全部 100%（129 句 0 缺失、34 分支 0 未走完）；tools/ 整体 86% → **88%**（4256 句 / 缺失 621 → **533**，恰为 snapshot.py 的 88 缺失）。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 scenario（334）/ smoke（67）/ app_run（66）/ suite（66），留待后续轮次按同一模式逐个收口；本轮只锁了 snapshot。下一轮候选：smoke.py（67 缺失）——`run_smoke` 的 fixture 加载与报告组装是快照链的下一环；或 app_run.py（66 缺失，0%）。
- `OffscreenHarness` 在全量套件里恒为 `_owns_app=False`（跑到本文件时 QGuiApplication 早已存在）；单跑本文件时恒为 True。两弧均由 ADR-619 的替身组确定性覆盖，本轮复用同一 harness 模式，不重复。
- QtObject 根的 `metaObject().className()` 是 `"QObject"` 而非 `"QtObject"`（QML 的 QtObject 类型即 QObject）；本轮按实测值断言。
- Text 节点包围盒宽 27.61 依赖字体度量，只断言 x/y 与宽高大于 0，不锁死具体值。

## 决策记录

- **为什么 main() 的 stdout JSON 要从第一个 "{" 起解析**：`OffscreenHarness` 构造时 RinUI 打一条 `✨ RinUIWindow Initializing` 横幅到 stdout（子进程跑时这条在子进程里，不影响父进程的 JSON 解析；进程内直调 main() 时横幅与 JSON 同在 pytest 的 capsys 里）。`_stdout_report` 辅助函数从第一个 `{` 起解析，既锁了报告内容，也把横幅视为已知噪声——不是忽略输出，而是明确分流。
- **为什么 runpy 警告要屏蔽而不是留着**：`runpy.run_module(..., run_name="__main__")` 重跑已导入模块时 CPython 固定发 RuntimeWarning（sys.modules 里已有该模块），这是守卫测试的固有副产物、无信息量；留着会让全量跑每轮多一条新警告，淹没既有 tarfile 警告的信号。`warnings.catch_warnings` 只包住该测试内的 run_module 调用，不动其他测试的警告行为；提交版目标重跑 184 passed / 0 warning 已证实。
- **为什么 __main__ 守卫用 runpy 而不用子进程**：子进程跑的覆盖率不计入父进程 coverage；runpy 在进程内以 `__main__` 名重跑，行覆盖直接计入本文件。`_TempModule` 会恢复 `sys.modules["__main__"]`，不污染后续测试。
- **为什么 QtObject 根的非 Item 分支还要另加 Python QObject 测试**：QML 的 QtObject 根覆盖的是 `snapshot_target` 里 `isinstance(root_obj, QQuickItem)` 为假的尺寸跳过弧；Python QObject 父子覆盖的是 `snapshot_node` 里 `obj.children()` 的 else 弧——两个分支不在同一函数，分开锁定，变异 M11（children 取空）与 M15（size_root 取反）各自只抓获其一。
- **为什么不用真实全量 --all 测 main()**：main() 的 --all 在真仓上要加载全部冒烟目标（与 `tests/ui_probe/test_snapshot.py` 的子进程重复一次，约十几秒）；monkeypatch 钉住 `discover_targets` 后 --all 只走 1 个目标，分支（`if args.all` 真弧、targets 非空、harness 构造与 close）全部覆盖，速度与确定性都更好；全量 --all 本身已有子进程测试锁定。
