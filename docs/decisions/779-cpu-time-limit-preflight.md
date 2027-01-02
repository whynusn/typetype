# ADR-779: CPU 时间上限预检——有限的 RLIMIT_CPU 不再中途杀进程

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–778）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，远端 CI 仍是旧 head 的结果，
> ADR-726–778 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3`、hub PR #2 远端 `c525c27`
> 公开 API 实查（open），hub verify 无签名为
> 既有治理例外；voyager 不在线（SSH
> Connection closed），三仓积压待推。

## 背景（实证）

- shell profile 的 `ulimit -t`、systemd 单元的
  `LimitCPU=` 给进程压一个累计 CPU 秒数上限
  （`RLIMIT_CPU`，按全部线程 CPU 时间之和
  计数）：软上限到点发 SIGXCPU（默认杀进程），
  硬上限到点 SIGKILL。此前启动资源预检收了
  NOFILE/FSIZE/STACK/NPROC/AS/DATA（ADR-757/
  766/769/770/772），唯独 CPU 时间无人判定。
  GUI 是长驻进程，没有任何有限值够用——有限
  上限只是把猝死定时：实测（offscreen 隔离
  HOME）启动播满 114 文件约耗 2.0 CPU 秒；
  硬上限 1 秒播种 30/114 后退出 -9（SIGKILL），
  软/硬 2 秒播种 78/114 后退出 -9；软 60 秒
  照常启动，但累计 60 CPU 秒后打字中途被杀、
  无 flush、控制台无说明，用户只见应用
  「莫名消失」。
- 同轮排除的环境面（播满 114 存活）：`TMPDIR`
  指向 FIFO/普通文件/不存在、`XDG_RUNTIME_DIR`
  指向 FIFO/普通文件、`FONTCONFIG_PATH`/
  `XDG_CONFIG_DIRS`/`XDG_DATA_DIRS` 指向 FIFO、
  `QT_PLUGIN_PATH`/`QT_QPA_PLATFORM_PLUGIN_PATH`/
  `QML2_IMPORT_PATH` 指向不存在目录、
  `OPENSSL_MODULES`/`GIO_MODULE_DIR`/
  `GSETTINGS_SCHEMA_DIR`/`GTK_PATH`/
  `QT_QPA_FONTDIR` 指向 FIFO、失效 `LC_ALL`/
  `LANG`；`HOME` 指向普通文件时应用降级存活
  （Qt 缓存警告），不构成判定面。

## 决策

- `startup_resources` 同单点扩
  `raise_cpu_soft_limit` / `cpu_limit_problem` /
  `cpu_limit_warning`：软上限有限时抬满硬上限
  并明说。**与内存/栈「硬无穷只抬到功能下限」
  不同**：CPU 时间没有「够用的有限下限」，
  留任何有限值都只是定时猝死，故硬无穷时
  抬到无穷（警告明说 + 逃生开关），硬有限时
  抬到硬上限并警告明说将在累计约该秒数后
  被系统杀掉（未保存进度可能丢失）。
- 硬上限低于危险线 3 秒（启动本身约耗 2 CPU
  秒）时播种/QML 加载中途必被 SIGKILL：
  CLI 判定后、播种与 Qt 导入前明说退出 1
  （同内存/栈/进程数口径），`--help` 与
  worker 分发不受影响（抬升在分发前、判定
  在 CLI 后；worker 自有 CPU 需求小，L3
  脚本 runner 自设 30/35 秒上限不受影响，
  子进程继承抬升后上限）。
- 逃生开关 `TYPETYPE_KEEP_CPU_LIMIT=1` 整段
  跳过（不抬升、不退出、不警告，后果自负）；
  软上限已无穷逐字不动；Windows 无
  `resource` 不动；bootstrap() 程序化调用
  不改宿主上限；抬升失败降级按原值判定，
  守卫不成为新启动失败源。

## 影响

- 带有限 CPU 上限拉起的用户启动时看到明说
  警告后照常运行，不再打字中途被系统杀掉；
  硬上限过低时启动前明说退出而非播种半途
  猝死；正常环境（软上限无穷）逐字不变。
  界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （125 → 127）：判定矩阵（软有限硬无穷抬满
  明说、软低硬有限抬到硬警告、危险线下退出
  文本、已无穷不动、逃生开关、Windows 不动、
  抬升失败按原值判定）与子进程形态（软 2
  硬无穷警告播满存活、硬 1 明说退出 1 零
  播种、逃生开关原样被系统杀掉且无警告、
  `--help` 硬 1 下照常退出 0、接线顺序在
  worker 分发之前且 bootstrap 不改宿主）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
