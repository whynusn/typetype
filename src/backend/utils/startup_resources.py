"""启动资源预检单点（ADR-757，内存面续 ADR-766，文件大小面续 ADR-769，栈面续 ADR-770，进程数面续 ADR-772，CPU 时间面续 ADR-779）。

继承状态（ADR-756）之外，父进程/环境还给启动留了几处
无人判定、且都实证会咬人的资源面：

- 打开文件数软上限（RLIMIT_NOFILE）过低：加固过的服务
  管理器/容器常把软上限压到 64 甚至更低，硬上限却高得多。
  实测软上限 32 时应用虽能拉起，播种却静默少 2 个文件；
  软上限 16 时播种 111 个文件后 GLib 因建不出管道
  abort（退出 133），报错与真实原因无关。修复：在硬上限
  内把软上限抬到 4096（无特权、标准做法），硬上限本身
  就低时抬到硬上限并由调用方警告，不假装够用。
- 配置/数据目录不可写（只读文件系统、磁盘满、权限）：
  既有口径是全线降级继续运行（ADR-749 配置内存默认、
  ADR-682 历史暂存内存、字统计降级内存库），但降级
  本身无人告知——实测只读 HOME 与 512 KiB 满盘下应用
  照常拉起、控制台零输出，播种只落 37/114 个文件，
  用户只会觉得「配置/文本/记录莫名消失」。修复：启动
  时对配置与数据目录做一次真实写探针（建目录 + 写
  64 KiB 并 fsync + 删除，延迟分配的满盘也暴露），
  不可写时把目录、原因与后果明说到 stderr 后继续
  降级运行，不改变 ADR-749 的不退出政策。
- 内存软上限过低（ADR-766）：shell profile 的
  ``ulimit -v``/``ulimit -d``、systemd 单元的
  ``LimitAS=``/``LimitDATA=`` 会给进程压一个远低于
  Qt 应用实际虚拟内存的上限（稳态实测 VmPeak 约
  903 MiB、RSS 约 229 MiB）。实测 RLIMIT_AS 硬上限
  256 MiB 时播种 30/114 文件后 ImportError 裸
  traceback；512 MiB 时播满 114 文件、QML 加载中途
  ``cannot allocate memory for thread-local data``
  abort（退出 127）或段错误；640 MiB 起正常。
  RLIMIT_DATA 硬上限 128 MiB 时播种 74 文件后
  ``std::bad_alloc`` abort，256 MiB 正常。修复同
  fd 口径：软上限低于功能下限（AS 1 GiB、DATA
  512 MiB）时在硬上限内抬升（硬无穷只抬到下限、
  不整段摘掉用户上限）；硬上限本身低于危险线
  （AS 576 MiB、DATA 192 MiB，取实测死/活之间）
  时内存降级无路可走——播种后 abort 比启动前
  明说退出更糟，调用方在 CLI 判定后、播种与 Qt
  导入前说明并退出 1（同 ADR-754 显示预检口径），
  ``--help`` 不受影响。硬上限在危险线与下限之间
  时抬到硬上限并警告继续。
  ``TYPETYPE_KEEP_MEMORY_LIMITS=1`` 整段跳过
  （不抬升、不退出，后果自负）。
- 单文件大小软上限过低（ADR-769）：shell profile 的
  ``ulimit -f``、systemd 单元的 ``LimitFSIZE=`` 会给
  进程压一个远低于播种文件体积的上限。实测软上限
  1 KiB 时播种只落 10/114 个文件（配置写不进改走
  内存默认、本地文库与字体播种失败），硬上限 0 时
  只落 6 个且控制台零输出；1 MiB 落 111 个、8 MiB
  落 113 个，缺的都是字体（完整字体文件约 25 MiB），
  32 MiB 起播满。应用不崩、全线降级，用户只会觉得
  「字体/文本/记录莫名消失」。修复同 fd 口径：软
  上限低于功能下限 64 MiB（完整字体约 25 MiB、日志
  轮转 10 MiB 之上留余量）时在硬上限内抬升（硬无穷
  只抬到下限、不整段摘掉用户上限）；硬上限本身低于
  下限时抬到硬上限，调用方明说警告后继续降级运行
  （同目录不可写口径，不退出），``--help`` 不受
  影响。``TYPETYPE_KEEP_FILE_SIZE_LIMIT=1`` 整段
  跳过（不抬升、不警告，后果自负）。
- 栈软上限过低（ADR-770）：shell profile 的
  ``ulimit -s``、systemd 单元的 ``LimitSTACK=``
  会给进程压一个远低于 QML 引擎需要的栈上限
  （桌面默认 8 MiB）。实测硬上限 64 KiB 时进程
  在进入 main 之前即段错误、零输出（--help
  同款，进程内预检够不着，记局限）；128 KiB
  时播种只落 71/114、QML 加载 RangeError
  洪泛约 484 KB 界面不可用；192 KiB 播满但
  仍有 RangeError；256 KiB 起启动干净。修复
  同 fd 口径：软上限低于 8 MiB 时在硬上限内
  抬升（硬无穷只抬到 8 MiB、不整段摘掉用户
  上限；主线程栈按当前上限按需增长、之后建
  的线程默认栈大小同取该上限，进程内抬升
  有效）；硬上限本身低于危险线 256 KiB 时
  界面必坏，调用方在 CLI 判定后、播种与 Qt
  导入前明说退出 1（同内存口径），危险线与
  下限之间警告继续，``--help`` 不受影响。
  ``TYPETYPE_KEEP_STACK_LIMIT=1`` 整段跳过
  （不抬升、不退出，后果自负）。
- 进程数软上限过低（ADR-772）：shell profile 的
  ``ulimit -u``、systemd 单元的 ``LimitNPROC=``
  会给进程压一个进程/线程数上限，且该上限按
  真实 UID 全系统计数——桌面上同 UID 已有任务
  先把额度占掉大半。实测同 UID 基线 28 个任务
  时硬上限 16 播种停滞在 33/114、QThread 创建
  失败刷屏，32 时字体设置处 ``can't start new
  thread`` 裸 traceback 退出 1，48 起干净（应用
  稳态 8 线程）；软上限 16/32、硬上限高同款，
  明明无特权即可抬升却无人抬。修复同 fd 口径
  但下限相对化：软上限低于 ``max(4096, 当前
  UID 任务数 + 512)`` 时在硬上限内抬升（硬无穷
  只抬到该下限）；硬上限封顶后余量是否够用不
  看绝对值（基线因机器而异），以实探 16 条
  线程判定——探不过明说退出 1，探得过但余量
  薄（生效值低于当前任务数 + 128，计数不可用
  时低于 4096）警告继续，特权绕过上限的形态
  实探自动反映、不误拦。``--help`` 不受影响。
  ``TYPETYPE_KEEP_PROCESS_LIMIT=1`` 整段跳过
  （不抬升、不退出、不警告，后果自负）。
- CPU 时间软上限有限（ADR-779）：shell profile 的
  ``ulimit -t``、systemd 单元的 ``LimitCPU=`` 给
  进程压一个累计 CPU 秒数上限，软上限到点发
  SIGXCPU（默认杀进程）、硬上限到点 SIGKILL，
  且按全部线程 CPU 时间之和计数。GUI 是长驻
  进程、没有任何有限值够用：实测启动播满约耗
  2 CPU 秒，硬上限 1 秒播种 30/114 后退出 -9、
  软/硬 2 秒播种 78/114 后退出 -9，软 60 秒
  也只是把猝死推迟到累计 60 CPU 秒（打字中途
  无 flush）。修复：软上限有限时在硬上限内
  抬到硬上限（硬无穷即抬到无穷——与内存/栈
  不同，CPU 时间没有「够用的有限下限」，留
  任何有限值都只是定时猝死，故整段抬满并
  明说）；硬上限本身有限时抬满后仍警告明说
  将在累计约该秒数后被系统杀掉，硬上限低于
  危险线 3 秒（启动本身约耗 2 CPU 秒）时
  CLI 判定后、播种与 Qt 导入前明说退出 1，
  ``--help`` 与 worker 分发不受影响。
  ``TYPETYPE_KEEP_CPU_LIMIT=1`` 整段跳过
  （不抬升、不退出、不警告，后果自负）。
  子进程继承抬升后上限；L3 脚本 runner 自设
  30/35 秒上限不受影响。

仅 main 入口接线（fd/内存抬升在一切判定之前，写探针在
CLI/显示/单实例判定之后、Qt 导入与播种之前——
--help 不建目录、不警告、不因内存上限退出）；
bootstrap() 程序化调用不改宿主进程的资源上限。
任何预检失败都降级放行，守卫本身绝不成为新的
启动失败源（同 ADR-749/755 口径）。
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "DANGER_CPU_LIMIT",
    "DANGER_STACK_LIMIT",
    "KEEP_FILE_SIZE_LIMIT_ENV",
    "KEEP_MEMORY_LIMITS_ENV",
    "KEEP_CPU_LIMIT_ENV",
    "KEEP_PROCESS_LIMIT_ENV",
    "KEEP_STACK_LIMIT_ENV",
    "TARGET_FILE_SIZE_LIMIT",
    "TARGET_OPEN_FILE_LIMIT",
    "TARGET_PROCESS_LIMIT",
    "TARGET_STACK_LIMIT",
    "CpuLimitStatus",
    "MemoryLimitStatus",
    "ProcessLimitStatus",
    "WritableProbeFailure",
    "cpu_limit_problem",
    "cpu_limit_warning",
    "memory_limit_problem",
    "probe_writable_dirs",
    "process_limit_problem",
    "process_limit_warning",
    "raise_cpu_soft_limit",
    "raise_file_size_soft_limit",
    "raise_memory_soft_limits",
    "raise_open_file_soft_limit",
    "raise_process_soft_limit",
    "raise_stack_soft_limit",
    "stack_limit_problem",
    "stack_limit_warning",
]

KEEP_MEMORY_LIMITS_ENV = "TYPETYPE_KEEP_MEMORY_LIMITS"
KEEP_FILE_SIZE_LIMIT_ENV = "TYPETYPE_KEEP_FILE_SIZE_LIMIT"
KEEP_STACK_LIMIT_ENV = "TYPETYPE_KEEP_STACK_LIMIT"
KEEP_PROCESS_LIMIT_ENV = "TYPETYPE_KEEP_PROCESS_LIMIT"
KEEP_CPU_LIMIT_ENV = "TYPETYPE_KEEP_CPU_LIMIT"
_TRUTHY = frozenset({"1", "true", "yes", "on"})
_MIB = 1024 * 1024

# 稳态实测约 18 个 fd，播种/抓取/子进程并发时更高；
# 4096 是常见桌面软上限量级，抬到此处足够且不贪。
TARGET_OPEN_FILE_LIMIT = 4096

# 播种的完整字体文件约 25 MiB、日志轮转上限 10 MiB；
# 下限取 64 MiB 留余量，历史库多年增长越过下限是
# 用户自设上限的政策面，不整段摘掉。
TARGET_FILE_SIZE_LIMIT = 64 * 1024 * 1024

# 桌面默认栈上限量级；QML 引擎深递归需要它，
# 256 KiB 以下实测界面必坏（RangeError 洪泛）。
TARGET_STACK_LIMIT = 8 * 1024 * 1024
DANGER_STACK_LIMIT = 256 * 1024
# 警告线低于抬升目标一截：macOS 主线程栈默认
# 8176 KiB（8 MiB 扣系统保留），按目标判警告会让
# 每个 macOS 用户每次启动都吃一条假警告（ADR-788
# CI 实测）。生效值在警告线与目标之间视为够用。
WARN_STACK_LIMIT = 4 * 1024 * 1024

# 进程数下限相对化（ADR-772）：上限按真实 UID 全
# 系统计数，绝对下限在任务多的桌面上仍不够。
# 抬升目标取 max(4096, 当前任务数 + 512)；余量
# 薄警告线取当前任务数 + 128（应用稳态 8 线程，
# worker 子进程与抓取并发另计）；危险判定实探
# 16 条线程，探不过即界面线程必建不出来。
TARGET_PROCESS_LIMIT = 4096
_PROCESS_RAISE_HEADROOM = 512
_PROCESS_WARN_HEADROOM = 128
# 当前任务数数不到的平台（macOS 无 /proc）警告线：
# macOS 每用户进程软上限默认仅 1333–2000，按
# 4096 目标判警告等于每次启动假警告（ADR-788）。
# 应用稳态约 8 线程，生效值 512 以上余量充足；
# 低于此值才警告，危险判定仍靠 16 线程实探。
_PROCESS_WARN_FLOOR_UNKNOWN = 512
_PROCESS_PROBE_THREADS = 16

# CPU 时间危险线（ADR-779）：启动播满实测约耗
# 2 CPU 秒（全部线程之和），硬上限低于 3 秒时
# 播种/QML 加载中途必被 SIGKILL，退出明说；
# 硬上限有限但过危险线时警告继续（猝死只是
# 推迟，用户可自行决定是否抬高）。
DANGER_CPU_LIMIT = 3

# 写探针字节数：1 字节在延迟分配/预留块的满盘上可能
# 假成功，64 KiB + fsync 让 ENOSPC 在探针期暴露。
_PROBE_BYTES = 64 * 1024


def raise_open_file_soft_limit(
    getrlimit_fn: Callable[[int], tuple[int, int]] | None = None,
    setrlimit_fn: Callable[[int, tuple[int, int]], None] | None = None,
    platform_name: str | None = None,
) -> tuple[int, int] | None:
    """在硬上限内抬升打开文件数软上限，返回 (旧值, 新值)。

    软上限已达目标、平台无 resource（Windows）、或调用
    失败时返回 None 降级。硬上限为无穷时抬到目标值；
    硬上限低于目标时只抬到硬上限（返回值让调用方判断
    是否仍过低并警告）。
    """
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    if getrlimit_fn is None or setrlimit_fn is None:
        try:
            import resource
        except ImportError:
            return None
        getrlimit_fn = resource.getrlimit if getrlimit_fn is None else getrlimit_fn
        setrlimit_fn = resource.setrlimit if setrlimit_fn is None else setrlimit_fn
        rlimit_nofile = resource.RLIMIT_NOFILE
        infinity = resource.RLIM_INFINITY
    else:
        rlimit_nofile = 7  # 注入假函数时仅作标识传递
        infinity = -1
    try:
        soft, hard = getrlimit_fn(rlimit_nofile)
    except (OSError, ValueError, AttributeError):
        return None
    if soft == infinity or soft >= TARGET_OPEN_FILE_LIMIT:
        return None
    ceiling = TARGET_OPEN_FILE_LIMIT if hard == infinity else hard
    new_soft = min(ceiling, TARGET_OPEN_FILE_LIMIT)
    if new_soft <= soft:
        return (soft, soft)
    try:
        setrlimit_fn(rlimit_nofile, (new_soft, hard))
    except (OSError, ValueError, AttributeError):
        return (soft, soft)
    return (soft, new_soft)


def raise_file_size_soft_limit(
    getrlimit_fn: Callable[[int], tuple[int, int]] | None = None,
    setrlimit_fn: Callable[[int, tuple[int, int]], None] | None = None,
    platform_name: str | None = None,
    environ: dict[str, str] | None = None,
) -> tuple[int, int] | None:
    """在硬上限内抬升单文件大小软上限，返回 (旧值, 生效值)。

    软上限已达下限、无穷、平台无 resource（Windows）、
    逃生开关开启或调用失败时返回 None 降级。硬上限为
    无穷时只抬到下限，不整段摘掉用户上限；硬上限低于
    下限时只抬到硬上限（返回值让调用方判断是否仍过低
    并警告降级）。生效值低于下限只警告不退出：应用在
    该状态下全线降级但能运行（同目录不可写口径）。
    """
    env = os.environ if environ is None else environ
    if env.get(KEEP_FILE_SIZE_LIMIT_ENV, "").strip().lower() in _TRUTHY:
        return None
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    if getrlimit_fn is None or setrlimit_fn is None:
        try:
            import resource
        except ImportError:
            return None
        getrlimit_fn = resource.getrlimit if getrlimit_fn is None else getrlimit_fn
        setrlimit_fn = resource.setrlimit if setrlimit_fn is None else setrlimit_fn
        rlimit_fsize = resource.RLIMIT_FSIZE
        infinity = resource.RLIM_INFINITY
    else:
        rlimit_fsize = 1  # 注入假函数时仅作标识传递
        infinity = -1
    try:
        soft, hard = getrlimit_fn(rlimit_fsize)
    except (OSError, ValueError, AttributeError):
        return None
    if soft == infinity or soft >= TARGET_FILE_SIZE_LIMIT:
        return None
    ceiling = TARGET_FILE_SIZE_LIMIT if hard == infinity else hard
    new_soft = min(ceiling, TARGET_FILE_SIZE_LIMIT)
    if new_soft <= soft:
        return (soft, soft)
    try:
        setrlimit_fn(rlimit_fsize, (new_soft, hard))
    except (OSError, ValueError, AttributeError):
        return (soft, soft)
    return (soft, new_soft)


def raise_stack_soft_limit(
    getrlimit_fn: Callable[[int], tuple[int, int]] | None = None,
    setrlimit_fn: Callable[[int, tuple[int, int]], None] | None = None,
    platform_name: str | None = None,
    environ: dict[str, str] | None = None,
) -> tuple[int, int] | None:
    """在硬上限内抬升栈软上限，返回 (旧值, 生效值)。

    软上限已达下限、无穷、平台无 resource（Windows）、
    逃生开关开启或调用失败时返回 None 降级。硬上限为
    无穷时只抬到下限，不整段摘掉用户上限；硬上限低于
    下限时只抬到硬上限（返回值让调用方按危险线判定
    警告或退出）。64 KiB 量级进程在进入 main 前即
    段错误，本预检够不着（记 ADR-770 局限）。
    """
    env = os.environ if environ is None else environ
    if env.get(KEEP_STACK_LIMIT_ENV, "").strip().lower() in _TRUTHY:
        return None
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    if getrlimit_fn is None or setrlimit_fn is None:
        try:
            import resource
        except ImportError:
            return None
        getrlimit_fn = resource.getrlimit if getrlimit_fn is None else getrlimit_fn
        setrlimit_fn = resource.setrlimit if setrlimit_fn is None else setrlimit_fn
        rlimit_stack = resource.RLIMIT_STACK
        infinity = resource.RLIM_INFINITY
    else:
        rlimit_stack = 3  # 注入假函数时仅作标识传递
        infinity = -1
    try:
        soft, hard = getrlimit_fn(rlimit_stack)
    except (OSError, ValueError, AttributeError):
        return None
    if soft == infinity or soft >= TARGET_STACK_LIMIT:
        return None
    ceiling = TARGET_STACK_LIMIT if hard == infinity else hard
    new_soft = min(ceiling, TARGET_STACK_LIMIT)
    if new_soft <= soft:
        return (soft, soft)
    try:
        setrlimit_fn(rlimit_stack, (new_soft, hard))
    except (OSError, ValueError, AttributeError):
        return (soft, soft)
    return (soft, new_soft)


def stack_limit_problem(limit: tuple[int, int] | None) -> str | None:
    """生效值低于危险线时返回明说退出的错误文本，否则 None。"""
    if limit is None or limit[1] >= DANGER_STACK_LIMIT:
        return None
    return (
        f"错误: 进程栈上限过低（{limit[1] // 1024} KiB，"
        f"至少需要约 {DANGER_STACK_LIMIT // 1024} KiB），"
        "typetype 无法启动：Qt 界面需要的调用栈超过该"
        "上限，强行启动界面会加载失败。\n"
        "请提高上限后重试（shell 里 ulimit -s，"
        "systemd 单元里 LimitSTACK=），"
        f"或设置 {KEEP_STACK_LIMIT_ENV}=1 跳过此检查。\n"
    )


def stack_limit_warning(limit: tuple[int, int] | None) -> str | None:
    """生效值低于警告线（且未判退出）时返回警告文本。"""
    if limit is None or limit[1] >= WARN_STACK_LIMIT:
        return None
    if stack_limit_problem(limit) is not None:
        return None
    return (
        f"警告: 进程栈上限过低（{limit[1] // 1024} KiB），"
        "界面深层加载可能失败；请提高进程的 RLIMIT_STACK "
        "硬上限（shell 里 ulimit -s，systemd 单元里 "
        "LimitSTACK=），或设置 "
        f"{KEEP_STACK_LIMIT_ENV}=1 跳过此检查。\n"
    )


@dataclass(frozen=True)
class ProcessLimitStatus:
    """进程数上限预检结果：抬升前软上限与生效值。

    ``current`` 为当前真实 UID 任务数（Linux 经
    /proc 计数，其余平台 None）；``desired`` 为
    相对化抬升目标。生效值低于 desired 表示硬
    上限封顶或抬升失败，余量判定交给
    ``process_limit_problem`` / ``process_limit_warning``。
    """

    soft_before: int
    effective: int
    current: int | None
    desired: int


def _count_uid_tasks() -> int | None:
    """数当前真实 UID 的任务（进程+线程）总数。

    仅 Linux /proc 可数；其余平台或读失败返回
    None，调用方按绝对下限判定。计数与上限的
    内核口径一致（同真实 UID 全部任务）。
    """
    if not sys.platform.startswith("linux"):
        return None
    try:
        uid = os.getuid()
        total = 0
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            try:
                # os.open 低层调用（ADR-747 口径）：/proc
                # 状态文件非普通文件，不走 open_regular_file
                fd = os.open(
                    f"/proc/{entry.name}/status",
                    os.O_RDONLY | getattr(os, "O_NONBLOCK", 0),
                )
                try:
                    raw = os.read(fd, 65536)
                finally:
                    os.close(fd)
                owner = None
                threads = None
                for line in raw.decode("utf-8", errors="replace").splitlines():
                    if line.startswith("Uid:"):
                        owner = int(line.split()[1])
                    elif line.startswith("Threads:"):
                        threads = int(line.split()[1])
                    if owner is not None and threads is not None:
                        break
            except (OSError, ValueError, IndexError):
                continue
            if owner == uid and threads is not None:
                total += threads
        return total or None
    except (OSError, AttributeError):
        return None


def raise_process_soft_limit(
    getrlimit_fn: Callable[[int], tuple[int, int]] | None = None,
    setrlimit_fn: Callable[[int, tuple[int, int]], None] | None = None,
    platform_name: str | None = None,
    environ: dict[str, str] | None = None,
    count_fn: Callable[[], int | None] | None = None,
) -> ProcessLimitStatus | None:
    """在硬上限内抬升进程数软上限，返回预检状态。

    软上限已达相对化目标、无穷、平台无 resource
    （Windows）、逃生开关开启或调用失败时返回
    None 降级。硬上限为无穷时只抬到目标，不整段
    摘掉用户上限；硬上限低于目标时只抬到硬上限，
    生效值由调用方按实探/余量判定退出或警告。
    """
    env = os.environ if environ is None else environ
    if env.get(KEEP_PROCESS_LIMIT_ENV, "").strip().lower() in _TRUTHY:
        return None
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    if getrlimit_fn is None or setrlimit_fn is None:
        try:
            import resource
        except ImportError:
            return None
        getrlimit_fn = resource.getrlimit if getrlimit_fn is None else getrlimit_fn
        setrlimit_fn = resource.setrlimit if setrlimit_fn is None else setrlimit_fn
        rlimit_nproc = resource.RLIMIT_NPROC
        infinity = resource.RLIM_INFINITY
    else:
        rlimit_nproc = 6  # 注入假函数时仅作标识传递
        infinity = -1
    try:
        soft, hard = getrlimit_fn(rlimit_nproc)
    except (OSError, ValueError, AttributeError):
        return None
    if soft == infinity:
        return None
    current = _count_uid_tasks() if count_fn is None else count_fn()
    desired = TARGET_PROCESS_LIMIT
    if current is not None:
        desired = max(desired, current + _PROCESS_RAISE_HEADROOM)
    if soft >= desired:
        return None
    ceiling = desired if hard == infinity else hard
    new_soft = min(ceiling, desired)
    effective = soft
    if new_soft > soft:
        try:
            setrlimit_fn(rlimit_nproc, (new_soft, hard))
            effective = new_soft
        except (OSError, ValueError, AttributeError):
            effective = soft
    return ProcessLimitStatus(
        soft_before=soft, effective=effective, current=current, desired=desired
    )


def _probe_thread_headroom(threads: int = _PROCESS_PROBE_THREADS) -> bool:
    """实探能否同时建出 threads 条线程，探完即收。

    上限按 UID 计数且特权形态可绕过，绝对值判定
    都会误判；直接建线程是唯一与内核口径一致的
    证据。只在生效值低于抬升目标时调用，正常
    环境零成本。
    """
    import threading

    release = threading.Event()
    started: list[threading.Thread] = []
    try:
        for _ in range(threads):
            thread = threading.Thread(target=release.wait, daemon=True)
            thread.start()
            started.append(thread)
        return True
    except (RuntimeError, OSError):
        return False
    finally:
        release.set()
        for thread in started:
            thread.join(timeout=5)


def process_limit_problem(
    status: ProcessLimitStatus | None,
    probe_fn: Callable[[], bool] | None = None,
) -> str | None:
    """余量实探不过时返回明说退出的错误文本，否则 None。"""
    if status is None or status.effective >= status.desired:
        return None
    probe = _probe_thread_headroom if probe_fn is None else probe_fn
    if probe():
        return None
    return (
        f"错误: 进程数上限过低（生效值 {status.effective}，"
        "且该上限按用户全部进程/线程计数），typetype "
        "无法启动：界面与后台任务需要的线程建不出来，"
        "强行启动会中途崩溃或停滞。\n"
        "请提高上限后重试（shell 里 ulimit -u，"
        "systemd 单元里 LimitNPROC=），"
        f"或设置 {KEEP_PROCESS_LIMIT_ENV}=1 跳过此检查。\n"
    )


def process_limit_warning(status: ProcessLimitStatus | None) -> str | None:
    """探得过但余量薄时返回警告文本，否则 None。"""
    if status is None or status.effective >= status.desired:
        return None
    threshold = (
        status.current + _PROCESS_WARN_HEADROOM
        if status.current is not None
        else _PROCESS_WARN_FLOOR_UNKNOWN
    )
    if status.effective >= threshold:
        return None
    return (
        f"警告: 进程数上限余量过低（生效值 {status.effective}，"
        "该上限按用户全部进程/线程计数），部分后台功能"
        "可能因建不出线程/子进程不可用；请提高进程的 "
        "RLIMIT_NPROC 硬上限（shell 里 ulimit -u，"
        "systemd 单元里 LimitNPROC=），或设置 "
        f"{KEEP_PROCESS_LIMIT_ENV}=1 跳过此检查。\n"
    )


@dataclass(frozen=True)
class MemoryLimitStatus:
    """一处内存上限的预检结果：抬升前软上限与生效值。

    ``effective`` 为抬升后软上限（字节）；``floor`` 是
    功能下限（低于它抬升），``danger`` 是危险线
    （生效值低于它必在播种/QML 加载中途 abort，
    调用方明说退出）。生效值在 danger 与 floor 之间
    表示硬上限封顶、警告后继续。
    """

    name: str
    soft_before: int
    effective: int
    floor: int
    danger: int


# (名称, resource 常量名, 功能下限, 危险线)。下限取稳态
# VmPeak 约 903 MiB 之上留余量；危险线取实测死/活之间
# （AS 512 MiB 死 / 640 MiB 活，DATA 128 MiB 死 /
# 256 MiB 活）。
_MEMORY_LIMIT_SPECS = (
    ("RLIMIT_AS", "RLIMIT_AS", 1024 * _MIB, 576 * _MIB),
    ("RLIMIT_DATA", "RLIMIT_DATA", 512 * _MIB, 192 * _MIB),
)


def raise_memory_soft_limits(
    getrlimit_fn: Callable[[int], tuple[int, int]] | None = None,
    setrlimit_fn: Callable[[int, tuple[int, int]], None] | None = None,
    platform_name: str | None = None,
    environ: dict[str, str] | None = None,
) -> tuple[MemoryLimitStatus, ...]:
    """在硬上限内抬升过低的内存软上限，返回逐项状态。

    软上限已达下限、无穷、平台无 resource（Windows）、
    逃生开关开启或调用失败的项不出现在结果里（不动
    即无事）。硬上限无穷时只抬到下限，不整段摘掉
    用户上限；硬上限低于下限时抬到硬上限，生效值
    由调用方按危险线判定警告或退出。
    """
    env = os.environ if environ is None else environ
    if env.get(KEEP_MEMORY_LIMITS_ENV, "").strip().lower() in _TRUTHY:
        return ()
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return ()
    if getrlimit_fn is None or setrlimit_fn is None:
        try:
            import resource
        except ImportError:
            return ()
        getrlimit_fn = resource.getrlimit if getrlimit_fn is None else getrlimit_fn
        setrlimit_fn = resource.setrlimit if setrlimit_fn is None else setrlimit_fn
        which_by_name = {
            "RLIMIT_AS": resource.RLIMIT_AS,
            "RLIMIT_DATA": resource.RLIMIT_DATA,
        }
        infinity = resource.RLIM_INFINITY
    else:
        # 注入假函数时以规格序作标识传递（同 fd 抬升口径）
        which_by_name = {
            name: index for index, (name, *_rest) in enumerate(_MEMORY_LIMIT_SPECS)
        }
        infinity = -1
    statuses: list[MemoryLimitStatus] = []
    for name, _attr, floor, danger in _MEMORY_LIMIT_SPECS:
        which = which_by_name[name]
        try:
            soft, hard = getrlimit_fn(which)
        except (OSError, ValueError, AttributeError):
            continue
        if soft == infinity or soft >= floor:
            continue
        ceiling = floor if hard == infinity else hard
        new_soft = min(ceiling, floor)
        effective = soft
        if new_soft > soft:
            try:
                setrlimit_fn(which, (new_soft, hard))
                effective = new_soft
            except (OSError, ValueError, AttributeError):
                effective = soft
        statuses.append(
            MemoryLimitStatus(
                name=name,
                soft_before=soft,
                effective=effective,
                floor=floor,
                danger=danger,
            )
        )
    return tuple(statuses)


def memory_limit_problem(
    statuses: Iterable[MemoryLimitStatus],
) -> str | None:
    """生效值低于危险线时返回明说退出的错误文本，否则 None。"""
    bad = [status for status in statuses if status.effective < status.danger]
    if not bad:
        return None
    detail = "、".join(
        f"{status.name} 上限 {status.effective // _MIB} MiB"
        f"（至少需要约 {status.danger // _MIB} MiB）"
        for status in bad
    )
    return (
        f"错误: 进程内存上限过低（{detail}），typetype "
        "无法启动：Qt 界面需要的虚拟内存超过该上限，"
        "强行启动会在加载中途崩溃。\n"
        "请提高上限后重试（shell 里 ulimit -v / ulimit -d，"
        "systemd 单元里 LimitAS= / LimitDATA=），"
        f"或设置 {KEEP_MEMORY_LIMITS_ENV}=1 跳过此检查。\n"
    )


@dataclass(frozen=True)
class CpuLimitStatus:
    """CPU 时间上限预检结果：抬升前软上限与生效值（秒）。

    ``effective`` 为抬升后软上限，-1 表示无穷
    （RLIM_INFINITY）；有限值表示硬上限封顶，
    累计 CPU 时间到该秒数进程将被系统杀掉。
    """

    soft_before: int
    effective: int


def raise_cpu_soft_limit(
    getrlimit_fn: Callable[[int], tuple[int, int]] | None = None,
    setrlimit_fn: Callable[[int, tuple[int, int]], None] | None = None,
    platform_name: str | None = None,
    environ: dict[str, str] | None = None,
) -> CpuLimitStatus | None:
    """把有限的 CPU 时间软上限抬到硬上限，返回预检状态。

    GUI 长驻进程没有任何有限 CPU 上限够用（留任何
    有限值都只是定时猝死），故与内存/栈「硬无穷
    只抬到下限」不同：软上限有限时直接抬满硬上限
    （硬无穷即无穷），调用方明说。软上限已无穷、
    平台无 resource（Windows）、逃生开关开启或
    调用失败时返回 None 降级；抬升失败时生效值
    保持原软上限，仍由调用方按危险线判定。
    """
    env = os.environ if environ is None else environ
    if env.get(KEEP_CPU_LIMIT_ENV, "").strip().lower() in _TRUTHY:
        return None
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    if getrlimit_fn is None or setrlimit_fn is None:
        try:
            import resource
        except ImportError:
            return None
        getrlimit_fn = resource.getrlimit if getrlimit_fn is None else getrlimit_fn
        setrlimit_fn = resource.setrlimit if setrlimit_fn is None else setrlimit_fn
        rlimit_cpu = resource.RLIMIT_CPU
        infinity = resource.RLIM_INFINITY
    else:
        rlimit_cpu = 0  # 注入假函数时仅作标识传递
        infinity = -1
    try:
        soft, hard = getrlimit_fn(rlimit_cpu)
    except (OSError, ValueError, AttributeError):
        return None
    if soft == infinity or soft >= 2**62:
        return None
    effective = soft
    if hard != soft:
        try:
            setrlimit_fn(rlimit_cpu, (hard, hard))
            effective = hard
        except (OSError, ValueError, AttributeError):
            effective = soft
    # 无穷的表示平台不一：Linux RLIM_INFINITY=-1，
    # macOS 是 INT64_MAX。状态里统一归一为 -1，
    # 否则警告文本会印出 9223372036854775807 秒
    # 且「已抬升为无上限」分支永不命中（ADR-788）。
    if effective == infinity or effective >= 2**62:
        effective = -1
    return CpuLimitStatus(soft_before=soft, effective=effective)


def cpu_limit_problem(status: CpuLimitStatus | None) -> str | None:
    """生效值低于危险线时返回明说退出的错误文本，否则 None。"""
    if status is None or status.effective < 0:
        return None
    if status.effective >= DANGER_CPU_LIMIT:
        return None
    return (
        f"错误: 进程 CPU 时间上限过低（{status.effective} 秒），"
        "typetype 无法启动：启动本身约需 2 秒 CPU 时间，"
        "强行启动会在加载中途被系统杀掉。\n"
        "请提高或取消上限后重试（shell 里 ulimit -t，"
        "systemd 单元里 LimitCPU=），"
        f"或设置 {KEEP_CPU_LIMIT_ENV}=1 跳过此检查。\n"
    )


def cpu_limit_warning(status: CpuLimitStatus | None) -> str | None:
    """抬升/封顶形态的明说警告；无事或已判退出时 None。"""
    if status is None or cpu_limit_problem(status) is not None:
        return None
    if status.effective < 0:
        return (
            f"警告: 检测到有限的进程 CPU 时间上限"
            f"（{status.soft_before} 秒），已抬升为无上限："
            "长驻界面进程累计 CPU 时间到点会被系统"
            "中途杀掉。如确需保留，设置 "
            f"{KEEP_CPU_LIMIT_ENV}=1。\n"
        )
    return (
        f"警告: 进程 CPU 时间上限为 {status.effective} 秒，"
        "累计 CPU 时间到点后 typetype 将被系统杀掉"
        "（未保存的进度可能丢失）；请提高或取消该"
        "上限（shell 里 ulimit -t，systemd 单元里 "
        f"LimitCPU=），或设置 {KEEP_CPU_LIMIT_ENV}=1 "
        "跳过此检查。\n"
    )


@dataclass(frozen=True)
class WritableProbeFailure:
    """一处不可写的启动目录：标签、路径与系统给出的原因。"""

    label: str
    path: Path
    reason: str


def _probe_one_dir(path: Path) -> str | None:
    """对单个目录做真实写探针，可写返回 None，否则返回原因。"""
    try:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        return exc.strerror or str(exc)
    if not path.is_dir():
        return "路径不是目录"
    probe = path / f".typetype-write-probe-{os.getpid()}"
    try:
        # O_EXCL 防跟随预置符号链接写到别处；同名残留时
        # 换后缀重试一次，仍冲突按不可写报（不删他人文件）。
        for candidate in (probe, probe.with_suffix(".1")):
            try:
                fd = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                break
            except FileExistsError:
                continue
        else:
            return "写探针文件已存在"
        try:
            os.write(fd, b"\0" * _PROBE_BYTES)
            os.fsync(fd)
        finally:
            os.close(fd)
            candidate.unlink(missing_ok=True)
    except OSError as exc:
        return exc.strerror or str(exc)
    return None


def probe_writable_dirs(
    dirs: Iterable[tuple[str, Path]],
) -> tuple[WritableProbeFailure, ...]:
    """逐个探针启动目录，返回不可写清单（同目录只探一次）。

    配置与数据在 Windows/macOS 同根，去重避免同一目录
    警告两遍。探针只建目录与临时文件并立即删除，不动
    任何既有文件。
    """
    failures: list[WritableProbeFailure] = []
    seen: dict[str, int] = {}
    for label, path in dirs:
        key = os.path.normcase(os.path.normpath(str(path)))
        if key in seen:
            # 同根只探一次，但标签合并明说两处同堵
            # （macOS/Windows 配置与数据同目录，只报
            # 「配置目录」会让用户以为数据还落得了盘）。
            index = seen[key]
            if index >= 0 and label not in failures[index].label:
                old = failures[index]
                failures[index] = WritableProbeFailure(
                    f"{old.label}/{label}", old.path, old.reason
                )
            continue
        reason = _probe_one_dir(path)
        if reason is not None:
            seen[key] = len(failures)
            failures.append(WritableProbeFailure(label, path, reason))
        else:
            seen[key] = -1
    return tuple(failures)
