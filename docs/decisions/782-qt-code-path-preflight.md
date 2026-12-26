# ADR-782: Qt 代码加载路径预检——相对条目不再让当前目录假模块顶替内置模块

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–781）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，远端 CI 仍是旧 head 的结果，
> ADR-726–781 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3` CI success、hub PR #2 远端
> `c525c27` CI failure 为 verify 无签名既有
> 治理例外，公开 API 实查；voyager 不在线
> （SSH Connection closed），三仓积压待推。

## 背景（实证）

- ADR-780 收了继承 `PATH` 的空/相对条目、
  ADR-781 收了动态链接器搜索路径，同一 cwd
  查找面还有 Qt 代码加载路径一侧此前无人
  判定：`QT_PLUGIN_PATH` /
  `QT_QPA_PLATFORM_PLUGIN_PATH` /
  `QML2_IMPORT_PATH` / `QML_IMPORT_PATH`
  的相对条目按当前目录解析、且排在内置路径
  之前。Qt 开发环境常全局带
  `QML2_IMPORT_PATH=./qml`、
  `QT_PLUGIN_PATH=./plugins` 之类相对值，
  从不可信目录（下载目录、解压的压缩包、
  共享目录）启动时，目录里的假模块/假插件
  先于内置的被加载。
- 实测（offscreen 隔离 HOME）：小 Qt 程序
  查得 `QT_PLUGIN_PATH=.` 时
  `libraryPaths()[0]` 是 cwd（内置 plugins
  之前），`QML2_IMPORT_PATH=.` /
  `QML_IMPORT_PATH=rel` 时 cwd 解析结果在
  内置 `Qt/qml` 之前；cwd 放假
  `QtQuick/Controls/qmldir`（空模块）+
  `QML2_IMPORT_PATH=.`（`.`/`sub`/
  `.:/nonexist`/`/nonexist:.` 与
  `QML_IMPORT_PATH=.` 各形态）启动，播种
  55/114 后 QML 加载崩
  （`ApplicationWindow is not a type`）
  裸 traceback 退出 1。
- 与 PATH/链接器不同：空条目 Qt 自己忽略、
  不指 cwd（实测 `QT_PLUGIN_PATH=:/nonexist`
  的 `libraryPaths()` 与
  `QML2_IMPORT_PATH=:/nonexist` 的
  `importPathList()` 均无 cwd），整串为空
  同样忽略；相对条目指向不存在目录时 Qt
  过滤掉。`QT_QML_IMPORT_PATH` 实测不被
  Qt 读取。同轮排除（播满 114 存活）：
  `PYTHONWARNINGS=error`、
  `QT_LOGGING_RULES=*.debug=true`、
  `XDG_DATA_DIRS=.`/`XDG_CONFIG_DIRS=.`、
  `FONTCONFIG_PATH=.`（cwd 放空
  fonts.conf）、`GIO_EXTRA_MODULES=.`、
  `OPENSSL_MODULES=.`。

## 决策

- `qt_env_preflight` 同单点扩
  `_sanitize_qt_code_path`：main 在 Qt 导入
  前（既有 `sanitize_qt_env` 调用点，
  `--help` 已在 CLI 判定退出、不警告）判定
  四个变量，剔除非空相对条目并逐变量明说，
  子进程继承净化后环境。
- 逐字保留：未设、整串为空、空条目（Qt
  忽略）、绝对条目（含不存在）、`qrc:`
  资源条目（分隔符为 `;` 时可表达）。剔完
  只剩空条目时整变量删除。逃生开关沿用
  `TYPETYPE_KEEP_QT_ENV=1` 整段跳过（确需
  相对插件/QML 路径的开发形态自担）；
  bootstrap() 程序化调用不改宿主环境；
  守卫不成为新启动失败源。
- 已知局限：绝对路径指向可写目录是用户
  显式配置，不在此判定（同 ADR-780）；
  `QT_QUICK_CONTROLS_CONF` 等单文件配置
  变量的相对值不在本轮口径（ADR-778 只收
  特殊文件形态）。

## 影响

- 带相对 Qt 代码路径从不可信目录启动的
  用户，启动时看到明说警告后照常运行，
  cwd 假插件/QML 模块不再顶替内置模块；
  正常环境（未设/全绝对/空条目）逐字不变、
  无警告。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （131 → 133）：判定矩阵（未设/空串/全
  绝对/空条目/qrc 不动、四变量相对条目
  剔除明说、剔空删除、逃生开关不动）与
  子进程形态（`QML2_IMPORT_PATH=.` + cwd
  假 `QtQuick/Controls` 警告播满、逃生开关
  原样 QML 加载崩退出 1、`--help` 退出 0
  不警告、接线顺序在 Qt 导入之前且
  bootstrap 不改宿主）；safe_write 计数
  不变（23，警告走既有 qt_env 通道）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
