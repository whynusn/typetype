"""启动资源预检单点（ADR-757，内存面续 ADR-766，文件大小面续 ADR-769，栈面续 ADR-770）。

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
    "DANGER_STACK_LIMIT",
    "KEEP_FILE_SIZE_LIMIT_ENV",
    "KEEP_MEMORY_LIMITS_ENV",
    "KEEP_STACK_LIMIT_ENV",
    "TARGET_FILE_SIZE_LIMIT",
    "TARGET_OPEN_FILE_LIMIT",
    "TARGET_STACK_LIMIT",
    "MemoryLimitStatus",
    "WritableProbeFailure",
    "memory_limit_problem",
    "probe_writable_dirs",
    "raise_file_size_soft_limit",
    "raise_memory_soft_limits",
    "raise_open_file_soft_limit",
    "raise_stack_soft_limit",
    "stack_limit_problem",
]

KEEP_MEMORY_LIMITS_ENV = "TYPETYPE_KEEP_MEMORY_LIMITS"
KEEP_FILE_SIZE_LIMIT_ENV = "TYPETYPE_KEEP_FILE_SIZE_LIMIT"
KEEP_STACK_LIMIT_ENV = "TYPETYPE_KEEP_STACK_LIMIT"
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
    seen: set[str] = set()
    for label, path in dirs:
        key = os.path.normcase(os.path.normpath(str(path)))
        if key in seen:
            continue
        seen.add(key)
        reason = _probe_one_dir(path)
        if reason is not None:
            failures.append(WritableProbeFailure(label, path, reason))
    return tuple(failures)
