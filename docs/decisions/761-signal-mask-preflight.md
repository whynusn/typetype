# ADR-761: 信号掩码预检——继承的阻塞掩码不再让 SIGTERM 全无反应

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–760）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> 三平台测试 job 仍红、其余 success，红为旧
> head，修复在本地积压）；texts PR #2 远端
> `52f9bb3` test success；hub PR #2 远端
> `c525c27` schema/hub-checks failure（本地
> ADR-012/013 已修待推，verify 无签名维持治理
> 例外）。voyager 不在线（SSH Connection
> closed），ADR-726–760 修复全在本地待推。
> 本轮补 ADR-752 信号优雅退出的继承状态面：
> handler 装对了，信号却可能永远投递不到。
> 同轮启动探针矩阵（offscreen 隔离 HOME，
> 33 例）排除：`QT_FONT_DPI=-5`、
> `QSG_RHI_BACKEND=nonexistent/vulkan`（Qt
> 自行回退并警告）、`QSG_RENDER_LOOP` 未知、
> `QT_IM_MODULE`/`QT_QPA_PLATFORMTHEME` 未知、
> `QT_LOGGING_RULES` 坏规则、
> `FONTCONFIG_FILE=/dev/null`/
> `FONTCONFIG_PATH` 不存在、坏代理环境
> （全仓 `trust_env=False` 不读）、
> `SSL_CERT_DIR`/`REQUESTS_CA_BUNDLE` 失效、
> `PYTHONINSPECT=1`、`PYTHONBREAKPOINT` 指向
> 不存在模块、`PYTHONOPTIMIZE=2`、
> `TERM=dumb`/未知、`COLUMNS/LINES` 0 与
> 巨数、无效 `LANG/LC_ALL`、失效/越界
> `TZ`、`GIT_DIR/GIT_WORK_TREE` 劫持（产品
> 无 git 子进程）、`XDG_SESSION_TYPE` 怪值、
> `QT_ACCESSIBILITY` 开、`EGL_PLATFORM`/
> `VK_ICD_FILENAMES` 失效、Mesa 覆盖、
> `QT_NO_GLIB=1`、`USER/LOGNAME` 空——均
> 正常拉起、SIGTERM 退出 143。另实证两例
> 留下轮（Qt 环境面续）：`QT_QUICK_CONTROLS_STYLE`
> 未知值播种 43 文件后 QML 加载
> RuntimeError 退出 1；`QT_FONT_DPI=10000`
> QPainter 全线失效（同 ADR-758 百分比缩放
> 形态）。

## 背景（实证）

- 信号阻塞掩码跨 `exec` 继承、handler 不
  继承。父进程在拉起子进程前阻塞
  SIGTERM/SIGINT/SIGHUP 是常见手法（进程
  管理器、守护化工具、测试驱动为防竞态先
  阻塞再由子进程自行解除），typetype 从
  未解除——ADR-752 的 handler 与 wakeup fd
  装得再对，信号也永远挂起不投递。
- 探针（QtCore + 真实
  `install_graceful_signal_shutdown` 子进程）：
  正常与继承 SIG_IGN 两形态 SIGTERM 均
  优雅退出 143；继承阻塞掩码形态 SIGTERM
  毫无反应、进程只能 SIGKILL——退出前
  flush（ADR-682 暂存落盘、字统计）与
  ADR-752 之前一样全丢，且用户连「杀不
  掉」的原因都看不到。注销/systemd stop
  场景下即被超时强杀。
- 启动期（播种/bootstrap）发出的 SIGTERM
  同样挂起：修复后应在安装完成瞬间按优雅
  退出投递，而不是解除瞬间走默认动作直杀。

## 决策

- 单点仍在 `utils.signal_shutdown`：
  `install_graceful_signal_shutdown` 收尾
  （handler、wakeup fd/QSocketNotifier 或
  心跳回落全部就绪之后）调用
  `_unblock_inherited_mask`，用
  `signal.pthread_sigmask(SIG_UNBLOCK, …)`
  只解除本模块所管信号
  （SIGINT/SIGTERM/SIGHUP/SIGBREAK 中实际
  装上的）里被继承掩码阻塞的那些；挂起
  信号随即投递走优雅退出。未管信号
  （SIGQUIT 等）逐字不动。
- `close()` 恢复继承的阻塞掩码（测试/重复
  安装不改宿主，同 ADR-756/757/758 口径）；
  首个信号后的 `_restore_handlers` 不恢复
  掩码——第二个信号强杀卡死退出的口径
  （ADR-752）不受影响。
- 无 `pthread_sigmask`（Windows）或调用
  失败一律降级旧行为，绝不成为启动失败
  源；`bootstrap()` 程序化调用不装信号
  处理、更不改宿主掩码（接线仍只在
  `main()`）。worker 子进程自此继承已解除
  的掩码，超时 kill 语义不变。

## 影响

- 继承阻塞掩码拉起时 SIGTERM/SIGINT 恢复
  优雅退出（flush 后 143/130）；安装前
  已挂起的信号同样优雅投递（含他人
  wakeup fd 心跳回落形态，探针实证）；
  正常环境逐字不变。界面无可见变化，
  无截图。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （86 → 90）：阻塞掩码子进程 SIGTERM
  优雅退出、安装前挂起信号投递、close
  恢复掩码 + 未管 SIGQUIT 不动、解除顺序
  与强杀路径不恢复掩码的接线断言；信号
  探针脚本扩 `block_mask`/`pending` 两形态。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
- 已知局限：只解除所管四信号；父进程
  阻塞 SIGQUIT 等未管信号时其默认动作
  仍不投递（非本模块口径）。下轮候选：
  `QT_QUICK_CONTROLS_STYLE` 未知值崩溃与
  `QT_FONT_DPI` 巨值 QPainter 失效
  （ADR-758 Qt 环境面续）。
