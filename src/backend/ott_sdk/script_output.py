"""ott-script 子进程输出整形纯核心（Phase 3b-part20）。

原属 ``integration/ott_script_client.py`` 的
``ScriptSandbox._execute_in_subprocess`` 输出处理段：子进程 stderr
摘要、stdout UTF-8 字节上限与 stdout JSON 解析。只做字符串/字节
运算，不碰子进程、文件与日志——日志口径仍由调用方保留。
"""

from __future__ import annotations

import json
import re

from .json_guard import bounded_json_loads

_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")

# 与原实现同值：stderr 摘要截断上限（字符数）。
STDERR_SUMMARY_MAX_CHARS = 400


def summarize_script_stderr(stderr: str | None) -> str:
    """取子进程 stderr 的最后一行非空行作异常摘要。

    空/全空白 stderr → ``stderr 空（N 字节）``（N 为原串字符数）；
    摘要超 400 字符 → 截断并补 ``…``。与原实现逐字一致。
    """
    # ADR-724：非 str 按空计；巨 stderr 只看尾部 1 MiB，
    # 不整份 splitlines 物化行列表。
    text = stderr if isinstance(stderr, str) else ""
    tail = text[-1024 * 1024 :]
    lines = [line.strip() for line in tail.splitlines() if line.strip()]
    summary = lines[-1] if lines else f"stderr 空（{len(text)} 字节）"
    if len(summary) > STDERR_SUMMARY_MAX_CHARS:
        summary = summary[:STDERR_SUMMARY_MAX_CHARS] + "…"
    return summary


def stdout_within_limit(stdout: str, max_bytes: int) -> bool:
    """stdout 是否在字节上限内。

    必须按 UTF-8 编码后字节数对比（text 模式下 ``len()`` 是字符数，
    多字节文本会绕过上限），与原实现口径一致。
    """
    # ADR-724：stdout/上限毒化 fail-closed（inf 上限不放行无界）。
    if not isinstance(stdout, str):
        return False
    if (
        isinstance(max_bytes, bool)
        or not isinstance(max_bytes, int)
        or not 0 <= max_bytes <= 64 * 1024 * 1024
    ):
        return False
    return len(stdout.encode("utf-8", "replace")) <= max_bytes


def parse_script_stdout(stdout: str) -> tuple[str, list | None]:
    """解析子进程 stdout JSON，返回 ``(状态, 条目列表)``。

    状态：``"ok"``（合法 JSON 且为列表）、``"bad_json"``（解析失败）、
    ``"not_list"``（合法 JSON 但不是列表）。调用方按状态决定日志口径：
    原实现仅 ``"bad_json"`` 记一条日志，``"not_list"`` 静默返回 None。
    """
    # ADR-724：只认 str stdout，bytes/容器不冒充子进程输出。
    if not isinstance(stdout, str):
        return "bad_json", None
    try:
        raw_entries = bounded_json_loads(stdout)
    except (json.JSONDecodeError, ValueError):
        return "bad_json", None
    if not isinstance(raw_entries, list):
        return "not_list", None
    return "ok", raw_entries
