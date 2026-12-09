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

import sys


def is_compiled() -> bool:
    """是否运行在打包二进制中（Nuitka 注入 __compiled__，冻结类同理）。"""
    return "__compiled__" in globals() or bool(getattr(sys, "frozen", False))
