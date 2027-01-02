"""Config package.

ADR-653: exports are lazy (PEP 562). Eagerly importing
``runtime_config`` here made every ``config.<leaf>`` import drag in
``runtime_config`` -> ``utils.logger``, so ``logger`` could not use
the leaf ``config.app_paths`` for its log path without a circular
import when logger happened to be imported first. Leaf modules
(``app_paths`` / ``runtime_config`` / ``text_source_config``) must
stay importable without side effects from sibling modules.
"""

from typing import Any

__all__ = ["RuntimeConfig", "TextSourceConfig", "TextSourceEntry"]


def __getattr__(name: str) -> Any:
    # 字面量导入（非 import_module 变量名形态，分层门禁 ADR-494 口径）
    if name == "RuntimeConfig":
        from .runtime_config import RuntimeConfig as value
    elif name == "TextSourceConfig":
        from .text_source_config import TextSourceConfig as value
    elif name == "TextSourceEntry":
        from .text_source_config import TextSourceEntry as value
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted([*globals(), *__all__])
