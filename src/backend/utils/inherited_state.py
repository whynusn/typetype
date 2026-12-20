"""继承进程状态预检单点（ADR-756，编码面续 ADR-760）。

进程从父进程继承的不只是环境变量，还有标准流与 umask，
此前都无人判定、且都实证会咬人：

- 标准流缺失：启动时 fd 0/1/2 被关闭（守护进程式拉起、
  脚本 ``1>&-``、Windows GUI 子系统无控制台），CPython
  把 ``sys.stdout`` / ``sys.stderr`` 置为 None，main 的
  ``--help`` 与错误说明直接 AttributeError 裸崩；且缺失
  的 fd 号会被随后打开的锁文件/数据库复用，print 与
  日志可能写进数据文件。修复：缺失的 fd 先以 devnull
  占位、None/已关闭的流换成 devnull 文本流，之后任何
  打开都不会再拿到 0/1/2。
- 标准流破裂管道：``typetype --help`` 的读者提前关闭
  （``| head -c0``、管道下游退出），写缓冲在退出 flush
  时抛 BrokenPipeError，解释器以 120 退出并刷
  「Exception ignored」——退出码不再表达判定结果。
  ``safe_write`` 写后立即 flush、吞掉破裂管道并把该 fd
  重定向 devnull 防退出期二次抛错，退出码由判定决定
  （help 0、未知参数 2、启动错误 1），不由读者决定。
- 标准流编码装不下中文（ADR-760）：父进程带
  ``PYTHONIOENCODING=ascii``/``cp1252``（或 Windows
  控制台代码页）拉起时，stdout 是 strict 的
  ascii/cp1252，main 的中文 ``--help`` 写出即抛
  UnicodeEncodeError 被 ``safe_write`` 吞掉——退出 0
  却零输出，静默假成功；stderr 是 backslashreplace，
  错误说明变成 ``\\u9519\\u8bef`` 转义串看不懂。
  既有 ``font_setup.ensure_utf8_stdio`` 把两流切
  UTF-8，但它在 Qt 导入后才执行，CLI/显示/单实例
  判定全在其之前。修复把同一政策提前到本单点：
  main 最前把 stdout/stderr reconfigure 为
  UTF-8 + errors="replace"（stdin 不动，worker
  协议自有口径），判定输出与后续日志同编码。
- umask 剥夺属主位：父进程 umask 含属主位（如 0o777，
  加固过的服务管理器/脚本）时，ADR-748 的目录
  mode=0o700、文件 mode=0o600 被 umask 再剥一层，
  建出 mode 000 的自有目录/文件——非 root 下播种当场
  EACCES，或下次启动读不回自己的配置。修复只清属主
  掩码位（``umask & 0o077``），组/其他掩码逐字保留：
  0o022/0o027/0o077 不变，0o777 变 0o077（仍全私有）。
  Windows 无 POSIX 权限位语义，不动。

仅 main 入口在一切之前调用（worker 分发、locale 自重启、
CLI/显示/单实例判定之前）；bootstrap() 程序化调用不改
宿主进程的流与 umask。任何修复失败都降级放行，守卫
本身绝不成为新的启动失败源（同 ADR-749/755 口径）。

继承的信号忽略处置（ADR-775）：exec 只重置被捕获的
handler，SIG_IGN 跨 exec 保留。父进程（守护化工具、
nohup 式拉起、进程管理器、测试驱动）若忽略了
SIGCHLD，子进程被内核自动回收，subprocess 拿不到
退出状态——实测退出码恒为 0：L3 脚本/regex worker/
wl-paste/fc-list/loginctl 失败全被判成功（假成功）。
SIGTERM/SIGINT/SIGHUP 被忽略时，bootstrap 装
ADR-752 handler 之前的启动窗口（播种/字体/QML，
数秒至更久）内信号被直接丢弃：systemd stop/终端
Ctrl+C 在此窗口发出后应用照常跑起来，只能 SIGKILL。
修复在 main 最前把这四个信号的 SIG_IGN 恢复为正常
处置（SIGINT 回 Python 默认 handler，其余 SIG_DFL）
并明说；正常处置与未管信号（SIGPIPE 等）逐字不动，
TYPETYPE_KEEP_IGNORED_SIGNALS=1 整段跳过。

继承的间隔定时器与非阻塞标准 fd（ADR-776）：
ITIMER_REAL/VIRTUAL/PROF 跨 exec 保留，父进程
（包装脚本/守护化工具）设的 alarm 会在应用运行
中途发 SIGALRM/SIGVTALRM/SIGPROF 默认杀进程
（实测 3 秒定时器播种 30/114 时退出 -14，无
flush）；标准 fd 的 O_NONBLOCK 同样跨 exec 保留
（异步日志管道/事件循环拉起），满管道时 --help
写出 EAGAIN 被 safe_write 吞掉静默零输出退出 0，
非阻塞 stdin 让 regex worker 读不到输入即以空
结果 ok 假成功退出。修复在 main 最前解除已武装
的间隔定时器、清掉 0/1/2 的 O_NONBLOCK 并明说；
未武装/阻塞形态逐字不动，逃生开关
TYPETYPE_KEEP_INHERITED_TIMERS=1 /
TYPETYPE_KEEP_NONBLOCK_STDIO=1 分别整段跳过。
应用自有 alarm（regex worker 的 1 秒自限）在分发
后才设置，不受影响。

错模式标准 fd 与异步信号标志（ADR-777）：标准
fd 的访问模式同样跨 exec 保留，父进程把只读
文件 dup 到 stdout 时 ``--help`` 写出 EBADF 被
safe_write 吞掉、静默零输出退出 0（假成功），
只读 stderr 让未知参数的错误说明整段丢失，只
写 stdin 让 worker 读不到输入。修复在 main 最
前把模式不对的 fd 以 devnull 占位（stdin 只读、
stdout/stderr 只写）并明说，警告路由到未被修
复的输出流保可见；O_ASYNC 同为打开文件描述
状态，stdin 管道带 O_ASYNC+属主为本进程时数
据一到 SIGIO 默认杀进程（实测播种 30 时退出
-29），与 O_NONBLOCK 同单点一并清掉。逃生开
关 TYPETYPE_KEEP_WRONG_MODE_STDIO=1 /
TYPETYPE_KEEP_NONBLOCK_STDIO=1 分别整段跳过。
O_PATH/目录形态的标准 fd 在解释器预初始化
init_sys_streams 即 fatal，应用代码够不着，
记局限。

环境配置文件指向特殊文件（ADR-778）：继承
环境里 ``OPENSSL_CONF`` / ``FONTCONFIG_FILE``
/ ``QT_QUICK_CONTROLS_CONF`` 若指向 FIFO
或 /dev/zero 之类特殊文件，读取方（OpenSSL/
fontconfig/Qt）打开即阻塞或无尽
读取，启动无限挂死且零输出（实测三者分别
播种 0/30/30 后 20 秒不返回；不存在/目录/
坏内容形态各库自行明说降级，ADR-763/765/773
已排除）。修复在 main 最前只 stat 不打开：
存在且非普通文件、非目录、非 /dev/null 的
整变量剔除并明说，按各库默认继续启动；
普通文件/目录/不存在/空串
逐字不动，逃生开关
TYPETYPE_KEEP_SPECIAL_ENV_FILES=1 整段跳过。
``SSLKEYLOGFILE`` 的 FIFO 形态已由 ADR-773
探写 ENXIO 剔除，不在此重复判定。文件形
``TZ``（``:/path``）指向 FIFO 时解释器初始
化 tzset 即挂（``python3 -c`` 同挂），应用
代码够不着，记局限。
继承的 PATH 相对/空条目（ADR-780）：应用以裸名
拉起 ``fc-list``（字体枚举）、``loginctl``
（显示服务器探测）、``wl-paste``（Wayland
剪贴板）等系统工具，查找走继承的 ``PATH``。
POSIX 口径下空条目与 ``.`` 都指当前目录，
相对条目按执行时当前目录解析：从不可信目录
（下载目录、解压的压缩包、共享目录）启动且
PATH 含空/相对条目时，目录里同名的假
``fc-list``/``loginctl`` 启动即被执行（实测
PATH=. 与 PATH=:/usr/bin 两形态 marker 双双
落盘），``wl-paste`` 亦同。PATH 为空串时
查找面只剩当前目录（``os.get_exec_path``
返回 ``['']``），真工具全找不到、假工具
照样执行。修复在 main 最前剔除空/相对条目
并明说，绝对条目逐字保留；剔完为空时回落
``os.defpath``（/bin:/usr/bin）保真工具
可达；PATH 未设时解释器本就用 defpath，
逐字不动。绝对但可写目录（如 /tmp）是
用户显式配置，不在此判定。逃生开关
TYPETYPE_KEEP_INHERITED_PATH=1 整段跳过；
Windows 的 PATH 语义与 CreateProcess
当前目录查找不同，不动记局限。

继承的动态链接器搜索路径（ADR-781）：
``LD_LIBRARY_PATH`` 的空条目（``:``、首尾
冒号——``LD_LIBRARY_PATH=$LD_LIBRARY_PATH:/opt``
在变量未设时拼出的正是首冒号）与相对条目
同样指当前目录，Qt 导入时加载的
``libfontconfig`` 等系统库会先在当前目录
找：实测 cwd 放假 ``libfontconfig.so.1``、
``LD_LIBRARY_PATH=:`` 启动，播种 1/114 后
PySide6 导入因假库缺符号裸 traceback
退出，``fc-list`` 子进程同面被假库构造器
执行。``LD_PRELOAD``/``LD_AUDIT`` 与 macOS
的 ``DYLD_*`` 相对条目同理。加载器在进程
启动时就缓存搜索路径，事后删环境变量救
不了本进程（实测删变量后 dlopen 仍命中
cwd 假库），故净化后带防环标记自重启
一次（同 ADR-768 口径），子进程继承净化
后环境。绝对条目、``$ORIGIN`` 等加载器
令牌条目、macOS ``@loader_path`` 等条目、
预载的裸库名（走系统缓存、不查 cwd）逐
字保留；整串为空时加载器本就忽略，不动。
逃生开关 TYPETYPE_KEEP_DYNAMIC_LINKER_PATH=1
整段跳过；Windows 的 DLL 查找不同，不动
记局限。解释器本体启动时已加载的库
（libc/libpython）若已被 cwd 假库顶替，
应用代码够不着，记局限。

继承的相对临时目录（ADR-783）：
``TMPDIR`` / ``TMP`` / ``TEMP`` 为相对值且
该目录在当前目录下存在时，Python
``tempfile`` 与 Qt ``QDir.tempPath()`` 都按
当前目录解析（实测 ``TMPDIR=./tmp`` 时
``gettempdir()`` 与 ``tempPath()`` 均指向
cwd/tmp），本应用的更新下载/暂存/updater
目录与 OTT 沙箱脚本临时目录随之落进启动
目录——从不可信目录启动时，暂存与待执行
的 updater 副本就放在该目录里。相对值
不存在时 tempfile 本就回落系统临时目录，
剔除不改变结果。修复在 main 最前剔除
非空相对值并明说、回落系统临时目录，
绝对值（含不存在）与空串逐字保留，逃生
开关 TYPETYPE_KEEP_RELATIVE_TEMP_DIR=1
整段跳过。相对 ``XDG_RUNTIME_DIR`` 实测
被 Qt 当未设置忽略，不在此判定。

继承的 ``PYTHONEXECUTABLE``（ADR-784）：
该变量非空时 CPython 把它原样当
``sys.executable``，且安装前缀按它的路径
推导——从带内嵌 Python 的宿主（Blender/
FreeCAD/QGIS 类应用为子进程预置此变量）
或包装脚本拉起时，值指向宿主的解释器，
venv 的 ``pyvenv.cfg`` 找不到、site-packages
整段丢失，实测 ``PYTHONEXECUTABLE=/bin/false``
与指向系统 python 两形态播种 1/114 后
PySide6 导入裸 traceback；即便导入侥幸
成功，worker 子进程与更新重启也以
``sys.executable`` 拉起，会跑错二进制。
真实被拉起的解释器保存在
``sys._base_executable``；变量非空且与它
不一致时剔除变量、带防环标记以真实解释器
自重启一次并明说，子进程继承净化后环境。
未设、空串（解释器本就忽略）与恰等于真实
解释器的值逐字不动；已重启过仍不一致、
启动形态无法重构或 exec 失败时明说降级、
删变量并把 ``sys.executable`` 修回真实值
护住子进程。逃生开关
TYPETYPE_KEEP_PYTHONEXECUTABLE=1 整段跳过。
"""

from __future__ import annotations

import os
import signal
import stat
import sys
from collections.abc import Callable, MutableMapping, Sequence
from typing import TextIO

__all__ = [
    "clear_nonblocking_standard_fds",
    "disarm_inherited_interval_timers",
    "ensure_inherited_process_state",
    "ensure_standard_streams",
    "ensure_utf8_output_streams",
    "normalize_umask",
    "repair_wrong_mode_standard_fds",
    "restore_ignored_signal_dispositions",
    "sanitize_dynamic_linker_env",
    "sanitize_inherited_path",
    "sanitize_python_executable_env",
    "sanitize_relative_temp_env",
    "sanitize_special_env_files",
    "safe_write",
]

_STREAMS = ((0, "stdin", "r"), (1, "stdout", "w"), (2, "stderr", "w"))


def _fd_is_open(fd: int) -> bool:
    try:
        os.fstat(fd)
    except OSError:
        return False
    return True


def _occupy_fd(fd: int) -> bool:
    """以 devnull 占位缺失的标准 fd，防后续打开复用 0/1/2。"""
    try:
        devnull_fd = os.open(os.devnull, os.O_RDWR)
    except OSError:
        return False
    try:
        if devnull_fd != fd:
            os.dup2(devnull_fd, fd)
            os.close(devnull_fd)
    except OSError:
        try:
            os.close(devnull_fd)
        except OSError:
            pass
        return False
    return True


def ensure_standard_streams() -> tuple[str, ...]:
    """修复缺失的标准流，返回被修复的流名。

    流为 None（fd 启动时已关闭 / 无控制台）或已关闭时，
    先占位对应 fd（若缺失），再换上 devnull 文本流；
    完好的流逐字不动。修复失败的流保持原样降级。
    """
    repaired: list[str] = []
    for fd, name, mode in _STREAMS:
        stream = getattr(sys, name, None)
        if stream is not None and not getattr(stream, "closed", False):
            if _fd_is_open(fd):
                continue
        if not _fd_is_open(fd):
            _occupy_fd(fd)
        try:
            # os.open+fdopen 而非裸 open：读面门禁（ADR-747）
            # 只许 open_regular_file 与自带 flags 的低层调用；
            # devnull 是字符设备，本就不能走普通文件预检。
            devnull_fd = os.open(os.devnull, os.O_RDWR)
            replacement = os.fdopen(
                devnull_fd, mode, encoding="utf-8", errors="replace"
            )
        except OSError:
            continue
        setattr(sys, name, replacement)
        repaired.append(name)
    return tuple(repaired)


def safe_write(stream: TextIO | None, text: str) -> bool:
    """把判定结果写到标准流；读者已走时静默吞掉。

    写后立即 flush，让破裂管道在此处暴露而不是拖到
    解释器退出 flush 变成退出码 120。失败时把该 fd
    重定向 devnull，避免退出期二次抛错。返回是否送达；
    调用方的退出码不依赖送达与否。
    """
    if not text:
        return True
    if stream is None:
        return False
    try:
        stream.write(text)
        stream.flush()
        return True
    except (BrokenPipeError, OSError, ValueError, AttributeError):
        pass
    try:
        fd = stream.fileno()
        devnull_fd = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(devnull_fd, fd)
        finally:
            os.close(devnull_fd)
    except (OSError, ValueError, AttributeError):
        pass
    return False


def normalize_umask(
    umask_fn: Callable[[int], int] | None = None,
    platform_name: str | None = None,
) -> tuple[int, int] | None:
    """清掉 umask 的属主掩码位，返回 (旧值, 新值)。

    组/其他掩码逐字保留（私有口径不放宽）；Windows 与
    调用失败返回 None 降级。读当前值须先设一个值：
    先设 0o077（全私有，中间态安全）拿到旧值，再设
    归一化结果——单线程启动期、任何文件创建之前调用，
    中间态无人观察。
    """
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return None
    fn = os.umask if umask_fn is None else umask_fn
    try:
        old = fn(0o077)
        new = old & 0o077
        if new != 0o077:
            fn(new)
    except (OSError, AttributeError):
        return None
    return (old, new)


def ensure_utf8_output_streams(
    streams: tuple[tuple[str, TextIO | None], ...] | None = None,
) -> tuple[str, ...]:
    """把 stdout/stderr 切到 UTF-8（ADR-760），返回切过的流名。

    与 ``font_setup.ensure_utf8_stdio`` 同政策（UTF-8 +
    errors="replace"），但提前到 main 最前：CLI/显示/
    单实例判定输出全是中文，继承的 ascii/cp1252 流
    装不下时 ``--help`` 静默零输出、错误说明变
    backslashreplace 转义串。stdin 不动（worker 协议
    自有口径）；无 reconfigure（StringIO 等）或切换
    失败的流保持原样降级，守卫绝不成为启动失败源。
    """
    targets = (
        (("stdout", sys.stdout), ("stderr", sys.stderr)) if streams is None else streams
    )
    switched: list[str] = []
    for name, stream in targets:
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError, AttributeError):
            continue
        switched.append(name)
    return tuple(switched)


def restore_ignored_signal_dispositions(
    environ: MutableMapping[str, str] | None = None,
    getsignal_fn: Callable[[int], object] | None = None,
    signal_fn: Callable[[int, object], object] | None = None,
    platform_name: str | None = None,
) -> tuple[str, ...]:
    """恢复被继承忽略的信号处置（ADR-775），返回恢复的信号名。

    只动 SIGTERM/SIGINT/SIGHUP/SIGCHLD 中处置恰为
    SIG_IGN 的：SIGINT 回 Python 默认 handler（正常
    启动口径，bootstrap 期 Ctrl+C 是 KeyboardInterrupt
    而非信号强杀），其余回 SIG_DFL。正常处置、自定义
    handler 与未管信号逐字不动；Windows 无 exec 继承
    忽略处置语义，不动。逃生开关整段跳过；单信号
    失败降级跳过，守卫不成为新启动失败源。
    """
    env = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_IGNORED_SIGNALS") == "1":
        return ()
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return ()
    get_handler = signal.getsignal if getsignal_fn is None else getsignal_fn
    set_handler = signal.signal if signal_fn is None else signal_fn
    restored: list[str] = []
    for name in ("SIGTERM", "SIGINT", "SIGHUP", "SIGCHLD"):
        signum = getattr(signal, name, None)
        if not isinstance(signum, int):
            continue
        try:
            if get_handler(signum) != signal.SIG_IGN:
                continue
            replacement: object = signal.SIG_DFL
            if name == "SIGINT":
                replacement = getattr(signal, "default_int_handler", signal.SIG_DFL)
            set_handler(signum, replacement)
        except (OSError, ValueError, AttributeError):
            continue
        restored.append(name)
    return tuple(restored)


def ensure_inherited_process_state() -> None:
    """main 入口最前调用：标准流占位 + 输出编码 + umask。"""
    ensure_standard_streams()
    ensure_utf8_output_streams()
    normalize_umask()


def clear_nonblocking_standard_fds(
    environ: MutableMapping[str, str] | None = None,
    getfl_fn: Callable[[int], int] | None = None,
    setfl_fn: Callable[[int, int], object] | None = None,
    platform_name: str | None = None,
) -> tuple[str, ...]:
    """清掉标准 fd 继承的 O_NONBLOCK/O_ASYNC，返回清过的流名。

    两者都是打开文件描述的状态，跨 exec 保留：
    异步日志管道或事件循环拉起的应用，stdout/stderr
    写满管道即 EAGAIN（--help 静默零输出、警告与
    日志丢失），stdin 非阻塞让 worker 协议读不到
    输入即假成功；stdin 带 O_ASYNC 且属主为本进程
    时数据一到 SIGIO 默认杀进程（ADR-777 实测播种
    30 时退出 -29）。只清 0/1/2 的这两位，其余标志
    逐字保留；阻塞形态、Windows、逃生开关不动；
    单 fd 失败降级跳过，守卫不成为新启动失败源。
    """
    env = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_NONBLOCK_STDIO") == "1":
        return ()
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return ()
    nonblock = getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_ASYNC", 0)
    if not nonblock:
        return ()
    if getfl_fn is None or setfl_fn is None:
        try:
            import fcntl
        except ImportError:
            return ()
        if getfl_fn is None:
            getfl_fn = lambda fd: fcntl.fcntl(fd, fcntl.F_GETFL)  # noqa: E731
        if setfl_fn is None:
            setfl_fn = lambda fd, flags: fcntl.fcntl(  # noqa: E731
                fd, fcntl.F_SETFL, flags
            )
    cleared: list[str] = []
    for fd, name, _mode in _STREAMS:
        try:
            flags = getfl_fn(fd)
            if not flags & nonblock:
                continue
            setfl_fn(fd, flags & ~nonblock)
        except (OSError, ValueError, AttributeError):
            continue
        cleared.append(name)
    return tuple(cleared)


def disarm_inherited_interval_timers(
    environ: MutableMapping[str, str] | None = None,
    getitimer_fn: Callable[[int], tuple[float, float]] | None = None,
    setitimer_fn: Callable[[int, float, float], object] | None = None,
    platform_name: str | None = None,
) -> tuple[str, ...]:
    """解除继承的间隔定时器，返回解除的定时器名。

    ITIMER_REAL/VIRTUAL/PROF 跨 exec 保留且处置
    重置为默认：父进程设的 alarm 会在运行中途以
    SIGALRM/SIGVTALRM/SIGPROF 杀掉应用（无 flush、
    无说明）。只解除已武装（delay 或 interval 非
    零）的，未武装逐字不动；Windows、逃生开关整段
    跳过；单个失败降级跳过。应用自有 alarm 在
    worker 分发后设置，不受影响。
    """
    env = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_INHERITED_TIMERS") == "1":
        return ()
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return ()
    get_timer = (
        getattr(signal, "getitimer", None) if getitimer_fn is None else getitimer_fn
    )
    set_timer = (
        getattr(signal, "setitimer", None) if setitimer_fn is None else setitimer_fn
    )
    if get_timer is None or set_timer is None:
        return ()
    disarmed: list[str] = []
    for name in ("ITIMER_REAL", "ITIMER_VIRTUAL", "ITIMER_PROF"):
        which = getattr(signal, name, None)
        if not isinstance(which, int):
            continue
        try:
            delay, interval = get_timer(which)
            if not delay and not interval:
                continue
            set_timer(which, 0.0, 0.0)
        except (OSError, ValueError, AttributeError, TypeError):
            continue
        disarmed.append(name)
    return tuple(disarmed)


def _replace_fd_with_devnull(fd: int, name: str) -> bool:
    """把错模式标准 fd 以 devnull 占位（模式与流向一致）。"""
    try:
        devnull_fd = os.open(
            os.devnull, os.O_RDONLY if name == "stdin" else os.O_WRONLY
        )
    except OSError:
        return False
    try:
        if devnull_fd != fd:
            os.dup2(devnull_fd, fd)
            os.close(devnull_fd)
    except OSError:
        try:
            os.close(devnull_fd)
        except OSError:
            pass
        return False
    return True


def repair_wrong_mode_standard_fds(
    environ: MutableMapping[str, str] | None = None,
    getfl_fn: Callable[[int], int] | None = None,
    replace_fn: Callable[[int, str], bool] | None = None,
    platform_name: str | None = None,
) -> tuple[str, ...]:
    """修复访问模式不对的标准 fd，返回被修复的流名（ADR-777）。

    stdin 只许 O_RDONLY/O_RDWR、stdout/stderr 只许
    O_WRONLY/O_RDWR：只读 stdout 让 --help 静默零
    输出退出 0、只读 stderr 让错误说明整段丢失、
    只写 stdin 让 worker 读不到输入。错模式 fd 以
    devnull 占位后既有 sys 流对象写/读随之落到
    devnull，不再 EBADF；模式正确逐字不动。
    Windows 无此语义、逃生开关整段跳过；单 fd
    失败降级跳过，守卫不成为新启动失败源。
    """
    env = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_WRONG_MODE_STDIO") == "1":
        return ()
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return ()
    if getfl_fn is None:
        try:
            import fcntl
        except ImportError:
            return ()
        getfl_fn = lambda fd: fcntl.fcntl(fd, fcntl.F_GETFL)  # noqa: E731
    replace = _replace_fd_with_devnull if replace_fn is None else replace_fn
    accmode = getattr(os, "O_ACCMODE", 0o3)
    repaired: list[str] = []
    for fd, name, _mode in _STREAMS:
        try:
            flags = getfl_fn(fd)
        except (OSError, ValueError, AttributeError):
            continue
        access = flags & accmode
        if name == "stdin":
            wrong = access not in (os.O_RDONLY, os.O_RDWR)
        else:
            wrong = access not in (os.O_WRONLY, os.O_RDWR)
        if not wrong:
            continue
        try:
            if not replace(fd, name):
                continue
        except (OSError, ValueError, AttributeError):
            continue
        repaired.append(name)
    return tuple(repaired)


# ADR-778：启动期会被整文件读取的环境配置文件变量。
# 值是路径（相对/绝对均可）。文件形 TZ 指向 FIFO 时
# 解释器初始化 tzset 即挂、应用代码够不着，记局限。
_ENV_FILE_VARS = ("OPENSSL_CONF", "FONTCONFIG_FILE", "QT_QUICK_CONTROLS_CONF")


def _is_special_env_file(
    path: str,
    stat_fn: Callable[[str], os.stat_result],
) -> bool:
    """路径存在且为特殊文件（FIFO/设备/socket）时为真。

    只 stat 不打开，判定本身永不阻塞。普通文件与目录
    为假（目录读取快速失败、各库自行明说降级）；
    /dev/null 为假（空配置的合法写法，fontconfig 已
    实证降级）；不存在/stat 失败为假（各库自行明说，
    不在此重复判定）。
    """
    try:
        mode = stat_fn(path).st_mode
    except (OSError, ValueError):
        return False
    if stat.S_ISREG(mode) or stat.S_ISDIR(mode):
        return False
    # /dev/null 字面量一并豁免：Windows 的 os.devnull 是 "nul"，
    # realpath("/dev/null") 与之对不上，跨平台配置里写的
    # /dev/null 会被误剔（ADR-894 CI 实测）。
    if stat.S_ISCHR(mode) and (
        path == "/dev/null" or os.path.realpath(path) == os.path.realpath(os.devnull)
    ):
        return False
    return True


def sanitize_special_env_files(
    environ: MutableMapping[str, str] | None = None,
    stat_fn: Callable[[str], os.stat_result] | None = None,
) -> tuple[str, ...]:
    """剔除指向特殊文件的环境配置文件变量，返回被剔除的变量名。

    ``OPENSSL_CONF`` / ``FONTCONFIG_FILE`` /
    ``QT_QUICK_CONTROLS_CONF`` 指向 FIFO 或 /dev/zero
    之类特殊文件时，读取方打开即阻塞或无尽读取，
    启动无限挂死且零输出（ADR-778 实测）。整变量
    剔除后按各库默认继续启动；普通文件、目录、
    不存在与空串逐字不动。文件形 ``TZ`` 指向 FIFO
    时解释器初始化 tzset 即挂，应用代码够不着，
    记局限不在此判定。
    逃生开关整段跳过；单变量失败降级跳过，守卫
    不成为新启动失败源。
    """
    env = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_SPECIAL_ENV_FILES") == "1":
        return ()
    do_stat = os.stat if stat_fn is None else stat_fn
    removed: list[str] = []
    for name in _ENV_FILE_VARS:
        value = env.get(name)
        if not value:
            continue
        if _is_special_env_file(value, do_stat):
            try:
                del env[name]
            except (KeyError, TypeError):
                continue
            removed.append(name)
    return tuple(removed)


def sanitize_inherited_path(
    environ: MutableMapping[str, str] | None = None,
    platform_name: str | None = None,
) -> tuple[str, ...]:
    """剔除 PATH 的空/相对条目，返回被剔除的条目（ADR-780）。

    空条目与 ``.`` 在 POSIX 查找口径下都指当前
    目录，相对条目按执行时当前目录解析：从不可
    信目录启动时，目录里同名的假 ``fc-list`` /
    ``loginctl`` / ``wl-paste`` 会被当系统工具
    执行。只剔空/相对条目，绝对条目（含不存在、
    重复）逐字保留；剔完为空（PATH 为空串或只
    剩相对条目）时回落 ``os.defpath``，真工具
    仍可达。PATH 未设逐字不动（解释器查找本就
    用 defpath）；Windows、逃生开关整段跳过；
    写入失败降级返回空，守卫不成为新启动失败源。
    """
    env = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_INHERITED_PATH") == "1":
        return ()
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return ()
    raw = env.get("PATH")
    if raw is None:
        return ()
    entries = raw.split(os.pathsep)
    kept = [entry for entry in entries if os.path.isabs(entry)]
    removed = tuple(entry for entry in entries if not os.path.isabs(entry))
    if not removed:
        return ()
    try:
        env["PATH"] = os.pathsep.join(kept) if kept else os.defpath
    except (KeyError, TypeError):
        return ()
    return removed


# ADR-783：临时目录环境变量（tempfile 依次查
# TMPDIR/TEMP/TMP，Qt tempPath 查 TMPDIR）。
_TEMP_ENV_VARS = ("TMPDIR", "TMP", "TEMP")


def sanitize_relative_temp_env(
    environ: MutableMapping[str, str] | None = None,
) -> tuple[str, ...]:
    """剔除相对值的临时目录变量，返回被剔除的变量名。

    ``TMPDIR`` / ``TMP`` / ``TEMP`` 为相对值且
    目录在当前目录下存在时，``tempfile`` 与
    Qt 都按当前目录解析（ADR-783 实测），更新
    暂存/updater 与沙箱脚本临时目录落进启动
    目录。整变量剔除后回落系统临时目录；
    未设、空串与绝对值（含不存在，tempfile
    自行回落）逐字不动。逃生开关整段跳过；
    单变量失败降级跳过，守卫不成为新启动
    失败源。
    """
    env = os.environ if environ is None else environ
    if env.get("TYPETYPE_KEEP_RELATIVE_TEMP_DIR") == "1":
        return ()
    removed: list[str] = []
    for name in _TEMP_ENV_VARS:
        value = env.get(name)
        if not value or os.path.isabs(value):
            continue
        try:
            del env[name]
        except (KeyError, TypeError):
            continue
        removed.append(name)
    return tuple(removed)


# ADR-781：动态链接器目录搜索变量（冒号分隔的目录表）。
_LINKER_DIR_VARS = (
    "LD_LIBRARY_PATH",
    "DYLD_LIBRARY_PATH",
    "DYLD_FALLBACK_LIBRARY_PATH",
    "DYLD_FRAMEWORK_PATH",
    "DYLD_FALLBACK_FRAMEWORK_PATH",
)
# ADR-781：动态链接器预载对象变量（库文件表）。
_LINKER_OBJECT_VARS = ("LD_PRELOAD", "LD_AUDIT", "DYLD_INSERT_LIBRARIES")
# 加载器令牌条目：$ORIGIN 等按二进制位置展开、
# @loader_path 等按加载方位置展开，都不是 cwd 相对。
_LINKER_TOKEN_PREFIXES = (
    "$ORIGIN",
    "${ORIGIN}",
    "$LIB",
    "${LIB}",
    "$PLATFORM",
    "${PLATFORM}",
    "@loader_path",
    "@executable_path",
    "@rpath",
)
_LINKER_ESCAPE_HATCH = "TYPETYPE_KEEP_DYNAMIC_LINKER_PATH"
_LINKER_REEXEC_MARKER = "TYPETYPE_DYNAMIC_LINKER_REEXEC"


def _linker_entry_is_safe(entry: str, *, object_list: bool) -> bool:
    """条目是否不按当前目录解析（ADR-781）。

    目录表只认绝对路径与加载器令牌条目，空条目与
    相对条目都指当前目录；对象表的裸库名（无
    ``/``）走系统缓存/默认目录、不查当前目录
    （实测 ``LD_PRELOAD=evil.so`` 在 cwd 有同名
    文件时仍报 cannot open 忽略），逐字保留，
    带 ``/`` 的相对路径才按 cwd 解析。
    """
    if os.path.isabs(entry) or entry.startswith(_LINKER_TOKEN_PREFIXES):
        return True
    return object_list and bool(entry) and "/" not in entry


def _sanitize_linker_var(
    env: MutableMapping[str, str], name: str, *, object_list: bool
) -> tuple[str, ...]:
    """剔除单个链接器变量的 cwd 相对条目，返回被剔条目。

    未设/整串为空逐字不动（加载器本就忽略空串，
    实测播满）；无危险条目逐字不动（含分隔符
    形态）；剔完为空整变量删除，不留空串。
    ``LD_PRELOAD`` 另认空白分隔（glibc 口径），
    净化后统一冒号连接。
    """
    raw = env.get(name)
    if not raw:
        return ()
    if name == "LD_PRELOAD":
        entries = raw.replace(" ", ":").replace("\t", ":").split(":")
    else:
        entries = raw.split(":")
    kept = [
        entry
        for entry in entries
        if _linker_entry_is_safe(entry, object_list=object_list)
    ]
    removed = tuple(
        entry
        for entry in entries
        if not _linker_entry_is_safe(entry, object_list=object_list)
    )
    if not removed:
        return ()
    try:
        if kept:
            env[name] = ":".join(kept)
        else:
            del env[name]
    except (KeyError, TypeError):
        return ()
    return removed


def sanitize_dynamic_linker_env(
    environ: MutableMapping[str, str] | None = None,
    *,
    argv: Sequence[str] | None = None,
    executable: str | None = None,
    exec_fn: Callable[[str, list[str], dict[str, str]], None] | None = None,
    platform_name: str | None = None,
) -> tuple[str, ...]:
    """净化链接器搜索路径的 cwd 相对条目并自重启一次（ADR-781）。

    ``LD_LIBRARY_PATH`` 等目录表的空/相对条目与
    ``LD_PRELOAD``/``LD_AUDIT``/``DYLD_*`` 对象表
    的相对路径条目让当前目录里的假系统库在 Qt
    导入/子工具启动时被加载（实测播种 1/114 后
    PySide6 导入裸 traceback）。加载器启动时已
    缓存搜索路径、事后删环境变量救不了本进程，
    故净化环境后带防环标记自重启一次并明说；
    子进程继承净化后环境。绝对/令牌/裸库名条目
    逐字保留；已重启过仍有危险条目、启动形态
    无法重构或 exec 失败时明说降级、按现状继续
    （环境已净化，子进程干净）。逃生开关与
    Windows 整段跳过；守卫不成为新启动失败源。
    返回警告清单（真 exec 成功时不返回，警告已
    先写 stderr；注入 ``exec_fn`` 时只返回清单）。
    """
    env = os.environ if environ is None else environ
    if env.get(_LINKER_ESCAPE_HATCH) == "1":
        return ()
    platform = sys.platform if platform_name is None else platform_name
    if platform.startswith("win"):
        return ()
    removed: list[str] = []
    for name in _LINKER_DIR_VARS:
        for entry in _sanitize_linker_var(env, name, object_list=False):
            removed.append(f"{name} 的 {entry!r}")
    for name in _LINKER_OBJECT_VARS:
        for entry in _sanitize_linker_var(env, name, object_list=True):
            removed.append(f"{name} 的 {entry!r}")
    if not removed:
        return ()
    detail = "、".join(removed)
    if env.get(_LINKER_REEXEC_MARKER) == "1":
        return (
            f"警告: 检测到动态链接器搜索路径含当前目录相对条目（{detail}），"
            "重启过仍在，本次按现状继续，当前目录里的同名库仍可能被"
            "加载；请从环境中移除这些条目后重新启动。\n",
        )
    args = list(sys.argv if argv is None else argv)
    exe = sys.executable if executable is None else executable
    if not exe or not args or args[0] in ("-c", "-m", "-"):
        return (
            f"警告: 检测到动态链接器搜索路径含当前目录相对条目（{detail}），"
            "已剔除护住子进程，但当前启动形态无法自动重启，本进程仍可能"
            "加载当前目录里的同名库；请移除这些条目后重新启动。\n",
        )
    if os.path.abspath(args[0]) == os.path.abspath(exe):
        command = args  # 打包形态：argv[0] 即二进制本身
    else:
        command = [exe, *args]
    exec_env = dict(env)
    exec_env[_LINKER_REEXEC_MARKER] = "1"
    warnings = (
        f"警告: 检测到动态链接器搜索路径含当前目录相对条目（{detail}），"
        "已剔除并自动重启一次：当前目录里的同名库不再被当作系统库"
        "加载。如确需保留，设置 TYPETYPE_KEEP_DYNAMIC_LINKER_PATH=1。\n",
    )
    # 真 exec 成功即替换进程镜像，警告必须先落盘；
    # 注入 exec_fn（门禁）时不写 stderr，只返回清单。
    if exec_fn is None:
        safe_write(sys.stderr, warnings[0])
    run = exec_fn if exec_fn is not None else os.execvpe
    try:
        run(command[0], command, exec_env)
    except OSError:
        failure = (
            "警告: 自动重启失败，本次按现状继续，当前目录里的同名库"
            "仍可能被加载；请移除上述条目后重新启动。\n"
        )
        if exec_fn is None:
            return (failure,)  # 前面的警告已写过，不重复
        return (*warnings, failure)
    return warnings


_PYTHON_EXECUTABLE_ESCAPE_HATCH = "TYPETYPE_KEEP_PYTHONEXECUTABLE"
_PYTHON_EXECUTABLE_REEXEC_MARKER = "TYPETYPE_PYTHONEXECUTABLE_REEXEC"


def sanitize_python_executable_env(
    environ: MutableMapping[str, str] | None = None,
    *,
    argv: Sequence[str] | None = None,
    base_executable: str | None = None,
    exec_fn: Callable[[str, list[str], dict[str, str]], None] | None = None,
) -> tuple[str, ...]:
    """剔除与真实解释器不一致的 PYTHONEXECUTABLE 并自重启一次（ADR-784）。

    ``PYTHONEXECUTABLE`` 非空时 CPython 原样把它当
    ``sys.executable``、安装前缀按它的路径推导：
    指向宿主/系统解释器时 venv 的 site-packages
    整段丢失（实测播种 1/114 后 PySide6 导入裸
    traceback），worker 与更新重启也会拉起错的
    二进制。真实被拉起的解释器在
    ``sys._base_executable``；变量非空且与它不
    一致时删变量、带防环标记以真实解释器自重启
    一次并明说。未设、空串与恰等于真实解释器
    的值逐字不动。已重启过仍不一致、启动形态
    无法重构、真实解释器取不到或 exec 失败时
    明说降级：删变量护住子进程，并把本进程
    ``sys.executable`` 修回真实值（仅真实环境
    调用时）。逃生开关整段跳过；守卫不成为新
    启动失败源。返回警告清单（真 exec 成功时
    不返回，警告已先写 stderr；注入 ``exec_fn``
    时只返回清单）。
    """
    env = os.environ if environ is None else environ
    if env.get(_PYTHON_EXECUTABLE_ESCAPE_HATCH) == "1":
        return ()
    value = env.get("PYTHONEXECUTABLE")
    if not value:
        return ()
    base = (
        getattr(sys, "_base_executable", "") or ""
        if base_executable is None
        else base_executable
    )
    # venv 形态下真实拉起的是 $VIRTUAL_ENV/bin/python，
    # _base_executable 是 venv 外的宿主解释器：拿它
    # 自重启会丢掉 venv 的 site-packages，播种后
    # PySide6 导入即崩（ADR-788 macOS CI 实测播种
    # 1/33）。VIRTUAL_ENV 在时以 venv 解释器为准：
    # 值恰等于它视为正确不动，重启也走它。
    venv_python = ""
    virtual_env = env.get("VIRTUAL_ENV") or ""
    if virtual_env:
        for _rel in (
            ("bin", "python"),
            ("bin", "python3"),
            ("Scripts", "python.exe"),
        ):
            _candidate = os.path.join(virtual_env, *_rel)
            if os.path.isfile(_candidate):
                venv_python = _candidate
                break
    if value == base or (venv_python and value == venv_python):
        return ()
    target = venv_python or base
    try:
        del env["PYTHONEXECUTABLE"]
    except (KeyError, TypeError):
        return ()
    detail = f"PYTHONEXECUTABLE={value!r}"

    def _degrade(reason: str) -> tuple[str, ...]:
        if environ is None and target:
            sys.executable = target
        return (
            f"警告: 检测到继承的 {detail} 与真实解释器不一致，{reason}，"
            "本次按现状继续，依赖包可能找不到、worker 可能拉起错的"
            "二进制；请从环境中移除该变量后重新启动。\n",
        )

    if env.get(_PYTHON_EXECUTABLE_REEXEC_MARKER) == "1":
        return _degrade("自动重启过仍在")
    args = list(sys.argv if argv is None else argv)
    if not target or not args or args[0] in ("-c", "-m", "-"):
        return _degrade("已剔除该变量护住子进程，但当前启动形态无法自动重启")
    if os.path.abspath(args[0]) in (
        os.path.abspath(base) if base else "",
        os.path.abspath(target),
    ):
        command = args  # 打包形态：argv[0] 即二进制本身
    else:
        command = [target, *args]
    exec_env = dict(env)
    exec_env[_PYTHON_EXECUTABLE_REEXEC_MARKER] = "1"
    warnings = (
        f"警告: 检测到继承的 {detail} 与真实解释器不一致，已剔除并"
        "自动重启一次：安装前缀与 worker 拉起不再被它带偏。"
        "如确需保留，设置 TYPETYPE_KEEP_PYTHONEXECUTABLE=1。\n",
    )
    # 真 exec 成功即替换进程镜像，警告必须先落盘；
    # 注入 exec_fn（门禁）时不写 stderr，只返回清单。
    if exec_fn is None:
        safe_write(sys.stderr, warnings[0])
    run = exec_fn if exec_fn is not None else os.execvpe
    try:
        run(command[0], command, exec_env)
    except OSError:
        failure = (
            "警告: 自动重启失败，本次按现状继续，依赖包可能找不到、"
            "worker 可能拉起错的二进制；请移除上述变量后重新启动。\n"
        )
        if environ is None and target:
            sys.executable = target
        if exec_fn is None:
            return (failure,)  # 前面的警告已写过，不重复
        return (*warnings, failure)
    return warnings
