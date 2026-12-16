# ADR-764: Qt 窗口几何预检——巨值 -qwindowgeometry 不再画不出界面/抗 SIGTERM

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–763）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED）；
> texts PR #2 远端 `52f9bb3`、hub PR #2 远端
> `c525c27` 不变。voyager 不在线（SSH Connection
> closed），ADR-726–763 修复与 texts/hub 各一至
> 两条提交全在本地待推。本轮收 ADR-753 命令行
> 预检透传的 Qt 开关里唯一实证咬人的带值开关。

## 背景（实证）

- ADR-753 起 Qt 自有开关原样透传给 QApplication，
  其中 `-qwindowgeometry`（初始窗口几何，启动
  脚本/窗口管理器集成按显示尺寸计算后传入）
  的值无人判定。实测（offscreen 隔离 HOME）：
  `100000x100000+0+0` QPainter 全线失效、警告
  洪泛（9 秒约 1.5MB stderr），无偏移形与双
  横线形同款；`50000x50000` 同款洪泛；
  `20000x20000` 与单边巨值 `1000000x10` 拉起
  后 SIGTERM 退不掉只能 SIGKILL（ADR-752 的
  退出 flush 全丢）；`16384x16384` SIGTERM
  退出拖慢数秒。多次出现时 Qt 取最后一次
  （坏值在前、合法在后不咬，反之咬）。
- 合法大窗口不咬：`15360x8640`（4 台 8K 拼接
  跨度）、`16384x8192`、`20000x10000`、
  `32768x4096`、`30000x1000`、`100000x100`
  均正常拉起 SIGTERM 干净退出。Qt 自己忽略的
  形态也不咬：`= `形（`-qwindowgeometry=...`）、
  大写 `X`、负尺寸、只有偏移（`+100000+100000`）、
  `bogus`、`0x0`、巨值偏移。
- 同轮探针排除（Qt 自行降级、不预检）：
  `-style` 未知值（Qt 警告并列出可用样式）、
  `-stylesheet` 不存在/目录、`-font Sans,10000`、
  `-geometry 100000x100000`（widget 几何，
  QML 窗口不受影响）、`-plugin`/`-platformtheme`/
  `-im`/`-session` 未知值、`-ncols` 巨值均正常
  拉起；环境侧 `QT_SCALE_FACTOR_ROUNDING_POLICY`/
  `QT_DPI_ADJUSTMENT_POLICY` 未知值（Qt 警告
  点名）、`QT_USE_PHYSICAL_DPI=1`、
  `QT_ENABLE_HIGHDPI_SCALING=0`、
  `QT_AUTO_SCREEN_SCALE_FACTOR=0`、
  `QT_FONT_DPI=96.5/1e9/-10000`、
  `QT_SCALE_FACTOR=1,25/0x10/1_00`、
  `QT_LOGGING_RULES` 垃圾、`QML_DISK_CACHE_PATH`
  不存在、Material accent/Universal 主题未知值、
  `QT_QUICK_CONTROLS_IMAGINE_PATH` 不存在、
  `QT_PLUGIN_PATH` 不存在、
  `QT_QPA_PLATFORMTHEME` 未知值、
  `QT_ACCESSIBILITY=1`、`QT_NO_GLIB=1`、
  `QT_X11_NO_MITSHM=1` 均正常拉起 SIGTERM
  干净退出。

## 决策

- `cli_args.sanitize_qt_args` 同单点新增判定
  （main 入口、CLI 判定后 Qt 导入与播种前，
  纯 stdlib）：`-qwindowgeometry`/`--qwindowgeometry`
  的值可解析为 `WxH` 或 `WxH±X±Y` 且单边
  >32768 或面积 >16384×8192（约 1.34 亿像素）
  时，整对开关剔除并明说警告、按默认窗口尺寸
  继续启动；多次出现逐对判定（合法的一对保留
  并生效）。合法几何、其他 Qt 开关与其值、
  Qt 忽略形态（`=` 形/大写 `X`/负尺寸/只有
  偏移/解析不了）逐字不动、顺序不变；其他
  带值开关的值即使长得像 `-qwindowgeometry`
  也不误判（按带值开关消费口径扫描）。
- 回显清洗沿 ADR-753（剥控制字符、截断）；
  逃生开关 `TYPETYPE_KEEP_QT_ARGS=1` 整段
  跳过；`--help`/`--version` 在判定之前退出、
  不警告；`bootstrap()` 程序化调用不改宿主
  argv，同 ADR-758 口径。

## 影响

- 启动脚本算错几何（倍乘/拼接跨度误算）的
  用户拉起时警告后正常启动，不再画不出界面
  或抗 SIGTERM 丢退出 flush；合法几何与正常
  启动逐字不变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （95 → 97）：几何矩阵（巨值/双横线/多次
  出现剔除、合法大窗口与 Qt 忽略形态不动、
  逃生开关、接线顺序）、坏几何子进程警告后
  拉起可 TERM 且无 QPainter 洪泛。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：面积上限按光栅内存与实测拖慢点
  定，确需超限窗口（巨型拼接墙）走逃生开关
  自担；`-geometry`（widget 几何）实测不影响
  QML 窗口，不判定。
