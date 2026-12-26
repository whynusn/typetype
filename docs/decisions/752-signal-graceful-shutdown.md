# ADR-752: 信号预检——SIGTERM 先 flush 再退、Ctrl+C 不再被吞

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–751）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–751 修复全在本地待推。本轮补环境轴的
> 信号面：应用此前不装任何信号处理。

## 背景（实证）

- 离屏探针（与 main 同构的 `app.exec()` +
  exec 后写 flush 标记）：SIGTERM 直接杀进程
  （exit 143），标记缺失——`main.shutdown()` 的
  退出前 flush（ADR-682/683/684 暂存落盘重试、
  字统计 flush）永不执行。注销、systemd stop、
  `kill`、任务管理器结束任务都走这条路，用户
  刚打的成绩/刚改的设置凭空消失。
- SIGINT 更隐蔽：Python 默认 handler 只在解释器
  执行字节码时跑，`QApplication.exec()` 是 C++
  事件循环、长期不回 Python——探针 Ctrl+C 后
  进程无限期无反应，只能另开终端 kill。
- bootstrap 期不在本轮范围：那时无会话暂存数据，
  SIGINT 以 KeyboardInterrupt 退出、播种等写面
  已有原子写保护（ADR-656）。

## 决策

- 新单点 `utils/signal_shutdown.py`（Qt 依赖同
  `utils/logger` 先例）：`set_wakeup_fd` +
  socketpair + `QSocketNotifier` 标准 self-pipe，
  信号在 Qt 事件循环里转成 `app.quit()`——exec
  正常返回，main 随即走既有 `shutdown()` 全链，
  与点关闭按钮同一条路。Python handler 只占位
  抑制默认动作，不在信号上下文碰 Qt。
- 信号集：SIGINT/SIGTERM/SIGHUP（POSIX 关终端）/
  SIGBREAK（Windows Ctrl+Break），平台没有的
  自动跳过；Windows SIGTERM 不由控制台产生，
  装了无害。
- 收到第一个信号即恢复默认 handler 并摘 wakeup
  fd：退出卡死时第二个信号立即强杀，不把用户
  锁在「杀不掉」里（门禁子进程实证 hang 中
  第二发 SIGTERM 以 -15 死）。
- 退出码：`received_signal` 记录信号号，main
  flush 后以 `128 + 信号号` 退出（143/130/129），
  不制造「成功退出」假象。
- 装不上降级旧行为、绝不成为新启动失败源：
  非主线程返回 None；已有他人 wakeup fd 不抢
  （原样恢复、回落 200ms QTimer 心跳让 Python
  handler 有机会执行）；平台不支持
  set_wakeup_fd 同回落心跳。

## 影响

- kill/注销/Ctrl+C/关终端时暂存数据先落盘再退，
  退出码保留信号语义；正常关窗路径逐字不变。
  界面无可见变化，无截图。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （54 → 58）：SIGTERM 子进程 flush+143、
  SIGINT 不被吞+130、第二信号强杀卡死退出、
  main 接线顺序 + 不抢他人 wakeup fd。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
