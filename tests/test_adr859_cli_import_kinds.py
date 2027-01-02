"""命令行/转发扩字体/快照/文件夹（ADR-859）。

拖放/粘贴已认四类导入（ADR-841–858），命令行与单实例
转发仍只认文本：``typetype font.ttf``、双击 .json 快照、
``typetype ~/texts/`` 一律退出 2。本轮位置参数与拖放
同口径（分类单点 import_expand）：直给文件按类封顶
明说、空文件夹明说、分组经桥接新信号 routeGroups 分发。
"""

from pathlib import Path
from types import SimpleNamespace

from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.import_expand import classify_import_urls
from src.backend.utils.instance_inbox import (
    drain_instance_requests,
    post_instance_request,
)

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _touch(path, text="正文"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ------------------------------------------------------------------
# 命令行位置参数扩类
# ------------------------------------------------------------------


def test_cli_accepts_font_snapshot_folder_mixed(tmp_path):
    font = _touch(tmp_path / "f.TTF", "font")
    snap = _touch(tmp_path / "s.json", "{}")
    folder = tmp_path / "pack"
    _touch(folder / "a.txt")
    text = _touch(tmp_path / "b.md")
    args = [str(font), str(snap), str(folder), str(text)]
    decision = evaluate_cli_args(args, "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == tuple(args)


def test_cli_folder_named_like_text_expands(tmp_path):
    folder = tmp_path / "x.txt"
    _touch(folder / "a.txt")
    decision = evaluate_cli_args([str(folder)], "0.0.0")
    assert decision.exit_code is None


def test_cli_empty_folder_exit_2(tmp_path):
    folder = tmp_path / "empty"
    _touch(folder / "pic.png", "x")
    decision = evaluate_cli_args([str(folder)], "0.0.0")
    assert decision.exit_code == 2
    assert "文件夹里没有可导入的文件" in decision.stderr
    assert decision.open_files == ()


def test_cli_direct_caps_per_kind(tmp_path):
    fonts = [_touch(tmp_path / f"{i}.ttf", "f") for i in range(101)]
    decision = evaluate_cli_args([str(f) for f in fonts], "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 100 个字体文件" in decision.stderr
    snaps = [_touch(tmp_path / f"s{i}.json", "{}") for i in range(21)]
    decision = evaluate_cli_args([str(s) for s in snaps], "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个快照文件" in decision.stderr  # ADR-860
    # 恰好封顶内混合放行
    ok = evaluate_cli_args([str(f) for f in fonts[:100]] + [str(snaps[0])], "0.0.0")
    assert ok.exit_code is None


def test_cli_unknown_and_missing_still_exit_2(tmp_path):
    # ADR-873 起 .pdf、ADR-1174 起 .xyz 已认抽文字，
    # 不支持类型例子换 .unknownext。
    bad = _touch(tmp_path / "a.unknownext", "x")
    decision = evaluate_cli_args([str(bad)], "0.0.0")
    assert decision.exit_code == 2
    assert "不支持的文件类型" in decision.stderr
    decision = evaluate_cli_args([str(tmp_path / "nope.ttf")], "0.0.0")
    assert decision.exit_code == 2
    assert "文件不存在" in decision.stderr
    decision = evaluate_cli_args(["https://example.com/f.ttf"], "0.0.0")
    assert decision.exit_code == 2
    assert "不支持的地址" in decision.stderr


def test_usage_mentions_all_kinds():
    usage = usage_text("0.0.0")
    assert ".ttf/.otf/.ttc" in usage
    assert ".json" in usage
    assert "文件夹" in usage


def test_classify_input_cap_covers_font_cap(tmp_path):
    fonts = [_touch(tmp_path / f"{i}.ttf", "f") for i in range(100)]
    groups = classify_import_urls([f.as_uri() for f in fonts])
    assert groups == [("font", [f.as_uri() for f in fonts])]


# ------------------------------------------------------------------
# 信箱上限随扩类
# ------------------------------------------------------------------


def test_inbox_accepts_over_twenty_up_to_cap(tmp_path):
    config = tmp_path / "cfg"
    files = [str(tmp_path / f"{i}.ttf") for i in range(100)]
    assert post_instance_request(config, files) is True
    drained = drain_instance_requests(config)
    assert len(drained) == 1 and len(drained[0]) == 100
    assert (
        post_instance_request(config, ["/tmp/a.txt"] * 181) is False
    )  # ADR-864 上限 180


# ------------------------------------------------------------------
# 桥接分组信号
# ------------------------------------------------------------------


def _bridge_with_capture():
    from src.backend.presentation.bridge import Bridge

    captured = []
    fake = SimpleNamespace(
        openImportGroupsRequested=SimpleNamespace(emit=captured.append),
        _validate_import_groups=lambda raw: Bridge._validate_import_groups(fake, raw),
        _open_import_url=lambda arg: Bridge._open_import_url(fake, arg),
    )
    fake._CLIPBOARD_GROUP_CAPS = Bridge._CLIPBOARD_GROUP_CAPS
    return Bridge, fake, captured


def test_bridge_groups_mixed_and_folder(tmp_path):
    bridge_cls, fake, captured = _bridge_with_capture()
    font = _touch(tmp_path / "f.otf", "f")
    folder = tmp_path / "pack"
    _touch(folder / "a.txt")
    _touch(folder / "s.json", "{}")
    count = bridge_cls.request_open_import_files(fake, [str(font), str(folder)])
    assert count == 3
    assert captured == [
        [
            {"kind": "font", "urls": [font.resolve().as_uri()]},
            {"kind": "text", "urls": [(folder / "a.txt").resolve().as_uri()]},
            {
                "kind": "snapshot",
                "urls": [(folder / "s.json").resolve().as_uri()],
            },
        ]
    ]


def test_bridge_rejects_without_signal(tmp_path):
    bridge_cls, fake, captured = _bridge_with_capture()
    bad = _touch(tmp_path / "a.pdf", "x")
    for args in (
        [str(bad)],
        ["https://example.com/f.ttf"],
        [None, 123, ""],
        "a.txt",
        None,
    ):
        assert bridge_cls.request_open_import_files(fake, args) == 0
    assert captured == []


def test_bridge_missing_text_still_previews(tmp_path):
    # 不存在路径按后缀照收（同拖放，预览报错推进）
    bridge_cls, fake, captured = _bridge_with_capture()
    missing = tmp_path / "gone.txt"
    assert bridge_cls.request_open_import_files(fake, [str(missing)]) == 1
    assert captured[0][0]["kind"] == "text"


# ------------------------------------------------------------------
# 接线契约
# ------------------------------------------------------------------


def test_main_and_qml_wiring():
    main_text = _read("main.py")
    assert "bridge.request_open_import_files(_open_files)" in main_text
    assert "bridge.request_open_import_files(list(_request))" in main_text
    shell = _read("src/qml/shell/MainDropImport.qml")
    assert "function onOpenImportGroupsRequested(groups)" in shell
    assert "root.routeGroups(groups)" in shell
