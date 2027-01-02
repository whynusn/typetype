# ADR-770: 栈上限预检——继承的 RLIMIT_STACK 过低不再界面加载失败

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–769）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED）；
> voyager 不在线（SSH Connection closed），
> ADR-726–769 修复与 texts/hub 提交全在本地待推。
> 本轮收 ADR-757/766/769 启动资源预检未判定的
> 栈上限面。

## 背景（实证）

- shell profile 的 `ulimit -s`、systemd 单元的
  `LimitSTACK=` 会给进程压一个远低于 QML 引擎
  需要的栈上限（桌面默认 8 MiB）。此前无人
  判定，实测（offscreen 隔离 HOME，播满为
  114 个文件）：硬上限 64 KiB 时进程在进入
  main 之前即段错误（退出 -11）、零输出，
  `--help` 同款；128 KiB 时播种只落 71 个、
  QML 加载 `RangeError: Maximum call stack
  size exceeded` 洪泛约 484 KB、界面不可用，
  进程却照常运行；192 KiB 播满但仍有
  RangeError；256 KiB 起启动干净。软上限
  128 KiB、硬无穷同款咬人——明明无特权即可
  抬升，却无人抬。
- 同轮排除的环境面（均正常播满拉起）：
  RLIMIT_MEMLOCK/MSGQUEUE 硬上限 0、
  RLIMIT_SIGPENDING 16、RLIMIT_RSS 1 MiB、
  RLIMIT_CORE 0、PYTHONOPTIMIZE=1/2、
  PYTHONUSERBASE 下 json.py 影子与
  usercustomize 抛错（venv 下用户站不生效）、
  QT_NO_GLIB、QT_ACCESSIBILITY=1 与失效
  AT_SPI_BUS_ADDRESS、COLUMNS=10/LINES=5
  下 --help、TERM=dumb/未知值、LC_ALL=
  de_DE.UTF-8（locale 不存在仅警告）、
  QT_AUTO_SCREEN_SCALE_FACTOR=0、
  QT_USE_PHYSICAL_DPI=1、
  QT_DISABLE_HIGHDPI_SCALING=1、失效
  WAYLAND_DISPLAY + XDG_SESSION_TYPE=
  wayland（offscreen 平台下）、
  XDG_CURRENT_DESKTOP/DESKTOP_SESSION
  未知值、GTK_THEME 未知值、XMODIFIERS/
  QT_IM_MODULE/GTK_IM_MODULE 未知值、
  PYTHONINTMAXSTRDIGITS=640。
  PYTHONINTMAXSTRDIGITS=100 在解释器配置
  期 fatal 并明说原因（must be >= 640），
  进程内无从预检，不作判定面。

## 决策

- `startup_resources` 同单点扩
  `raise_stack_soft_limit`（同 fd/内存/文件
  大小口径）：软上限低于功能下限 8 MiB
  （桌面默认量级）时在硬上限内抬升，硬无穷
  只抬到下限、不整段摘掉用户上限；已达
  下限/无穷逐字不动。主线程栈按当前上限
  按需增长、之后建的线程默认栈大小同取该
  上限，进程内抬升实证有效（软 128 KiB
  硬无穷抬升后播满、无 RangeError）。
- 硬上限本身低于危险线 256 KiB（取实测
  死/活之间：192 KiB 仍有 RangeError、
  256 KiB 干净）时界面必坏，main 在 CLI
  判定后、播种与 Qt 导入前明说上限值、后果
  与出路（ulimit -s / LimitSTACK=）退出 1
  零播种（同内存口径 ADR-766）；危险线与
  下限之间随启动警告明说后继续运行；
  `--help` 不受影响。
- 抬升在 worker 分发之前（worker 同受益）；
  逃生开关 `TYPETYPE_KEEP_STACK_LIMIT=1`
  整段跳过（不抬升、不退出、不警告，后果
  自负）；bootstrap() 程序化调用不改宿主
  进程上限；预检失败降级放行，绝不成为新
  启动失败源。

## 影响

- 全局设了低 `ulimit -s` 的用户软上限被抬到
  功能下限后正常启动；硬上限过低者启动时
  明说原因与出路，不再面对 RangeError 洪泛
  的坏界面；正常环境逐字不变。界面无可见
  变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （107 → 109）：抬升矩阵（软低硬无穷只抬到
  下限、硬封顶暴露生效值、硬即软不动、已达
  下限/无穷不动、逃生开关、Windows、get/set
  失败降级、危险线判定）与子进程形态（软
  128 KiB 抬升后播满无警告、硬 128 KiB 明说
  退出 1 零播种、硬 512 KiB 警告后播满、
  逃生开关原样落不满、`--help` 退出 0 无
  警告、接线顺序）；safe_write 计数 10 → 11。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：硬上限 64 KiB 量级时进程在进入
  main 之前即段错误零输出，进程内预检够
  不着（同 ADR-767 encodings.py 影子局限）；
  该量级远低于任何桌面默认，属宿主配置
  事故，出路是提高宿主上限。
