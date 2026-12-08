"""ADR-549：三处近失叶模块剩余单点盲区目标测试收口。

缺口来源：全量 coverage（ADR-548 轮，hidden_files/coverage_adr548_src.txt）：
- infrastructure/network_errors.py 80%（10 句 / 2 缺失）：NetworkHttpStatusError
  的 __init__（13-14 行）未走过。
- application/gateways/local_article_gateway.py 80%（25 句 / 5 缺失）：
  get_article（15 行）/ load_content（18 行）/ resolve_article_path（33 行）/
  delete_article（36 行）/ rename_article（39 行）五个纯转发方法未走过。
- integration/ott_dsl.py 84%（81 句 / 11 缺失）：_run_regex 的子进程失败五路
  （134-135、137、140-141、143 行）、_regex_runner 的空结果一路（175 行）、
  _evaluate 的引擎错误转换一路（271-274 行）未走过。

生产代码一字未动。
"""

from __future__ import annotations

import subprocess
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.backend.application.gateways.local_article_gateway import LocalArticleGateway
from src.backend.infrastructure.network_errors import (
    CatalogServiceError,
    NetworkDecodeError,
    NetworkError,
    NetworkHttpStatusError,
    NetworkRequestError,
    NetworkTimeoutError,
    SubmitScoreError,
)
from src.backend.integration import ott_dsl as dsl_mod
from src.backend.integration.ott_dsl import (
    DslError,
    _evaluate,
    _regex_runner,
    _run_regex,
)
from src.backend.models.dto.local_article import LocalArticleCatalogItem
from src.backend.ott_sdk.dsl_engine import CallBudget


def _item() -> LocalArticleCatalogItem:
    return LocalArticleCatalogItem(
        article_id="article-1",
        title="长文",
        path="/tmp/article.txt",
        char_count=10,
        modified_timestamp=1.0,
    )


class TestNetworkErrors:
    def test_http_status_error_carries_status_and_message(self) -> None:
        err = NetworkHttpStatusError(404, "not found")
        assert err.status_code == 404
        assert str(err) == "not found"
        assert isinstance(err, NetworkError)

    def test_error_classes_are_network_errors(self) -> None:
        for cls in (
            NetworkTimeoutError,
            NetworkDecodeError,
            NetworkRequestError,
            CatalogServiceError,
        ):
            err = cls("boom")
            assert isinstance(err, NetworkError)
            assert str(err) == "boom"

    def test_submit_score_error_is_plain_exception(self) -> None:
        err = SubmitScoreError("submit failed")
        assert isinstance(err, Exception)
        assert not isinstance(err, NetworkError)
        assert str(err) == "submit failed"


class TestLocalArticleGateway:
    def test_get_article_delegates(self) -> None:
        repository = MagicMock()
        repository.get_article.return_value = _item()
        gateway = LocalArticleGateway(repository)

        assert gateway.get_article("article-1").title == "长文"
        repository.get_article.assert_called_once_with("article-1")

    def test_load_content_delegates(self) -> None:
        repository = MagicMock()
        repository.load_article_content.return_value = "正文内容"
        gateway = LocalArticleGateway(repository)

        assert gateway.load_content("article-1") == "正文内容"
        repository.load_article_content.assert_called_once_with("article-1")

    def test_resolve_article_path_delegates(self) -> None:
        repository = MagicMock()
        repository.resolve_article_path.return_value = "/tmp/article.txt"
        gateway = LocalArticleGateway(repository)

        assert gateway.resolve_article_path("article-1") == "/tmp/article.txt"
        repository.resolve_article_path.return_value = None
        assert gateway.resolve_article_path("missing") is None
        assert repository.resolve_article_path.call_count == 2

    def test_delete_article_delegates(self) -> None:
        repository = MagicMock()
        repository.delete_article.return_value = True
        gateway = LocalArticleGateway(repository)

        assert gateway.delete_article("article-1") is True
        repository.delete_article.return_value = False
        assert gateway.delete_article("gone") is False
        assert repository.delete_article.call_count == 2

    def test_rename_article_delegates(self) -> None:
        repository = MagicMock()
        repository.rename_article.return_value = True
        gateway = LocalArticleGateway(repository)

        assert gateway.rename_article("article-1", "新标题") is True
        repository.rename_article.assert_called_once_with("article-1", "新标题")


class TestRunRegexFailures:
    def test_timeout_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _raise(*args: object, **kwargs: object) -> None:
            raise subprocess.TimeoutExpired(cmd=["python"], timeout=1.0)

        monkeypatch.setattr(dsl_mod.subprocess, "run", _raise)
        assert _run_regex({"op": "match", "pattern": "a", "text": "a"}) is None

    def test_os_error_returns_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def _raise(*args: object, **kwargs: object) -> None:
            raise OSError("no such executable")

        monkeypatch.setattr(dsl_mod.subprocess, "run", _raise)
        assert _run_regex({"op": "match", "pattern": "a", "text": "a"}) is None

    def test_nonzero_returncode_returns_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            dsl_mod.subprocess,
            "run",
            lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=b""),
        )
        assert _run_regex({"op": "match", "pattern": "a", "text": "a"}) is None

    def test_invalid_json_stdout_returns_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            dsl_mod.subprocess,
            "run",
            lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"not json{"),
        )
        assert _run_regex({"op": "match", "pattern": "a", "text": "a"}) is None

    def test_non_dict_or_not_ok_returns_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            dsl_mod.subprocess,
            "run",
            lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"[1, 2]"),
        )
        assert _run_regex({"op": "match", "pattern": "a", "text": "a"}) is None
        monkeypatch.setattr(
            dsl_mod.subprocess,
            "run",
            lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout=b'{"ok": false}'
            ),
        )
        assert _run_regex({"op": "match", "pattern": "a", "text": "a"}) is None

    def test_ok_result_returns_dict(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            dsl_mod.subprocess,
            "run",
            lambda *args, **kwargs: SimpleNamespace(
                returncode=0, stdout=b'{"ok": true, "content": "x"}'
            ),
        )
        assert _run_regex({"op": "match", "pattern": "a", "text": "a"}) == {
            "ok": True,
            "content": "x",
        }


class TestRegexRunnerAndEvaluate:
    def test_regex_runner_none_result_returns_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(dsl_mod, "_run_regex", lambda payload: None)
        assert _regex_runner("a", "a", "match", "") is None

    def test_regex_runner_non_string_content_returns_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            dsl_mod, "_run_regex", lambda payload: {"ok": True, "content": 42}
        )
        assert _regex_runner("a", "a", "match", "") is None

    def test_evaluate_success_returns_value(self) -> None:
        assert _evaluate({"fn": "str", "args": [42]}, CallBudget()) == "42"

    def test_evaluate_engine_error_becomes_dsl_error(self) -> None:
        with pytest.raises(DslError):
            _evaluate({"fn": "evil", "args": []}, CallBudget())

    def test_evaluate_exhausted_budget_becomes_dsl_error(self) -> None:
        with pytest.raises(DslError):
            _evaluate({"fn": "str", "args": [42]}, CallBudget(max_calls=0))
