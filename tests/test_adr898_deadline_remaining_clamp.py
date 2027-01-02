"""ADR-898: FetchDeadline.remaining() 永不超总预算。

PR #55 head 265bb12d Windows CI 实测失败：
test_capped_timeout_poison[inf/nan/base2] 断言
30.000000000000057 <= 30 不成立——remaining() =
(start + total) - now，粗粒度单调钟下 now == start，
浮点舍入使剩余量超总预算 5.7e-14。utils 与 ott_sdk
两份 FetchDeadline 同病，remaining() 一律钳到 total_s；
_end / total_s 事后毒化按到期（fail-closed）。
"""

from __future__ import annotations

import pytest

from src.backend.ott_sdk import http_body as sdk_hb
from src.backend.utils import http_body as hb

# (START + 30) - START == 30.000000000000057，与 CI 实测同值。
START = 500.49469980918883
NAN = float("nan")
INF = float("inf")


@pytest.mark.parametrize("module", [hb, sdk_hb])
def test_remaining_never_exceeds_total_at_start(module) -> None:
    assert (START + 30) - START > 30  # 浮点超额前提成立
    deadline = module.FetchDeadline(30, clock=lambda: START)
    assert deadline.remaining() == 30.0


def test_capped_timeout_never_exceeds_total_at_start() -> None:
    deadline = hb.FetchDeadline(30, clock=lambda: START)
    for base in ("5", NAN, INF, None, 10**30):
        timeout = deadline.capped_timeout(base)
        assert 0 < timeout.read <= 30
        assert timeout.connect <= 30
        assert timeout.write <= 30
        assert timeout.pool <= 30


@pytest.mark.parametrize("module", [hb, sdk_hb])
def test_remaining_clamped_when_clock_goes_backwards(module) -> None:
    now = [1000.0]
    deadline = module.FetchDeadline(30, clock=lambda: now[0])
    now[0] = 900.0  # 时钟回拨不得把剩余量放大到超总预算
    assert deadline.remaining() == 30.0


@pytest.mark.parametrize("module", [hb, sdk_hb])
@pytest.mark.parametrize("poison", [NAN, INF, "30", None, True, -1, 0, []])
def test_remaining_total_poison_fail_closed(module, poison) -> None:
    deadline = module.FetchDeadline(30, clock=lambda: START)
    deadline.total_s = poison
    assert deadline.remaining() == 0.0


@pytest.mark.parametrize("module", [hb, sdk_hb])
@pytest.mark.parametrize("poison", [NAN, INF, "x", None, True, []])
def test_remaining_end_poison_fail_closed(module, poison) -> None:
    deadline = module.FetchDeadline(30, clock=lambda: START)
    deadline._end = poison  # noqa: SLF001 - 事后毒化
    assert deadline.remaining() == 0.0


@pytest.mark.parametrize("module", [hb, sdk_hb])
def test_remaining_end_poison_huge_clamped_to_total(module) -> None:
    deadline = module.FetchDeadline(30, clock=lambda: START)
    deadline._end = START + 10**9  # noqa: SLF001 - 事后毒化
    assert deadline.remaining() == 30.0


@pytest.mark.parametrize("module", [hb, sdk_hb])
def test_remaining_normal_countdown_unchanged(module) -> None:
    now = [100.0]
    deadline = module.FetchDeadline(30, clock=lambda: now[0])
    assert deadline.remaining() == 30.0
    now[0] = 112.5
    assert deadline.remaining() == 17.5
    now[0] = 131.0
    assert deadline.remaining() == -1.0
