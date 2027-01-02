# ADR-652: 打包面收口——worker 子进程标志分发（Nuitka 下不再拉起 GUI）

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`integration/worker_command.py`（新）、`ott_dsl.py`、`ott_script_client.py`、`ott_script_runner.py`、`main.py`
> 前置：ADR-648–651 修掉 PR CI 三平台已知红因与编码/文件系统/路径面，
> 修复积压待 voyager 上线推送；本轮继续预审计平台假设——打包形态面

## 背景

开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台测试红为已知
（ADR-648–651 修复在本地未推）；voyager SSH 仍 Connection closed，
待推积压不变。

本轮盘点打包形态（`build-release.yml` 三平台 Nuitka standalone），
发现一处真机行为缺口（非 CI 问题）：三处 worker 子进程启动都假设
`sys.executable` 是 Python 解释器——

1. L1 正则提取 `ott_dsl._run_regex`：`[sys.executable, regex_worker.py]`；
2. L3 脚本沙箱 `ott_script_client`：`[sys.executable, ott_script_runner.py, script]`；
3. seccomp 能力探测 `ott_script_runner.seccomp_available`：
   `[sys.executable, "-c", _SECCOMP_PROBE]`。

Nuitka standalone 下 `sys.executable` 是应用二进制本身，worker .py
已编译进二进制、不再以文件存在。照旧拼命令等于用 worker 脚本路径
当参数再启动一个 GUI 实例：正则提取 1s 硬超时恒失败（L1 规则的
正则原语在发布包里全灭）、L3 脚本恒失败、seccomp 探测恒假（连带
`run_script` 的双沙箱可用判定在 Linux 发布包里也可能误拒）。开发
环境与 CI 全量测试都跑在解释器形态下，这条路径从未被覆盖。

## 决定

1. **命令构造单点**：新增 `integration/worker_command.py`——
   `is_compiled()`（Nuitka 注入的 `__compiled__` 或 `sys.frozen`）
   判定形态；`worker_command(kind, *args)` 开发形态拼脚本路径、
   打包形态拼 `[sys.executable, --typetype-worker=<kind>, *args]`。
   `ott_dsl` 与 `ott_script_client` 两处调用点改走单点。
2. **main.py 顶部标志分发**：`_dispatch_worker` 在导入 Qt 之前
   （模块顶层、`__main__` 守卫内）按 `--typetype-worker=regex /
   script-runner / seccomp-probe` 分发到对应 worker 入口并退出；
   worker 只依赖 stdlib，不拉起 GUI、不吃正则 1s 超时预算。未知
   kind 返回 2。非 worker 调用与被 import（ui_probe）路径不变。
3. **seccomp 探测去 `-c` 源码形态**：探测本体从字符串源码改为
   runner 内真实函数 `run_seccomp_probe()`（不引入 exec，动态执行
   门禁口径不变）；开发形态经 `ott_script_runner.py --seccomp-probe`
   自调用、打包形态经标志分发。runner 独立运行不 import 包内模块，
   命令构造自带一份同口径（`_seccomp_probe_command`，标志名同步
   注释锁死）。
4. **收口断言锁死**：新增 `tests/test_worker_command_closure.py`
   8 则——两种形态命令构造、probe 命令两形态、main 分发三路
   子进程实测（regex 提取、runner 缺脚本退出码、未知 kind 拒绝、
   probe 与直跑口径一致）、src 内无裸 `[sys.executable, ...]`
   worker 启动残留扫描（单点两文件除外）。

R3 三重收益：UX（发布包里 L1 正则与 L3 脚本真正可用，不再静默
失败或弹第二个窗口）、DX（worker 启动口径单点、开发/打包两形态
同一入口）、AX（扫描断言锁死防回退，分发在 Qt 导入前、worker
保持 stdlib-only）。

## 影响

- 开发形态行为逐字不变（命令仍是解释器 + 脚本路径；probe 从
  `-c` 源码改为脚本自调用，sentinel 与退出码口径不变）。
- 打包形态三处 worker 改走自调用分发；未实测 Nuitka 产物本身
  （本机无打包流水线），分发路径以解释器形态子进程实测覆盖，
  形态判定以 `__compiled__`/`sys.frozen` 双信号覆盖。
- 无界面变化，不出截图。
- 待推积压：typetype 75e2d28..本轮提交（ADR-640–652）、hub
  c525c27..f2fb7b6，voyager 上线后先补推再看三平台 CI 新暴露面。
