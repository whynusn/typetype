# ADR-648: PR CI 三平台红根因收口——offscreen、pywin32、沙箱测试钉平台

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：CI 工作流、依赖声明、测试夹具；生产行为仅补 Windows 依赖
> 前置：2026-12-08 三仓 PR 首推，typetype PR #55 的 ci.yml 五项全绿，但 multi-platform-tests 三平台全红；本轮按「CI 红先修 CI」规则定位修复，不堆新功能

## 背景

取三平台 job 日志逐项定位，红因互不相同、且都不是本地全量能发现的
（本地是 Linux + offscreen 口径）：

1. **Linux exit 134（abort）**：工作流未设 `QT_QPA_PLATFORM`，CI 无
   显示器，第一个 `QGuiApplication`（test_adr459 的 `_ensure_app`）
   直接 abort，全量一条没跑完。
2. **Windows 收集期 3 个 ImportError**：test_adr559/560 顶层
   `import fcntl`（Windows 无此模块）；test_adr556 import RinUI，
   `RinUI.core.window` 在 Windows 上 import `win32con` 等，但
   pyproject 从未声明 pywin32——这不只是 CI 问题，Windows 真机装
   依赖后同样起不来。
3. **macOS 26 failed**：25 条是 Landlock/seccomp（Linux 专属）测试
   未钉平台——桩装好了，但被测函数见非 Linux 直接返回/拒绝，
   断言全落空；1 条 ui_probe 场景在原生平台下 Enter 投递未落地
   （本地 offscreen 口径下通过，ADR-644 的默认轮询已在本地分支）。

同日三仓评审：Copilot 三仓均因请求者额度不足未评审，无实质意见；
open-typing-texts PR #2 CI 全绿；ott-source-hub 的 schema job 红
（钉住的旧 tag schema 不认 manifest 新字段）与 hub-checks 红
（manifest 无签名，既有治理例外）另见 hub ADR-012。

## 决定

1. **三平台统一 offscreen**：multi-platform-tests 三个测试步骤都
   预置 `QT_QPA_PLATFORM=offscreen`，与本地全量口径一致，键盘/
   剪贴板事件投递不随原生平台漂移。另在 `tests/conftest.py`
   收集前为无显示器 Linux `setdefault` offscreen——任何入口
   （本地容器、其它 CI）跑全量都不再 abort；有桌面或显式预置时
   不干预。
2. **补 pywin32 依赖**：`pywin32>=306; platform_system == 'Windows'`
   进 pyproject 并同步 uv.lock（CI `uv sync --frozen`）。
3. **fcntl 测试去顶层导入**：test_adr559/560 的 lockf 失败注入改
   为把假模块（`SimpleNamespace(lockf=...)`）钉到
   `runtime_config.fcntl` 上，三平台同走被测分支，不再依赖
   「测试与生产 import 到同一 fcntl 模块对象」。
4. **沙箱测试钉平台/可用性**：test_adr567/568 autouse 钉
   `sys.platform="linux"`（非 Linux 分支由既有 test_d1/test_a3
   显式改钉 win32 覆盖，后钉覆盖先钉）；test_adr571 autouse 把
   双沙箱可用性门禁钉为可用（拒绝路径由既有测试覆盖）。不
   skipif——非 Linux CI 上也真走被测分支，覆盖不丢。
5. **收口断言锁死**：新增 `tests/test_ci_platform_closure.py`
   5 则，逐项断言上述修复在位，并全仓扫描测试文件顶层
   POSIX 专属导入（fcntl/resource/termios/pwd/grp/pty/tty），
   新写即报红。

R3 三重收益：UX（Windows 真机依赖补齐、装完能起）、DX（CI 三
平台与本地同一口径，红因可定位）、AX（收口断言 + 顶层导入扫描
防回退）。

## 影响

- 生产代码一字未动；依赖面 +1（仅 Windows）。
- Windows/macOS 全量此前从未跑完过：本轮修掉的是已知的收集期与
  平台假设红因，推送后 CI 若再暴露新的平台假设，按同一规则
  下一轮继续修，不在红 PR 上堆功能。
- 无界面变化，不出截图。
