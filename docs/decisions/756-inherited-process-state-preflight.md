# ADR-756: 继承进程状态预检——标准流缺失/破裂管道与 umask 属主位

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–755）。
> PR #55 远端 head `8d1a345` 未变、voyager 不在线，
> ADR-726–755 修复全在本地待推。本轮补启动面的
> 继承状态面：父进程传给子进程的不只是环境变量，
> 还有标准流与 umask，此前两处都无人判定。
> 同轮探针排除：已删 cwd、失效 TMPDIR、配置路径
> 是普通文件/符号链接环、失效 XDG_RUNTIME_DIR、
> RLIMIT_FSIZE——均正常启动或既有降级吸收。

## 背景（实证）

- 标准流缺失：fd 1 启动时关闭（脚本 `1>&-`、
  守护进程式拉起）时 CPython 把 `sys.stdout`
  置为 None，`main.py --help` 在
  `sys.stdout.write` 处 AttributeError 裸崩
  退出 1；Windows GUI 子系统无控制台同形态。
  且缺失的 0/1/2 号会被随后打开的锁文件、
  数据库复用，print/日志可能写进数据文件。
- 破裂管道：`--help`/`--version` 的读者提前
  关闭时，缓冲写在解释器退出 flush 抛
  BrokenPipeError，退出码变 120 并刷
  「Exception ignored」——脚本拿到的退出码
  不再表达判定结果（未知参数本应 2）。
- umask 属主位：umask 0o777 下启动，ADR-748
  的目录 mode=0o700、文件 mode=0o600 被 umask
  再剥一层，实测播种目录/文件 mode 全 000；
  本机 root 掩盖了后果，非 root 下播种当场
  EACCES 或下次启动读不回自己的配置。

## 决策

- 新单点 `utils/inherited_state.py`（无 Qt 依赖）：
  - `ensure_standard_streams`：流为 None/已关闭
    或对应 fd 缺失时，先以 devnull 占位 fd
    （防后续打开复用 0/1/2），再换 devnull
    文本流；完好流逐字不动，修复失败降级。
  - `safe_write`：判定输出写后立即 flush，
    破裂管道/关流静默吞掉并把该 fd 重定向
    devnull 防退出期二次抛错；退出码由判定
    决定（help 0、未知 2、启动错误 1），
    不由读者是否提前关闭决定。
  - `normalize_umask`：只清属主掩码位
    （`umask & 0o077`），组/其他掩码逐字
    保留——0o022/0o027/0o077 不变，
    0o777 变 0o077 仍全私有，私有口径
    不放宽；Windows 无 POSIX 权限位语义
    不动，调用失败降级。
- 仅 main 入口最前接线（locale 自重启、worker
  分发、CLI/显示/单实例判定之前，worker 子进程
  同享修复后的流与 umask）；CLI/显示/单实例
  三处判定输出全走 `safe_write`。
  `bootstrap()` 程序化调用不改宿主进程的
  流与 umask（同 ADR-755 不加锁口径）。
- 不恢复 SIGPIPE 默认处置：GUI 运行中 stdout
  管道读者退出不应杀掉应用；只收口判定输出面。
- 已建出的 mode 000 存量目录不在本轮修复面
  （归一化只保证此后新建属主可达）；存量
  目录权限收紧/修复涉及共享目录口径，另议。

## 影响

- 关 stdout 启动 `--help` 退出 0 无裸崩；
  破裂管道下 help 0、未知参数 2，无
  Exception ignored；umask 0o777 下新建
  自有目录 0o700、文件 0o600。正常终端、
  管道、umask 0o022/0o077 启动逐字不变。
  界面无可见变化，无截图。
- 四则门禁进 `tests/test_ci_platform_closure.py`
  （70 → 74）：关流/破裂管道子进程退出码、
  三流修复 + fd 占位不复用、umask 矩阵与
  真实建目录文件权限、main 接线顺序 +
  bootstrap 不改宿主。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
