"""ADR-864：多仓库链接逐个确认队列。

拖放/粘贴/命令行此前只收第一个仓库订阅链接（其余静默
丢弃、命令行直给两个退出 2）。本轮封顶放宽到 20（与
文本队列同口径）：拖放 uri-list 全收（含与文件混拖）、
剪贴板多行全是链接才认、命令行/单实例转发至多 20 个；
添加订阅对话框内排队逐个预填预览确认，确认/取消/Esc
推进，提交在飞等结果（成功推进、失败重开暂停、超时
推进）。不自动订阅，确认与信任门仍归用户。
"""

from pathlib import Path
from types import SimpleNamespace

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.ott_sdk.normalize import classify_repo_subscription_url
from src.backend.utils.cli_args import evaluate_cli_args, usage_text
from src.backend.utils.instance_inbox import (
    drain_instance_requests,
    post_instance_request,
)

ROOT = Path(__file__).resolve().parents[1]
REPO_A = "https://github.com/whynusn/typetype"
REPO_B = "https://github.com/whynusn/open-typing-texts"
RAW_A = "https://raw.githubusercontent.com/whynusn/typetype/HEAD/ott-repo.json"
RAW_B = "https://raw.githubusercontent.com/whynusn/open-typing-texts/HEAD/ott-repo.json"


def _eval(args):
    return evaluate_cli_args(args, "0.0.0", classify_repo_subscription_url)


def test_cli_accepts_many_repos_cap_20():
    decision = _eval([REPO_A, REPO_B])
    assert decision.exit_code is None
    assert decision.open_files == (REPO_A, REPO_B)
    many = [f"https://github.com/owner/repo{i}" for i in range(21)]
    decision = _eval(many)
    assert decision.exit_code == 2
    assert "一次至多打开 20 个仓库订阅链接" in decision.stderr
    assert "至多 20 个" in usage_text("0.0.0")


def test_inbox_cap_180(tmp_path):
    config = tmp_path / "cfg"
    assert post_instance_request(config, [REPO_A, REPO_B]) is True
    assert drain_instance_requests(config) == [(REPO_A, REPO_B)]
    assert post_instance_request(config, ["/tmp/a.txt"] * 180) is True
    assert post_instance_request(config, ["/tmp/a.txt"] * 181) is False


def _bridge():
    from src.backend.presentation.bridge import Bridge

    captured = []
    fake = SimpleNamespace(
        openImportGroupsRequested=SimpleNamespace(emit=captured.append),
        _validate_import_groups=lambda raw: Bridge._validate_import_groups(fake, raw),
        _open_import_url=lambda arg: Bridge._open_import_url(fake, arg),
    )
    fake._CLIPBOARD_GROUP_CAPS = Bridge._CLIPBOARD_GROUP_CAPS
    return Bridge, fake, captured


def test_bridge_repo_group_all_deduped_last(tmp_path):
    Bridge, fake, captured = _bridge()
    text = tmp_path / "a.txt"
    text.write_text("正文", encoding="utf-8")
    count = Bridge.request_open_import_files(fake, [REPO_A, str(text), REPO_B, REPO_A])
    assert count == 3
    assert captured[0][-1] == {"kind": "repo", "urls": [RAW_A, RAW_B]}
    assert captured[0][0]["kind"] == "text"


def test_validate_repo_group_cap_20_reclassifies():
    Bridge, fake, _captured = _bridge()
    urls = ["https://example.com/evil"] + [
        f"https://github.com/owner/repo{i}" for i in range(25)
    ]
    groups = Bridge._validate_import_groups(fake, [{"kind": "repo", "urls": urls}])
    assert len(groups[0][1]) == 20
    assert all(u.endswith("/ott-repo.json") for u in groups[0][1])


class _Reader:
    def __init__(self, text, urls=()):
        self._text = text
        self._urls = list(urls)

    def text(self):
        return self._text

    def urls(self):
        return self._urls


def _usecase(text, urls=()):
    uc = object.__new__(LoadTextUseCase)
    uc._clipboard_reader = _Reader(text, urls)
    return uc


def test_clipboard_multi_line_repos():
    uc = _usecase(f"{REPO_A}\n\n{REPO_B}\n{REPO_A}\n")
    assert uc.clipboard_repo_urls() == [RAW_A, RAW_B]
    assert uc.clipboard_repo_url() == RAW_A


def test_clipboard_mixed_text_not_repos():
    # 混有普通文字行整串仍是正文，不劫持粘贴载文。
    assert _usecase(f"{REPO_A}\n这是一段正文").clipboard_repo_urls() == []
    assert _usecase("普通正文").clipboard_repo_urls() == []
    # 文件复制优先（file:// 在场不认链接）。
    uc = _usecase(REPO_A, urls=["file:///tmp/a.txt"])
    assert uc.clipboard_repo_urls() == []


def test_bridge_clipboard_repo_urls_reclassifies_and_fallback():
    from src.backend.presentation.bridge import Bridge

    fake = SimpleNamespace(
        _text_adapter=SimpleNamespace(
            clipboard_repo_urls=lambda: [REPO_A, "随便一串", REPO_A, REPO_B]
        )
    )
    assert Bridge._clipboard_repo_urls(fake) == [RAW_A, RAW_B]
    fake._clipboard_repo_urls = lambda: Bridge._clipboard_repo_urls(fake)
    assert Bridge.clipboardRepoUrls(fake) == [RAW_A, RAW_B]
    # 旧适配器只有单串口径时回落单元素；毒化回包回 []。
    fake_old = SimpleNamespace(
        _text_adapter=SimpleNamespace(clipboard_repo_url=lambda: REPO_A)
    )
    assert Bridge._clipboard_repo_urls(fake_old) == [RAW_A]
    fake_bad = SimpleNamespace(
        _text_adapter=SimpleNamespace(clipboard_repo_urls=lambda: "不是列表")
    )
    assert Bridge._clipboard_repo_urls(fake_bad) == []


def test_qml_wiring():
    drop = (ROOT / "src/qml/upload/UploadDropArea.qml").read_text(encoding="utf-8")
    assert "signal repoDropped(var urls)" in drop
    assert "root.repoDropped(hit.urls)" in drop
    assert "function _repoUrls(drag)" in drop
    shell = (ROOT / "src/qml/shell/MainDropImport.qml").read_text(encoding="utf-8")
    assert '"repo": 20' in shell
    assert "root.routeRepos(group.urls)" in shell
    assert "function routeRepos(urls)" in shell
    paste = (ROOT / "src/qml/shell/MainPasteImport.qml").read_text(encoding="utf-8")
    assert "appBridge.clipboardRepoUrls()" in paste
    assert "root.dropImport.routeRepos(urls)" in paste
    dialog = (ROOT / "src/qml/hub/HubAddRepoDialog.qml").read_text(encoding="utf-8")
    assert "property var _urlQueue: []" in dialog
    assert "function _enqueueUrl(url)" in dialog
    assert "function _advanceUrlQueue()" in dialog
    assert "onClosed:" in dialog
    assert "root._enqueueUrl(url)" in dialog
