"""按日单字榜单（Phase 9-part3，见 ADR-155）。

把 Phase 9-part1（ADR-153）的日粒度记录读成一份“某日弱字复盘”：
纯领域按日榜单（与 Phase 8 累计报告同款三榜 + 分桶口径，但样本
只取该日）→ Service.daily_char_ranking（先 flush 再读日表）→
CLI daily-ranking 子命令 → Adapter / Bridge / 设置页今日榜单卡片。

测试分四层，均不联网、不启动 UI：
- 纯领域：总量口径、他日行过滤、min_count 与 top_n、空日、
  参数校验；
- Service：未落库的当日击键计入榜单、无日仓返回空榜；
- CLI：指定日榜单、非法日期返回码 2、空日返回码 0、缺省今天；
- Adapter / Bridge / QML 静态契约：信号、槽、接线、卡片按钮与
  信号处理函数的名字与调用关系（与 Phase 9-part2 同款做法，
  真实加载由 tests/ui_probe 冒烟覆盖）；
- ADR-155 存在且立项正确（QML 只展示今日、不写盘、不补 0）。
"""

import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from src.backend.domain.services.char_daily_report import (
    build_daily_char_ranking,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.noop_char_stats_repository import (
    NoopCharStatsRepository,
)
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.presentation.adapters.char_stats_adapter import CharStatsAdapter
from tests.sync_thread_pool import SyncThreadPool

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"
SECTION = REPO_ROOT / "src/qml/settings/CharStatsSyncSection.qml"
PAGE = REPO_ROOT / "src/qml/pages/SettingsPage.qml"
QMLDIR = REPO_ROOT / "src/qml/settings/qmldir"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADAPTER = REPO_ROOT / "src/backend/presentation/adapters/char_stats_adapter.py"

D1 = "2026-11-01"
D2 = "2026-11-02"


def _daily(day, ch, count, errors, total_ms, min_ms=100.0, max_ms=900.0):
    return DailyCharStat(
        day=day,
        char=ch,
        char_count=count,
        error_char_count=errors,
        total_ms=float(total_ms),
        min_ms=min_ms,
        max_ms=max_ms,
    )


def _seed_rows():
    # D1：的 10 次 1 错（avg 250）、是 5 次 3 错（avg 700）、
    # 我 5 次 0 错（avg 100）、人 2 次 2 错（avg 700，未达标）；
    # D2 的行不得漏进 D1 榜单。
    return [
        _daily(D1, "的", 10, 1, 2500),
        _daily(D1, "是", 5, 3, 3500),
        _daily(D1, "我", 5, 0, 500),
        _daily(D1, "人", 2, 2, 1400),
        _daily(D2, "的", 100, 0, 10000),
    ]


def _service(tmp_path: Path, name: str) -> CharStatsService:
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / name))
    return CharStatsService(repository=repo)


def _capture(adapter: CharStatsAdapter) -> dict[str, list]:
    captured: dict[str, list] = {"loaded": [], "failed": []}
    adapter.charStatsDailyRankingLoaded.connect(captured["loaded"].append)
    adapter.charStatsDailyRankingFailed.connect(captured["failed"].append)
    return captured


class TestPureRanking:
    def test_totals_and_three_lists(self):
        ranking = build_daily_char_ranking(_seed_rows(), D1)
        assert ranking["day"] == D1
        # 总量含未达标的“人”：22 次、6 错、错误率 27.3%、平均 359.1ms。
        assert ranking["totals"] == {
            "distinct_chars": 4,
            "total_keystrokes": 22,
            "total_errors": 6,
            "error_rate": 27.3,
            "avg_ms": 359.1,
            "total_ms": 7900.0,
        }
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == [
            "是",
            "的",
            "我",
        ]
        assert [e["ch"] for e in ranking["slowest_by_avg_ms"]] == [
            "是",
            "的",
            "我",
        ]
        # 次数并列（是 / 我均为 5 次）按码点升序：我 < 是。
        assert [e["ch"] for e in ranking["most_practiced"]] == [
            "的",
            "我",
            "是",
        ]
        assert ranking["error_rate_buckets"] == {
            "zero": 1,
            "low": 0,
            "medium": 1,
            "high": 1,
        }
        # 条目复用 DailyCharStat.to_dict() 口径（ch / errorRate / avgMs）。
        weakest = ranking["weakest_by_error_rate"][0]
        assert weakest["ch"] == "是" and weakest["errorRate"] == 60.0
        assert weakest["avgMs"] == 700.0

    def test_other_day_rows_never_leak(self):
        ranking = build_daily_char_ranking(_seed_rows(), D2)
        assert ranking["totals"]["total_keystrokes"] == 100
        assert [e["ch"] for e in ranking["most_practiced"]] == ["的"]

    def test_min_count_and_top_n(self):
        ranking = build_daily_char_ranking(_seed_rows(), D1, top_n=2)
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == ["是", "的"]
        strict = build_daily_char_ranking(_seed_rows(), D1, min_count=6)
        assert [e["ch"] for e in strict["weakest_by_error_rate"]] == ["的"]
        # totals 不受 min_count 影响。
        assert strict["totals"]["total_keystrokes"] == 22

    def test_empty_day_is_empty_not_error(self):
        ranking = build_daily_char_ranking(_seed_rows(), "2026-11-03")
        assert ranking["totals"] == {
            "distinct_chars": 0,
            "total_keystrokes": 0,
            "total_errors": 0,
            "error_rate": 0.0,
            "avg_ms": 0.0,
            "total_ms": 0.0,
        }
        assert ranking["weakest_by_error_rate"] == []
        assert ranking["error_rate_buckets"] == {
            "zero": 0,
            "low": 0,
            "medium": 0,
            "high": 0,
        }

    def test_invalid_params_raise(self):
        for bad_day in ("2026-13-01", "11-01"):
            with pytest.raises(ValueError):
                build_daily_char_ranking(_seed_rows(), bad_day)
        for kwargs in (
            {"top_n": 0},
            {"top_n": True},
            {"min_count": 0},
        ):
            with pytest.raises(ValueError):
                build_daily_char_ranking(_seed_rows(), D1, **kwargs)


class TestServiceRanking:
    def test_unflushed_today_keystrokes_count(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        today = date.today().isoformat()
        for _ in range(4):
            service.accumulate("的", 250.0, False)
        service.accumulate("的", 250.0, True)
        # 未调 flush：daily_char_ranking 先 flush 再读日表，必须计入。
        ranking = service.daily_char_ranking(today)
        assert ranking["totals"]["total_keystrokes"] == 5
        assert ranking["totals"]["total_errors"] == 1
        # 第二次调用不 double-count（flush 后待落库集已清空）。
        assert service.daily_char_ranking(today)["totals"]["total_keystrokes"] == 5

    def test_no_daily_repo_returns_empty_ranking(self):
        service = CharStatsService(repository=NoopCharStatsRepository())
        ranking = service.daily_char_ranking(D1)
        assert ranking["day"] == D1
        assert ranking["totals"]["total_keystrokes"] == 0
        assert ranking["weakest_by_error_rate"] == []

    def test_invalid_day_raises(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        with pytest.raises(ValueError):
            service.daily_char_ranking("2026-02-30")


class TestDailyRankingCli:
    def _run(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )

    def _seed_db(self, tmp_path: Path, name: str) -> str:
        db = str(tmp_path / name)
        repo = SqliteCharStatsRepository(db_path=db)
        repo.init_db()
        repo.add_daily_batch(_seed_rows())
        repo.close()
        return db

    def test_cli_ranking_for_day(self, tmp_path: Path):
        db = self._seed_db(tmp_path, "c.db")
        proc = self._run("daily-ranking", "--db", db, "--day", D1)
        assert proc.returncode == 0, proc.stderr
        ranking = json.loads(proc.stdout)
        assert ranking["day"] == D1
        assert ranking["totals"]["total_keystrokes"] == 22
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == [
            "是",
            "的",
            "我",
        ]

    def test_cli_invalid_day_returns_2(self, tmp_path: Path):
        db = self._seed_db(tmp_path, "c.db")
        proc = self._run("daily-ranking", "--db", db, "--day", "2026-13-01")
        assert proc.returncode == 2

    def test_cli_invalid_top_n_returns_2(self, tmp_path: Path):
        db = self._seed_db(tmp_path, "c.db")
        proc = self._run("daily-ranking", "--db", db, "--day", D1, "--top-n", "0")
        assert proc.returncode == 2

    def test_cli_empty_day_returns_0_with_empty_ranking(self, tmp_path: Path):
        db = self._seed_db(tmp_path, "c.db")
        proc = self._run("daily-ranking", "--db", db, "--day", "2026-11-03")
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout)["weakest_by_error_rate"] == []

    def test_cli_default_day_is_today(self, tmp_path: Path):
        service = _service(tmp_path, "d.db")
        for _ in range(5):
            service.accumulate("的", 200.0, False)
        service.flush()
        db = str(tmp_path / "d.db")
        proc = self._run("daily-ranking", "--db", db)
        assert proc.returncode == 0, proc.stderr
        ranking = json.loads(proc.stdout)
        assert ranking["day"] == date.today().isoformat()
        assert ranking["totals"]["total_keystrokes"] == 5


class TestAdapterRanking:
    def test_today_ranking_matches_service(self, tmp_path: Path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "a.db"))
        repo.init_db()
        service = CharStatsService(repository=repo)
        today = date.today().isoformat()
        repo.add_daily_batch(
            [
                _daily(today, "的", 10, 1, 2500),
                _daily(today, "是", 5, 3, 3500),
            ]
        )
        before = repo.get_daily_range(today, today)
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking()
        assert captured["failed"] == []
        assert len(captured["loaded"]) == 1
        ranking = captured["loaded"][0]
        assert ranking["day"] == today
        assert [e["ch"] for e in ranking["weakest_by_error_rate"]] == [
            "是",
            "的",
        ]
        # 只读聚合：重复生成一致且库未改动。
        adapter.buildDailyCharRanking()
        assert captured["loaded"][1] == ranking
        assert repo.get_daily_range(today, today) == before

    def test_explicit_day_and_params(self, tmp_path: Path):
        repo = SqliteCharStatsRepository(db_path=str(tmp_path / "a.db"))
        repo.init_db()
        service = CharStatsService(repository=repo)
        repo.add_daily_batch(_seed_rows())
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking(D1, 1, 5)
        assert captured["failed"] == []
        assert [e["ch"] for e in captured["loaded"][0]["weakest_by_error_rate"]] == [
            "是"
        ]

    def test_no_service_and_illegal_params_emit_failed(self, tmp_path: Path):
        adapter = CharStatsAdapter(char_stats_service=None)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking()
        assert len(captured["failed"]) == 1 and captured["loaded"] == []

        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("2026-13-01")
        adapter.buildDailyCharRanking("", 0, 5)
        adapter.buildDailyCharRanking("", 10, True)
        assert len(captured["failed"]) == 3
        assert captured["loaded"] == []

    def test_empty_day_emits_loaded_not_failed(self, tmp_path: Path):
        service = _service(tmp_path, "a.db")
        adapter = CharStatsAdapter(char_stats_service=service)
        adapter._thread_pool = SyncThreadPool()
        captured = _capture(adapter)
        adapter.buildDailyCharRanking("2026-11-03")
        assert captured["failed"] == []
        assert captured["loaded"][0]["weakest_by_error_rate"] == []


def _code(path: Path) -> str:
    source = path.read_text(encoding="utf-8")
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


class TestBridgeContract:
    def test_bridge_signals_slots_and_forwarding(self):
        source = _code(BRIDGE)
        for name, sig in (
            ("charStatsDailyRankingLoaded", "Signal(dict)"),
            ("charStatsDailyRankingFailed", "Signal(str)"),
        ):
            assert f"{name} = {sig}" in source, name
            assert f"self._char_stats_adapter.{name}.connect" in source, name
        assert (
            'def buildCharStatsDailyRanking(\n        self, day: str = "", '
            "top_n: int = 10, min_count: int = 5" in source
        )
        assert (
            "self._char_stats_adapter.buildDailyCharRanking(day, top_n, min_count)"
            in source
        )
        # 本轮插入不得抢占相邻槽的装饰器：queueTextSession
        # 仍须带 @Slot(list)。
        assert '@Slot("QVariantMap")\n    def queueTextSession' in source  # ADR-640

    def test_adapter_surface(self):
        source = _code(ADAPTER)
        assert "charStatsDailyRankingLoaded = Signal(dict)" in source
        assert "charStatsDailyRankingFailed = Signal(str)" in source
        assert (
            'def buildDailyCharRanking(\n        self, day: str = "", '
            "top_n: int = 10, min_count: int = 5" in source
        )


class TestQmlContract:
    def test_section_ranking_card_and_handlers(self):
        assert SECTION.exists()
        source = _code(SECTION)
        assert (
            'appBridge.buildCharStatsDailyRanking("", '
            "dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)"
            in source
        )
        assert "function onCharStatsDailyRankingLoaded(data)" in source
        assert "function onCharStatsDailyRankingFailed(message)" in source
        assert "function _formatDailyRankingEntries(entries, mode)" in source
        assert "dailyRankingStatusText" in source
        assert "dailyRankingMinCountShown" in source
        assert "dailyRankingLoaded" in source
        assert "dailyRankingTotalsText" in source
        assert "dailyRankingWeakestText" in source
        assert "visible: dailyRankingLoaded" in source
        assert "今日单字榜单" in source

    def test_page_and_qmldir_unchanged(self):
        page = _code(PAGE)
        assert "CharStatsSyncSection {" in page
        # 同一区块内加卡片：不新增区块文件，qmldir 不新增注册行。
        assert "DailyRankingSection" not in QMLDIR.read_text(encoding="utf-8")

    def test_adr155_exists_and_scopes_correctly(self):
        matches = sorted((REPO_ROOT / "docs" / "decisions").glob("155-*.md"))
        assert len(matches) == 1
        text = matches[0].read_text(encoding="utf-8")
        assert "Phase 9-part3" in text
        assert "CharStatsSyncSection" in text
        assert "buildCharStatsDailyRanking" in text
        assert "daily-ranking" in text
