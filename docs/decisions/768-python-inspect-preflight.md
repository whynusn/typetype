# ADR-768: Python 交互模式预检——PYTHONINSPECT 不再让退出挂 REPL

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–767）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED；
> 远端 check-runs 为旧 head 既有状态，ADR-726–767
> 修复待推）。texts PR #2 远端 `52f9bb3`、hub
> PR #2 远端 `c525c27`（公开 API 实查）。voyager
> 不在线（SSH Connection closed），三仓积压待推
> 不变。

## 背景（实证）

- 继承的 `PYTHONINSPECT`（开发者 shell profile
  全局设置）或 `-i` 开关让解释器在脚本结束时进入
  交互 REPL：`sys.exit` 不退出，而是抛
  `SystemExit` traceback 后停在 `>>>` 提示符。
  此前无人判定，实测（offscreen 隔离 HOME）：
  `--help`/`--version` 打印后 traceback、退出码
  0 变 1，stdin 是终端时无限挂在 REPL（pty 实证
  3 秒后进程仍活、提示符在等输入）；未知开关
  退出码 2 变 1；worker 分发
  （`--typetype-worker=bogus`）退出码 2 变 1，
  正常完成的 worker 同样 traceback，父进程把
  成功判失败（stdin 管道未关时还会挂住读协议的
  管道）。GUI 本体走 `os._exit` 不受影响，但
  启动期一切 `sys.exit` 判定（CLI/内存/显示/
  单实例）与未捕获异常都挂住进程、占着单实例
  锁，关掉窗口也退不干净、再启动被单实例守卫
  拒绝。取值语义实测：空串与 `0` 不开启，
  `false`/`yes` 等任意其他非空值都开启。
- 同轮探针排除（自行降级/不预检，均正常拉起
  播种 114 文件 SIGTERM 干净退出）：
  `PYTHONWARNINGS=error`（含
  Deprecation/ResourceWarning 全 error）、
  `PYTHONBREAKPOINT` 不存在、`PYTHONPROFILEIMPORTTIME`
  （--help 退出 0，仅 stderr 刷导入计时）、
  `QT_RHI_BACKEND` 未知/vulkan/metal、
  `QSG_RENDER_LOOP` 未知/windows、代理环境
  畸形/socks5/坏端口/`NO_PROXY` 垃圾（全仓
  httpx 恒 `trust_env=False`，本就不读）、
  `SSL_CERT_FILE`/`SSL_CERT_DIR` 不存在、
  `QML2_IMPORT_PATH` 影子 QtQuick/RinUI 空模块、
  `QT_PLUGIN_PATH`/`QT_QPA_PLATFORM_PLUGIN_PATH`
  损坏平台插件或不存在、`GIO_MODULE_DIR` 损坏
  模块、`GSETTINGS_SCHEMA_DIR` 不存在、
  `QT_QUICK_CONTROLS_CONF` 不存在（Qt 自己警告
  后继续）/坏样式名、`QT_QPA_FONTDIR` 不存在、
  `EGL_PLATFORM`/`LIBGL_DRIVERS_PATH`/
  `MESA_LOADER_DRIVER_OVERRIDE`/
  `QT_XCB_GL_INTEGRATION`/
  `QT_WAYLAND_SHELL_INTEGRATION` 未知值、
  `QT_LOGGING_RULES=*=false`、QML 磁盘缓存路径
  指向文件下、`QT_QPA_PLATFORMTHEME` 未知值。

## 决策

- 新增 `src/backend/utils/python_inspect_preflight.py`
  单点（`sanitize_python_inspect`，纯 stdlib），
  main 入口在继承状态修复之后、worker 分发与
  CLI 判定之前调用；以 `sys.flags.inspect` 为准
  判定开启（不自己解析取值语义），未开启逐字
  不动、零警告。
- 开启时剔除环境里的 `PYTHONINSPECT`、带防环
  标记 `TYPETYPE_PYTHON_INSPECT_REEXEC=1` 以
  重构命令（不带 `-i`，两种来源一并收掉；打包
  形态 `argv[0]` 即二进制不重复拼解释器）自动
  重启自身一次，明说警告后照常启动；重启后
  环境不再含该变量，worker 子进程天然干净。
  已重启过仍开启、启动形态不可重构
  （`-c`/`-m`/stdin）或 exec 失败时明说降级
  按现状继续，并同样剔除环境变量护住子进程；
  预检绝不成为新的启动失败源。
- 逃生开关 `TYPETYPE_KEEP_PYTHON_INSPECT=1`
  整段跳过（确需交互调试的用户自担，环境逐字
  不动）；`bootstrap()` 程序化调用不改宿主
  进程。`--help` 在该环境下先警告（stderr）后
  照常输出帮助退出 0。

## 影响

- 全局设了 `PYTHONINSPECT` 的开发者警告后正常
  启动与退出，`--help` 退出码与 worker 判定
  恢复原义；正常环境逐字不变。界面无可见
  变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （103 → 105）：重启矩阵（未开启/逃生开关
  逐字不动、剔除+防环标记+命令重构、打包
  形态、防环降级、不可重构形态、重启失败）与
  子进程形态（`PYTHONINSPECT=1` 警告后
  `--help` 退出 0 无 traceback、未知开关与
  worker 退出码恢复 2、`-i` 同款收掉、逃生
  开关保留 traceback 退出 1、正常启动播种
  拉起 SIGTERM 干净退出、接线顺序）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：逃生开关或降级形态下本进程的
  `sys.flags.inspect` 改不了，退出仍停 REPL
  （已明说出路）；ui_probe/pytest 等开发入口
  不经本预检（同 bootstrap 口径，开发入口
  本就是交互调试面）。
