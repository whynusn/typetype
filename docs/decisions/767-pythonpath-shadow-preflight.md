# ADR-767: PYTHONPATH 遮蔽预检——同名影子模块不再裸 traceback

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–766）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED；
> 远端 check-runs 含 Linux/macOS 测试 failure，
> 为旧 head 既有红，ADR-726–766 修复待推）。
> texts PR #2 / hub PR #2 公开 API 本轮被
> rate limit 拒绝（403），未实查到，不假装查过。
> voyager 不在线（SSH Connection closed），三仓
> 积压待推不变。本轮收 ADR-766 留下的
> `PYTHONPATH` 遮蔽标准库候选。

## 背景（实证）

- 继承的 `PYTHONPATH`（全局 shell profile、其他
  项目的开发环境、IDE 注入）排在标准库与
  site-packages 之前，条目里只要有一个与标准库/
  依赖同名的模块，导入先命中它。此前无人判定，
  实测（offscreen 隔离 HOME）：
  `dataclasses.py`/`typing.py`/`pathlib.py`/
  `collections.py`/`re.py`/`enum.py`/
  `functools.py`/`importlib.py`/`__future__.py`
  影子让 main 顶部导入即裸 traceback 退出 1、
  零播种；`json.py`（含包形 `json/__init__.py`、
  zip 内 `json.py`、空条目指向 cwd 的 `json.py`、
  `json.pyc`）播种 1–2 文件后 `AttributeError`
  退出 1；`src.py` 或带 `__init__.py` 的 `src/`
  包让 `src.backend` 整体找不到（仓内 `src` 是
  命名空间包，普通模块/包胜过命名空间部分）；
  `PySide6.py`/`PySide6/` 包播种 1 文件后
  `ModuleNotFoundError`，`httpx.py`/`keyring.py`/
  `cryptography.py`/`charset_normalizer.py`
  播种约 30 文件后裸崩。`sitecustomize` 先行
  导入影子 `json` 时同样播种后崩——此时光剔除
  路径救不回已导入的影子。
- 同轮探针排除（自行降级/不预检）：`os.py` 影子
  （解释器启动期已从标准库预载、影子不生效，
  正常拉起）、命名空间目录 `json/`/`src/` 无
  `__init__.py`（输给普通包/与仓内命名空间
  合并，正常拉起）、`RinUI.py`（脚本目录在
  PYTHONPATH 之前、仓内普通包先胜）、Linux 上
  `JSON.py` 大小写不同（Windows/macOS 文件
  系统不分大小写、会咬，判定按平台收）、
  `bs4.py`/`darkdetect.py`/`Crypto.py`/
  `evdev.py`/`typing_extensions.py` 启动期
  不咬（懒导入/有降级，但功能用到时同样裸崩，
  一并纳入受保护名）、无关模块条目、
  `sitecustomize.py` 本身抛错（site 明说且
  不致命）。`encodings.py` 影子让解释器启动期
  fatal、main 跑不到，进程内无从预检。

## 决策

- 新增仓根单文件 `pythonpath_preflight.py`
  （`sanitize_pythonpath`/`write_warnings`），
  main 入口最前、一切导入判定与播种之前调用
  （`os`/`sys` 为解释器预载真身除外，
  `dataclasses` 导入移到预检之后）。模块必须
  住仓根且只依赖 `sys` 与预载的 `os`/`zipimport`：
  判定对象包括 `src` 本身被遮蔽，放进
  `src/backend/utils/` 会在判定前导入失败；
  `typing`/`collections.abc` 等可被遮蔽的
  模块一律不导入。
- 扫描 `PYTHONPATH` 各条目（目录与
  zip/egg/whl 文件，含 zip 内子目录前缀、空
  条目即 cwd、相对条目）：条目内含标准库
  （`sys.stdlib_module_names`）、本仓
  （`src`/`RinUI`）或依赖顶层名（pyproject
  直接依赖导入名 + httpx 栈/soupsieve/
  shiboken6 等关键传递依赖）的普通模块/包
  （`.py`/`.pyc`/扩展后缀/`__init__` 包形；
  Windows/macOS 大小写不敏感比对）即整条从
  `sys.path` 与环境 `PYTHONPATH` 剔除、明说
  条目与影子名后继续启动，子进程/worker 继承
  清洗后环境；脚本目录（`sys.path[0]`）不动。
  仓根自身条目（`PYTHONPATH=.`，内含
  `RinUI`/`src` 是本体）与名为
  `site-packages`/`dist-packages` 的条目
  （显式注入依赖的合法形态）豁免。
- 影子模块已被导入进程（如 `sitecustomize`
  先行导入）时剔除路径救不回：带防环标记
  `TYPETYPE_PYTHONPATH_REEXEC=1` 以清洗后
  环境自动重启自身一次（同 ADR-746 自重启
  口径）；已重启过仍在、启动形态不可重构
  （`-c`/`-m`）或 exec 失败时明说降级
  继续，预检绝不成为新启动失败源。
- 逃生开关 `TYPETYPE_KEEP_PYTHONPATH=1`
  整段跳过；打包形态（Nuitka/冻结）不读
  PYTHONPATH 恒 no-op；`bootstrap()` 程序化
  调用不改宿主路径。`--help` 在影子环境下
  先警告后照常输出帮助退出 0（判定必须在
  CLI 导入之前，警告是明说不是拦截）。

## 影响

- 全局 `PYTHONPATH` 指向其他项目（含
  `json.py`/`src/` 等常见同名物）的用户警告
  后正常启动，不再零播种裸 traceback 或播种
  半途崩；正常环境逐字不变。界面无可见变化，
  无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （101 → 103）：剔除矩阵（目录/zip/命名空间
  不咬/仓根与 site-packages 豁免/大小写平台
  口径/逃生开关/已导入重启与防环与重启失败）
  与子进程形态（`dataclasses`+`json`+`src`
  包影子警告后 `--help` 退出 0、逃生开关裸崩
  退出 1、正常启动播种拉起 SIGTERM 干净
  退出、接线顺序）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：`encodings.py` 等启动期影子在
  main 之前 fatal，进程内无从预检（须用户
  清理 PYTHONPATH）；`-S` 形态 os 未预载时
  整段跳过（该形态 site-packages 本不在
  路径上）；ui_probe/pytest 等开发入口不经
  本预检（同 bootstrap 口径）。
