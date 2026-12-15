# ADR-772: 进程数上限预检——继承的 RLIMIT_NPROC 过低不再裸 traceback / 播种停滞

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–771）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED）；
> texts PR #2 远端 `52f9bb3` 公开 API 实查绿，
> hub PR #2 公开 API 本轮 rate limit 未实查；
> voyager 不在线（SSH Connection closed），
> ADR-726–771 修复与 texts/hub 提交全在本地待推。
> 本轮收 ADR-771 留下的 RLIMIT_NPROC 面
> （RLIMIT_CPU 为有意时间政策，ADR-766 已定不预检）。

## 背景（实证）

- shell profile 的 `ulimit -u`、systemd 单元的
  `LimitNPROC=` 会给进程压一个进程/线程数上限，
  且该上限按真实 UID 全系统计数——桌面上同 UID
  已有任务先把额度占掉大半，上限绝对值本身
  说明不了够不够。此前无人判定，实测（offscreen
  隔离 HOME，播满 114 个文件，同 UID 基线 28 个
  任务）：硬上限 16 时播种停滞在 33/114、进程
  存活但只剩 1 线程、QThread 创建失败
  （Resource temporarily unavailable）刷屏；
  32 时播种 30 个后字体设置处
  `can't start new thread` 裸 traceback 退出 1；
  48 起播满干净（应用稳态 8 线程）。软上限
  16/32、硬上限高同款咬人——明明无特权即可
  抬升，却无人抬。`--help` 在硬上限 16 下
  照常退出 0。
- 同轮排除的环境面（均正常播满 114 拉起）：
  `PYTHONPYCACHEPREFIX` 指向不存在目录、
  `QT_LOGGING_RULES` 坏值（Qt 自行忽略并明说）、
  `QML2_IMPORT_PATH` 与
  `QT_QPA_PLATFORM_PLUGIN_PATH` 指向不存在目录、
  `PYTHONWARNINGS=ignore`、`MALLOC_ARENA_MAX=1`。

## 决策

- `startup_resources` 同单点扩
  `raise_process_soft_limit`（同 fd/内存/文件
  大小/栈口径）：软上限低于相对化目标
  `max(4096, 当前 UID 任务数 + 512)` 时在硬
  上限内抬升，硬无穷只抬到目标、不整段摘掉
  用户上限；已达目标/无穷逐字不动。当前任务数
  Linux 经 /proc 按真实 UID 计数（与内核口径
  一致），其余平台计数不可用时按绝对下限 4096。
- 硬上限封顶后余量够不够不看绝对值（基线因
  机器而异、特权形态可绕过上限）：CLI 判定后、
  播种与 Qt 导入前实探 16 条线程——探不过界面
  线程必建不出来，明说上限值、计数口径与出路
  （ulimit -u / LimitNPROC=）退出 1 零播种
  （同内存/栈口径）；探得过但余量薄（生效值
  低于当前任务数 + 128，计数不可用时低于
  4096）随启动警告明说后继续。实探只在生效值
  低于抬升目标时做，正常环境零成本；特权绕过
  上限的形态实探自动反映、不误拦。`--help`
  不受影响。
- 抬升在 worker 分发之前（worker 同受益）；
  逃生开关 `TYPETYPE_KEEP_PROCESS_LIMIT=1`
  整段跳过（不抬升、不退出、不警告，后果
  自负）；bootstrap() 程序化调用不改宿主进程
  上限；预检失败降级放行，绝不成为新启动
  失败源。

## 影响

- 全局设了低 `ulimit -u` 的用户软上限被抬到
  相对化目标后正常启动；硬上限过低者启动时
  明说原因与出路，不再面对裸 traceback 或
  播种停滞的半死界面；正常环境逐字不变。
  界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （111 → 113）：抬升矩阵（软低硬无穷只抬到
  目标、目标随基线走、硬封顶暴露生效值、硬即
  软不动、计数不可用按绝对下限、已达目标/无穷
  不动、逃生开关、Windows、get/set 失败降级、
  实探危险判定、余量薄警告线）与子进程形态
  （软 32 抬升后播满无警告、硬 16 明说退出 1
  零播种、逃生开关原样落不满、`--help` 退出 0
  无警告、接线顺序）；safe_write 计数 11 → 13。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
