"""ADR-851：Gitee/GitLab blob/tree 地址自动转 raw manifest。

ADR-850 只转 GitHub，并注明 Gitee 等托管的 raw 形态与默认
分支口径未实证。查证结论：Gitee raw 为
``gitee.com/{owner}/{repo}/raw/{branch}/{path}`` 且没有
HEAD 写法（须写分支名）；GitLab raw 为
``gitlab.com/{project}/-/raw/{ref}/{path}``，项目可嵌套
子组。两家主页/clone 形默认分支未知，不猜；只转带显式
ref 的 blob/tree 形。blob 形以 ott-repo.json 结尾、旧校验
会放行，但抓回的是 HTML 文件页，转换后才真能订阅。
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.backend.ott_sdk.normalize import normalize_repo_subscription_url as norm
from src.backend.presentation.adapters.registry_adapter import RegistryAdapter


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "https://gitee.com/chengzi_h/corpus/blob/master/ott-repo.json",
            "https://gitee.com/chengzi_h/corpus/raw/master/ott-repo.json",
        ),
        (
            "https://gitee.com/a/b/blob/v1.2/sub/dir/ott-repo.json",
            "https://gitee.com/a/b/raw/v1.2/sub/dir/ott-repo.json",
        ),
        (
            "http://gitee.com/a/b/tree/master",
            "https://gitee.com/a/b/raw/master/ott-repo.json",
        ),
        (
            "https://gitee.com/a/b/tree/dev/sub/",
            "https://gitee.com/a/b/raw/dev/sub/ott-repo.json",
        ),
        (
            "https://gitlab.com/group/proj/-/blob/main/ott-repo.json",
            "https://gitlab.com/group/proj/-/raw/main/ott-repo.json",
        ),
        (
            "https://gitlab.com/group/sub/proj/-/blob/main/sub/ott-repo.json"
            "?ref_type=heads#L3",
            "https://gitlab.com/group/sub/proj/-/raw/main/sub/ott-repo.json",
        ),
        (
            "https://gitlab.com/group/proj/-/tree/main",
            "https://gitlab.com/group/proj/-/raw/main/ott-repo.json",
        ),
        (
            "https://gitlab.com/group/proj/-/tree/v2/sub?ref_type=tags",
            "https://gitlab.com/group/proj/-/raw/v2/sub/ott-repo.json",
        ),
    ],
)
def test_blob_and_tree_forms_convert_to_raw(url, expected):
    assert norm(url) == expected


@pytest.mark.parametrize(
    "url",
    [
        # 主页/clone 默认分支未知，不猜 master/main。
        "https://gitee.com/a/b",
        "https://gitee.com/a/b.git",
        "git@gitee.com:a/b.git",
        "https://gitlab.com/group/proj",
        "git@gitlab.com:group/proj.git",
        # 非 manifest 文件、其他子页、自托管、带凭据/端口。
        "https://gitee.com/a/b/blob/master/README.md",
        "https://gitee.com/a/b/releases",
        "https://gitee.com/explore/b/blob/master/ott-repo.json",
        "https://gitlab.com/group/proj/-/blob/main/README.md",
        "https://gitlab.com/group/proj/-/merge_requests/1",
        "https://gitlab.com/group/proj/-/blob/main/ott-repo.json?plain=1",
        "https://gitlab.example.com/group/proj/-/blob/main/ott-repo.json",
        "https://user@gitee.com/a/b/blob/master/ott-repo.json",
        "https://gitee.com:8443/a/b/blob/master/ott-repo.json",
        "https://gitee.com/a/b/tree/../etc",
        "https://gitlab.com/group/proj/-/tree/../etc",
        # 已是 raw 形，原样。
        "https://gitee.com/a/b/raw/master/ott-repo.json",
        "https://gitlab.com/group/proj/-/raw/main/ott-repo.json",
    ],
)
def test_uncertain_forms_pass_through_unchanged(url):
    assert norm(url) == url


class _Pool:
    def __init__(self):
        self.started = []

    def start(self, worker):
        self.started.append(worker)


def _adapter(config):
    adapter = RegistryAdapter(MagicMock(), MagicMock(), runtime_config=config)
    adapter._thread_pool = _Pool()
    return adapter


def test_add_repo_stores_gitee_raw_identity():
    config = MagicMock()
    config.source_repos.repos = []
    adapter = _adapter(config)
    adapter.addRepo("https://gitee.com/a/b/blob/master/ott-repo.json")
    config.add_source_repo.assert_called_once()
    assert (
        config.add_source_repo.call_args[0][0]
        == "https://gitee.com/a/b/raw/master/ott-repo.json"
    )


def test_preview_uses_gitlab_raw_url():
    config = MagicMock()
    config.source_repos.repos = []
    adapter = _adapter(config)
    result = adapter.previewRepoManifest("https://gitlab.com/g/p/-/tree/main")
    assert result == {
        "url": "https://gitlab.com/g/p/-/raw/main/ott-repo.json",
        "pending": True,
    }


def test_qml_dialog_mirrors_gitee_gitlab_rules():
    code = Path("src/qml/hub/HubAddRepoDialog.qml").read_text(encoding="utf-8")
    assert "gitee\\.com" in code
    assert "gitlab\\.com" in code
    assert "Gitee/GitLab 文件页地址" in code
