"""命令行打开文本文件（ADR-854）。

拖放（ADR-841–848）、粘贴（ADR-849/852）、仓库链接
（ADR-853）让文件与链接任意页进窗，剩的入口缺口是启动
本身：ADR-753 起位置参数一律退出 2，文件管理器「打开
方式」/终端 ``typetype ~/text.txt`` 打不开。本轮收一个
.txt/.md/.markdown 位置参数（路径或 file:// 地址），
预检存在性/普通文件后启动进导入预览，与拖放同路；
不存在/类型不认/多个文件退出 2 明说、不播种。
"""

from pathlib import Path
from types import SimpleNamespace

from src.backend.utils.cli_args import evaluate_cli_args, usage_text

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def _text_file(tmp_path, name="a.txt"):
    target = tmp_path / name
    target.write_text("正文\n", encoding="utf-8")
    return target


# ------------------------------------------------------------------
# cli_args 判定
# ------------------------------------------------------------------


def test_single_text_file_accepted(tmp_path):
    target = _text_file(tmp_path)
    decision = evaluate_cli_args([str(target)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_file == str(target)


def test_markdown_and_uppercase_accepted(tmp_path):
    for name in ("a.md", "b.markdown", "C.TXT", "D.Md"):
        target = _text_file(tmp_path, name)
        decision = evaluate_cli_args([str(target)], "0.0.0")
        assert decision.exit_code is None, name
        assert decision.open_file == str(target)


def test_file_url_accepted_with_escapes(tmp_path):
    target = _text_file(tmp_path, "hello world#tag.txt")
    url = target.as_uri()
    assert "%20" in url
    decision = evaluate_cli_args([url], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_file == url


def test_qt_options_mix_with_file(tmp_path):
    target = _text_file(tmp_path)
    for args in (
        ["-platform", "offscreen", str(target)],
        [str(target), "-platform", "offscreen"],
        ["--", str(target)],
        ["-platform", "offscreen", "--", str(target)],
    ):
        decision = evaluate_cli_args(args, "0.0.0")
        assert decision.exit_code is None, args
        assert decision.open_file == str(target)


def test_dash_prefixed_name_after_double_dash(tmp_path, monkeypatch):
    _text_file(tmp_path, "-x.txt")
    monkeypatch.chdir(tmp_path)
    decision = evaluate_cli_args(["--", "-x.txt"], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_file == "-x.txt"


def test_missing_file_exit_2(tmp_path):
    decision = evaluate_cli_args([str(tmp_path / "nope.txt")], "0.0.0")
    assert decision.exit_code == 2
    assert "文件不存在" in decision.stderr
    assert decision.open_file is None


def test_unsupported_type_exit_2(tmp_path):
    # ADR-873 起 .pdf、ADR-1174 起 .xyz 已认抽文字，
    # 不支持类型例子换 .unknownext。
    target = _text_file(tmp_path, "a.unknownext")
    decision = evaluate_cli_args([str(target)], "0.0.0")
    assert decision.exit_code == 2
    assert "不支持的文件类型" in decision.stderr
    assert ".txt/.md/.markdown" in decision.stderr


def test_https_url_exit_2():
    decision = evaluate_cli_args(["https://example.com/x.txt"], "0.0.0")
    assert decision.exit_code == 2
    assert "不支持的地址" in decision.stderr


def test_directory_named_like_text_exit_2(tmp_path):
    # ADR-859：文件夹位置参数展开导入；空文件夹明说退出 2，
    # 不再按普通文件误收/误拒。
    (tmp_path / "dir.txt").mkdir()
    decision = evaluate_cli_args([str(tmp_path / "dir.txt")], "0.0.0")
    assert decision.exit_code == 2
    assert "文件夹里没有可导入的文件" in decision.stderr


def test_two_files_queue(tmp_path):
    # ADR-856：多文件进导入队列，不再退出 2。
    first = _text_file(tmp_path, "a.txt")
    second = _text_file(tmp_path, "b.txt")
    decision = evaluate_cli_args([str(first), str(second)], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_files == (str(first), str(second))
    assert decision.open_file == str(first)


def test_stdin_dash_exit_2():
    decision = evaluate_cli_args(["-"], "0.0.0")
    assert decision.exit_code == 2
    assert "标准输入" in decision.stderr


def test_help_and_version_still_win(tmp_path):
    target = _text_file(tmp_path)
    assert evaluate_cli_args([str(target), "--help"], "1.2.3").exit_code == 0
    assert evaluate_cli_args(["--version", str(target)], "1.2.3").stdout == (
        "typetype 1.2.3\n"
    )


def test_usage_mentions_text_file():
    usage = usage_text("1.2.3")
    assert "typetype [选项] [文件、文件夹或压缩包...]" in usage  # ADR-865
    assert ".txt/.md/.markdown" in usage
    assert "命令行不收文件参数" not in usage


def test_no_file_open_file_is_none():
    decision = evaluate_cli_args(["-platform", "offscreen"], "0.0.0")
    assert decision.exit_code is None
    assert decision.open_file is None


# ------------------------------------------------------------------
# 桥接 request_open_text_file
# ------------------------------------------------------------------


def _bridge_with_capture():
    from src.backend.presentation.bridge import Bridge

    captured = []
    fake = SimpleNamespace(
        openTextFilesRequested=SimpleNamespace(emit=captured.append),
        _dropped_file_path=Bridge._dropped_file_path,
        _open_text_file_url=lambda arg: Bridge._open_text_file_url(fake, arg),
        request_open_text_files=lambda args: Bridge.request_open_text_files(fake, args),
    )
    return Bridge, fake, captured


def test_bridge_emits_file_url_for_path(tmp_path):
    bridge_cls, fake, captured = _bridge_with_capture()
    target = _text_file(tmp_path, "hello world.txt")
    assert bridge_cls.request_open_text_file(fake, str(target)) is True
    assert captured == [[target.resolve().as_uri()]]


def test_bridge_passes_file_url_through():
    bridge_cls, fake, captured = _bridge_with_capture()
    url = "file:///tmp/hello%20world.txt"
    assert bridge_cls.request_open_text_file(fake, url) is True
    assert captured == [[url]]


def test_bridge_rejects_without_signal():
    bridge_cls, fake, captured = _bridge_with_capture()
    for bad in ("", "a.pdf", "https://example.com/x.txt", None, 123):
        assert bridge_cls.request_open_text_file(fake, bad) is False
    assert captured == []


# ------------------------------------------------------------------
# 接线契约
# ------------------------------------------------------------------


def test_main_strips_and_passes_open_file():
    main_text = _read("main.py")
    # 文件参数从 argv 剥掉再交给 Qt，原文传 bootstrap
    assert "_rest.remove(_open_file)" in main_text
    assert "bridge.request_open_import_files(_open_files)" in main_text  # ADR-859
    # 信号在主窗口加载后才发（Connections 已在位）
    assert main_text.index("rin_window.load(main_qml_path)") < main_text.index(
        "bridge.request_open_import_files(_open_files)"
    )
    assert "def bootstrap(" in main_text
    assert "open_file: str | None = None" in main_text


def test_drop_import_routes_open_text_file():
    shell = _read("src/qml/shell/MainDropImport.qml")
    assert "function onOpenTextFilesRequested(urls)" in shell
    assert 'root.routeFiles(urls, "text")' in shell
