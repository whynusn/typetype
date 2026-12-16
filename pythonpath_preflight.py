"""PYTHONPATH 遮蔽预检单点（ADR-767）。

继承的 ``PYTHONPATH`` 排在标准库与 site-packages 之前：
里面只要有一个与标准库/依赖同名的模块，导入就先命中
它。实测（offscreen 隔离 HOME，ADR-767 探针）：

- ``dataclasses.py``/``typing.py``/``pathlib.py``/
  ``collections.py``/``re.py``/``enum.py``/
  ``functools.py``/``importlib.py``/``__future__.py``
  影子模块让 main 顶部导入即裸 traceback 退出 1、
  零播种；``json.py``（含包形 ``json/__init__.py``、
  zip 内 ``json.py``、空条目指向的 cwd 里 ``json.py``）
  播种 2 文件后 ``AttributeError`` 退出 1。
- ``src.py`` 或带 ``__init__.py`` 的 ``src/`` 包让
  ``src.backend`` 整体找不到（仓内 ``src`` 是命名空间
  包，普通模块/包在任何位置都胜过命名空间部分）；
  ``PySide6.py``/``PySide6/`` 包、``httpx.py``、
  ``keyring.py``、``cryptography.py``、
  ``charset_normalizer.py`` 同样裸崩（播种 1–31 文件）。
- 不咬的形态（不预检）：``os.py``（解释器启动期已从
  标准库预载，影子不生效）、命名空间目录（``json/``
  无 ``__init__.py`` 输给标准库普通包）、``RinUI.py``
  （脚本目录在 PYTHONPATH 之前，仓内普通包先胜）、
  Linux 上大小写不同的 ``JSON.py``（Windows/macOS
  文件系统不分大小写，会咬）、无同名模块的无关条目、
  ``sitecustomize.py`` 抛错（site 自己明说且不致命；
  但它若已把影子模块导入进程，见下重启口径）。
  ``encodings.py`` 影子让解释器启动期就 fatal、main
  根本跑不到，进程内无从预检，不在本单点口径。

本模块必须住在仓根、只依赖 ``sys`` 与启动期预载的
``os``/``zipimport``：判定对象恰恰包括 ``src`` 本身
被遮蔽的形态，放进 ``src/backend/utils/`` 会在判定
之前就导入失败；``typing``/``collections.abc`` 等
同样可被遮蔽，一律不导入。

口径（main 入口最前、一切判定与播种之前）：扫描
``PYTHONPATH`` 各条目（目录与 zip/egg/whl 文件），
条目内含标准库（``sys.stdlib_module_names``）、本仓
（``src``/``RinUI``）或依赖顶层名的普通模块/包
（``.py``/``.pyc``/扩展后缀/``__init__`` 包形；
Windows/macOS 按大小写不敏感比对）即整条从
``sys.path`` 与环境 ``PYTHONPATH`` 中剔除并明说
警告后继续启动（子进程/worker 继承清洗后的环境）。
仓根自身条目（``PYTHONPATH=.`` 常见形态，内含
``RinUI``/``src`` 是本仓本体）与名为
``site-packages``/``dist-packages`` 的条目（显式
注入依赖的合法形态）豁免。影子模块已被导入进程
（如 ``sitecustomize`` 先行导入）时剔除路径救不回，
带防环标记自动重启自身一次；重启失败/已重启过则
明说后降级继续。显式设置
``TYPETYPE_KEEP_PYTHONPATH=1`` 时整段跳过。
打包形态（Nuitka/冻结）不读 PYTHONPATH，恒为
no-op；``bootstrap()`` 程序化调用不改宿主路径，
同 ADR-756/757 口径。
"""

import sys

__all__ = ["sanitize_pythonpath", "write_warnings"]

_KEEP_ENV = "TYPETYPE_KEEP_PYTHONPATH"
_REEXEC_MARKER = "TYPETYPE_PYTHONPATH_REEXEC"

# 标准库之外的受保护顶层名：本仓本体 + pyproject 直接
# 依赖的导入名 + 关键传递依赖（httpx 栈/bs4 的
# soupsieve/PySide6 的 shiboken6）。bs4/darkdetect/
# Crypto/evdev/typing_extensions 影子启动期不咬
# （懒导入/有降级），但功能用到时同样裸崩，一并收。
_EXTRA_NAMES = frozenset(
    {
        "src",
        "RinUI",
        "PySide6",
        "shiboken6",
        "bs4",
        "soupsieve",
        "httpx",
        "httpcore",
        "h11",
        "anyio",
        "sniffio",
        "certifi",
        "idna",
        "keyring",
        "cryptography",
        "darkdetect",
        "evdev",
        "Crypto",
        "charset_normalizer",
        "typing_extensions",
        "yaml",
        "jsonschema",
        "win32api",
        "win32con",
        "win32gui",
        "win32timezone",
        "pywintypes",
        "objc",
        "Foundation",
        "AppKit",
        "Quartz",
        "Cocoa",
    }
)

_MODULE_SUFFIXES = frozenset({".py", ".pyc", ".so", ".pyd"})
_ZIP_SUFFIXES = (".zip", ".egg", ".whl")


def _clean(value: str) -> str:
    """回显清洗：剥控制字符、截断，防终端转义注入。"""
    cleaned = "".join(ch for ch in value if ch.isprintable())
    if len(cleaned) > 120:
        cleaned = cleaned[:120] + "…"
    return cleaned or "(空)"


def _os_module() -> object | None:
    """取启动期预载的真 os；不可用时返回 None 降级。

    正常启动（非 -S）os 已在 sys.modules 里且来自
    标准库，PYTHONPATH 的 os.py 影子不生效（探针
    实证）；-S 等形态下导入到的可能是影子，缺
    environ/listdir/pathsep 即判定不可用、整段跳过
    ——那种形态 site-packages 本就不在路径上，
    应用本来就起不来，不由本单点兜底。
    """
    module = sys.modules.get("os")
    if module is None:
        try:
            import os as module  # noqa: PLC0415 - 预载缺失时才导入
        except Exception:  # noqa: BLE001 - 预检绝不成为新失败源
            return None
    if not all(
        hasattr(module, attr) for attr in ("environ", "listdir", "pathsep", "path")
    ):
        return None
    return module


def _protected_names(case_insensitive: bool) -> dict:
    """受保护顶层名映射：比对键 -> 规范名。"""
    names = set(sys.stdlib_module_names) | _EXTRA_NAMES
    if case_insensitive:
        return {name.casefold(): name for name in names}
    return {name: name for name in names}


def _module_file_stem(filename: str) -> str | None:
    """文件名是普通模块文件时返回其顶层名，否则 None。

    认 ``name.py``/``name.pyc``/``name.so``/``name.pyd``
    与扩展形 ``name.cpython-312-*.so``/``name.abi3.so``。
    """
    stem, dot, rest = filename.partition(".")
    if not dot or not stem:
        return None
    suffix = "." + rest
    if suffix in _MODULE_SUFFIXES:
        return stem
    if (rest.startswith("cpython-") or rest.startswith("abi3.")) and (
        filename.endswith(".so") or filename.endswith(".pyd")
    ):
        return stem
    return None


def _dir_shadow_names(os_mod: object, entry: str, names: dict, fold: bool) -> list:
    """目录条目内的影子模块规范名清单（去重保序）。"""
    try:
        children = os_mod.listdir(entry)
    except OSError:
        return []
    found: list = []
    for child in children:
        key = child.casefold() if fold else child
        stem = _module_file_stem(child)
        if stem is not None:
            stem_key = stem.casefold() if fold else stem
            canonical = names.get(stem_key)
            if canonical is not None and os_mod.path.isfile(
                os_mod.path.join(entry, child)
            ):
                if canonical not in found:
                    found.append(canonical)
            continue
        canonical = names.get(key)
        if canonical is None:
            continue
        package_dir = os_mod.path.join(entry, child)
        if not os_mod.path.isdir(package_dir):
            continue
        try:
            inner = os_mod.listdir(package_dir)
        except OSError:
            continue
        for inner_name in inner:
            if _module_file_stem(inner_name) == "__init__":
                if canonical not in found:
                    found.append(canonical)
                break
    return found


def _zip_shadow_names(entry: str, names: dict, fold: bool) -> list:
    """zip/egg/whl 条目内的影子模块规范名清单。

    用启动期预载的 zipimport 读中央目录，不导入
    zipfile（它自己也可能被同条目遮蔽）。条目可带
    zip 内子目录前缀（``x.zip/sub``），按前缀过滤。
    """
    zipimport = sys.modules.get("zipimport")
    if zipimport is None:
        return []
    try:
        importer = zipimport.zipimporter(entry)
        files = importer._files  # noqa: SLF001 - 无公开枚举 API
        prefix = importer.prefix or ""
    except Exception:  # noqa: BLE001 - 坏 zip 条目 Python 自己忽略
        return []
    found: list = []
    for arcname in files:
        if prefix:
            if not arcname.startswith(prefix):
                continue
            arcname = arcname[len(prefix) :]
        parts = arcname.split("/")
        if len(parts) == 1:
            stem = _module_file_stem(parts[0])
            if stem is None:
                continue
            canonical = names.get(stem.casefold() if fold else stem)
        elif len(parts) == 2 and _module_file_stem(parts[1]) == "__init__":
            canonical = names.get(parts[0].casefold() if fold else parts[0])
        else:
            continue
        if canonical is not None and canonical not in found:
            found.append(canonical)
    return found


def _entry_shadow_names(os_mod: object, entry: str, names: dict, fold: bool) -> list:
    if os_mod.path.isdir(entry):
        return _dir_shadow_names(os_mod, entry, names, fold)
    if os_mod.path.isfile(entry) and entry.lower().endswith(_ZIP_SUFFIXES):
        return _zip_shadow_names(entry, names, fold)
    # zip 内子目录形（x.zip/sub）：路径本身不是文件，
    # 交给 zipimporter 判定，坏条目返回空。
    if any(
        suffix + "/" in entry.lower() or suffix + "\\" in entry.lower()
        for suffix in _ZIP_SUFFIXES
    ):
        return _zip_shadow_names(entry, names, fold)
    return []


def sanitize_pythonpath(
    environ: dict | None = None,
    path: list | None = None,
    *,
    argv: list | None = None,
    exec_fn: object = None,
    modules: dict | None = None,
    platform_name: str | None = None,
    repo_root: str | None = None,
) -> tuple:
    """剔除含影子模块的 PYTHONPATH 条目，返回警告清单。

    同时清洗 ``sys.path``（或注入的 ``path``）与环境
    ``PYTHONPATH``；无影子/逃生开关/打包形态时逐字
    不动。影子已被导入时自动重启一次（注入
    ``exec_fn`` 时以其代替 exec，供门禁断言）。
    """
    if environ is None and (
        "__compiled__" in globals() or getattr(sys, "frozen", False)
    ):
        return ()
    os_mod = _os_module()
    if os_mod is None:
        return ()
    env = os_mod.environ if environ is None else environ
    if env.get(_KEEP_ENV) == "1":
        return ()
    raw = env.get("PYTHONPATH")
    if not raw:
        return ()
    platform = sys.platform if platform_name is None else platform_name
    fold = platform == "win32" or platform == "darwin"
    names = _protected_names(fold)
    if repo_root is None:
        repo_root = os_mod.path.dirname(os_mod.path.abspath(__file__))
    repo_real = os_mod.path.realpath(repo_root)
    try:
        cwd = os_mod.getcwd()
    except OSError:
        cwd = repo_root

    poisoned: list = []  # (原始条目, 解析后绝对路径, 影子名清单)
    seen_raw: set = set()
    for entry in raw.split(os_mod.pathsep):
        if entry in seen_raw:
            continue
        seen_raw.add(entry)
        resolved = os_mod.path.abspath(entry) if entry else cwd
        if os_mod.path.realpath(resolved) == repo_real:
            continue
        if os_mod.path.basename(resolved) in ("site-packages", "dist-packages"):
            continue
        shadow = _entry_shadow_names(os_mod, resolved, names, fold)
        if shadow:
            poisoned.append((entry, resolved, shadow))
    if not poisoned:
        return ()

    warnings: list = []
    for entry, resolved, shadow in poisoned:
        shown = "、".join(shadow[:8])
        if len(shadow) > 8:
            shown += f" 等 {len(shadow)} 个"
        label = entry if entry else f"(空条目，即当前目录 {resolved})"
        warnings.append(
            f"警告: PYTHONPATH 条目 {_clean(label)} 含有遮蔽标准库/"
            f"依赖的同名模块（{_clean(shown)}），继续用它启动会"
            "裸崩或功能莫名失效，已从本次启动的搜索路径中移除"
            "该条目；确需原样保留可设置 "
            f"{_KEEP_ENV}=1。\n"
        )

    poisoned_raw = {entry for entry, _resolved, _shadow in poisoned}
    kept = [e for e in raw.split(os_mod.pathsep) if e not in poisoned_raw]
    if kept:
        env["PYTHONPATH"] = os_mod.pathsep.join(kept)
    else:
        env.pop("PYTHONPATH", None)

    search_path = sys.path if path is None else path
    poisoned_real = {os_mod.path.realpath(resolved) for _e, resolved, _s in poisoned}
    kept_path = []
    for index, item in enumerate(search_path):
        if index == 0:
            kept_path.append(item)  # 脚本目录不动
            continue
        item_resolved = os_mod.path.abspath(item) if item else cwd
        if item in poisoned_raw or os_mod.path.realpath(item_resolved) in poisoned_real:
            continue
        kept_path.append(item)
    search_path[:] = kept_path
    try:
        import importlib  # noqa: PLC0415 - 影子剔除后导入的才是真身

        importlib.invalidate_caches()
    except Exception:  # noqa: BLE001 - 缓存失效失败不拦启动
        pass

    loaded: list = []
    module_map = sys.modules if modules is None else modules
    for _entry, resolved, shadow in poisoned:
        prefix = resolved + os_mod.sep
        for name in shadow:
            module = module_map.get(name)
            module_file = getattr(module, "__file__", None)
            if isinstance(module_file, str) and (
                module_file == resolved or module_file.startswith(prefix)
            ):
                if name not in loaded:
                    loaded.append(name)
    if not loaded:
        return tuple(warnings)

    shown_loaded = "、".join(loaded[:8])
    if env.get(_REEXEC_MARKER) == "1":
        warnings.append(
            f"警告: 影子模块（{_clean(shown_loaded)}）已被导入进程"
            "且重启过仍在，本次按现状继续，部分功能可能失效；"
            "请从 PYTHONPATH 中移除上述条目后重新启动。\n"
        )
        return tuple(warnings)
    args = list(sys.argv if argv is None else argv)
    exe = sys.executable
    if not exe or not args or args[0] in ("-c", "-m", "-"):
        warnings.append(
            f"警告: 影子模块（{_clean(shown_loaded)}）已被导入进程，"
            "且当前启动形态无法自动重启，本次按现状继续；"
            "请从 PYTHONPATH 中移除上述条目后重新启动。\n"
        )
        return tuple(warnings)
    if os_mod.path.abspath(args[0]) == os_mod.path.abspath(exe):
        command = args
    else:
        command = [exe, *args]
    env[_REEXEC_MARKER] = "1"
    warnings.append(
        f"警告: 影子模块（{_clean(shown_loaded)}）已被导入进程，"
        "剔除路径救不回，正在以清洗后的 PYTHONPATH 自动"
        "重启一次。\n"
    )
    # 真 exec 成功即替换进程镜像，警告必须先落盘；
    # 注入 exec_fn（门禁）时不写 stderr，只返回清单。
    if exec_fn is None:
        write_warnings(tuple(warnings))
    run = exec_fn if exec_fn is not None else os_mod.execvpe
    try:
        run(command[0], command, dict(env))
    except OSError:
        failure = (
            "警告: 自动重启失败，本次按现状继续；请从 "
            "PYTHONPATH 中移除上述条目后重新启动。\n"
        )
        if exec_fn is None:
            return (failure,)  # 前面的警告已写过，不重复
        warnings.append(failure)
    return tuple(warnings)


def write_warnings(warnings: tuple) -> None:
    """把警告写到 stderr；流缺失/破裂时静默（退出码不由读者决定）。"""
    stream = sys.stderr
    if stream is None:
        return
    for warning in warnings:
        try:
            stream.write(warning)
        except Exception:  # noqa: BLE001 - 同 safe_write 口径
            return
    try:
        stream.flush()
    except Exception:  # noqa: BLE001
        pass
