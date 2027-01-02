"""ADR-655 收口：打包资源根单点解析。

此前资源定位散在六处各自猜：app_paths/container/font_setup 按
``__file__`` 上溯仓库根、qt_local_text_loader 按 ``sys.argv[0]``
父目录、main.py 按 ``__file__`` 目录、update_adapter 自维护
exe/Resources/.app 探查清单。Nuitka standalone 下编译模块的
``__file__`` 是 dist 内不存在的镜像路径（Linux/Windows 恰好
上溯到 dist 根、macOS 数据落 ``Contents/Resources`` 时恒错），
``argv[0]`` 为裸命令名时 resolve 按当前目录拼假路径。统一收敛
到 ``utils.packaging.resource_path``：候选根按存在性选。
"""

import sys
from pathlib import Path

from src.backend.config import app_paths
from src.backend.integration.qt_local_text_loader import QtLocalTextLoader
from src.backend.utils import packaging

REPO_ROOT = Path(__file__).resolve().parents[1]


def _compiled(monkeypatch, tmp_path: Path, executable: Path) -> None:
    monkeypatch.setattr(packaging, "is_compiled", lambda: True)
    monkeypatch.setattr(sys, "executable", str(executable))
    monkeypatch.setattr(sys, "argv", [str(executable)])
    # 开发根指向空目录，排除真实仓库资源干扰候选选择
    empty = tmp_path / "empty-dev"
    empty.mkdir(exist_ok=True)
    monkeypatch.setattr(packaging, "_dev_root", lambda: empty)


def test_dev_resource_path_is_repo_root():
    assert packaging.resource_path("resources", "texts") == (
        REPO_ROOT / "resources" / "texts"
    )
    assert packaging.bundled_root_for("src", "qml", "Main.qml") == REPO_ROOT


def test_compiled_dist_layout_exe_dir(tmp_path, monkeypatch):
    dist = tmp_path / "main.dist"
    (dist / "resources" / "texts").mkdir(parents=True)
    _compiled(monkeypatch, tmp_path, dist / "main")

    assert packaging.resource_path("resources", "texts") == (
        dist / "resources" / "texts"
    )


def test_compiled_macos_app_resources_layout(tmp_path, monkeypatch):
    app = tmp_path / "TypeType.app"
    macos = app / "Contents" / "MacOS"
    resources = app / "Contents" / "Resources" / "resources" / "texts"
    macos.mkdir(parents=True)
    resources.mkdir(parents=True)
    _compiled(monkeypatch, tmp_path, macos / "main")

    assert packaging.resource_path("resources", "texts") == resources


def test_compiled_bare_argv0_not_resolved_against_cwd(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    decoy = tmp_path / "cwd" / "resources" / "texts"
    decoy.mkdir(parents=True)
    _compiled(monkeypatch, tmp_path, dist / "main")
    monkeypatch.setattr(sys, "argv", ["main"])  # PATH 裸命令名
    monkeypatch.chdir(tmp_path / "cwd")

    # 资源不存在时回退首选候选（exe 目录），不落到 cwd 假路径
    assert packaging.resource_path("resources", "texts") == (
        dist / "resources" / "texts"
    )


def test_compiled_missing_resource_falls_back_to_exe_dir(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    _compiled(monkeypatch, tmp_path, dist / "main")

    assert packaging.resource_path("resources", "ott-repo") == (
        dist / "resources" / "ott-repo"
    )


def test_app_paths_seeding_uses_packaged_resources(tmp_path, monkeypatch):
    app = tmp_path / "TypeType.app"
    macos = app / "Contents" / "MacOS"
    seed = app / "Contents" / "Resources" / "resources" / "texts"
    macos.mkdir(parents=True)
    seed.mkdir(parents=True)
    (seed / "前五百.txt").write_text("的一是了", encoding="gbk")
    _compiled(monkeypatch, tmp_path, macos / "main")
    monkeypatch.setattr(app_paths, "user_texts_dir", lambda: tmp_path / "user")

    assert app_paths.ensure_user_texts_seeded() == 1
    assert (tmp_path / "user" / "前五百.txt").exists()
    assert app_paths.load_common_chars() == ["的", "一", "是", "了"]


def test_qt_loader_relative_path_uses_packaged_resources(tmp_path, monkeypatch):
    app = tmp_path / "TypeType.app"
    macos = app / "Contents" / "MacOS"
    texts = app / "Contents" / "Resources" / "resources" / "texts"
    macos.mkdir(parents=True)
    texts.mkdir(parents=True)
    (texts / "demo.txt").write_text("打包文本", encoding="utf-8")
    _compiled(monkeypatch, tmp_path, macos / "main")

    loader = QtLocalTextLoader()
    assert loader.load_text("resources/texts/demo.txt") == "打包文本"
    assert loader.load_text("qrc:/texts/demo.txt") is None


def test_builtin_ott_repo_dir_packaged(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    repo = dist / "resources" / "ott-repo"
    repo.mkdir(parents=True)
    (repo / "ott-repo.json").write_text("{}", encoding="utf-8")
    _compiled(monkeypatch, tmp_path, dist / "main")

    assert app_paths.builtin_ott_repo_dir() == repo
    assert app_paths.builtin_ott_repo_url().endswith("ott-repo.json")
