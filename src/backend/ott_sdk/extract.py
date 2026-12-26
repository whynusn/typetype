"""OTT SDK：extract_spec 分派判定与正则首值选取纯核心（Phase 3b-part9）。

边界与 ott_sdk.rule 相同：仅标准库，无 Qt、无应用配置、
无网络（含 DNS 解析）、无日志、无 httpx、无 bs4、无子进程。

本机原先在 ``integration/ott_rule_interpreter.py`` 的
``extract_field`` / ``_first_group_value``，语义现收敛于此，
调用方只剩“正则子进程 / bs4 集成”的薄壳：
- 正则提取：ReDoS 防护要求 regex_worker 子进程执行，非纯函数；
- CSS 提取：依赖 bs4，非纯函数；
- JSON path 提取：已在 ott_sdk.rule（``extract_json_path``）。

分派顺序（自原实现逐条保留，改动任一条即改语义）：
1. spec 为空（falsy）→ stringify（调用方直接字符串化 data）；
2. strip 后以 ``$.`` 开头或 ``$[`` 开头 → JSON path；
3. strip 后恰为 ``$`` → stringify（不是 JSON path）；
4. strip 后以 ``/`` 开头且以 ``/`` 结尾 → 正则（pattern 去两端斜杠）；
5. strip 后含 ``?P<`` → 正则（pattern 即 spec 本身）；
6. 其余 → CSS 选择器。

有意保留的边界口径：
- 仅空白的 spec（如 ``"   "``）不是 falsy，strip 后为空串，
  落入 CSS 分支；调用方 CSS 提取对空选择器返回 ``""``，
  故结果是 ``""`` 而非 stringify——不要把空白“修正”为
  stringify，那会改语义。
- 单字符 ``"/"`` 同时满足开头与结尾，属正则分支，
  pattern 为空串，调用方正则提取对空 pattern 返回空结果。
"""

from __future__ import annotations

# 分派种类：调用方据此分派到 JSON path / 正则子进程 / bs4，
# stringify 表示直接字符串化 data（空 spec 与 "$" 两种情形）。
EXTRACT_JSON = "json"
EXTRACT_REGEX = "regex"
EXTRACT_CSS = "css"
EXTRACT_STRINGIFY = "stringify"


def classify_extract_spec(spec: str) -> str:
    """判定 extract_spec 走哪个提取分支。

    输入为原始 spec（调用前不 strip 也可，内部统一 strip 后判定；
    但正则 pattern 的去斜杠仍由 ``regex_pattern`` 对 strip 后
    的 spec 做，与原实现一致）。
    """
    # ADR-724：spec 只认有界 str；容器/巨串不派发到
    # 正则子进程或 CSS 引擎，按空 spec 的 stringify 回落。
    if not isinstance(spec, str) or not spec or len(spec) > 10_000:
        return EXTRACT_STRINGIFY
    stripped = spec.strip()
    if stripped.startswith(("$.", "$[")):
        return EXTRACT_JSON
    if stripped == "$":
        return EXTRACT_STRINGIFY
    if stripped.startswith("/") and stripped.endswith("/"):
        return EXTRACT_REGEX
    if "?P<" in stripped:
        return EXTRACT_REGEX
    return EXTRACT_CSS


def regex_pattern(spec: str) -> str:
    """取正则分支的 pattern。

    调用方须保证 ``classify_extract_spec(spec) == EXTRACT_REGEX``；
    ``/.../`` 形式去两端斜杠，其余（含 ``?P<`` 命名组）即 spec
    本身。输入内部 strip，与原实现一致。
    """
    if not isinstance(spec, str) or len(spec) > 10_000:
        return ""
    stripped = spec.strip()
    if stripped.startswith("/") and stripped.endswith("/"):
        return stripped[1:-1]
    return stripped


def first_group_value(result: dict[str, str] | None) -> str:
    """从正则提取结果中取第一个非空值。

    优先 ``content`` / ``title`` / ``text`` / ``name`` 顺序，
    否则取 dict 中第一个非空值；空或全空返回 ``""``。
    """
    # ADR-724：只认 dict 且值只认非空 str，容器不冒充提取结果。
    if not isinstance(result, dict) or not result:
        return ""
    for key in ("content", "title", "text", "name"):
        value = result.get(key)
        if isinstance(value, str) and value:
            return value
    for value in result.values():
        if isinstance(value, str) and value:
            return value
    return ""
