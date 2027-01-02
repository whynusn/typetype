# ADR-771: 安全路径预检——PYTHONSAFEPATH/-P/-I 不再零播种裸 traceback

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–770）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED；
> texts PR #2 远端 `52f9bb3`、hub PR #2 远端
> `c525c27` 公开 API 实查）；voyager 不在线
> （SSH Connection closed），ADR-726–770 修复与
> texts/hub 提交全在本地待推。本轮收继承的
> Python 安全路径设置面。

## 背景（实证）

- 出于安全习惯在 shell profile 里全局导出
  `PYTHONSAFEPATH=1`（PEP 587 的推荐姿势），或
  包装脚本带 `-P`/`-I` 启动时，解释器不把脚本
  目录放进 `sys.path`。本应用入口 `main.py` 的
  同目录模块（`pythonpath_preflight`、`src/`、
  `RinUI/`）随之全部找不到：实测（offscreen
  隔离 HOME）`PYTHONSAFEPATH=1` 完整启动零播种、
  `ModuleNotFoundError: No module named
  'pythonpath_preflight'` 裸 traceback 退出 1，
  `--help` 同款；`-P`、`-I` 同款。此前无人判定，
  用户只见一行与自身设置无关的导入错误。
- 同轮排除的环境面（均正常播满 114 拉起）：
  `TMPDIR` 指向不存在目录/普通文件、
  `XDG_RUNTIME_DIR` 不存在、`OPENSSL_CONF`
  不存在。`PYTHONHOME` 指向不存在目录时解释器
  在进入 main 之前 fatal，进程内无从预检（同
  ADR-767 `encodings.py` 影子局限），不作判定面。
  另实证两面留待后续轮次：`RLIMIT_CPU` 软上限
  1 秒（硬无穷）播种中途被 SIGXCPU 杀死；
  `RLIMIT_NPROC` 16 时 QThread 创建失败刷屏。

## 决策

- `main.py` 入口最前（`__main__` 内、一切自有
  导入与 ADR-767 PYTHONPATH 预检之前）把脚本
  真实目录（`os.path.realpath(__file__)` 的
  dirname，符号链接入口也落到真实仓根）补到
  `sys.path` 首位：已在首位逐字不动，在别处
  先摘除再置首（恢复普通形态脚本目录先于
  `PYTHONPATH` 的优先级）；取不到 `__file__`
  时降级放行，预检绝不成为新启动失败源。
- 不设逃生开关：用户明确运行本入口时，同目录
  模块即应用本体，与普通形态解释器自动放脚本
  目录同口径同信任；安全路径防的是「运行陌生
  脚本时其目录里的同名模块冒充标准库」，而
  main.py 本身已在执行，兄弟模块不构成新增
  信任面。`bootstrap()` 程序化调用不改宿主
  路径（同 ADR-756/757 口径）；以 spec 方式
  加载 main 的宿主仍须自备路径，记局限。

## 影响

- 全局开了安全路径的用户照常启动：实测
  `PYTHONSAFEPATH=1` 与异 cwd 绝对路径启动
  播满 114、`-I` 播满、符号链接入口 `--help`
  退出 0；正常环境 `sys.path` 逐字不变。
  界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （109 → 111）：`--help` 四形态（环境变量/
  `-P`/`-I`/普通）退出 0 且无
  ModuleNotFoundError；安全路径完整启动播满
  存活 + 接线顺序（补位在 pythonpath 预检导入
  之前、bootstrap 不含补位代码）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
