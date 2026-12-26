"""字提示方案导入（ADR-149，fork 2d1f8ca 重实现）。

格式：每行“汉字<Tab>提示”，哈希查单字，无分词。
导入校验 .txt 后缀与至少一条有效提示，同名覆盖，已在目录内不重复复制。
"""

from pathlib import Path

import pytest

from src.backend.integration.file_ziti_repository import FileZitiRepository

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _repo(tmp_path: Path) -> FileZitiRepository:
    return FileZitiRepository(tmp_path / "schemes")


def test_import_copies_and_returns_stem(tmp_path):
    source = tmp_path / "my-scheme.txt"
    source.write_text("汉\t提示一\n字\t提示二\n", encoding="utf-8")
    repo = _repo(tmp_path)
    assert repo.import_scheme(str(source)) == "my-scheme"
    data = repo.load_scheme("my-scheme")
    assert data.hints == {"汉": "提示一", "字": "提示二"}


def test_import_rejects_non_txt_and_empty(tmp_path):
    source = tmp_path / "scheme.md"
    source.write_text("汉\t提示\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"\.txt"):
        _repo(tmp_path).import_scheme(str(source))
    empty = tmp_path / "empty.txt"
    empty.write_text("无提示行\n", encoding="utf-8")
    with pytest.raises(ValueError, match="没有找到有效"):
        _repo(tmp_path).import_scheme(str(empty))
    with pytest.raises(FileNotFoundError):
        _repo(tmp_path).import_scheme(str(tmp_path / "missing.txt"))


def test_import_overwrites_same_name(tmp_path):
    source = tmp_path / "scheme.txt"
    source.write_text("汉\t旧\n", encoding="utf-8")
    repo = _repo(tmp_path)
    repo.import_scheme(str(source))
    source.write_text("汉\t新\n", encoding="utf-8")
    repo.import_scheme(str(source))
    assert repo.load_scheme("scheme").hints == {"汉": "新"}


def test_bridge_and_qml_expose_import():
    bridge = (PROJECT_ROOT / "src/backend/presentation/bridge.py").read_text(
        encoding="utf-8"
    )
    assert "zitiSchemeImportFailed" in bridge  # ADR-640：成功不另发信号
    assert "importZitiScheme" in bridge
    assert "openZitiFileDialog" in bridge
    section = (PROJECT_ROOT / "src/qml/settings/ZitiSection.qml").read_text(
        encoding="utf-8"
    )
    assert "openZitiFileDialog" in section
    assert "导入方案" in section
