"""多文本文件导入队列（ADR-856）。

拖放/粘贴多选文本此前只取第一个、其余静默丢弃，命令行
给两个文件直接退出 2，单实例转发也只带一个。本轮四路
同收至多 20 个文本文件进导入队列（MainDropImport），
逐个预览确认：导入成功/取消跳过/读失败自动载入下一个，
导入失败留在当前重试，离开导入页整队作废。
"""

import json
import time
from pathlib import Path
from types import SimpleNamespace

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.utils.cli_args import evaluate_cli_args
from src.backend.utils.instance_inbox import (
    drain_instance_requests,
    post_instance_request,
)

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _text_file(tmp_path, name):
    target = tmp_path / name
    target.write_text("正文\n", encoding="utf-8")
    return target


# ------------------------------------------------------------------
# 命令行多文件
# ------------------------------------------------------------------


def test_cli_multiple_files_in_order(tmp_path):
    files = [_text_file(tmp_path, f"{i}.txt") for i in range(3)]
    decision = evaluate_cli_args([str(f) for f in files], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == tuple(str(f) for f in files)
    assert decision.open_file == str(files[0])


def test_cli_over_twenty_files_exit_2(tmp_path):
    files = [_text_file(tmp_path, f"{i}.txt") for i in range(21)]
    decision = evaluate_cli_args([str(f) for f in files], "0.0.0")
    assert decision.exit_code == 2
    assert "一次至多打开 20 个文本文件" in decision.stderr
    assert decision.open_files == ()


def test_cli_one_bad_among_many_exit_2(tmp_path):
    good = _text_file(tmp_path, "a.txt")
    decision = evaluate_cli_args([str(good), str(tmp_path / "missing.txt")], "0.0.0")
    assert decision.exit_code == 2
    assert "文件不存在" in decision.stderr


def test_cli_same_file_twice_is_two_items(tmp_path):
    target = _text_file(tmp_path, "a.txt")
    decision = evaluate_cli_args([str(target), str(target)], "0.0.0")
    assert decision.open_files == (str(target), str(target))


# ------------------------------------------------------------------
# 信箱 v2 多文件 + v1 兼容
# ------------------------------------------------------------------


def test_inbox_multiple_files_roundtrip(tmp_path):
    config = tmp_path / "cfg"
    files = [str(tmp_path / "a.txt"), str(tmp_path / "b.md")]
    assert post_instance_request(config, files) is True
    assert drain_instance_requests(config) == [
        tuple(str(Path(f).resolve()) for f in files)
    ]


def test_inbox_rejects_over_twenty_and_bad_items(tmp_path):
    config = tmp_path / "cfg"
    assert (
        post_instance_request(config, [f"/tmp/{i}.txt" for i in range(161)]) is False
    )  # ADR-860 上限 160
    assert post_instance_request(config, ["/tmp/a.txt", ""]) is False
    assert post_instance_request(config, ["/tmp/a.txt", 42]) is False
    assert post_instance_request(config, 42) is False
    assert drain_instance_requests(config) == []


def test_inbox_empty_list_is_activate(tmp_path):
    config = tmp_path / "cfg"
    assert post_instance_request(config, []) is True
    assert drain_instance_requests(config) == [None]


def test_inbox_v1_single_file_still_drains(tmp_path):
    config = tmp_path / "cfg"
    inbox = config / "instance-inbox"
    inbox.mkdir(parents=True)
    (inbox / "request-0000000000001-1-aaaa.json").write_text(
        json.dumps({"version": 1, "open_file": "/tmp/a.txt", "posted_at": time.time()}),
        encoding="utf-8",
    )
    assert drain_instance_requests(config) == [("/tmp/a.txt",)]


def test_inbox_v2_bad_shapes_dropped(tmp_path):
    config = tmp_path / "cfg"
    inbox = config / "instance-inbox"
    inbox.mkdir(parents=True)
    now = time.time()
    bad = [
        {"version": 2, "open_files": "a.txt", "posted_at": now},
        {"version": 2, "open_files": [42], "posted_at": now},
        {
            "version": 2,
            "open_files": ["/tmp/a.txt"] * 161,
            "posted_at": now,
        },  # ADR-860 上限 160
        {"version": 2, "open_files": [""], "posted_at": now},
    ]
    for index, payload in enumerate(bad):
        (inbox / f"request-{index:013d}-1-aaaa.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )
    assert drain_instance_requests(config, now=now) == []


# ------------------------------------------------------------------
# 粘贴分类多文本
# ------------------------------------------------------------------


class _FakeClipboard:
    def __init__(self, urls):
        self._urls = urls

    def text(self):
        return ""

    def urls(self):
        return self._urls


def _classify(urls):
    usecase = LoadTextUseCase(text_gateway=None, clipboard_reader=_FakeClipboard(urls))
    return usecase.clipboard_import_files()


def test_clipboard_collects_all_text_files():
    kind, urls = _classify(
        ["file:///tmp/a.txt", "file:///tmp/b.md", "file:///tmp/c.ttf"]
    )
    assert kind == "text"
    assert urls == ["file:///tmp/a.txt", "file:///tmp/b.md"]


def test_clipboard_text_capped_at_twenty():
    kind, urls = _classify([f"file:///tmp/{i}.txt" for i in range(25)])
    assert kind == "text"
    assert len(urls) == 20


# ------------------------------------------------------------------
# 桥接多文件
# ------------------------------------------------------------------


def _bridge_with_capture():
    from src.backend.presentation.bridge import Bridge

    captured = []
    fake = SimpleNamespace(
        openTextFilesRequested=SimpleNamespace(emit=captured.append),
        importPreviewCancelled=SimpleNamespace(emit=lambda: captured.append("x")),
        _dropped_file_path=Bridge._dropped_file_path,
    )
    fake._open_text_file_url = lambda arg: Bridge._open_text_file_url(fake, arg)
    return Bridge, fake, captured


def test_bridge_emits_url_list_skipping_bad(tmp_path):
    bridge_cls, fake, captured = _bridge_with_capture()
    first = _text_file(tmp_path, "a.txt")
    count = bridge_cls.request_open_text_files(
        fake, [str(first), "https://example.com/x.txt", "file:///tmp/b.md"]
    )
    assert count == 2
    assert captured == [[first.resolve().as_uri(), "file:///tmp/b.md"]]


def test_bridge_no_signal_when_none_recognized():
    bridge_cls, fake, captured = _bridge_with_capture()
    assert bridge_cls.request_open_text_files(fake, ["a.pdf", None]) == 0
    assert bridge_cls.request_open_text_files(fake, "a.txt") == 0
    assert captured == []


def test_bridge_cancel_notify_emits():
    bridge_cls, fake, captured = _bridge_with_capture()
    bridge_cls.notifyImportPreviewCancelled(fake)
    assert captured == ["x"]


# ------------------------------------------------------------------
# QML 队列契约
# ------------------------------------------------------------------


def test_drop_area_collects_text_with_badge():
    s = _read("src/qml/upload/UploadDropArea.qml")
    assert "byKind[fileKind]" in s  # ADR-857 分组全收
    assert "bucket.length >= 20" in s
    assert "将逐个预览 %1 个文本文件" in s


def test_main_drop_import_queue_advances():
    s = _read("src/qml/shell/MainDropImport.qml")
    assert "property var _textQueue: []" in s
    assert "function _advanceTextQueue()" in s
    # 成功/取消/读失败推进，离开导入页作废
    assert "function onUploadResult(success, message, textId)" in s
    assert "function onImportPreviewCancelled()" in s
    assert "function onTextFileLoaded(preview)" in s
    assert "function onCurrentPageChanged()" in s
    # 队列在走时新文件排队尾，总长封顶
    assert "40 - root._textQueue.length" in s
    assert "qsTr" not in s


def test_upload_page_cancel_notifies_queue():
    s = _read("src/qml/pages/UploadTextPage.qml")
    assert "appBridge.notifyImportPreviewCancelled()" in s


def test_main_passes_open_files():
    main_text = _read("main.py")
    assert "post_instance_request(_config_dir, _cli.open_files)" in main_text
    assert "bridge.request_open_import_files(list(_request))" in main_text  # ADR-859
    assert "open_files: tuple[str, ...] | list[str] | None = None" in main_text
