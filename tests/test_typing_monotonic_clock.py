"""单调时钟（ADR-144）：用时按真实经过时间实测，暂停不计入。

用假时钟推进，不依赖真实等待；生产默认时钟为 time.monotonic。
"""

from src.backend.domain.services.typing_service import TypingService

DOC = "你好世界"


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def _started_service(clock: FakeClock) -> TypingService:
    service = TypingService(clock=clock)
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    return service


def test_elapsed_is_real_time_not_tick_count():
    clock = FakeClock()
    service = _started_service(clock)
    clock.advance(5.0)
    service.update_elapsed()
    assert service.state.score_data.time == 5.0
    assert service.verify_replay()


def test_tick_merge_does_not_lose_time():
    """一次刷新拨 1 秒，只记一条 TimeAdvanced(1.0)，时间照样是 1 秒。"""
    clock = FakeClock()
    service = _started_service(clock)
    clock.advance(1.0)
    service.update_elapsed()
    assert service.state.score_data.time == 1.0
    intervals = [
        e.interval for e in service.events if type(e).__name__ == "TimeAdvanced"
    ]
    assert intervals == [1.0]
    assert service.verify_replay()


def test_pause_interval_is_excluded():
    clock = FakeClock()
    service = _started_service(clock)
    clock.advance(2.0)
    service.stop()
    assert service.state.score_data.time == 2.0
    clock.advance(10.0)
    service.update_elapsed()
    assert service.state.score_data.time == 2.0
    service.start()
    clock.advance(3.0)
    service.update_elapsed()
    assert service.state.score_data.time == 5.0
    assert service.verify_replay()


def test_stop_settles_and_freezes():
    clock = FakeClock()
    service = _started_service(clock)
    clock.advance(2.5)
    service.stop()
    assert service.state.score_data.time == 2.5
    clock.advance(10.0)
    service.update_elapsed()
    assert service.state.score_data.time == 2.5
    assert service.verify_replay()


def test_clear_resets_clock():
    clock = FakeClock()
    service = _started_service(clock)
    clock.advance(2.0)
    service.update_elapsed()
    service.clear()
    assert service.state.score_data.time == 0.0
    service.start()
    clock.advance(1.0)
    service.update_elapsed()
    assert service.state.score_data.time == 1.0
    assert service.verify_replay()


def test_commit_timestamps_use_monotonic_clock():
    clock = FakeClock()
    service = _started_service(clock)
    service.handle_committed_text("你", 1)
    assert service.state.last_commit_time_ms == 1000.0 * 1000
    clock.advance(2.0)
    service.handle_committed_text("好", 1)
    assert service.state.last_commit_time_ms == 1002.0 * 1000
    assert service.verify_replay()


def test_speed_uses_monotonic_time():
    clock = FakeClock()
    service = _started_service(clock)
    service.handle_committed_text("你好", 2)
    clock.advance(60.0)
    service.update_elapsed()
    assert service.state.score_data.speed == 2.0
    assert service.verify_replay()
