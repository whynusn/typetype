# ADR-769: 单文件大小上限预检——继承的 RLIMIT_FSIZE 过低不再静默缺文件

<!-- 状态: accepted | 决策日期: 2026-12-15 | 最后验证: 2026-12-15 -->

> 日期：2026-12-15 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–768）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查：
> open、无新评审，Copilot 评审仍为旧 COMMENTED）；
> voyager 不在线（SSH Connection closed），
> ADR-726–768 修复与 texts/hub 提交全在本地待推。
> 本轮收 ADR-757/766 启动资源预检未判定的单文件
> 大小上限面。

## 背景（实证）

- shell profile 的 `ulimit -f`、systemd 单元的
  `LimitFSIZE=` 会给进程压一个远低于播种文件
  体积的单文件大小上限。此前无人判定，实测
  （offscreen 隔离 HOME，播满为 114 个文件）：
  软上限 1 KiB（硬无穷）播种只落 10 个——配置
  写不进改走内存默认、本地文库文本与字体播种
  失败（`[Errno 27] File too large`），应用照常
  拉起全线降级；硬上限 1 KiB 同款落 10 个；
  硬上限 0 只落 6 个且控制台零输出。1 MiB 落
  111 个、8 MiB 落 113 个，缺的都是字体
  （完整字体文件约 25 MiB）；32 MiB 起播满。
  用户只会觉得「字体/文本/记录莫名消失」，
  与目录不可写（ADR-757）同款静默降级，但
  写探针只写 64 KiB、上限在 64 KiB 与字体
  体积之间时探针假成功，无人告知真实原因。
- 同轮排除的环境面（均正常播满拉起）：RLIMIT_CPU
  软/硬 2 秒（启动 CPU 未触线）、PYTHONVERBOSE
  （导入轨迹洪泛但拉起）、PYTHONDEVMODE、
  QT_OPENGL 未知值、QT_QPA_FONTDIR 与
  FONTCONFIG_PATH 不存在、LD_PRELOAD 不存在
  （ld.so 明说忽略）、GLIBC_TUNABLES 坏值、
  MALLOC_CHECK_=3、OPENSSL_MODULES 不存在、
  TZ 坏值、QT_MESSAGE_PATTERN 坏占位、
  QML_FORCE_DISK_CACHE + 不存在缓存路径。
  SSLKEYLOGFILE 指向不存在目录时探针一轮曾
  traceback 退出，但复跑三轮与 httpx/ssl 直测
  均不复现（keylog 文件在握手时才打开，启动期
  不咬），不作本轮判定面。

## 决策

- `startup_resources` 同单点扩
  `raise_file_size_soft_limit`（同 fd/内存口径）：
  软上限低于功能下限 64 MiB（完整字体约
  25 MiB、日志轮转 10 MiB 之上留余量）时在硬
  上限内抬升，硬无穷只抬到下限、不整段摘掉
  用户上限（历史库多年增长越过下限是用户
  自设上限的政策面）；已达下限/无穷逐字不动。
- 硬上限本身低于下限时抬到硬上限，main 在
  CLI/显示/单实例判定之后、Qt 导入与播种之前
  随启动警告明说上限值、后果与出路（ulimit -f /
  LimitFSIZE=）后继续降级运行，不退出——应用
  在该状态下能运行，同目录不可写口径
  （ADR-749/757）；`--help` 不警告、不受影响。
- 抬升在 worker 分发之前（worker 写文件同受
  益）；逃生开关 `TYPETYPE_KEEP_FILE_SIZE_LIMIT=1`
  整段跳过（不抬升、不警告，后果自负）；
  bootstrap() 程序化调用不改宿主进程上限；
  预检失败降级放行，绝不成为新启动失败源。

## 影响

- 全局设了低 `ulimit -f` 的用户软上限被抬到
  功能下限后播满正常启动；硬上限过低者启动
  时明说原因与出路，不再静默缺文件；正常
  环境逐字不变。界面无可见变化，无截图。
- 两则门禁进 `tests/test_ci_platform_closure.py`
  （105 → 107）：抬升矩阵（软低硬无穷只抬到
  下限、硬封顶暴露生效值、硬即软不动、已达
  下限/无穷不动、逃生开关、Windows、get/set
  失败降级）与子进程形态（软 1 KiB 抬升后播满
  无警告、硬 1 KiB 警告后降级运行、逃生开关
  原样落不满、`--help` 退出 0 无警告、接线
  顺序）。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮提交、
  texts `4d58bff`、hub `e6e7c38`）；hub verify
  无签名维持治理例外。
- 已知局限：硬上限在 64 MiB 与历史库实际体积
  之间时，库增长触线仍会写失败降级——那是
  用户自设上限的政策面，逃生开关与警告出路
  已明说，不整段摘掉。
