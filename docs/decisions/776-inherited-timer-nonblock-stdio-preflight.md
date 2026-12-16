# ADR-776: 继承定时器与非阻塞标准流预检——父进程 alarm 不再中途杀进程、EAGAIN 不再静默吞输出

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–775）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为
> 2026-12-08 旧 COMMENTED；远端 CI 仍是旧
> head 的结果，ADR-726–775 修复全在本地待推）；
> texts PR #2 远端 `52f9bb3` CI success、hub
> PR #2 远端 `c525c27` CI failure 为 verify
> 无签名既有治理例外（公开 API 实查）；
> voyager 不在线（SSH Connection closed），
> 三仓积压待推。

## 背景（实证）

- 间隔定时器跨 exec 保留、信号处置重置为
  默认：包装脚本/守护化工具在拉起前设的
  `alarm`/`setitimer(ITIMER_REAL)` 会在应用
  运行中途发 SIGALRM 直接杀进程——探针实证
  3 秒定时器在播种 30/114 时退出 -14，无
  flush、无说明。ITIMER_VIRTUAL/PROF 同理
  （SIGVTALRM/SIGPROF）。应用此前无人判定
  继承定时器（ADR-761/775 只收掩码与忽略
  处置）；自有 alarm 只有 regex worker 分发
  后的 1 秒自限，与继承定时器无关。
- 标准 fd 的 O_NONBLOCK 是打开文件描述的
  状态、同样跨 exec 保留：异步日志管道/
  事件循环拉起时，满管道的 stdout 让
  `--help` 写出 EAGAIN 被 safe_write 吞掉，
  静默零输出退出 0（假成功）；非阻塞 stdin
  让 regex worker 读不到输入即以空结果
  `{"ok": true}` 退出 0（探针实证，阻塞
  形态则正常等待输入后真算）。stderr 非
  阻塞时警告与日志同理丢失。
- 同轮排除的环境面（均正常播满 114 拉起）：
  `RLIMIT_MSGQUEUE=0`、`RLIMIT_SIGPENDING=0`、
  `RLIMIT_NICE=0`、`RLIMIT_RTPRIO=0`。

## 决策

- `inherited_state` 同单点扩两函数：
  `disarm_inherited_interval_timers` 只解除
  已武装（delay 或 interval 非零）的
  ITIMER_REAL/VIRTUAL/PROF 并明说，未武装
  逐字不动；`clear_nonblocking_standard_fds`
  只清 fd 0/1/2 的 O_NONBLOCK 位、其余标志
  保留并明说，阻塞形态逐字不动。Windows
  无此语义，不动；单项失败降级跳过，守卫
  不成为新启动失败源。
- 接线在 main 入口最前（继承状态预检同处、
  worker 分发与一切判定之前，worker 继承
  净化后状态；regex worker 自有 alarm 在
  分发后设置不受影响）；逃生开关
  `TYPETYPE_KEEP_INHERITED_TIMERS=1` /
  `TYPETYPE_KEEP_NONBLOCK_STDIO=1` 分别
  整段跳过（确需父进程超时强杀/异步管道
  的场景后果自负）；bootstrap() 程序化
  调用不改宿主定时器与 fd 标志。

## 影响

- 被带 alarm 或非阻塞标准流拉起的用户启动
  时看到明说警告后照常运行，不再中途无故
  被杀或静默丢输出/假成功；正常拉起逐字
  不变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （119 → 121）：解除/清位矩阵（已武装解除、
  未武装不动、只清非阻塞位、逃生开关与
  Windows 跳过、单项失败降级）与子进程形态
  （8 秒定时器警告后播满且越过原定期存活、
  逃生开关无警告且 SIGALRM 原样杀进程、
  接线顺序）；safe_write 计数 16 → 18。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
