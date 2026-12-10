"""ADR-684：练单器/本地文章当前段与 runtime_config 落盘失败降级。

探针背景：两仓储 save_current_segment 抛 OSError 即抛穿，靠
service/用例吞错，读回旧值/None，腾出磁盘也补不回；本地文章
delete/rename 先动文件再写进度，写失败抛错与事实相反；
runtime_config 保存失败只记日志，最后一次改动无下次保存即丢。
"""

import json
from pathlib import Path
from unittest import mock

import src.backend.integration.file_local_article_repository as article_mod
import src.backend.integration.file_trainer_repository as trainer_mod
from src.backend.config.runtime_config import RuntimeConfig
from src.backend.integration.file_local_article_repository import (
    FileLocalArticleRepository,
)
from src.backend.integration.file_trainer_repository import FileTrainerRepository

REPO_ROOT = Path(__file__).resolve().parents[1]
_NO_SPACE = OSError(28, "No space left on device")


def _fail(module):
    return mock.patch.object(module, "atomic_write_text", side_effect=_NO_SPACE)


def test_trainer_failure_pending_visible_and_merges_other(tmp_path):
    (tmp_path / "t.txt").write_text("a\nb\n", encoding="utf-8")
    repo = FileTrainerRepository(tmp_path)
    assert repo.save_current_segment("t", 2) is True
    with _fail(trainer_mod):
        assert repo.save_current_segment("t", 5) is False
        assert repo.load_current_segment("t") == 5  # 读含暂存
        assert repo.save_current_segment("u", 3) is False
    other = FileTrainerRepository(tmp_path)
    assert other.save_current_segment("v", 7) is True  # 他方期间写入
    assert repo.flush_pending() is True
    fresh = FileTrainerRepository(tmp_path)
    assert fresh.load_current_segment("t") == 5
    assert fresh.load_current_segment("u") == 3
    assert fresh.load_current_segment("v") == 7  # 他方不被覆盖
    assert repo.flush_pending() is True  # 无暂存不回退


def test_article_failure_pending_visible_and_merges_other(tmp_path):
    (tmp_path / "a.txt").write_text("hello world", encoding="utf-8")
    repo = FileLocalArticleRepository(tmp_path)
    aid = repo.list_articles()[0].article_id
    assert repo.save_current_segment(aid, 2) is True
    with _fail(article_mod):
        assert repo.save_current_segment(aid, 6) is False
        assert repo.load_current_segment(aid) == 6
    other = FileLocalArticleRepository(tmp_path)
    assert other.save_current_segment("other-id", 9) is True
    assert repo.flush_pending() is True
    fresh = FileLocalArticleRepository(tmp_path)
    assert fresh.load_current_segment(aid) == 6
    assert fresh.load_current_segment("other-id") == 9


def test_article_delete_drops_pending_and_write_failure_not_raised(tmp_path):
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    repo = FileLocalArticleRepository(tmp_path)
    aid = repo.list_articles()[0].article_id
    assert repo.save_current_segment(aid, 2) is True
    with _fail(article_mod):
        assert repo.save_current_segment(aid, 4) is False
        # 文件已删，进度清理写失败不得抛错报失败
        assert repo.delete_article(aid) is True
    assert repo.flush_pending() is True  # 暂存已丢弃，不复活
    assert repo.load_current_segment(aid) == 2  # 盘上残留条目原样


def test_article_rename_moves_pending_and_write_failure_recovers(tmp_path):
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    repo = FileLocalArticleRepository(tmp_path)
    aid = repo.list_articles()[0].article_id
    assert repo.save_current_segment(aid, 3) is True
    with _fail(article_mod):
        # 文件已改名，进度迁移写失败不得抛错；段号转暂存待重试
        assert repo.rename_article(aid, "b") is True
        new_id = repo.list_articles()[0].article_id
        assert repo.load_current_segment(new_id) == 3
    assert repo.flush_pending() is True
    fresh = FileLocalArticleRepository(tmp_path)
    assert fresh.load_current_segment(new_id) == 3


def test_parent_path_blocked_degrades_not_raises(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    trainer = FileTrainerRepository(blocker / "sub")
    assert trainer.save_current_segment("t", 1) is False
    assert trainer.load_current_segment("t") == 1
    article = FileLocalArticleRepository(blocker / "sub")
    assert article.save_current_segment("a", 1) is False
    assert article.load_current_segment("a") == 1


def test_runtime_config_failure_pending_flush_and_reload_clears(tmp_path):
    path = tmp_path / "config.json"
    config = RuntimeConfig.load_from_file(str(path))
    assert config.flush_pending() is True  # 无待落盘不写文件
    # 父路径被文件占用：保存失败记待落盘，内存状态保留
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    config._config_path = str(blocker / "config.json")
    config.update_ui_config(theme="dark")
    assert config._save_pending is True
    assert config.flush_pending() is False  # 仍失败，标志保留
    config._config_path = str(path)  # 腾出路径后退出 flush 补回
    assert config.flush_pending() is True
    assert config._save_pending is False
    assert json.loads(path.read_text(encoding="utf-8"))["ui"]["theme"] == "dark"
    # reload 以磁盘为准，未落盘改动放弃、标志清除
    config._config_path = str(blocker / "config.json")
    config.update_ui_config(theme="light")
    assert config._save_pending is True
    config._config_path = str(path)
    config.reload()
    assert config._save_pending is False
    assert config.ui.get("theme") == "dark"


def test_callers_no_longer_swallow_and_bridge_flush_covers():
    service = (REPO_ROOT / "src/backend/domain/services/trainer_service.py").read_text(
        encoding="utf-8"
    )
    assert "except OSError" not in service.split("def _save_progress")[1]
    usecase = (
        REPO_ROOT
        / "src/backend/application/usecases/load_local_article_segment_usecase.py"
    ).read_text(encoding="utf-8")
    assert "except OSError" not in usecase
    bridge = (REPO_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    flush = bridge.split("def flush_pending_session_data")[1].split("def ")[0]
    assert "flush_pending_progress" in flush
    assert "runtime_config" in flush
