""".ttc 集合字体导入（ADR-848）。

中文系统字体大量以 .ttc 分发，仓储魔数白名单本就含 ttcf，
拒的只是扩展名——改名 .ttf 即可导入。五处同口径扩认：
仓储扩展名集、种子复制、对话框过滤器、桥接拖放后缀集、
拖放区正则。一文件一条目（主干身份不变），.woff2 不扩。
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _write_ttc(path):
    path.write_bytes(b"ttcf" + b"\x00" * 64)
    return path


def test_repository_accepts_ttc_and_lists_it(tmp_path):
    from src.backend.integration.file_font_repository import FileFontRepository

    src = _write_ttc(tmp_path / "msyh.ttc")
    repo = FileFontRepository(tmp_path / "fonts")
    entry = repo.add_font(str(src))
    assert entry.name == "msyh"
    assert entry.file_name == "msyh.ttc"
    assert [e.name for e in repo.list_fonts()] == ["msyh"]
    assert repo.get_font_path("msyh").endswith("msyh.ttc")


def test_repository_ttc_stem_identity_and_remove(tmp_path):
    from src.backend.integration.file_font_repository import FileFontRepository

    repo = FileFontRepository(tmp_path / "fonts")
    repo.add_font(str(_write_ttc(tmp_path / "A.ttc")))
    # 同主干 A.ttf 仍互斥（ADR-686 身份键不变）
    ttf = tmp_path / "A.ttf"
    ttf.write_bytes(b"\x00\x01\x00\x00" + b"\x00" * 64)
    with pytest.raises(FileExistsError):
        repo.add_font(str(ttf))
    assert repo.remove_font("A") is True
    assert repo.list_fonts() == []


def test_repository_fake_ttc_still_rejected_by_magic(tmp_path):
    from src.backend.integration.file_font_repository import FileFontRepository

    fake = tmp_path / "fake.ttc"
    fake.write_bytes(b"NOPE" + b"\x00" * 64)
    repo = FileFontRepository(tmp_path / "fonts")
    with pytest.raises(ValueError, match="sfnt"):
        repo.add_font(str(fake))
    assert repo.list_fonts() == []


def test_bridge_drop_accepts_ttc_rejects_woff2():
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    captured = []
    bridge.addFont = captured.append
    assert bridge.loadDroppedFontFiles(["file:///tmp/msyh.ttc"]) == 1
    assert captured == ["/tmp/msyh.ttc"]
    assert bridge.loadDroppedFontFiles(["file:///tmp/NOTO.TTC"]) == 1
    assert captured[-1] == "/tmp/NOTO.TTC"
    # .woff2 网页字体不扩，零信号
    assert bridge.loadDroppedFontFiles(["file:///tmp/font.woff2"]) == 0
    assert len(captured) == 2


def test_all_five_sites_same_suffixes():
    repo_src = _read("src/backend/integration/file_font_repository.py")
    for ext in ('".ttf"', '".otf"', '".ttc"'):
        assert ext in repo_src.split("_FONT_MAGICS")[0]
    paths_src = _read("src/backend/config/app_paths.py")
    assert '{".ttf", ".otf", ".ttc"}' in paths_src
    bridge_src = _read("src/backend/presentation/bridge.py")
    assert (
        '"字体文件 (*.ttf *.otf *.ttc *.ttf.gz *.otf.gz *.ttc.gz *.ttf.bz2 *.otf.bz2 *.ttc.bz2 *.ttf.xz *.otf.xz *.ttc.xz *.ttf.Z *.otf.Z *.ttc.Z *.ttf.lzma *.otf.lzma *.ttc.lzma *.zip *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tbz *.tar.xz *.txz *.tar.Z *.taz *.tar.lzma *.zipx *.jar *.war *.ear *.aar *.apk *.ipa *.whl *.egg *.nupkg *.vsix *.xpi *.crx *.oxt *.appx *.msix *.alfredworkflow *.box *.crate *.deb *.rpm *.iso *.cab *.pkg *.xar *.7z *.ar *.a *.cpio *.cpio.gz *.cpio.bz2 *.cpio.xz *.cpio.Z *.cpio.lzma)"'
        in bridge_src
    )
    assert 'self._dropped_file_path(url, (".ttf", ".otf", ".ttc"))' in bridge_src
    drop_src = _read("src/qml/upload/UploadDropArea.qml")
    assert r"/\.(ttf|otf|ttc)$/i" in drop_src
