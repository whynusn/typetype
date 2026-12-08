# ADR-034: OTT SDK 抽取第十三批——ott-script AST 安全检查纯核心（Phase 3b-part13）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-033 收尾时留下二选一：宣告 3b 完成，或绞杀 ott_script_safety
的 AST 纯判定段。复查确认后者整模块可抽：`integration/ott_script_safety.py`
（390 行）只用标准库 `ast` / `dataclasses`，无 Qt、无应用配置、
无网络、无文件读写、无子进程、无日志、无 httpx、无 bs4——
它是 ott_sdk 边界内最干净的整模块候选，且是脚本源安全的第一道防线，
抽成纯包后可被 open-typing-texts / ott-source-hub 一侧复用同一判定口径，
不再各自维护一份黑名单。解释器一侧在 ADR-033 已抽完，
本批遂选绞杀而非宣告完成。

## 决策

- 整模块原样迁入 `ott_sdk/script_safety.py`，仅模块 docstring
  追加 Phase 3b-part13 与 ott_sdk 边界说明，判定逻辑、黑白名单、
  报告形状与 issue code 逐字零改动。
- `integration/ott_script_safety.py` 收敛为薄转发（含常量、
  `ValidationIssue` / `ValidationReport`、公开入口与旧测试直接导入的
  `_resolve_call_target` 等内部构件），供旧调用方与旧测试零改动导入。
- 唯一 in-repo 调用方 `integration/ott_script_client.py` 改为直接导入
  `ott_sdk.script_safety.validate_script_source`（并按 ruff I001
  修正导入顺序），证明抽取真实生效而非仅留转发。
- 新增测试 `tests/test_ott_sdk_script_safety.py`（15 条纯函数测试，
  不引 integration、不做网络）：白名单导入与 Crypto 别名放行、
  `def __init__` 不受 dunder 拦截、subprocess 导入 / eval 调用 /
  赋值别名 eval / 深层链 os.system 拦截、dunder 属性与
  `__builtins__` 引用拦截、非字面量与高风险动态导入拦截、
  字面量白名单动态导入不追加 dynamic issue（但 importlib 本身
  不在白名单内故整体仍 invalid）、invalid_python 报告形状、
  白名单常量口径、integration 薄转发与 ott_sdk 直引结论一致。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 白名单判定：模块等于白名单项或以 `白名单项 + "."` 开头即放行，
  其余一律 `banned_import`；`importlib` 本身不在白名单内——
  动态导入检查只决定是否追加 `banned_dynamic_import`，
  不改变 importlib 导入本身被拒的结论。
- 调用目标解析：属性链下探到根 Name，module 取根名（查 import 别名）、
  attr 取最外层函数名，中段属性不参与判定；`e = eval` 式赋值别名
  经 assignments 解析为 `builtins.eval`。
- `__init__` 等方法定义名不受 dunder 属性拦截（FunctionDef 的 name
  不是 Attribute）；逃逸链下一步的 `__globals__` / `__closure__` /
  `__code__` / `__dict__` 等属性访问才被拦截。
- ruff 既有问题随原文件迁移，不在本批修：`ott_sdk/script_safety.py`
  的 2 项 UP040（TypeAlias 未用 `type` 关键字）与
  `ott_script_client.py` 的 3 项（UP037 / SIM102 × 2）均与干净树
  逐项相同，非本批引入。

## 不做

- 沙箱执行层未动：`ott_script_runner.py`（子进程资源限制、
  Landlock / seccomp、白名单模块注入）与 `ott_script_client.py`
  的下载缓存、子进程调度仍在 integration，属执行层。
- 黑白名单口径未扩未缩：新增模块白名单、放宽 dunder 拦截、
  改动态导入判定均不在本批，改任一条即改安全语义。
- 3b 完成宣告仍未做：本批之后，解释器与脚本安全判定均已入
  ott_sdk；下一批再评估宣告 3b 完成转入 Phase 4。

## 验证

- ruff format 通过；新增文件与薄转发 ruff check 通过；
  迁移文件与调用方的 5 项 ruff 问题均与干净树逐项相同，
  均系既有问题，非本批引入。
- 定向测试 212 通过 + 2 基线既有失败
  （test_ott_rule_interpreter TestJsonDepthGuard，干净树同复现）；
- 全量 1393 通过、4 跳过、28 失败 + 6 错误，失败集与
  hidden_files/fail_after.txt 基线逐项一致，无新增失败。
