# ADR-763: Qt 逐屏缩放预检——逐屏倍数过大不再画不出界面/抗 SIGTERM

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–762）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED）；
> texts PR #2 远端 `52f9bb3`、hub PR #2 远端
> `c525c27` 不变。voyager 不在线（SSH Connection
> closed），ADR-726–762 修复与 texts/hub 各一至
> 两条提交全在本地待推。本轮收 ADR-758 全局缩放
> 预检漏掉的逐屏版（同单点续）。

## 背景（实证）

- `QT_SCREEN_SCALE_FACTORS` 是 `QT_SCALE_FACTOR`
  的逐屏版（`2;1.5` 或 `HDMI-1=2;DP-1=1.5`，
  多屏用户按屏调缩放的正道），ADR-758 只判定
  全局版、逐屏版无人判定。实测（offscreen 隔离
  HOME）：`100`（百分比手误同款）QPainter 全线
  失效、警告洪泛（9 秒 577KB stderr），
  `100;1` 同款（625KB）；`20`/`50` 拉起后
  SIGTERM 退不掉只能 SIGKILL；`1e9` 播种都
  拖不完（9 秒只落 73/114 文件）。`10` 正常
  拉起且 SIGTERM 干净退出。
- 与全局版不同，逐屏版的 `0`/`0;0`/`-1`/
  `0.01`/`nan`/`inf`/`abc` Qt 自己忽略、正常
  启动（全局版 `0`/`nan`/`0.01` 是空转抗
  SIGTERM）；`1;100` 与具名 `offscreen=100`
  在单屏 offscreen 上不咬——坏值在第二屏/
  具名屏上，单屏机看不见、多屏机即咬。
- 同轮探针排除（Qt 自行降级、不预检）：
  `QT_DEVICE_PIXEL_RATIO=100/0`、
  `QT_AUTO_SCREEN_SCALE_FACTOR=1`、
  `QT_QUICK_CONTROLS_CONF` 指向不存在文件
  （Qt 自己警告点名）/目录、Material 主题/
  变体未知值、`QT_QPA_FONTDIR` 不存在、
  `QT_XCB_GL_INTEGRATION`/`QT_OPENGL`/
  `QT_ANGLE_PLATFORM`/`QT_RHI_BACKEND`/
  `QSG_ANTIALIASING_METHOD` 未知值、
  `QT_MESSAGE_PATTERN` 垃圾、
  `QT_QUICK_FLICKABLE_WHEEL_DECELERATION`
  nan/巨值、`QT_WAYLAND_FORCE_DPI=10000`
  均正常拉起 SIGTERM 干净退出。

## 决策

- `qt_env_preflight.sanitize_qt_env` 同单点扩
  一处判定（main 入口、Qt 导入与播种前，纯
  stdlib，接线不变）：`QT_SCREEN_SCALE_FACTORS`
  任一条目（分号分隔，`值` 或 `屏名=值`）可
  解析为有限数且 > 10（与全局版上限同口径：
  真实显示缩放最高约 4，10 以上只可能是百分
  比手误）时整串剔除并明说警告、按默认缩放
  继续启动；解析不了、非有限（nan/inf）、
  ≤10（含 0/负数/极小值）与下划线形态（Qt
  不认）逐字不动——只收实证咬人的形态。
- 回显清洗、逃生开关 `TYPETYPE_KEEP_QT_ENV=1`
  整段跳过、`--help` 不警告、`bootstrap()`
  不改宿主环境，全部沿 ADR-758 口径不变。

## 影响

- 逐屏缩放写成百分比/巨值的用户拉起时警告后
  正常启动；合法逐屏缩放与正常环境逐字不变。
  界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （93 → 95）：逐屏矩阵（单值/第二屏/具名/
  混杂坏值剔除、边界与 Qt 忽略形态不动）、
  坏值子进程警告后拉起可 TERM 且无 QPainter
  洪泛 + 逃生开关原样保留。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：整串剔除会连带丢掉同串里合法的
  其他屏倍数（警告已明说正确写法，用户改对
  坏条目即可恢复）；确需 >10 逐屏缩放走逃生
  开关自担。
