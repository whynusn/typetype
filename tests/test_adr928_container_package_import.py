"""容器包变体导入（ADR-928）。

盘点：压缩包只认 .zip 与 tar 家族后缀，同容器的
包变体全路不认——.jar/.apk/.whl/.nupkg/.vsix 等
zip 形包与 .box/.crate tar 形包里的 README/许可
文本/字体/快照只能先改后缀或解压。改：ZIP/TAR
后缀表扩入同容器变体，成员口径不变（只收文本/
字体/快照、嵌套包不递归、从不执行包内代码），
顶层拖放/粘贴/命令行/转发、三个导入对话框、文
件夹内成员都认；坏包/无可收成员走既有空包承
接面。成员确无可收类的包（.gem/.cbz/.snupkg/
.ova/.unitypackage/.appxbundle）不认。
"""

import io
import tarfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtCore import QObject

from src.backend.presentation.bridge import Bridge
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls, file_url_to_path

ZIP_VARIANTS = (
    ".zipx",
    ".jar",
    ".war",
    ".ear",
    ".aar",
    ".apk",
    ".ipa",
    ".whl",
    ".egg",
    ".nupkg",
    ".vsix",
    ".xpi",
    ".crx",
    ".oxt",
    ".appx",
    ".msix",
    ".alfredworkflow",
)
TAR_VARIANTS = (".box", ".crate")


def _names(groups):
    return [
        (kind, [Path(file_url_to_path(url)).name for url in urls])
        for kind, urls in groups
    ]


def _make_zip_package(path, members=None):
    with zipfile.ZipFile(path, "w") as bundle:
        for name, data in (members or {"readme.txt": "中文正文\n"}).items():
            bundle.writestr(name, data)
    return path


def _make_tar_package(path, mode="w:gz", members=None):
    with tarfile.open(path, mode) as bundle:
        for name, data in (members or {"readme.md": "中文正文\n"}).items():
            raw = data.encode("utf-8") if isinstance(data, str) else data
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            bundle.addfile(info, io.BytesIO(raw))
    return path


def test_zip_variants_expand_members_only(tmp_path):
    for suffix in ZIP_VARIANTS:
        package = _make_zip_package(
            tmp_path / f"probe{suffix}",
            {
                "readme.txt": "中文正文\n",
                "main.py": "print(1)\n",
                "classes.dex": b"\x00\x01",
                "nested.zip": b"PK\x03\x04",
            },
        )
        if suffix == ".crx":
            package.write_bytes(
                b"Cr24\x03\x00\x00\x00" + b"\x00" * 64 + package.read_bytes()
            )
        groups = classify_import_urls([package.as_uri()])
        assert _names(groups) == [("text", ["readme.txt"])], suffix


def test_tar_variants_expand_members_only(tmp_path):
    crate = _make_tar_package(tmp_path / "probe.crate", "w:gz")
    box = _make_tar_package(
        tmp_path / "probe.box",
        "w",
        {"metadata.json": "{}", "Vagrantfile": "Vagrant.configure\n"},
    )
    assert _names(classify_import_urls([crate.as_uri()])) == [("text", ["readme.md"])]
    assert _names(classify_import_urls([box.as_uri()])) == [
        ("snapshot", ["metadata.json"])
    ]


def test_package_member_kinds_font_and_snapshot(tmp_path):
    package = _make_zip_package(
        tmp_path / "probe.vsix",
        {"README.md": "说明\n", "package.json": "{}", "font.ttf": b"f"},
    )
    groups = classify_import_urls([package.as_uri()])
    assert dict(_names(groups)) == {
        "text": ["README.md"],
        "font": ["font.ttf"],
        "snapshot": ["package.json"],
    }


def test_uppercase_package_suffix(tmp_path):
    package = _make_zip_package(tmp_path / "PROBE.APK")
    assert _names(classify_import_urls([package.as_uri()])) == [
        ("text", ["readme.txt"])
    ]


def test_bad_and_memberless_packages_return_empty(tmp_path):
    bad = tmp_path / "bad.jar"
    bad.write_text("不是 zip", encoding="utf-8")
    assert classify_import_urls([bad.as_uri()]) == []
    empty = _make_zip_package(tmp_path / "empty.whl", {"main.py": "print(1)\n"})
    assert classify_import_urls([empty.as_uri()]) == []
    bad_tar = tmp_path / "bad.crate"
    bad_tar.write_text("不是 tar", encoding="utf-8")
    assert classify_import_urls([bad_tar.as_uri()]) == []


def test_excluded_packages_stay_unrecognized(tmp_path):
    for suffix in (
        ".gem",
        ".cbz",
        ".cbt",
        ".snupkg",
        ".ova",
        ".unitypackage",
        ".appxbundle",
        ".msixbundle",
        ".7z",
        ".rar",
    ):
        package = _make_zip_package(tmp_path / f"probe{suffix}")
        assert classify_import_urls([package.as_uri()]) == [], suffix


def test_package_member_traversal_rejected(tmp_path):
    package = _make_zip_package(
        tmp_path / "probe.jar",
        {"../evil.txt": "越界\n", "ok.txt": "正文\n"},
    )
    assert _names(classify_import_urls([package.as_uri()])) == [("text", ["ok.txt"])]


def test_package_folder_member_position_and_bad_skipped(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "1.txt").write_text("第一章", encoding="utf-8")
    _make_zip_package(folder / "2.jar", {"inner.txt": "夹内正文\n"})
    (folder / "3.apk").write_text("不是 zip", encoding="utf-8")
    groups = classify_import_urls([folder.as_uri()])
    assert _names(groups) == [("text", ["1.txt", "inner.txt"])]


def test_folder_plus_same_package_dedupes(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    package = _make_zip_package(folder / "a.whl")
    groups = classify_import_urls([folder.as_uri(), package.as_uri()])
    assert _names(groups) == [("text", ["readme.txt"])]


def test_package_inside_archive_not_recursive(tmp_path):
    inner = _make_zip_package(tmp_path / "inner.jar")
    outer = tmp_path / "outer.zip"
    with zipfile.ZipFile(outer, "w") as bundle:
        bundle.write(inner, "inner.jar")
        bundle.writestr("b.txt", "正文\n")
    groups = classify_import_urls([outer.as_uri()])
    assert _names(groups) == [("text", ["b.txt"])]


def test_cli_package_accepted_bad_and_cap(tmp_path):
    package = _make_zip_package(tmp_path / "probe.nupkg")
    decision = evaluate_cli_args([str(package)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(package),)
    assert ".jar/.apk/.whl/.nupkg/.vsix" in usage_text("0.0.0")

    bad = tmp_path / "bad.apk"
    bad.write_text("不是 zip", encoding="utf-8")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "压缩包里没有可导入的文件" in decision.stderr

    decision = evaluate_cli_args([str(package)] * 21, "0.0.0")
    assert decision.exit_code == 2
    assert "至多打开 20 个压缩包" in decision.stderr


class _FakeFileDialog:
    exec_value = True
    files_value: list[str] = []
    filters: list[str] = []

    class FileMode:
        ExistingFile = 0
        ExistingFiles = 1

    def setFileMode(self, mode):
        pass

    def setNameFilter(self, name_filter):
        _FakeFileDialog.filters.append(name_filter)

    def setWindowTitle(self, title):
        pass

    def exec(self):
        return _FakeFileDialog.exec_value

    def selectedFiles(self):
        return list(_FakeFileDialog.files_value)


@pytest.fixture(autouse=True)
def _fake_dialog(monkeypatch):
    _FakeFileDialog.exec_value = True
    _FakeFileDialog.files_value = []
    _FakeFileDialog.filters = []
    monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", _FakeFileDialog)
    yield


def _build_bridge():
    bridge = Bridge.__new__(Bridge)
    QObject.__init__(bridge)
    bridge._char_stats_adapter = MagicMock()
    bridge._font_adapter = MagicMock()
    return bridge


def test_text_dialog_package_expands_and_filter_lists_it(tmp_path):
    package = _make_zip_package(tmp_path / "probe.xpi")
    _FakeFileDialog.files_value = [str(package)]
    bridge = _build_bridge()
    previews = []
    bridge.textFilePathLoaded.connect(previews.append)

    bridge.openTextFileDialog()

    for suffix in ZIP_VARIANTS + TAR_VARIANTS:
        assert f"*{suffix}" in _FakeFileDialog.filters[0], suffix
    assert [Path(file_url_to_path(u) or u).name for u in previews] == ["readme.txt"]
    assert Bridge._dialog_import_paths([str(package)], "font") == []


def test_bridge_open_import_url_accepts_package(tmp_path):
    package = _make_zip_package(tmp_path / "probe.apk")
    crate = _make_tar_package(tmp_path / "probe.crate")
    bridge = _build_bridge()
    assert bridge._open_import_url(str(package)) == package.resolve().as_uri()
    assert bridge._open_import_url(str(crate)) == crate.resolve().as_uri()
