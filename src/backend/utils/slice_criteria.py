"""达标开关（condition_on）推断单点（ADR-696）。

达标阈值的 0 是合法值（只卡其余项），全 0 + 连达标 3 次 +
失败不重打也是合法设置。此前恢复路径由「任一阈值非 0 或
on_fail≠none」反推开关，漏了 pass_count_min：上述设置被判
为关，连达标次数被强制回 1。偏好文件则根本不存开关，
关达标启动时面板阈值被清零落盘、回读时 0 又被 QML 的
``||`` 默认值吞成 100/95（QML 侧单点为 helpers/
SliceCriteria.js 的 pickDefined）。

现口径：偏好显式落盘 ``condition_on``；只有旧数据缺键时
才推断。推断规则两处共用本函数，差异只在 on_fail 是否
计入——进度 metrics 的 on_fail 是会话生效值（关达标时恒
为 "none"），计入；偏好旧文件的 on_fail 是面板原值（关
达标时也照存），不计入，否则关达标存下的 retype 会把
开关误判为开。
"""

from __future__ import annotations

from typing import Any


def _is_real_number(value: Any) -> bool:
    """真数值：非 bool int（任意精度）或有限 float。"""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and value == value and abs(value) != float("inf")


def infer_condition_on(metrics: dict[str, Any], *, on_fail_counts: bool) -> bool:
    """旧数据缺 ``condition_on`` 键时由指标反推达标开关。

    任一阈值非 0、连达标次数 > 1，或（进度口径下）
    on_fail_action 非 "none"，即视为开。全 0 + 达标 1 次
    与关达标的会话生效值逐字相同，判关无语义损失。
    ADR-723：metrics 非 dict 回 False 不裸崩；阈值只认真
    数值（"5"/NaN/True/容器不冒充非 0 阈值）；on_fail_counts
    只认真 bool；on_fail_action 只认已知非 none 枚举
    （retype/shuffle），未知字符串不误判为开。
    """
    if not isinstance(metrics, dict):
        return False
    for key in ("key_stroke_min", "speed_min", "accuracy_min"):
        threshold = metrics.get(key, 0)
        if _is_real_number(threshold) and threshold != 0:
            return True
    pass_count = metrics.get("pass_count_min", 1)
    if _is_real_number(pass_count) and pass_count > 1:
        return True
    return bool(
        on_fail_counts is True
        and metrics.get("on_fail_action", "none") in ("retype", "shuffle")
    )
