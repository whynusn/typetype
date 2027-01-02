"""semver 版本比较单点（ADR-737）。

客户端 OTA 检查（update_checker）与发布侧清单单调守卫
（scripts/guard_manifest_publish.py）共用同一口径：发布侧
判断「新清单是否比 main 上现清单旧」必须与客户端判断
「清单版本是否比当前版本新」完全一致，两份实现漂移会让
守卫放行客户端眼中的降级、或误拦正常发布。本模块零依赖，
发布 job 只装 cryptography 也能导入。
"""

from __future__ import annotations

# ADR-702：远端版本字符串有界口径（与 update_checker 同值）。
MAX_VERSION_LEN = 128
# 单个版本数字段的钳制上限：超过 9 位的段一律按此值比较
# （远大于任何真实版本，且避免 int() 的 4300 位转换上限抛错）。
_VERSION_SEGMENT_CAP = 1_000_000_000
_MAX_PRERELEASE_IDS = 32


def parse_version(value: str) -> tuple[tuple[int, int, int], list[str] | None]:
    """解析 ``major.minor.patch[-prerelease]`` 版本。

    容忍 ``v`` 前缀与多余数字段。返回
    ``((major, minor, patch), prerelease_identifiers | None)``；
    无法解析的段按 0 处理（比较趋同，不崩溃）。
    """
    # ADR-702：只认 ASCII 数字（上标/阿拉伯数字等 isdigit 为真
    # 但 int() 抛错或语义含糊）；超长段钳制、段数与 prerelease
    # 标识符数有界，远端毒化 tag 不得让版本比较抛错或空转。
    text = str(value).strip()[: MAX_VERSION_LEN * 4].lstrip("vV")
    main, sep, pre = text.partition("-")
    if not sep:
        pre = ""
    nums: list[int] = []
    for part in main.split(".", 3)[:3]:
        digits = "".join(ch for ch in part if "0" <= ch <= "9").lstrip("0")
        if not digits:
            nums.append(0)
        elif len(digits) > 9:
            nums.append(_VERSION_SEGMENT_CAP)
        else:
            nums.append(int(digits))
    while len(nums) < 3:
        nums.append(0)
    pre_ids: list[str] | None = None
    if pre:
        pre_ids = [ident for ident in pre.split(".") if ident][:_MAX_PRERELEASE_IDS]
    return (nums[0], nums[1], nums[2]), pre_ids


def compare_prerelease(a: list[str], b: list[str]) -> int:
    """semver prerelease 标识符比较：数值标识符 < 字母数字标识符，较短者小。"""
    for x, y in zip(a, b):
        # ADR-702：数值标识符只认 ASCII 数字，且按去前导零后的
        # 长度+字典序比较，不做 int() 转换（超长段不抛错）。
        x_num = x.isascii() and x.isdigit()
        y_num = y.isascii() and y.isdigit()
        if x_num and y_num:
            x_norm = x.lstrip("0") or "0"
            y_norm = y.lstrip("0") or "0"
            if (len(x_norm), x_norm) != (len(y_norm), y_norm):
                return -1 if (len(x_norm), x_norm) < (len(y_norm), y_norm) else 1
            continue
        if x_num != y_num:
            return -1 if x_num else 1
        if x != y:
            return -1 if x < y else 1
    if len(a) != len(b):
        return -1 if len(a) < len(b) else 1
    return 0


def version_gt(a: str, b: str) -> bool:
    """semver 比较：``a > b``。

    规则：core (major.minor.patch) 大者新；core 相同则 release（无
    prerelease）恒大于带 prerelease 的版本；两者都是 prerelease 时按
    semver 规则比较标识符。
    """
    a_core, a_pre = parse_version(a)
    b_core, b_pre = parse_version(b)
    if a_core != b_core:
        return a_core > b_core
    if a_pre is None and b_pre is not None:
        return True
    if a_pre is not None and b_pre is None:
        return False
    if a_pre is None and b_pre is None:
        return False
    return compare_prerelease(a_pre, b_pre) > 0
