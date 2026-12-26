# ADR-766: 内存上限预检——继承的 RLIMIT_AS/DATA 过低不再播种后 abort

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–765）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED；
> 远端 check-runs 2 项 success）；texts PR #2
> 远端 `52f9bb3`、hub PR #2 远端 `c525c27`
> 不变（公开 API 实查）。voyager 不在线（SSH
> Connection closed），ADR-726–765 修复与
> texts/hub 各一至两条提交全在本地待推。本轮收
> ADR-757 启动资源预检未判定的内存上限面。

## 背景（实证）

- shell profile 的 `ulimit -v`/`ulimit -d`、systemd
  单元的 `LimitAS=`/`LimitDATA=` 会给进程压一个
  远低于 Qt 应用实际虚拟内存的上限（稳态实测
  VmPeak 约 903 MiB、RSS 约 229 MiB、8 线程）。
  此前无人判定，实测（offscreen 隔离 HOME）：
  RLIMIT_AS 硬上限 256 MiB 播种 30/114 文件后
  `ImportError: libQt6QuickTemplates2.so.6:
  failed to map segment` 裸 traceback 退出 1；
  512 MiB 播满 114 文件、QML 加载中途
  `cannot allocate memory for thread-local data:
  ABORT` 退出 127（另一轮段错误 -11）；640 MiB
  起正常拉起。RLIMIT_DATA 硬上限 128 MiB 播种
  74 文件后 `std::bad_alloc` abort（-6），
  256 MiB 正常。软上限低、硬上限无穷同样咬人
  （软 512 MiB 实测播满后段错误），而软上限本可
  无特权抬升。
- 同轮探针排除（自行降级/不预检）：已删 cwd
  （正常拉起，仅 fontconfig 一行报错）、`PWD`
  说谎、`PATH` 未设/为空（仅 loginctl 探测警告
  明说）、`USER`/`LOGNAME` 未设、`LC_ALL` 不存在
  /垃圾值/`zh_CN.GBK`（locale 警告后正常）、
  `DBUS_SESSION_BUS_ADDRESS` 失效/垃圾、
  `QT_IM_MODULE=ibus`/`fcitx` 无守护进程、
  `XDG_RUNTIME_DIR` mode 755、`HOME` 指向文件、
  配置目录符号链接环（ADR-749/757 明说降级）、
  XDG 根 2400 字符深路径（字统计降级内存库明说）、
  RLIMIT_STACK 256 KiB、RLIMIT_NPROC 64、
  RLIMIT_FSIZE 1 MiB（字体播种失败明说跳过）、
  `XAUTHORITY`/`GTK_MODULES`/`OPENSSL_MODULES`/
  `QT_PLUGIN_PATH`/`EDITOR`/`BROWSER`/`SHELL`
  失效、`HOSTNAME` 10 万字、`TERM`/`TERMINFO`
  失效、`XDG_DATA_DIRS` 指向 FIFO、
  `XDG_CONFIG_DIRS` 不存在，均正常拉起 SIGTERM
  干净退出；失效 Wayland/X11 显示由 ADR-754
  明说退出。`RLIMIT_CPU` 是有意的时间政策、不
  预检。`PYTHONPATH` 遮蔽标准库（`json.py`/
  `PySide6.py` 影子模块）实测裸 traceback 退出
  1——真实缺口，留作下一轮候选，不在本单点口径。

## 决策

- `startup_resources.raise_memory_soft_limits`
  同单点新增（main 入口一切判定之前、纯 stdlib，
  同 ADR-757 fd 抬升口径）：RLIMIT_AS 软上限低于
  功能下限 1 GiB、RLIMIT_DATA 低于 512 MiB 时
  在硬上限内抬升——硬无穷只抬到下限（不整段
  摘掉用户上限），硬低于下限抬到硬上限；已达
  下限/无穷/Windows/调用失败不动降级。
- 硬上限本身低于危险线（AS 576 MiB、DATA
  192 MiB，取实测死/活之间）时内存无降级路：
  `memory_limit_problem` 在 CLI 判定后、单实例
  与播种/Qt 导入前明说（上限值、至少需要量、
  `ulimit`/systemd 出路）退出 1，零播种——播满
  后 abort 比启动前明说退出更糟，同 ADR-754
  显示预检口径。硬上限在危险线与下限之间时
  抬到硬上限、警告后继续。`--help`/`--version`
  在判定之前退出、不受影响；worker 分发在抬升
  之后、判定之前（worker 内存需求低，不拦）。
- 逃生开关 `TYPETYPE_KEEP_MEMORY_LIMITS=1`
  整段跳过（不抬升、不退出，后果自负）；
  `bootstrap()` 程序化调用不改宿主上限，同
  ADR-757 口径。

## 影响

- 压了低内存软上限的用户抬升后正常启动；硬
  上限过低的用户启动前得到明说与出路，不再
  播种半途裸 traceback/abort；正常环境逐字
  不变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （99 → 101）：抬升矩阵（软低硬无穷/硬封顶/
  硬低于危险线/已达下限/逃生开关/Windows/
  调用失败）与子进程形态（硬 512 MiB 退出 1
  零播种无 traceback、`--help` 不受影响、软
  512 MiB 硬无穷抬升后拉起播种、接线顺序）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：cgroup `MemoryMax=` 不在 rlimit
  口径内（内核 OOM killer 面，进程内无从预检）；
  `PYTHONPATH` 遮蔽留下一轮。
