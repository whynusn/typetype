"""ADR-658 收口：scripts/ 直写改走 atomic_write 单点。

ADR-656 把 src 内写面收敛到 ``utils.atomic_write`` 并 AST 盘点锁死，
但 scripts/ 三个脚本仍直写目标：char_stats_sync 15 处导出/备份、
gen_version_manifest 写签名 version.json、regen_adr_index 写索引
README。直写写一半崩溃/磁盘满即截断原文件——备份文件被截断时
「备份写失败则取消导入」只保住库，旧备份本身已毁；version.json
半截会让发版链拿着坏清单继续。另全量导出写失败此前裸抛
traceback，与增量导出的返回码 2 口径不一致，一并收齐。
"""

import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from src.backend.domain.services.char_stats_sync import snapshot_to_dict
from src.backend.integration.sqlite_char_stats_repository import (
    SqliteCharStatsRepository,
)
from src.backend.models.entity.char_stat import CharStat

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, script: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


cli = _load("char_stats_sync_adr658", "char_stats_sync.py")
gen = _load("gen_version_manifest_adr658", "gen_version_manifest.py")
regen = _load("regen_adr_index_adr658", "regen_adr_index.py")


def _residue(directory: Path) -> list[Path]:
    return [p for p in directory.iterdir() if p.name.endswith(".tmp")]


def _boom_replace(monkeypatch) -> None:
    def boom(*args):
        raise OSError("replace boom")

    monkeypatch.setattr(os, "replace", boom)


def _seed_db(tmp_path: Path) -> str:
    db = str(tmp_path / "a.db")
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        repo.save_batch(
            [
                CharStat(
                    char="的",
                    char_count=10,
                    error_char_count=2,
                    total_ms=5000.0,
                    min_ms=100.0,
                    max_ms=900.0,
                    last_seen="2026-10-31 20:00:00",
                )
            ]
        )
    finally:
        repo.close()
    return db


def _dirty_chars(db: str) -> list[str]:
    repo = SqliteCharStatsRepository(db_path=db)
    try:
        repo.init_db()
        return [s.char for s in repo.get_dirty()]
    finally:
        repo.close()


def test_full_export_write_failure_returns_2_and_preserves_original(
    tmp_path, monkeypatch, capsys
):
    db = _seed_db(tmp_path)
    out = tmp_path / "snap.json"
    out.write_text("旧快照", encoding="utf-8")
    _boom_replace(monkeypatch)
    assert cli.main(["export", "--db", db, "--out", str(out)]) == 2
    assert "无法写入快照" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "旧快照"
    assert _residue(tmp_path) == []


def test_delta_export_write_failure_keeps_watermark_and_original(tmp_path, monkeypatch):
    db = _seed_db(tmp_path)
    out = tmp_path / "delta.json"
    out.write_text("旧增量", encoding="utf-8")
    _boom_replace(monkeypatch)
    assert cli.main(["export", "--delta", "--db", db, "--out", str(out)]) == 2
    assert out.read_text(encoding="utf-8") == "旧增量"
    assert _dirty_chars(db) == ["的"]  # 水位未推进，下次仍含该行
    assert _residue(tmp_path) == []


def test_backup_write_failure_preserves_old_backup_and_cancels_import(
    tmp_path, monkeypatch
):
    db = _seed_db(tmp_path)
    incoming = tmp_path / "incoming.json"
    incoming.write_text(
        json.dumps(snapshot_to_dict([]), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    backup = tmp_path / "backup.json"
    backup.write_text("旧备份", encoding="utf-8")
    _boom_replace(monkeypatch)
    rc = cli.main(
        [
            "import",
            "--file",
            str(incoming),
            "--db",
            db,
            "--backup-to",
            str(backup),
        ]
    )
    assert rc == 2
    assert backup.read_text(encoding="utf-8") == "旧备份"
    assert _dirty_chars(db) == ["的"]
    assert _residue(tmp_path) == []


def test_export_overwrite_success_leaves_no_residue(tmp_path):
    db = _seed_db(tmp_path)
    out = tmp_path / "snap.json"
    out.write_text("旧快照", encoding="utf-8")
    assert cli.main(["export", "--db", db, "--out", str(out)]) == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["kind"] == "full"
    assert _residue(tmp_path) == []


def test_gen_manifest_write_failure_preserves_original(tmp_path, monkeypatch, capsys):
    out = tmp_path / "version.json"
    out.write_text("旧清单", encoding="utf-8")
    secret = Ed25519PrivateKey.generate().private_bytes_raw().hex()
    monkeypatch.setenv("UPDATE_SIGNING_SECRET_KEY", secret)
    for name in ("UPDATE_VERSION", "UPDATE_ASSETS", "UPDATE_SHA256", "UPDATE_OUT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "gen_version_manifest.py",
            "--version",
            "v0.5.0",
            "--assets",
            "a.tar.gz=https://example.com/a.tar.gz",
            "--sha256",
            "a.tar.gz=" + "ab" * 32,
            "--out",
            str(out),
        ],
    )
    _boom_replace(monkeypatch)
    with pytest.raises(SystemExit) as excinfo:
        gen.main()
    assert excinfo.value.code == 1
    assert "写入失败" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "旧清单"
    assert _residue(tmp_path) == []


def _regen_repo(tmp_path: Path, monkeypatch) -> Path:
    decisions = tmp_path / "docs" / "decisions"
    decisions.mkdir(parents=True)
    (decisions / "001-thing.md").write_text(
        "# ADR-001: Thing\n\n"
        "<!-- 状态: accepted | 决策日期: 2026-01-02 | 最后验证: 2026-01-02 -->\n",
        encoding="utf-8",
    )
    readme = decisions / "README.md"
    readme.write_text(
        "<!-- 状态: active | 最后验证: 2026-01-01 -->\n"
        "# 架构决策记录\n\n## 索引\n\n"
        "| 编号 | 标题 | 日期 | 状态 |\n"
        "|:---|:---|:---|:---|\n"
        "| 001 | [Thing](./001-thing.md) | 2026-01-02 | accepted |\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(regen, "DECISIONS", decisions)
    monkeypatch.setattr(regen, "README", readme)
    monkeypatch.setattr(sys, "argv", ["regen_adr_index.py", "--apply"])
    return readme


def test_regen_apply_success_no_residue(tmp_path, monkeypatch):
    readme = _regen_repo(tmp_path, monkeypatch)
    regen.main()
    assert "| 001 | [Thing](./001-thing.md) |" in readme.read_text(encoding="utf-8")
    assert _residue(readme.parent) == []


def test_regen_apply_write_failure_preserves_readme(tmp_path, monkeypatch):
    readme = _regen_repo(tmp_path, monkeypatch)
    original = readme.read_text(encoding="utf-8")
    _boom_replace(monkeypatch)
    with pytest.raises(OSError, match="replace boom"):
        regen.main()
    assert readme.read_text(encoding="utf-8") == original
    assert _residue(readme.parent) == []
