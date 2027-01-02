import os
import sys

if __name__ == "__main__":
    # ADR-771：安全路径预检——继承的 PYTHONSAFEPATH=1
    # 或 -P/-I 开关让解释器不把脚本目录放进 sys.path，
    # 本文件同目录的 pythonpath_preflight/src/RinUI
    # 全部找不到，--help 也零播种裸 traceback。用户
    # 明确运行本入口时同目录模块即应用本体（与普通
    # 形态解释器自动放脚本目录同口径），在一切自有
    # 导入之前把脚本真实目录补到 sys.path 首位；已在
    # 首位逐字不动，取不到 __file__ 时降级放行。只在
    # __main__ 做，bootstrap 程序化调用不改宿主路径。
    try:
        _script_dir = os.path.dirname(os.path.realpath(__file__))
    except Exception:  # noqa: BLE001 - 预检绝不成为新启动失败源
        _script_dir = ""
    if _script_dir and sys.path[:1] != [_script_dir]:
        while _script_dir in sys.path:
            sys.path.remove(_script_dir)
        sys.path.insert(0, _script_dir)
    del _script_dir
    # ADR-767：PYTHONPATH 遮蔽预检——继承的 PYTHONPATH
    # 含与标准库/依赖同名的模块（json.py/PySide6.py/
    # src 包等）时一切判定之前就裸 traceback；含影子
    # 的条目整条剔除明说后继续，影子已被导入则自动
    # 重启一次。预检模块住仓根且只依赖 sys 与预载
    # os：src 本身可被遮蔽，放进 src/ 会先导入失败。
    # os/sys 是解释器预载真身，不受影子影响；其余
    # 导入一律排在本预检之后。
    from pythonpath_preflight import sanitize_pythonpath, write_warnings

    write_warnings(sanitize_pythonpath())

from dataclasses import dataclass  # noqa: E402
from pathlib import Path  # noqa: E402


def _dispatch_worker(argv: list[str]) -> int | None:
    """打包形态的 worker 子进程分发（ADR-652）。

    Nuitka standalone 下 sys.executable 是应用二进制本身，worker 以
    ``--typetype-worker=<kind>`` 标志自调用；必须在导入 Qt 之前完成
    分发，worker 只依赖 stdlib、不拉起 GUI。非 worker 调用返回 None
    走正常启动。标志名与 integration.worker_command 同步。
    """
    if len(argv) < 2 or not argv[1].startswith("--typetype-worker="):
        return None
    kind = argv[1].split("=", 1)[1]
    if kind == "regex":
        from src.backend.integration.regex_worker import main as regex_main

        return regex_main()
    if kind == "script-runner":
        from src.backend.integration.ott_script_runner import main as runner_main

        return runner_main([argv[0], *argv[2:]])
    if kind == "seccomp-probe":
        from src.backend.integration.ott_script_runner import run_seccomp_probe

        return run_seccomp_probe()
    return 2


if __name__ == "__main__":
    # ADR-756：继承进程状态预检——标准流缺失（fd 关闭/
    # 无控制台）先以 devnull 占位修复，umask 属主掩码位
    # 清除防自有目录/文件建出 mode 000；一切判定之前。
    from src.backend.utils.inherited_state import (
        clear_nonblocking_standard_fds,
        disarm_inherited_interval_timers,
        ensure_inherited_process_state,
        repair_wrong_mode_standard_fds,
        restore_ignored_signal_dispositions,
        safe_write,
        sanitize_dynamic_linker_env,
        sanitize_inherited_path,
        sanitize_python_executable_env,
        sanitize_relative_temp_env,
        sanitize_special_env_files,
    )

    ensure_inherited_process_state()
    # ADR-784：继承的 PYTHONEXECUTABLE——非空
    # 时解释器原样把它当 sys.executable、安装
    # 前缀按它的路径推导，从带内嵌 Python 的
    # 宿主拉起时 venv site-packages 整段丢失
    # （实测播种 1/114 后 PySide6 导入裸
    # traceback），worker/更新重启也拉起错的
    # 二进制。必须排在一切自重启（链接器/
    # locale）与 worker 分发之前：那些重启
    # 命令都以 sys.executable 拼。与真实解释
    # 器不一致时剔除并自重启一次明说，未设/
    # 空串/恰等于真实值逐字不动。
    for _python_executable_warning in sanitize_python_executable_env():
        safe_write(sys.stderr, _python_executable_warning)
    # ADR-781：继承的动态链接器搜索路径空/相对
    # 条目——LD_LIBRARY_PATH 的空条目（首尾冒号）
    # 与相对条目指当前目录，Qt 导入加载的
    # libfontconfig 等系统库会先在 cwd 找（实测
    # 假库让播种 1/114 后 PySide6 导入裸
    # traceback），fc-list 子进程同面。加载器
    # 启动时已缓存搜索路径、删环境变量救不了
    # 本进程，故净化后自重启一次；必须排在
    # 一切库加载（ssl/Qt）与子进程之前，且排在
    # PATH 净化之前免重启后警告重复。
    for _linker_warning in sanitize_dynamic_linker_env():
        safe_write(sys.stderr, _linker_warning)
    # ADR-780：继承的 PATH 空/相对条目——空条目与
    # "." 都指当前目录，相对条目按执行时当前目录
    # 解析；从不可信目录启动时同名假 fc-list/
    # loginctl/wl-paste 会被当系统工具执行（实测
    # PATH=. 与 PATH=:/usr/bin 双双中招），PATH
    # 为空串时查找面只剩当前目录、真工具全找不到。
    # worker 分发与一切子进程之前剔除空/相对条目
    # 并明说，绝对条目逐字保留，剔完为空回落
    # defpath，子进程继承净化后环境。
    _removed_path_entries = sanitize_inherited_path()
    if _removed_path_entries:
        safe_write(
            sys.stderr,
            "警告: 检测到 PATH 含空/相对条目（"
            + "、".join(repr(entry) for entry in _removed_path_entries)
            + "），已剔除：当前目录里的同名程序不再被"
            "当作系统工具（fc-list/loginctl/wl-paste）"
            "执行。如确需保留，设置 "
            "TYPETYPE_KEEP_INHERITED_PATH=1。\n",
        )
    # ADR-783：继承的相对临时目录——TMPDIR/TMP/
    # TEMP 为相对值且目录在 cwd 下存在时，
    # tempfile 与 Qt tempPath 都按当前目录
    # 解析，更新暂存/updater 与沙箱脚本临时
    # 目录落进启动目录。worker 分发与一切
    # 临时目录使用之前剔除并明说，回落系统
    # 临时目录；绝对值/空串逐字保留。
    _relative_temp_vars = sanitize_relative_temp_env()
    if _relative_temp_vars:
        safe_write(
            sys.stderr,
            "警告: 检测到临时目录变量为当前目录相对值（"
            + "、".join(_relative_temp_vars)
            + "），已忽略这些变量改用系统临时目录："
            "更新暂存与脚本临时文件不再落进启动目录。"
            "如确需保留，设置 "
            "TYPETYPE_KEEP_RELATIVE_TEMP_DIR=1。\n",
        )
    # ADR-778：OPENSSL_CONF/FONTCONFIG_FILE/
    # QT_QUICK_CONTROLS_CONF 指向 FIFO
    # 或 /dev/zero 之类特殊文件时，读取方打开即阻塞
    # 或无尽读取，启动无限挂死且零输出。必须排在
    # 一切 ssl 导入之前（ADR-773/774 预检导入 ssl
    # 时 OpenSSL 已读 OPENSSL_CONF，排其后警告都
    # 出不来）；只 stat 不打开地剔除并明说，按各库
    # 默认继续启动，普通文件/目录/不存在逐字不动。
    _special_env_files = sanitize_special_env_files()
    if _special_env_files:
        safe_write(
            sys.stderr,
            "警告: 检测到环境配置文件变量指向管道/特殊设备（"
            + "、".join(_special_env_files)
            + "），已忽略这些变量继续启动：读取方不再"
            "因打开特殊文件无限挂死。如确需保留，设置 "
            "TYPETYPE_KEEP_SPECIAL_ENV_FILES=1。\n",
        )
    # ADR-777：错模式标准 fd——只读 stdout 让 --help
    # 静默零输出退出 0、只读 stderr 让错误说明整段
    # 丢失、只写 stdin 让 worker 读不到输入；以
    # devnull 占位修复并明说，警告路由到未被修复的
    # 输出流保可见（stderr 被修复时走 stdout）。
    _repaired_fds = repair_wrong_mode_standard_fds()
    if _repaired_fds:
        _warn_stream = (
            sys.stdout
            if "stderr" in _repaired_fds and "stdout" not in _repaired_fds
            else sys.stderr
        )
        safe_write(
            _warn_stream,
            "警告: 检测到访问模式不对的标准流（"
            + "、".join(_repaired_fds)
            + "），已以空设备占位：判定输出与 worker"
            "输入不再因模式不对静默丢失。如确需保留，"
            "设置 TYPETYPE_KEEP_WRONG_MODE_STDIO=1。\n",
        )
        del _warn_stream
    # ADR-776：继承的非阻塞标准 fd 与间隔定时器——
    # O_NONBLOCK 跨 exec 保留时满管道 --help 静默零
    # 输出、worker stdin 假成功；ITIMER_* 跨 exec
    # 保留时父进程 alarm 中途 SIGALRM 杀进程无
    # flush。一切判定与 worker 分发之前清掉/解除
    # 并明说，正常形态逐字不动。
    _cleared_fds = clear_nonblocking_standard_fds()
    if _cleared_fds:
        safe_write(
            sys.stderr,
            "警告: 检测到继承的非阻塞/异步信号标准流（"
            + "、".join(_cleared_fds)
            + "），已恢复阻塞模式：判定输出与 worker"
            "输入不再因 EAGAIN 静默丢失、数据到达不再"
            "以 SIGIO 杀进程。如确需保留，"
            "设置 TYPETYPE_KEEP_NONBLOCK_STDIO=1。\n",
        )
    _disarmed_timers = disarm_inherited_interval_timers()
    if _disarmed_timers:
        safe_write(
            sys.stderr,
            "警告: 检测到继承的间隔定时器（"
            + "、".join(_disarmed_timers)
            + "），已解除：父进程的 alarm 不再中途"
            "杀掉应用。如确需保留，设置 "
            "TYPETYPE_KEEP_INHERITED_TIMERS=1。\n",
        )
    # ADR-775：继承的信号忽略处置——SIGCHLD 被忽略时
    # 子进程退出码恒为 0（脚本/worker 失败假成功），
    # SIGTERM/SIGINT/SIGHUP 被忽略时启动窗口内信号
    # 被丢弃（systemd stop/Ctrl+C 无效只能强杀）；
    # 一切判定与 worker 分发之前恢复正常处置并明说。
    _restored_signals = restore_ignored_signal_dispositions()
    if _restored_signals:
        safe_write(
            sys.stderr,
            "警告: 检测到继承的信号忽略处置（"
            + "、".join(_restored_signals)
            + "），已恢复正常处置：子进程退出码与"
            "停止/中断信号不再被吞。如确需保留，设置 "
            "TYPETYPE_KEEP_IGNORED_SIGNALS=1。\n",
        )
    # ADR-768：继承的 PYTHONINSPECT/-i 让 sys.exit 抛
    # SystemExit traceback 后停在 REPL（--help 退出码
    # 0 变 1、终端下无限挂、worker 正常完成被判失败）；
    # worker 分发与 CLI 判定之前剔除该设置自动重启一次。
    from src.backend.utils.python_inspect_preflight import (
        sanitize_python_inspect,
    )

    for _inspect_warning in sanitize_python_inspect():
        safe_write(sys.stderr, _inspect_warning)
    # ADR-773：SSLKEYLOGFILE 指向不可写路径时 ssl 建
    # context 直接抛错，全仓 httpx 客户端（trust_env=
    # False 也管不到该变量）在 bootstrap 期裸 traceback
    # 退出；worker 分发之前探可写性，坏值剔除明说后
    # 照常启动，子进程继承净化后环境。
    from src.backend.utils.ssl_keylog_preflight import (
        sanitize_ssl_keylog_env,
    )

    for _keylog_warning in sanitize_ssl_keylog_env():
        safe_write(sys.stderr, _keylog_warning)
    # ADR-774：SSL_CERT_FILE/DIR 失效把默认信任库压到
    # 零张 CA 时 urllib 路径（OTT 注册表/hub）HTTPS
    # 验证全败、httpx 走 certifi 却正常；worker 分发
    # 之前判定，零信任才剔除恢复系统默认并明说。
    from src.backend.utils.ssl_keylog_preflight import (
        sanitize_ssl_cert_env,
    )

    for _cert_warning in sanitize_ssl_cert_env():
        safe_write(sys.stderr, _cert_warning)
    # ADR-757：打开文件数软上限过低（服务管理器/容器压到
    # 64 以下）时播种静默缺文件、GLib 建不出管道 abort；
    # 硬上限内抬到 4096，仍过低则记下待判定后警告。
    from src.backend.utils.startup_resources import (
        raise_cpu_soft_limit,
        raise_file_size_soft_limit,
        raise_memory_soft_limits,
        raise_open_file_soft_limit,
        raise_process_soft_limit,
        raise_stack_soft_limit,
    )

    _fd_limit = raise_open_file_soft_limit()
    # ADR-769：单文件大小软上限过低（ulimit -f /
    # LimitFSIZE=）时播种只落一小部分且近乎静默
    # （1 KiB 落 10/114、硬上限 0 落 6 且零输出）；
    # 硬上限内抬到 64 MiB，仍过低记下待判定后警告。
    _fsize_limit = raise_file_size_soft_limit()
    # ADR-770：栈软上限过低（ulimit -s / LimitSTACK=）
    # 时 QML 加载 RangeError 洪泛、界面不可用
    # （128 KiB 播种只落 71/114）；硬上限内抬到
    # 8 MiB，仍低于危险线记下待判定后明说退出。
    _stack_limit = raise_stack_soft_limit()
    # ADR-772：进程数软上限过低（ulimit -u /
    # LimitNPROC=，按真实 UID 全系统计数）时线程
    # 建不出来（基线 28 任务时软 32 裸 traceback、
    # 软 16 播种停滞 QThread 刷屏）；在硬上限内抬到
    # max(4096, 当前任务数+512)，硬封顶余量判定
    # 在 CLI 之后（--help 不受影响）。
    _process_limit = raise_process_soft_limit()
    # ADR-766：内存软上限（ulimit -v/-d、systemd
    # LimitAS=/LimitDATA=）低于功能下限时在硬上限内
    # 抬升；硬上限本身过低的判定在 CLI 之后（--help
    # 不因内存上限退出），播种与 Qt 导入之前。
    _memory_limits = raise_memory_soft_limits()
    # ADR-779：CPU 时间软上限有限（ulimit -t /
    # LimitCPU=）时累计 CPU 秒数到点 SIGXCPU/
    # SIGKILL 中途杀进程无 flush（硬 1 秒播种
    # 30/114 退出 -9、软/硬 2 秒播种 78/114
    # 退出 -9）；GUI 长驻无有限值够用，软上限
    # 抬满硬上限（硬无穷即无穷），硬上限封顶
    # 的判定/警告在 CLI 之后（--help 与 worker
    # 分发不受影响）。
    _cpu_limit = raise_cpu_soft_limit()
    # ADR-746：文件系统编码非 UTF-8（LC_ALL=C + PYTHONUTF8=0
    # 等）时中文文件名全线 UnicodeEncodeError、首启播种即崩；
    # 任何文件 IO 与 worker 分发之前带 PYTHONUTF8=1 重启自身。
    from src.backend.utils.utf8_runtime import ensure_utf8_filesystem

    ensure_utf8_filesystem(sys.argv)
    _worker_exit = _dispatch_worker(sys.argv)
    if _worker_exit is not None:
        sys.exit(_worker_exit)
    # ADR-753：--help/--version/未知开关/位置参数在导入
    # Qt 与任何播种之前判定并退出，不再拉起 GUI 吞掉。
    from src.backend.ott_sdk.normalize import classify_repo_subscription_url
    from src.backend.utils.cli_args import (
        evaluate_cli_args,
        sanitize_qt_args,
    )
    from src.backend.version import APP_VERSION

    # ADR-863：仓库订阅链接判定口径在 ott_sdk，utils 层
    # 的 cli_args 不得导入 ott_sdk（分层门禁），入口注入。
    _cli = evaluate_cli_args(sys.argv[1:], APP_VERSION, classify_repo_subscription_url)
    # ADR-854/856：文本文件参数从 argv 剥掉再交给 Qt
    # （位置参数不是 Qt 开关），原文留给 bootstrap 进
    # 导入队列逐个预览。逐个 remove 只剥一份（同名
    # 文件给两次是两个队列项，argv 里也有两份）。
    if _cli.open_files:
        _rest = sys.argv[1:]
        for _open_file in _cli.open_files:
            _rest.remove(_open_file)
        sys.argv[1:] = _rest
        del _rest, _open_file
    if _cli.exit_code is not None:
        # ADR-756：safe_write 吞破裂管道，退出码由判定
        # 决定（help 0/未知 2），不由读者是否提前关闭决定。
        safe_write(sys.stdout, _cli.stdout)
        safe_write(sys.stderr, _cli.stderr)
        sys.exit(_cli.exit_code)
    # ADR-764：-qwindowgeometry 巨值窗口（QPainter 失效
    # 洪泛/抗 SIGTERM）在 Qt 导入与播种前剔除并明说，
    # 按默认窗口尺寸继续启动；--help 已在前面退出。
    _clean_args, _qt_arg_warnings = sanitize_qt_args(sys.argv[1:])
    sys.argv[1:] = _clean_args
    for _qt_arg_warning in _qt_arg_warnings:
        safe_write(sys.stderr, _qt_arg_warning)
    # ADR-766：内存硬上限低于危险线时播种/QML 加载
    # 中途必 abort（512 MiB 实测播满后崩），在播种与
    # Qt 导入前明说退出 1；硬上限封顶但过危险线时
    # 警告后继续。--help 已在前面退出，不受影响。
    from src.backend.utils.startup_resources import memory_limit_problem

    _memory_problem = memory_limit_problem(_memory_limits)
    if _memory_problem is not None:
        safe_write(sys.stderr, _memory_problem)
        sys.exit(1)
    for _memory_status in _memory_limits:
        if _memory_status.effective < _memory_status.floor:
            safe_write(
                sys.stderr,
                f"警告: {_memory_status.name} 上限 "
                f"{_memory_status.effective // (1024 * 1024)} MiB "
                "低于建议值，部分功能可能因内存不足不可用；"
                "请提高进程的内存硬上限。\n",
            )
    # ADR-770：栈硬上限低于危险线时 QML 加载必
    # RangeError 洪泛、界面不可用，在播种与 Qt
    # 导入前明说退出 1；硬上限封顶但过危险线时
    # 随启动警告明说后继续。--help 已退出。
    from src.backend.utils.startup_resources import stack_limit_problem

    _stack_problem = stack_limit_problem(_stack_limit)
    if _stack_problem is not None:
        safe_write(sys.stderr, _stack_problem)
        sys.exit(1)
    # ADR-772：进程数硬上限封顶且 16 线程实探不过
    # 时界面线程必建不出来，在播种与 Qt 导入前明说
    # 退出 1；探得过但余量薄时警告后继续。--help
    # 已退出，不受影响。
    from src.backend.utils.startup_resources import (
        process_limit_problem,
        process_limit_warning,
    )

    _process_problem = process_limit_problem(_process_limit)
    if _process_problem is not None:
        safe_write(sys.stderr, _process_problem)
        sys.exit(1)
    _process_warning = process_limit_warning(_process_limit)
    if _process_warning is not None:
        safe_write(sys.stderr, _process_warning)
    # ADR-779：CPU 时间硬上限低于危险线 3 秒时
    # 启动中途必被 SIGKILL，在播种与 Qt 导入前
    # 明说退出 1；硬上限有限过危险线/软上限已
    # 抬满时警告明说后继续。--help 已退出。
    from src.backend.utils.startup_resources import (
        cpu_limit_problem,
        cpu_limit_warning,
    )

    _cpu_problem = cpu_limit_problem(_cpu_limit)
    if _cpu_problem is not None:
        safe_write(sys.stderr, _cpu_problem)
        sys.exit(1)
    _cpu_warning = cpu_limit_warning(_cpu_limit)
    if _cpu_warning is not None:
        safe_write(sys.stderr, _cpu_warning)
    # ADR-754：无显示环境在导入 Qt 与播种之前判定，
    # 不再先播种再由 QApplication abort（退出码 134）。
    from src.backend.utils.display_preflight import evaluate_display

    _display_problem = evaluate_display(sys.argv[1:])
    if _display_problem is not None:
        safe_write(sys.stderr, f"错误: {_display_problem}\n")
        sys.exit(1)
    # ADR-755：单实例守卫——同一配置目录已有实例运行时
    # 说明后退出 1，不再双开同库并发（多进程同库不在
    # 支持范围）；锁不可用降级放行，不成新启动失败源。
    # 句柄持有到进程退出（os._exit 时 OS 释放）。
    from src.backend.config.app_paths import user_config_dir
    from src.backend.utils.single_instance import acquire_instance_lock

    try:
        _instance_lock_path = user_config_dir() / "instance.lock"
    except Exception:  # noqa: BLE001 - 配置目录不可解析时降级，后续播种按既有口径报错
        _instance_lock_path = None
    _instance_lock = acquire_instance_lock(_instance_lock_path)
    if _instance_lock is None:
        # ADR-855：已有实例运行时不再只明说退出——把
        # 文本文件（或无文件 = 请窗口来到前台）投进
        # 配置目录信箱，运行中实例轮询消费、按拖放
        # 同路进导入预览；投递成功退出 0，投不进去
        # 才回落旧口径明说退出 1。
        from src.backend.utils.instance_inbox import post_instance_request

        _config_dir = (
            _instance_lock_path.parent if _instance_lock_path is not None else None
        )
        if post_instance_request(_config_dir, _cli.open_files):
            if _cli.open_file is not None:
                safe_write(
                    sys.stdout,
                    "TypeType 已在运行，已把文件交给"
                    "运行中的窗口打开（按拖放同路导入）。\n",
                )
            else:
                safe_write(
                    sys.stdout,
                    "TypeType 已在运行，已请运行中的窗口来到前台。\n",
                )
            sys.exit(0)
        safe_write(
            sys.stderr,
            "错误: TypeType 已在运行（同一配置目录），"
            "本次启动已取消。\n"
            "如需多开，请换配置目录，或设置 "
            "TYPETYPE_ALLOW_MULTIPLE_INSTANCES=1。\n",
        )
        sys.exit(1)
    # ADR-757：配置/数据目录不可写（只读文件系统/磁盘满）
    # 时既有全线降级继续运行，但此前无人告知，用户只见
    # 配置/文本/记录莫名消失。启动写探针明说目录、原因
    # 与后果后继续降级（不退出，同 ADR-749 政策）。
    from src.backend.config.app_paths import user_data_dir
    from src.backend.utils.startup_resources import probe_writable_dirs

    _startup_warnings: list[str] = []
    if _fd_limit is not None and _fd_limit[1] < 64:
        _startup_warnings.append(
            f"警告: 打开文件数上限过低（{_fd_limit[1]}），"
            "部分功能可能不可用；请提高进程的 "
            "RLIMIT_NOFILE 硬上限。\n"
        )
    from src.backend.utils.startup_resources import (
        TARGET_FILE_SIZE_LIMIT,
        stack_limit_warning,
    )

    _stack_warning = stack_limit_warning(_stack_limit)
    if _stack_warning is not None:
        _startup_warnings.append(_stack_warning)

    if _fsize_limit is not None and _fsize_limit[1] < TARGET_FILE_SIZE_LIMIT:
        _startup_warnings.append(
            "警告: 单文件大小上限过低"
            f"（{_fsize_limit[1] // 1024} KiB），字体、文本、"
            "配置与记录等大文件可能写不进磁盘；请提高进程的 "
            "RLIMIT_FSIZE 硬上限（shell 里 ulimit -f，"
            "systemd 单元里 LimitFSIZE=），或设置 "
            "TYPETYPE_KEEP_FILE_SIZE_LIMIT=1 跳过此检查。\n"
        )
    _probe_dirs = []
    for _label, _resolve in (
        ("配置目录", user_config_dir),
        ("数据目录", user_data_dir),
    ):
        try:
            _probe_dirs.append((_label, _resolve()))
        except Exception as exc:  # noqa: BLE001 - 不可解析时明说后降级
            _startup_warnings.append(
                f"警告: {_label}不可解析（{exc}），本次改动与记录可能不落盘。\n"
            )
    for _failure in probe_writable_dirs(_probe_dirs):
        _startup_warnings.append(
            f"警告: {_failure.label}不可写：{_failure.path}"
            f"（{_failure.reason}）。本次启动的改动、文本与"
            "记录可能不落盘；请检查目录权限与磁盘空间。\n"
        )
    if _startup_warnings:
        safe_write(sys.stderr, "".join(_startup_warnings))
    # ADR-758/765/782：Qt 环境变量预检——QT_SCALE_FACTOR
    # 越界（0/nan/0.01 空转抗 SIGTERM、150 百分比手误
    # 画不出界面）、QT_QUICK_BACKEND 未知值（Qt5 的
    # opengl 播种后 abort）与 Qt 代码加载路径相对条目
    # （QT_PLUGIN_PATH/QML2_IMPORT_PATH 等按当前目录
    # 解析且排在内置路径之前，cwd 假 QtQuick/Controls
    # 顶替内置模块 QML 加载崩）在 Qt 导入前剔除并
    # 明说，按默认值继续启动；--help 已在前面判定
    # 退出，不受影响。
    from src.backend.utils.qt_env_preflight import sanitize_qt_env

    for _qt_env_warning in sanitize_qt_env():
        safe_write(sys.stderr, _qt_env_warning)

from PySide6.QtCore import QUrl  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
from PySide6.QtQml import QQmlEngine  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
from PySide6.QtWidgets import QApplication  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）

from RinUI import RinUIWindow  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
from src.backend.config.container import (  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
    create_adapters,
    create_gateways,
    create_infra,
    create_providers,
    create_repos,
    create_services,
    create_use_cases,
    ensure_app_initialized,
)
from src.backend.config.font_setup import (  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
    ensure_utf8_stdio,
    install_rinui_darkdetect_patch,
    setup_app_font,
    setup_quick_controls_style,
)
from src.backend.config.runtime_config import RuntimeConfig  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
from src.backend.integration.wayland_clipboard_reader import WaylandClipboardReader  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
from src.backend.presentation.bridge import Bridge  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
from src.backend.utils.logger import (  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
    install_qt_message_handler,
    is_debug_enabled,
    log_debug,
)
from src.backend.utils.signal_shutdown import (  # noqa: E402  # worker 分发须在导入 Qt 前完成（ADR-652）
    install_graceful_signal_shutdown,
)

ensure_utf8_stdio()

# 在 ThemeManager 实例化之前修补 RinUI darkdetect 检测
install_rinui_darkdetect_patch()


@dataclass
class AppRuntime:
    """启动后的运行时句柄。

    供自动化验收（tools/ui_probe）使用：拿到 engine/window/bridge 后做
    真实运行时的快照与交互，而不被事件循环阻塞。
    """

    app: QApplication
    window: RinUIWindow
    engine: QQmlEngine
    bridge: "Bridge"
    services: object
    providers: object
    adapters: object


def bootstrap(
    argv: list[str] | None = None,
    open_file: str | None = None,
    instance_config_dir: Path | None = None,
    open_files: tuple[str, ...] | list[str] | None = None,
) -> AppRuntime:
    """构建对象图并加载主窗口（不进入事件循环）。

    argv 可传 ``["-platform", "offscreen"]`` 之类参数供离屏自动化使用。
    open_files 是命令行文本文件参数原文列表（ADR-856，
    cli_args 已校验；open_file 单文件旧调用同路合并）；
    主窗口加载后经桥接进导入队列逐个预览，与拖放同路。
    instance_config_dir 非 None 时轮询单实例信箱
    （ADR-855）：只有真持锁的主实例传（main 入口判定），
    程序化调用默认不轮询、不碰真实配置目录。
    """
    # ADR-754：程序化调用同口径——无显示环境在播种与
    # QApplication 构造（abort）之前抛错；已有实例不拦。
    if QApplication.instance() is None:
        from src.backend.utils.display_preflight import evaluate_display

        _args = list(argv) if argv is not None else list(sys.argv)
        if _args and not _args[0].startswith("-"):
            _args = _args[1:]
        _display_problem = evaluate_display(_args)
        if _display_problem is not None:
            raise RuntimeError(_display_problem)
    install_qt_message_handler()
    ensure_app_initialized()

    app = QApplication.instance() or QApplication(
        argv if argv is not None else sys.argv
    )
    setup_app_font(app)
    setup_quick_controls_style()

    runtime_config = RuntimeConfig.load_from_file()

    # 构建对象图
    infra = create_infra(runtime_config)
    repos = create_repos()
    providers = create_providers(runtime_config, infra)
    clipboard = QApplication.clipboard()
    gateways = create_gateways(runtime_config, providers, infra, repos, clipboard)
    clipboard_reader = WaylandClipboardReader(clipboard)
    use_cases = create_use_cases(gateways, repos, providers, clipboard_reader)
    services = create_services(infra, runtime_config)
    adapters = create_adapters(
        services, gateways, use_cases, providers, infra, runtime_config
    )

    from src.backend.application.usecases.slice_metrics_prefs_usecase import (
        SliceMetricsPrefsUseCase,
    )
    from src.backend.application.usecases.slice_progress_usecase import (
        SliceProgressUseCase,
    )
    from src.backend.config.app_paths import (
        open_library_view_state_path,
        slice_metrics_prefs_path,
        text_slice_progress_path,
    )
    from src.backend.integration.open_library_view_state_store import (
        OpenLibraryViewStateStore,
    )
    from src.backend.integration.slice_metrics_prefs_store import SliceMetricsPrefsStore
    from src.backend.integration.text_slice_progress_store import TextSliceProgressStore

    slice_metrics_store = SliceMetricsPrefsStore(slice_metrics_prefs_path())
    open_library_view_state_store = OpenLibraryViewStateStore(
        open_library_view_state_path()
    )
    text_slice_progress_store = TextSliceProgressStore(text_slice_progress_path())

    bridge = Bridge(
        typing_adapter=adapters.typing,
        text_adapter=adapters.text,
        char_stats_adapter=adapters.char_stats,
        upload_text_adapter=adapters.upload_text,
        registry_adapter=adapters.registry,
        wenlai_adapter=adapters.wenlai,
        ai_text_adapter=adapters.ai_text,
        local_article_adapter=adapters.local_article,
        ziti_adapter=adapters.ziti,
        trainer_adapter=adapters.trainer,
        font_adapter=adapters.font,
        typing_totals_gateway=gateways.typing_totals,
        typing_history_gateway=gateways.typing_history,
        key_listener=adapters.key_listener,
        slice_metrics_prefs_usecase=SliceMetricsPrefsUseCase(slice_metrics_store),
        slice_progress_usecase=SliceProgressUseCase(text_slice_progress_store),
        ott_segment_provider_factory=adapters.ott_segment_provider_factory,
        update_adapter=adapters.update,
        open_library_view_state_store=open_library_view_state_store,
    )

    # ADR-014：QApplication 就绪后按配置触发一次后台自动更新检查（失败静默）。
    # update_adapter 未装配（并行 lane 未完成）时无操作。
    if runtime_config.update.enabled and runtime_config.update.auto_check:
        bridge.trigger_auto_update_check()

    # QML 引擎
    rin_window = RinUIWindow()
    engine = rin_window.engine
    # 打包资源根单点解析（ADR-655）：__file__ 上溯在 macOS .app
    # Resources 落点恒错，QML/RinUI/resources 按存在性选根。
    from src.backend.utils.packaging import bundled_root_for, resource_path

    qml_root = bundled_root_for("src", "qml", "Main.qml")
    engine.rootContext().setContextProperty("appBridge", bridge)
    engine.addImportPath(str(qml_root))
    rinui_root = bundled_root_for("RinUI")
    if rinui_root != qml_root:
        engine.addImportPath(str(rinui_root))
    resource_base_url = QUrl.fromLocalFile(str(resource_path("resources")) + "/")
    engine.rootContext().setContextProperty(
        "resourceBaseUrl", resource_base_url.toString()
    )
    engine.rootContext().setContextProperty("qmlDebug", is_debug_enabled())
    # ADR-786：打字区回退字体族用真实系统等宽族名，
    # 通用名 monospace 在 macOS/Windows 刷字体别名警告
    from src.backend.config.font_setup import system_fixed_font_family

    engine.rootContext().setContextProperty(
        "systemFixedFontFamily", system_fixed_font_family()
    )

    main_qml_path = str(qml_root / "src" / "qml" / "Main.qml")
    log_debug(f"Loading QML from: {main_qml_path}")
    rin_window.load(main_qml_path)

    # ADR-854/856：命令行文本文件在主窗口（含
    # MainDropImport 的 Connections）加载后才发信号，
    # 启动信号不丢；多个进导入队列逐个预览。
    _open_files = list(open_files) if open_files else []
    if open_file:
        _open_files.insert(0, open_file)
    if _open_files:
        bridge.request_open_import_files(_open_files)

    # ADR-855：真持锁的主实例轮询单实例信箱——第二次
    # 启动（文件管理器双击/终端带文件）投递的请求在
    # 这里消费：窗口来到前台，文件按拖放同路进导入
    # 预览。启动期间投递的先立即 drain 一次，之后
    # 500ms 轮询（信箱空时只是一次 listdir）。
    if instance_config_dir is not None:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QWindow

        from src.backend.utils.instance_inbox import drain_instance_requests

        def _drain_instance_inbox() -> None:
            for _request in drain_instance_requests(instance_config_dir):
                _root = getattr(rin_window, "root_window", None)
                if _root is not None:
                    try:
                        if _root.visibility() == QWindow.Visibility.Minimized:
                            _root.showNormal()
                        _root.raise_()
                        _root.requestActivate()
                    except Exception:  # noqa: BLE001 - 带前台失败不挡打开文件
                        pass
                if _request:
                    bridge.request_open_import_files(list(_request))

        _inbox_timer = QTimer(app)
        _inbox_timer.setInterval(500)
        _inbox_timer.timeout.connect(_drain_instance_inbox)
        _inbox_timer.start()
        _drain_instance_inbox()

    return AppRuntime(
        app=app,
        window=rin_window,
        engine=engine,
        bridge=bridge,
        services=services,
        providers=providers,
        adapters=adapters,
    )


def shutdown(runtime: AppRuntime) -> None:
    """事件循环结束后的清理（worker flush / 连接池关闭 / 键盘监听停止 / 主题线程停止）。

    主题监听线程必须在**这里**显式停：它跑的是轮询循环，若在退出期仍活着，
    Qt 销毁 QThread 时会直接 qFatal 导致进程 SIGABRT（实测每次必现）。
    """
    runtime.bridge.flush_pending_session_data()  # ADR-682 退出前重试暂存落盘
    runtime.services.char_stats.flush()
    runtime.providers.federation.close()
    if runtime.adapters.key_listener:
        runtime.adapters.key_listener.stop()
    theme_manager = getattr(runtime.window, "theme_manager", None)
    if theme_manager is not None:
        theme_manager.clean_up()


def main(
    open_file: str | None = None,
    instance_config_dir: Path | None = None,
    open_files: tuple[str, ...] | list[str] | None = None,
):
    runtime = bootstrap(
        open_file=open_file,
        instance_config_dir=instance_config_dir,
        open_files=open_files,
    )
    # ADR-752：SIGTERM/SIGINT/SIGHUP 先 quit 走 shutdown flush
    # 再以 128+信号号退出，不再被操作系统直接杀掉丢暂存数据。
    signals = install_graceful_signal_shutdown(runtime.app)
    exit_code = runtime.app.exec()
    shutdown(runtime)
    if signals is not None and signals.received_signal is not None:
        exit_code = 128 + signals.received_signal
    os._exit(exit_code)


if __name__ == "__main__":
    _cli_decision = globals().get("_cli")
    _lock = globals().get("_instance_lock")
    _lock_path = globals().get("_instance_lock_path")
    # ADR-855：只有真持锁才轮询信箱——降级放行（锁不可
    # 用/显式多开）时可能有多个实例，抢消费会把请求
    # 送进错的窗口，不如不转发。
    main(
        open_files=(_cli_decision.open_files if _cli_decision is not None else None),
        instance_config_dir=(
            _lock_path.parent
            if _lock is not None and _lock.held and _lock_path is not None
            else None
        ),
    )
