# ADR-784: PYTHONEXECUTABLE 预检——继承的宿主解释器路径不再弄丢 venv 前缀

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–783）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，远端 CI 仍是旧 head 的结果，
> ADR-726–783 修复全在本地待推）；texts PR #2
> 远端 `52f9bb3` CI success、hub PR #2 远端
> `c525c27` CI failure 为 verify 无签名既有
> 治理例外，公开 API 实查；voyager 不在线
> （SSH Connection closed），三仓积压待推。

## 背景（实证）

- 继承环境预检已收 PYTHONPATH 遮蔽
  （ADR-767）、PYTHONINSPECT（ADR-768）、
  PYTHONSAFEPATH（ADR-771），同族的
  `PYTHONEXECUTABLE` 此前无人判定：该变量
  非空时 CPython 把它原样当
  `sys.executable`，且安装前缀按它的路径
  推导。带内嵌 Python 的宿主应用
  （Blender/FreeCAD/QGIS 类）常为子进程
  预置此变量指向宿主解释器，从其终端/
  插件拉起本应用时即继承到错误值。
- 实测（venv 解释器拉起）：`PYTHONEXECUTABLE`
  指向 `/bin/false`、系统 python、不存在
  路径、裸名 `python3` 四形态，
  `sys.executable` 均被原样劫持、
  `sys.prefix` 落回 `/usr`，venv 的
  `pyvenv.cfg` 找不到、site-packages 整段
  丢失，播种 1/114 后 PySide6 导入裸
  traceback 退出 1。真实被拉起的解释器
  保存在 `sys._base_executable`（四形态
  均为 venv python）；变量未设、空串
  （解释器忽略）、恰等于真实解释器时
  前缀正确、播满。相对值指向同一文件
  （`.venv/bin/python`）前缀虽对，
  `sys.executable` 仍是相对串，worker
  子进程与更新重启以它拉起时按彼时 cwd
  解析，同样不可靠。
- 即便导入侥幸成功（依赖另在
  PYTHONPATH 上），`worker_command` 与
  更新重启都以 `sys.executable` 拼命令，
  会拉起错的二进制（`/bin/false` 即
  worker 全灭）。
- 同轮排除（均播满存活）：未知
  `QT_QUICK_CONTROLS_CONF` 不存在路径
  （Qt 自行警告；未知样式已由 ADR-762
  收）、`QSG_RENDER_LOOP` 坏值、
  `FONTCONFIG_FILE=/dev/null`（fontconfig
  明说报错降级）、`QT_IMAGEIO_MAXALLOC=1`、
  `QT_QPA_PLATFORMTHEME` 坏值、
  `XDG_CURRENT_DESKTOP=KDE`、
  `OPENSSL_CONF=/dev/null`、
  `G_DEBUG=fatal-warnings,fatal-criticals`、
  `ICU_DATA` 不存在、`QT_NO_GLIB=1`、
  `PYTHONDEVMODE=1`、`PYTHONOPTIMIZE=2`、
  `QT_IM_MODULE` 坏值（离屏无输入法面）、
  `PWD` 不存在、`TZ=XXX+999`、
  `QT_QPA_GENERIC_PLUGINS` 坏值、
  `WAYLAND_SOCKET=999`（离屏平台不读）。

## 决策

- `inherited_state` 同单点扩
  `sanitize_python_executable_env`：main
  最前（一切自重启——链接器 ADR-781、
  locale ADR-746——与 worker 分发之前，
  那些重启命令都以 `sys.executable` 拼）
  判定：变量非空且与
  `sys._base_executable` 不一致时删变量、
  带防环标记以真实解释器自重启一次并
  明说，子进程继承净化后环境；打包形态
  `argv[0]` 即真实二进制时原样重跑。
- 逐字保留：未设、空串、恰等于真实
  解释器的值。逃生开关
  `TYPETYPE_KEEP_PYTHONEXECUTABLE=1`
  整段跳过；bootstrap() 程序化调用不改
  宿主环境；守卫不成为新启动失败源。
- 降级口径：已重启过仍不一致、启动
  形态无法重构（`-c`/`-m`/`-`）、真实
  解释器取不到或 exec 失败时明说降级，
  删变量护住子进程并把本进程
  `sys.executable` 修回真实值（同
  ADR-768/781 口径）。
- 已知局限：`PYTHONHOME` 指向错误
  前缀时解释器在进入应用代码前即失败，
  应用代码够不着，记局限；打包形态
  （Nuitka）是否采信该变量未经实测，
  本判定按真实解释器口径同样护住
  worker 拉起面。

## 影响

- 从带内嵌 Python 的宿主拉起的用户，
  启动时看到明说警告后照常运行，依赖
  包与 worker 不再被宿主解释器路径带
  偏；正常环境（未设/空/恰等于真实值）
  逐字不变、无警告。界面无可见变化，
  无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （135 → 137）：判定矩阵（未设/空串/
  恰等不动、不一致删变量自重启重构
  命令、打包形态原样重跑、逃生开关
  不动、已重启/无法重构/exec 失败降级）
  与子进程形态（`PYTHONEXECUTABLE=/bin/false`
  警告自重启播满、恰等于真实值不警告
  播满、逃生开关原样崩退出 1、`--help`
  退出 0 警告走 stderr、接线顺序在
  链接器净化与 worker 分发之前且
  bootstrap 不改宿主）；safe_write
  计数 24 → 25。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
