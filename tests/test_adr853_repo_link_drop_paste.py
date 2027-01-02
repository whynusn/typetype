"""拖入/粘贴仓库链接进添加订阅（ADR-853）。

ADR-850/851 让添加订阅对话框认仓库主页/clone/blob/tree
地址，拖放线（ADR-841–848）与粘贴线（ADR-849/852）让文件
与纯文本任意页进窗；剩的对称缺口是仓库链接本身：浏览器
把 GitHub 仓库主页拖到窗口上被拒（uri-list 非 file），
复制链接任意页 Ctrl+V 不是把地址当正文打就是毫无反应。
本轮整串可订阅的仓库/manifest 地址拖入或粘贴，进添加
订阅对话框预填 + 自动预览（不自动订阅）；判定口径单点在
ott_sdk.classify_repo_subscription_url。
"""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from src.backend.application.usecases.load_text_usecase import LoadTextUseCase
from src.backend.ott_sdk.normalize import classify_repo_subscription_url

ROOT = Path(__file__).resolve().parents[1]

REPO_HOME = "https://github.com/whynusn/open-typing-texts"
REPO_RAW = (
    "https://raw.githubusercontent.com/whynusn/open-typing-texts/HEAD/ott-repo.json"
)


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


# ------------------------------------------------------------------
# classify_repo_subscription_url
# ------------------------------------------------------------------


def test_classify_repo_shapes_normalize():
    assert classify_repo_subscription_url(REPO_HOME) == REPO_RAW
    assert classify_repo_subscription_url(REPO_HOME + ".git") == REPO_RAW
    assert (
        classify_repo_subscription_url("git@github.com:whynusn/typetype.git")
        == "https://raw.githubusercontent.com/whynusn/typetype/HEAD/ott-repo.json"
    )
    assert (
        classify_repo_subscription_url(
            "https://gitee.com/owner/repo/blob/main/ott-repo.json"
        )
        == "https://gitee.com/owner/repo/raw/main/ott-repo.json"
    )
    assert (
        classify_repo_subscription_url("https://gitlab.com/group/sub/repo/-/tree/main")
        == "https://gitlab.com/group/sub/repo/-/raw/main/ott-repo.json"
    )


def test_classify_manifest_forms_pass_through():
    assert classify_repo_subscription_url(REPO_RAW) == REPO_RAW
    assert (
        classify_repo_subscription_url("https://example.com/texts/ott-repo.json")
        == "https://example.com/texts/ott-repo.json"
    )
    # 尾斜杠去掉，与对话框校验 rstrip("/") 同口径。
    assert (
        classify_repo_subscription_url("https://example.com/ott-repo.json/")
        == "https://example.com/ott-repo.json"
    )
    assert (
        classify_repo_subscription_url("file:///home/u/repo/ott-repo.json")
        == "file:///home/u/repo/ott-repo.json"
    )
    # 前后空白（复制常带换行）先去掉。
    assert classify_repo_subscription_url(f"  {REPO_HOME}\n") == REPO_RAW


def test_classify_rejects_non_subscription_text():
    # 普通链接/图片/仓库子页不冒充订阅意图。
    assert classify_repo_subscription_url("https://example.com/page") == ""
    assert classify_repo_subscription_url("https://example.com/a.png") == ""
    assert classify_repo_subscription_url(REPO_HOME + "/issues") == ""
    assert classify_repo_subscription_url("https://github.com/explore") == ""
    # 正文里夹链接：整串判定，串内空白不认。
    assert classify_repo_subscription_url(f"看这个 {REPO_HOME} 很好") == ""
    assert classify_repo_subscription_url(f"{REPO_HOME} {REPO_HOME}") == ""
    # 无主机段的 manifest 形与对话框同口径拒绝。
    assert classify_repo_subscription_url("https://ott-repo.json") == ""
    assert classify_repo_subscription_url("") == ""
    assert classify_repo_subscription_url(None) == ""
    assert classify_repo_subscription_url(123) == ""
    assert classify_repo_subscription_url("x" * 5000) == ""


# ------------------------------------------------------------------
# 用例层剪贴板判定
# ------------------------------------------------------------------


class FakeClipboard:
    def __init__(self, text="", urls=None):
        self._text = text
        self._urls = urls

    def text(self):
        return self._text

    def urls(self):
        return self._urls


def _repo_url(text="", urls=None):
    usecase = LoadTextUseCase(
        text_gateway=None,
        clipboard_reader=FakeClipboard(text=text, urls=urls),
    )
    return usecase.clipboard_repo_url()


def test_clipboard_repo_url_recognizes_link():
    assert _repo_url(text=REPO_HOME) == REPO_RAW
    assert _repo_url(text="一段正文") == ""


def test_clipboard_repo_url_file_copy_wins():
    # 文件管理器复制时 text/plain 往往是路径串，文件优先。
    assert _repo_url(text=REPO_HOME, urls=["file:///tmp/a.txt"]) == ""


def test_clipboard_repo_url_poisoned_reader():
    class Boom:
        def text(self):
            raise RuntimeError("boom")

        def urls(self):
            return None

    usecase = LoadTextUseCase(text_gateway=None, clipboard_reader=Boom())
    assert usecase.clipboard_repo_url() == ""


# ------------------------------------------------------------------
# 桥接槽/信号/分流
# ------------------------------------------------------------------


def _bridge(repo_result="", classify_result=("", [])):
    from src.backend.presentation.bridge import Bridge

    bridge = Bridge.__new__(Bridge)
    # QObject 未初始化时信号不可用，裸实例以记录器替信号。
    bridge.clipboardImportRequested = SimpleNamespace(
        emitted=[],
        emit=lambda k, u: bridge.clipboardImportRequested.emitted.append((k, u)),
    )
    bridge.openAddRepoRequested = SimpleNamespace(
        emitted=[],
        emit=lambda u: bridge.openAddRepoRequested.emitted.append(u),
    )
    bridge._text_adapter = SimpleNamespace(
        clipboard_import_files=lambda: classify_result,
        clipboard_repo_url=lambda: repo_result,
        loadTextFromClipboard=MagicMock(),
    )
    bridge._load_clipboard_like_text = MagicMock()
    return bridge


def test_bridge_classify_and_request_slots():
    bridge = _bridge()
    assert bridge.classifyRepoUrl(REPO_HOME) == REPO_RAW
    assert bridge.classifyRepoUrl("https://example.com/") == ""
    bridge.requestOpenAddRepo(REPO_HOME)
    assert bridge.openAddRepoRequested.emitted == [REPO_RAW]
    # 不认的地址不发信号，不弹空对话框。
    bridge.requestOpenAddRepo("https://example.com/page")
    assert bridge.openAddRepoRequested.emitted == [REPO_RAW]


def test_bridge_clipboard_repo_url_reclassifies_poison():
    # 毒化适配器回任意串，桥接再分类一次才放行。
    assert _bridge(repo_result=REPO_HOME).clipboardRepoUrl() == REPO_RAW
    assert _bridge(repo_result="随便一串").clipboardRepoUrl() == ""
    assert _bridge(repo_result=None).clipboardRepoUrl() == ""


def test_load_text_from_clipboard_diverts_repo_link():
    bridge = _bridge(repo_result=REPO_RAW)
    bridge.loadTextFromClipboard()
    assert bridge.clipboardImportRequested.emitted == [("repo", [REPO_RAW])]
    bridge._load_clipboard_like_text.assert_not_called()


def test_load_text_from_clipboard_plain_text_unchanged():
    bridge = _bridge(repo_result="")
    bridge.loadTextFromClipboard()
    assert bridge.clipboardImportRequested.emitted == []
    bridge._load_clipboard_like_text.assert_called_once()


def test_load_text_from_clipboard_file_still_first():
    # 字体文件与仓库链接同在剪贴板时文件分流优先（ADR-852）。
    bridge = _bridge(
        repo_result=REPO_RAW,
        classify_result=("font", ["file:///tmp/a.ttf"]),
    )
    bridge.loadTextFromClipboard()
    assert bridge.clipboardImportRequested.emitted == [("font", ["file:///tmp/a.ttf"])]


# ------------------------------------------------------------------
# QML 接线静态契约
# ------------------------------------------------------------------


def test_drop_area_repo_kind_contract():
    drop = _read("src/qml/upload/UploadDropArea.qml")
    assert "signal repoDropped(var urls)" in drop  # ADR-864 多链接
    assert "appBridge.classifyRepoUrl" in drop
    assert 'kind: "repo"' in drop
    assert "root.repoDropped(hit.urls)" in drop
    assert "ic_fluent_library_20_regular" in drop


def test_drop_import_route_repo_contract():
    shell = _read("src/qml/shell/MainDropImport.qml")
    assert "function routeRepo(url)" in shell
    assert "onRepoDropped" in shell
    assert "TextLoadHubPage.qml" in shell
    assert "appBridge.requestOpenAddRepo(urls[i])" in shell  # ADR-864 逐个


def test_paste_import_repo_contract():
    shell = _read("src/qml/shell/MainPasteImport.qml")
    assert 'kind === "repo"' in shell
    assert "routeRepo" in shell
    assert "appBridge.clipboardRepoUrl()" in shell


def test_add_repo_dialog_prefill_contract():
    dialog = _read("src/qml/hub/HubAddRepoDialog.qml")
    assert "function openWithUrl(url)" in dialog
    assert "function _startPreview()" in dialog
    assert "function onOpenAddRepoRequested(url)" in dialog
    assert "root.openWithUrl(url)" in dialog
    # 预览按钮与预填自动预览共用同一入口，不留两份派发。
    assert "onClicked: root._startPreview()" in dialog
    assert dialog.count("previewRepoManifest(") == 1
