"""ADR-863：命令行/单实例转发认仓库订阅链接。

拖入/粘贴仓库链接已进添加订阅预填预览（ADR-853），
命令行 ``typetype https://github.com/owner/repo`` 仍退出
2「不支持的地址」。本轮位置参数扩认仓库链接：判定经入口
注入的 ott_sdk 分类器（utils 不得导入 ott_sdk），至多一个，
与文件混合时 repo 组殿后；信箱原样转发链接，桥接再分类。
不自动订阅，确认与信任门仍归用户。
"""

from pathlib import Path
from types import SimpleNamespace

from src.backend.ott_sdk.normalize import classify_repo_subscription_url
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.instance_inbox import (
    drain_instance_requests,
    post_instance_request,
)

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/whynusn/typetype"
MANIFEST = "https://raw.githubusercontent.com/whynusn/typetype/HEAD/ott-repo.json"


def _eval(args):
    return evaluate_cli_args(args, "0.0.0", classify_repo_subscription_url)


def test_cli_accepts_repo_url_forms():
    for arg in (
        REPO,
        "git@github.com:whynusn/typetype.git",
        "https://example.com/ott-repo.json",
        "https://gitee.com/owner/repo/blob/main/ott-repo.json",
    ):
        decision = _eval([arg])
        assert decision.exit_code is None, arg
        assert decision.open_files == (arg,)


def test_cli_repo_mixed_with_files_and_cap(tmp_path):
    text = tmp_path / "a.txt"
    text.write_text("正文", encoding="utf-8")
    decision = _eval([REPO, str(text)])
    assert decision.exit_code is None
    assert decision.open_files == (REPO, str(text))
    # ADR-864：多链接逐个确认队列，封顶 20。
    decision = _eval([REPO, "https://github.com/whynusn/open-typing-texts"])
    assert decision.exit_code is None


def test_cli_non_repo_url_still_exit_2():
    for arg in (
        "https://example.com/f.ttf",
        "https://github.com/whynusn/typetype/issues/1",
        "https://example.com/page",
    ):
        decision = _eval([arg])
        assert decision.exit_code == 2, arg
        assert "不支持的地址" in decision.stderr


def test_cli_without_classifier_repo_url_rejected():
    decision = evaluate_cli_args([REPO], "0.0.0")
    assert decision.exit_code == 2


def test_cli_local_ott_repo_json_stays_snapshot(tmp_path):
    snap = tmp_path / "ott-repo.json"
    snap.write_text("{}", encoding="utf-8")
    assert _eval([str(snap)]).exit_code is None
    assert _eval([snap.as_uri()]).exit_code is None


def test_cli_classifier_exception_not_accepted():
    def boom(_arg):
        raise RuntimeError("boom")

    decision = evaluate_cli_args([REPO], "0.0.0", boom)
    assert decision.exit_code == 2


def test_usage_mentions_repo_and_snapshot_cap():
    usage = usage_text("0.0.0")
    assert "仓库订阅链接" in usage
    assert "快照 .json（至多 20 个）" in usage  # ADR-860 口径同步
    assert "不自动订阅" in usage


def test_inbox_forwards_repo_url_verbatim(tmp_path):
    config = tmp_path / "cfg"
    args = [REPO, "git@github.com:whynusn/typetype.git", "/tmp/a.txt"]
    assert post_instance_request(config, args) is True
    drained = drain_instance_requests(config)
    # 本地路径投递时 resolve() 绝对化（ADR-855）：macOS 上
    # /tmp 是 /private/tmp 的符号链接，期望值同口径解析，
    # 仓库链接两项原样（ADR-889，CI macOS 实测）。
    expected = (args[0], args[1], str(Path("/tmp/a.txt").resolve()))
    assert drained == [expected]
    assert post_instance_request(config, ["/tmp/a.txt"] * 180) is True
    assert post_instance_request(config, ["/tmp/a.txt"] * 181) is False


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


def test_bridge_repo_group_normalized_last(tmp_path):
    Bridge, fake, captured = _bridge_with_capture()
    text = tmp_path / "a.txt"
    text.write_text("正文", encoding="utf-8")
    count = Bridge.request_open_import_files(fake, [REPO, str(text)])
    assert count == 2
    groups = captured[0]
    assert groups[-1] == {"kind": "repo", "urls": [MANIFEST]}
    assert groups[0]["kind"] == "text"


def test_bridge_repo_only_and_second_repo_kept():
    # ADR-864：第二个链接进确认队列，不再丢弃。
    Bridge, fake, captured = _bridge_with_capture()
    count = Bridge.request_open_import_files(
        fake, [REPO, "https://github.com/whynusn/open-typing-texts"]
    )
    assert count == 2
    assert captured == [
        [
            {
                "kind": "repo",
                "urls": [
                    MANIFEST,
                    "https://raw.githubusercontent.com/whynusn/"
                    "open-typing-texts/HEAD/ott-repo.json",
                ],
            }
        ]
    ]


def test_bridge_non_repo_url_dropped():
    Bridge, fake, captured = _bridge_with_capture()
    assert Bridge.request_open_import_files(fake, ["https://example.com/x"]) == 0
    assert captured == []


def test_validate_repo_group_reclassifies():
    Bridge, fake, _captured = _bridge_with_capture()
    groups = Bridge._validate_import_groups(
        fake,
        [
            {"kind": "repo", "urls": ["https://example.com/evil", REPO]},
            {"kind": "repo", "urls": ["https://github.com/a/b"]},
        ],
    )
    assert groups == [
        ("repo", [MANIFEST, "https://raw.githubusercontent.com/a/b/HEAD/ott-repo.json"])
    ]


def test_qml_and_main_wiring():
    qml = (ROOT / "src/qml/shell/MainDropImport.qml").read_text(encoding="utf-8")
    assert '"repo": 20' in qml  # ADR-864 队列封顶
    assert '["font", "snapshot", "text", "repo"]' in qml
    assert "root.routeRepos(group.urls)" in qml
    main = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "classify_repo_subscription_url" in main
    cli = (ROOT / "src/backend/utils/cli_args.py").read_text(encoding="utf-8")
    assert "ott_sdk.normalize" not in cli  # 分层：注入不直引
