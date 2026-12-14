# ADR-765: Qt 致命警告预检——继承的 QT_FATAL_WARNINGS 不再让良性警告 abort 整个进程

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–764）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED）；
> texts PR #2 远端 `52f9bb3`、hub PR #2 远端
> `c525c27` 不变（公开 API 实查）。voyager 不在线
> （SSH Connection closed），ADR-726–764 修复与
> texts/hub 各一至两条提交全在本地待推。本轮收
> ADR-758 Qt 环境预检未判定的致命警告开关。

## 背景（实证）

- `QT_FATAL_WARNINGS` / `QT_FATAL_CRITICALS` 是
  Qt 开发/CI 环境常全局设置的调试开关（让第一条
  警告/critical 直接 abort 以便抓栈）。继承到本
  应用后，任何一条良性 Qt 警告都会杀掉整个进程：
  实测（offscreen 隔离 HOME）`QT_FATAL_WARNINGS=1`
  加未知 `-style nonexistent-xyz`（Qt 本会警告后
  忽略、列出可用样式）播种只落 30/114 文件即
  abort（退出 -6、无说明）；加 `-qmljsdebugger`
  忽略警告落 33 文件 abort；`minimal` 平台插件
  警告同样 abort。自有消息处理器救不了：警告
  照常进日志、随后照样 abort。真实桌面上插件/
  字体/QML 的良性警告并不罕见，等于装了这个
  环境变量的机器上应用随机启动即崩或用中途崩。
  单独设置而无警告时能正常拉起（干净 offscreen
  无 Qt 警告），所以更难排查。
- 取值语义实测反直觉（小脚本 qWarning/qCritical
  矩阵）：空串、`0`/`00`/`+0`、`2`/`10`/
  `2147483647` 不致命；`1`、负数（`-1`/`-100`）、
  解析不了的值全致命——包括 `false`、`bogus`、
  空白串、`1_0`、`0.0`、溢出 int32 的
  `2147483648`。即「设了 false 想关掉」反而致命。
- 同轮探针排除（Qt 自行降级、不预检）：
  `-qwindowopacity`（Qt 不认、ADR-753 按未知
  开关退出 2 明说）、`-qmljsdebugger=port:0,block`
  （调试未启用、Qt 警告忽略）、
  `QT_QUICK_CONTROLS_STYLE_PATH`/`QML_IMPORT_PATH`/
  `QML2_IMPORT_PATH` 不存在、`OPENSSL_CONF`
  不存在/目录、`TMPDIR`/`XDG_RUNTIME_DIR`
  不存在/指向文件、`FONTCONFIG_FILE` 不存在
  （仅一行 fontconfig 报错）、`QT_DEBUG_PLUGINS=1`、
  `QT_LOGGING_RULES=*=true`（日志变多不崩）、
  Material/Imagine/Universal 主题未知值、
  `XCURSOR_SIZE` 巨值、光标/GTK 主题未知、
  `QSG_RENDER_LOOP`/`QT_OPENGL`/`QT_ANGLE_PLATFORM`/
  `QT_WAYLAND_CLIENT_BUFFER_INTEGRATION` 未知值、
  `QT_IM_MODULE=qtvirtualkeyboard`、
  `QT_MEDIA_BACKEND` 未知、失效 `PULSE_SERVER`、
  `SSL_CERT_FILE`/`REQUESTS_CA_BUNDLE` 不存在、
  `MALLOC_ARENA_MAX` 巨值、`GLIBC_TUNABLES` 垃圾、
  `-reverse`/`-sync`、`-qwindowtitle`/`-name`/
  `-title` 10 万字、`-qwindowicon` 不存在、
  `-background`/`-foreground` 未知颜色、
  `-visual`/`-inputstyle` 未知值、
  `-platformpluginpath` 不存在、
  `offscreen:size=` 巨值/0/1/垃圾（env 与参数两形）、
  `minimal`/`vnc` 平台、`QT_QPA_EGLFS_*`/
  `QT_QPA_FB_*` 巨值（未选该平台不生效）、
  `PYTHON_KEYRING_BACKEND` 指向不存在模块
  （密钥环降级明说）、`TYPETYPE_LOG_FILE` 指向
  `/dev/full`/`/dev/null`/目录（文件日志降级明说）
  均正常拉起 SIGTERM 干净退出。
  `PYTHONHASHSEED=abc` 在解释器预初始化即 fatal、
  本进程代码无从拦截，不在本单点口径内。

## 决策

- `qt_env_preflight.sanitize_qt_env` 同单点新增
  判定（main 入口、Qt 导入与播种之前，纯
  stdlib）：`QT_FATAL_WARNINGS` /
  `QT_FATAL_CRITICALS` 为致命形态（非空且不是
  0 或 ≥2 的 int32 整数）时从环境剔除并明说
  警告、按默认启动；空串/`0`/≥2 等不致命形态
  与无关变量逐字不动。回显清洗沿 ADR-758
  （剥控制字符、截断）。
- 逃生开关 `TYPETYPE_KEEP_QT_ENV=1` 整段跳过
  （确需用致命警告调试本应用的用户自担）；
  `--help`/`--version` 在判定之前退出、不警告；
  `bootstrap()` 程序化调用不改宿主环境，同
  ADR-758 口径。

## 影响

- 全局设了致命警告开关（Qt 开发/CI 机器）的
  用户拉起时警告后正常启动，良性 Qt 警告不再
  abort 整个进程、播种不再半途而废；正常环境
  与不致命形态逐字不变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （97 → 99）：致命/不致命取值矩阵（两变量）、
  致命开关 + 未知 `-style` 子进程警告后拉起
  可 TERM 且逃生开关原样保留。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：确需致命警告调试走逃生开关；
  `PYTHONHASHSEED` 等解释器预初始化面不在
  本单点口径内。
