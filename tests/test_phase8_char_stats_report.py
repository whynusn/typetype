"""Phase 8-part1：字符统计本地学习分析报告（见 ADR-139）。

只读聚合：纯函数 build_char_stats_report、Service.build_report、
CLI report 子命令三层。报告不写库、不改快照、不改合并语义；
榜单与分桶只统计达标字（char_count >= min_count），防单样本噪声。
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.backend.domain.services.char_stats_report import build_char_stats_report
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_stat import CharStat

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "char_stats_sync.py"


def _stat(ch, count, errors, total_ms, min_ms=100.0, max_ms=900.0):
    return CharStat(
        char=ch,
        char_count=count,
        error_char_count=errors,
        total_ms=float(total_ms),
        min_ms=min_ms,
        max_ms=max_ms,
        last_seen="2026-10-31 20:00:00",
    )


def _fixture():
    # 的 5% / 是 50% / 我 0% / 你 100% 但仅 3 次（未达标）/ 他 20%
    return [
        _stat("的", 100, 5, 30000),
        _stat("是", 20, 10, 10000),
        _stat("我", 20, 0, 4000),
        _stat("你", 3, 3, 900),
        _stat("他", 10, 2, 6000),
    ]


def test_totals_cover_full_library_not_qualified_only():
    report = build_char_stats_report(_fixture())
    assert report["totals"] == {
        "distinct_chars": 5,
        "total_keystrokes": 153,
        "total_errors": 20,
        "error_rate": 13.1,
        "avg_ms": 332.7,
        # Phase 42-part1（见 ADR-231）：夹具总耗时原值加总
        # 30000 + 10000 + 4000 + 900 + 6000 = 50900.0。
        "total_ms": 50900.0,
    }


def test_rankings_exclude_below_min_count_and_break_ties_by_char():
    report = build_char_stats_report(_fixture())
    assert [e["ch"] for e in report["weakest_by_error_rate"]] == [
        "是",
        "他",
        "的",
        "我",
    ]
    assert [e["ch"] for e in report["slowest_by_avg_ms"]] == [
        "他",
        "是",
        "的",
        "我",
    ]
    # 次数并列（是 / 我均为 20 次）按码点升序：我 < 是
    assert [e["ch"] for e in report["most_practiced"]] == [
        "的",
        "我",
        "是",
        "他",
    ]
    assert "你" not in [e["ch"] for e in report["weakest_by_error_rate"]]


def test_top_n_limits_each_list_and_buckets_count_qualified_only():
    report = build_char_stats_report(_fixture(), top_n=2)
    assert [e["ch"] for e in report["weakest_by_error_rate"]] == ["是", "他"]
    assert [e["ch"] for e in report["slowest_by_avg_ms"]] == ["他", "是"]
    assert report["error_rate_buckets"] == {
        "zero": 1,
        "low": 1,
        "medium": 1,
        "high": 1,
    }


def test_empty_input_and_invalid_params():
    report = build_char_stats_report([])
    assert report["totals"] == {
        "distinct_chars": 0,
        "total_keystrokes": 0,
        "total_errors": 0,
        "error_rate": 0.0,
        "avg_ms": 0.0,
        "total_ms": 0.0,
    }
    assert report["weakest_by_error_rate"] == []
    assert report["error_rate_buckets"] == {
        "zero": 0,
        "low": 0,
        "medium": 0,
        "high": 0,
    }
    for kwargs in (
        {"top_n": 0},
        {"top_n": -1},
        {"min_count": 0},
        {"top_n": True},
        {"min_count": 2.5},
    ):
        with pytest.raises(ValueError):
            build_char_stats_report(_fixture(), **kwargs)


def test_service_report_reads_full_repository_not_session_cache(tmp_path):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "stats.db"))
    service = CharStatsService(repository=repo)
    # 直接落库（模拟此前会话已持久化的字）：Service 会话缓存为空，
    # 报告仍须以仓库全集为准（与 export_snapshot 同款理由）。
    repo.save_batch(_fixture())
    report = service.build_report()
    assert report["totals"]["distinct_chars"] == 5
    assert report["weakest_by_error_rate"][0]["ch"] == "是"


def _run_cli(tmp_path, *extra):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "report", "--db", str(tmp_path / "cli.db")]
        + list(extra),
        capture_output=True,
        text=True,
        timeout=60,
        encoding="utf-8",
        errors="replace",
    )
    return proc


def test_cli_report_stdout_and_out_file(tmp_path):
    repo = SqliteCharStatsRepository(db_path=str(tmp_path / "cli.db"))
    repo.init_db()
    repo.save_batch(_fixture())
    repo.close()

    proc = _run_cli(tmp_path, "--top-n", "2")
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["totals"]["total_keystrokes"] == 153
    assert [e["ch"] for e in report["weakest_by_error_rate"]] == ["是", "他"]

    out = tmp_path / "report.json"
    proc = _run_cli(tmp_path, "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text(encoding="utf-8"))["totals"]["distinct_chars"] == 5


def test_cli_report_invalid_param_returns_2_and_writes_nothing(tmp_path):
    out = tmp_path / "bad.json"
    proc = _run_cli(tmp_path, "--top-n", "0", "--out", str(out))
    assert proc.returncode == 2
    assert not out.exists()


def test_adr_139_exists():
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob("139-*.md"))
    assert len(matches) == 1
    text = matches[0].read_text(encoding="utf-8")
    assert "学习分析报告" in text
    assert "char_stats_report" in text
