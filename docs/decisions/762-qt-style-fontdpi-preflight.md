# ADR-762: Qt 样式与字体 DPI 预检——未知样式不再 QML 加载崩、巨值 DPI 不再画不出界面

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–761）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为额度不足
> 评论）；texts PR #2 远端 `52f9bb3`、hub
> PR #2 远端 `c525c27` 不变。voyager 不在线
> （SSH Connection closed），ADR-726–761
> 修复与 texts/hub 各一至两条提交全在本地
> 待推。本轮收 ADR-761 留下的 Qt 环境面
> 候选（ADR-758 同单点续）。

## 背景（实证）

- `QT_QUICK_CONTROLS_STYLE` 未知值：
  `setup_quick_controls_style` 尊重用户显式
  设置，但名字不存在时播种 44 文件后 QML
  加载 `module "..." is not installed`、
  traceback 退出 1。大小写敏感——`material`、
  `FUSION` 同样崩；`Basic`/`Fusion`/
  `Imagine`/`Material`/`Universal`/`Default`
  与空值正常拉起。
- `QT_FONT_DPI` 过大：`10000` 时 QPainter
  全线失效、警告洪泛（数秒 793KB stderr）；
  `6000` 同款（910KB）；`4000` 内存涨到
  被 OOM 强杀；`1000`/`1500`/`2000` 正常
  拉起且 SIGTERM 干净退出。真实显示最高
  约 400 DPI。`0`/`-5`/`abc`/`1` Qt 自己
  忽略或无害（ADR-758/761 已排除）。

## 决策

- `qt_env_preflight.sanitize_qt_env` 同单点
  扩两处判定（main 入口、Qt 导入与播种前，
  纯 stdlib，接线不变）：
  - 样式不在内置集合（Basic/Fusion/Imagine/
    Material/Universal/Default，外加本平台
    原生名 Windows 的 `Windows`、macOS 的
    `macOS`；异平台原生名在本平台设了即崩，
    一并剔除）时剔除并明说警告、按默认
    样式继续启动。自备样式模块是真扩展点，
    走既有逃生开关 `TYPETYPE_KEEP_QT_ENV=1`
    整段跳过，警告里明说。
  - `QT_FONT_DPI` 可解析为整数且 > 1000
    时剔除并明说警告、按默认 DPI 继续
    启动；解析不了（`abc`/`96.5`/`1_000`，
    Python int 认下划线而 Qt 不认，显式
    放行）与 ≤1000（含 0/负数）逐字不动。
- 回显清洗、逃生开关、`--help` 不警告、
  `bootstrap()` 不改宿主环境，全部沿
  ADR-758 口径不变。

## 影响

- 未知/大小写不对的样式与巨值 DPI 拉起时
  警告后正常启动；合法样式、合法 DPI 与
  正常环境逐字不变。界面无可见变化，
  无截图。
- 三则门禁进 `tests/test_ci_platform_closure.py`
  （90 → 93）：样式矩阵（未知/大小写/异
  平台原生名剔除、内置与本平台原生名
  不动）、DPI 矩阵（>1000 剔除、边界与
  解析不了不动）、坏样式+DPI 子进程警告
  后拉起可 TERM 且无 QPainter 洪泛 +
  逃生开关原样保留。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
- 已知局限：自备样式模块用户须显式设
  逃生开关（警告已明说）；`QT_QUICK_CONTROLS_CONF`
  等样式附属变量未实证咬人，不预检。
