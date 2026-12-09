"""打包形态判定单点（ADR-652 / ADR-654）。

Nuitka standalone 打包后 ``sys.executable`` 是应用二进制本身，
且 Nuitka 只向编译模块注入 ``__compiled__``、不设置 PyInstaller
式的 ``sys.frozen``。此前 worker 启动（ADR-652）与 OTA 更新
（ADR-654）各判一处、口径还不一致：更新侧只认 ``sys.frozen``，
在真实发布包里永远走开发形态分支（安装目录按 ``sys.argv[0]``
猜、macOS 不认 ``.app`` 包、updater 脚本按 ``__file__`` 上溯
仓库根）。判定收敛到本叶子模块，任何层可导入。

``ott_script_runner`` 作为独立脚本运行、不 import 包内模块，
其内自带一份同口径判定（改口径须同步）。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_compiled() -> bool:
    """是否运行在打包二进制中（Nuitka 注入 __compiled__，冻结类同理）。"""
    return "__compiled__" in globals() or bool(getattr(sys, "frozen", False))


def _dev_root() -> Path:
    """开发形态仓库根（src/backend/utils 上溯三层）。"""
    return Path(__file__).resolve().parents[3]


def _candidate_roots() -> list[Path]:
    """打包资源根候选，按优先级排序、去重。

    Nuitka standalone 把 ``--include-data-dir`` 的数据放在可执行文件
    旁（Linux/Windows dist 根）；macOS ``.app`` 包里数据可能落在
    ``Contents/Resources``（构建脚本对 updater 的三处探查已坐实
    落点不固定）。此前各调用方各自按 ``__file__`` 上溯或
    ``sys.argv[0]`` 猜：编译模块的 ``__file__`` 指向 dist 内并不
    存在的镜像路径（Linux/Windows 恰好上溯到 dist 根、macOS
    Resources 落点则恒错），``argv[0]`` 为裸命令名时 resolve
    还会按当前目录拼出假路径。候选统一在此枚举，调用方只问
    ``resource_path``。
    """
    roots: list[Path] = []
    if is_compiled():
        executable = Path(sys.executable).resolve()
        exe_dir = executable.parent
        roots += [exe_dir, exe_dir.parent / "Resources", exe_dir.parent]
        for parent in executable.parents:
            if parent.name.endswith(".app"):
                roots += [
                    parent / "Contents" / "Resources",
                    parent / "Contents" / "MacOS",
                    parent,
                ]
        # 不加开发仓根：真实 dist 里 __file__ 上溯与 exe 目录重合，
        # 模拟/测试时反而会漏进真仓资源、掩盖打包落点错误。
    else:
        roots.append(_dev_root())
    argv0 = sys.argv[0] if sys.argv else ""
    if argv0 and os.sep in argv0:
        roots.append(Path(argv0).resolve().parent)
    seen: set[Path] = set()
    unique: list[Path] = []
    for root in roots:
        root = root.resolve()
        if root not in seen:
            seen.add(root)
            unique.append(root)
    return unique


def bundled_root_for(*parts: str) -> Path:
    """含 ``parts`` 相对路径的资源根；都不存在时回退首选候选。"""
    candidates = _candidate_roots()
    for root in candidates:
        if root.joinpath(*parts).exists():
            return root
    return candidates[0]


def resource_path(*parts: str) -> Path:
    """打包资源路径单点解析（开发仓 / dist 根 / macOS Resources）。"""
    return bundled_root_for(*parts).joinpath(*parts)
