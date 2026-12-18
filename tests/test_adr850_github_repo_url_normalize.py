"""ADR-850：GitHub 仓库主页/clone/blob 地址自动转 raw manifest。

此前添加订阅只认以 ott-repo.json 结尾的地址，从浏览器复制的
仓库主页地址被拒并反问「是不是仓库主页地址」。能确定性转换
的形态直接转（主页/clone 用 HEAD 解析默认分支，blob/tree
保留显式 ref），转换结果为 raw 形，jsDelivr 降级与 tag
钉扎随之可用；形态不确定的一律原样交既有校验拒绝。
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.backend.ott_sdk.normalize import normalize_repo_subscription_url as norm
from src.backend.presentation.adapters.registry_adapter import RegistryAdapter

RAW = "https://raw.githubusercontent.com/whynusn/ott-source-hub/HEAD/ott-repo.json"


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/whynusn/ott-source-hub",
        "https://github.com/whynusn/ott-source-hub/",
        "https://github.com/whynusn/ott-source-hub.git",
        "http://www.github.com/whynusn/ott-source-hub?tab=readme#readme",
        "git@github.com:whynusn/ott-source-hub.git",
        "git@github.com:whynusn/ott-source-hub",
        "ssh://git@github.com/whynusn/ott-source-hub.git",
    ],
)
def test_homepage_and_clone_forms_normalize_to_head_raw(url):
    assert norm(url) == RAW


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://github.com/a/b/blob/main/ott-repo.json",
            "https://raw.githubusercontent.com/a/b/main/ott-repo.json",
        ),
        (
            "https://github.com/a/b/blob/v1.2/sub/dir/ott-repo.json",
            "https://raw.githubusercontent.com/a/b/v1.2/sub/dir/ott-repo.json",
        ),
        (
            "https://github.com/a/b/tree/dev",
            "https://raw.githubusercontent.com/a/b/dev/ott-repo.json",
        ),
        (
            "https://github.com/a/b/tree/dev/sub",
            "https://raw.githubusercontent.com/a/b/dev/sub/ott-repo.json",
        ),
    ],
)
def test_blob_and_tree_forms_keep_ref(url, expected):
    assert norm(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/ott-repo.json",
        "https://raw.githubusercontent.com/a/b/main/ott-repo.json",
        "https://github.com/a",
        "https://github.com/a/b/releases",
        "https://github.com/a/b/issues/1",
        "https://github.com/settings/profile",
        "https://github.com/login/oauth",
        "https://github.com/a/b/blob/main/README.md",
        "https://github.com/a/b/blob/main/ott-repo.json?plain=1",
        "https://github.com/-bad/b",
        "https://github.com/a/..",
        "https://github.com/a/b/tree/../etc",
        "https://user@github.com/a/b",
        "https://github.com:8443/a/b",
        "git@gitlab.com:a/b.git",
        "file:///home/u/repo/ott-repo.json",
        "",
        "not a url",
    ],
)
def test_uncertain_forms_pass_through_unchanged(url):
    assert norm(url) == url


def test_non_string_and_huge_inputs_do_not_crash():
    assert norm(None) == ""
    assert norm(123) == ""
    huge = "https://github.com/" + "a" * 5000
    assert norm(huge) == huge


class _Pool:
    def __init__(self):
        self.started = []

    def start(self, worker):
        self.started.append(worker)


def _adapter(config):
    adapter = RegistryAdapter(MagicMock(), MagicMock(), runtime_config=config)
    adapter._thread_pool = _Pool()
    return adapter


def test_add_repo_stores_normalized_identity():
    config = MagicMock()
    config.source_repos.repos = []
    adapter = _adapter(config)
    adapter.addRepo("https://github.com/whynusn/ott-source-hub")
    config.add_source_repo.assert_called_once()
    assert config.add_source_repo.call_args[0][0] == RAW


def test_preview_uses_normalized_url():
    config = MagicMock()
    config.source_repos.repos = []
    adapter = _adapter(config)
    result = adapter.previewRepoManifest("git@github.com:whynusn/ott-source-hub.git")
    assert result == {"url": RAW, "pending": True}


def test_qml_dialog_normalizes_before_validate_submit_preview():
    code = Path("src/qml/hub/HubAddRepoDialog.qml").read_text(encoding="utf-8")
    assert "function _normalizeRepoUrl(u) {" in code
    assert "root._normalizeRepoUrl(addRepoUrlField.text.trim())" in code
    assert "或 GitHub 仓库主页地址" in code
    assert "是不是仓库主页地址" not in code
