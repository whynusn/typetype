# ADR-775: 继承信号忽略处置预检——SIGCHLD 被忽略不再子进程假成功、停止信号不再启动窗口被吞

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–774）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为
> 2026-12-08 旧 COMMENTED；远端 CI 仍是旧
> head 的结果，ADR-726–774 修复全在本地待推）；
> texts PR #2 远端 `52f9bb3`、hub PR #2 远端
> `c525c27`（verify 无签名既有治理例外）；
> voyager 不在线（SSH Connection closed），
> 三仓积压待推。

## 背景（实证）

- exec 只重置被捕获的信号 handler，`SIG_IGN`
  处置跨 exec 保留。守护化工具、nohup 式拉起、
  进程管理器与测试驱动常在拉起子进程前忽略
  信号，应用此前无人判定继承处置（ADR-761
  只收了阻塞掩码）。
- SIGCHLD 被忽略：子进程退出即被内核自动回收，
  `subprocess` 拿不到退出状态——探针实证子进程
  `sys.exit(3)`/`sys.exit(7)` 的 returncode 恒
  为 0（等待/超时语义正常，只丢退出码）。本应用
  全量子进程面靠 returncode 判定：L3 脚本
  （ott_script_client）、regex worker（ott_dsl）、
  wl-paste 剪贴板、fc-list 字体、loginctl、
  seccomp 探针——失败全被判成功，是静默假成功。
- SIGTERM/SIGINT/SIGHUP 被忽略：ADR-752 的
  handler 在 bootstrap 完成后才装，启动窗口
  （播种/字体/QML 加载，实测数秒、慢盘更久）
  内发出的信号被直接丢弃——探针实证播种完成
  立刻发 SIGTERM 后进程 20 秒不退（handler
  装好后才恢复 143 优雅退出）；systemd stop/
  终端 Ctrl+C 在此窗口发出后应用照常跑起来，
  只能 SIGKILL，flush 全丢。SIGINT 被忽略时
  CPython 连默认 handler 都不装（getsignal
  实证为 SIG_IGN）。
- 同轮排除的环境面（均正常播满 114 拉起）：
  SIGQUIT/SIGUSR1 被忽略（未管信号，不动）、
  `SQLITE_TMPDIR` 不存在、`HOME` 未设（XDG
  在场）、`QT_MESSAGE_PATTERN` 坏占位（Qt
  自行明说）、`OPENSSL_MODULES` 不存在、
  `QT_QPA_FONTDIR`/`FONTCONFIG_PATH` 不存在。

## 决策

- `inherited_state` 同单点扩
  `restore_ignored_signal_dispositions`：只动
  SIGTERM/SIGINT/SIGHUP/SIGCHLD 中处置恰为
  SIG_IGN 的——SIGINT 回 Python 默认 handler
  （正常启动口径，bootstrap 期 Ctrl+C 是
  KeyboardInterrupt 而非信号强杀），其余回
  SIG_DFL。正常处置、自定义 handler 与未管
  信号（SIGPIPE 等）逐字不动；Windows 无 exec
  继承忽略处置语义，不动。
- 接线在 main 入口最前（继承状态预检同处、
  worker 分发与一切判定之前，worker 子进程
  继承恢复后处置），恢复了哪些信号明说并给出
  出路；逃生开关 `TYPETYPE_KEEP_IGNORED_SIGNALS=1`
  整段跳过；bootstrap() 程序化调用不改宿主
  处置；单信号失败降级跳过，守卫不成为新
  启动失败源。

## 影响

- 被守护化工具以忽略信号方式拉起的用户启动时
  看到一条明说警告后，子进程退出码恢复真实、
  停止/中断信号全程生效；正常拉起逐字不变。
  界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （117 → 119）：恢复矩阵（全忽略恢复且 SIGINT
  回默认 handler、正常/自定义处置不动、逃生
  开关与 Windows 跳过、单信号失败降级）与
  子进程形态（SIGCHLD+SIGTERM 忽略警告后播满
  且 SIGTERM 生效、逃生开关无警告且 SIGTERM
  原样被吞、接线顺序）；safe_write 计数
  15 → 16。
- CI 转绿仍须 voyager 在线推送后远端重跑确证；
  三仓积压待推不变（typetype 本轮提交、texts
  `4d58bff`、hub `e6e7c38`）；hub verify 无签名
  维持治理例外。
