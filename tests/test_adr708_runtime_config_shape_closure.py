"""ADR-708：runtime_config 读回值域收口测试。

config.json 单字段毒化（手改/同步写坏）：strict_length "false"
经 bool() 反转、巨数 TTL/上限、十万字 URL、五千条列表、
default_key/label 容器、AiConfig/trust_state 容器直构崩。
"""

from src.backend.config.runtime_config import (
    AiConfig,
    OttConfig,
    RuntimeConfig,
    SourceRepoEntry,
    SourceReposConfig,
    UpdateConfig,
    WenlaiConfig,
)
from src.backend.config.text_source_config import TextSourceEntry

BIG = "x" * 100_000
HUGE = 10**30


def test_container_enums_do_not_crash():
    assert AiConfig(provider=["openai"]).provider == "deepseek"
    assert AiConfig(api_format={}).api_format == "openai_chat"
    entry = SourceRepoEntry(url="https://a.example", trust_state=["verified"])
    assert entry.trust_state == "unverified"


def test_ai_non_str_url_model_fall_back_to_provider_defaults():
    cfg = AiConfig(base_url=["https://x"], model={"m": 1})
    assert cfg.base_url == "https://api.deepseek.com"
    assert cfg.model == "deepseek-chat"
    assert len(AiConfig(base_url="https://" + BIG).base_url) == 4096


def test_strict_length_string_false_not_inverted():
    cfg = RuntimeConfig._from_dict({"wenlai": {"strict_length": "false"}})
    assert cfg.wenlai.strict_length is False
    cfg = RuntimeConfig._from_dict({"wenlai": {"strict_length": "true"}})
    assert cfg.wenlai.strict_length is True
    assert WenlaiConfig(strict_length="false").strict_length is False


def test_huge_numbers_clamped():
    cfg = RuntimeConfig._from_dict(
        {
            "ott": {"cache_ttl_seconds": HUGE, "max_content_bytes": HUGE},
            "update": {"check_interval_hours": HUGE},
            "text_session": {"small_file_threshold": HUGE},
            "typing_history_max_records": HUGE,
            "ai": {"timeout": 1e308, "max_chars": HUGE},
            "wenlai": {"length": HUGE, "user_id": HUGE},
            "weak_practice": {"seed": 10**5000},
        }
    )
    assert cfg.ott.cache_ttl_seconds == 31_536_000
    assert cfg.ott.max_content_bytes == 64 * 1024 * 1024
    assert cfg.update.check_interval_hours == 24 * 366
    assert cfg.text_session.small_file_threshold == 10**10
    assert cfg.typing_history_max_records == 100_000
    assert cfg.ai.timeout == 600.0
    assert cfg.ai.max_chars == 100_000
    assert cfg.wenlai.length == 1_000_000
    assert cfg.wenlai.user_id == 10**15
    assert cfg.weak_practice.seed == 2**63 - 1


def test_negative_history_max_clamped_to_update_domain():
    cfg = RuntimeConfig._from_dict({"typing_history_max_records": -5})
    assert cfg.typing_history_max_records == 100


def test_long_strings_and_lists_bounded():
    cfg = RuntimeConfig._from_dict(
        {
            "wenlai": {"base_url": "https://" + BIG, "username": BIG},
            "source_repos": [{"url": f"https://r{i}.example"} for i in range(5000)],
            "ott": {"route_mirrors": ["https://m.example/"] * 5000},
            "update": {"mirrors": ["https://m.example/"] * 5000},
            "blocked_content_hashes": ["h" * 64] * 20_000,
        }
    )
    assert len(cfg.wenlai.base_url) == 4096
    assert len(cfg.wenlai.username) == 512
    assert len(cfg.source_repos.repos) == 1000
    assert len(cfg.ott.route_mirrors) == 100
    assert len(cfg.update.mirrors) == 100
    assert len(cfg.blocked_content_hashes) == 10_000


def test_overlong_repo_url_dropped_not_truncated():
    entry = SourceRepoEntry(url="https://" + BIG, pinned_pubkey=BIG)
    assert entry.url == ""
    # 公钥截断保留（fail-closed），不清空降级
    assert len(entry.pinned_pubkey) == 4096


def test_text_source_containers_cleaned():
    cfg = RuntimeConfig._from_dict(
        {
            "default_text_source_key": ["a"],
            "text_sources": {"a": {"label": ["L"], "local_path": "/tmp/x"}},
        }
    )
    assert cfg.text_source_config.default_key == "a"
    assert cfg.text_source_config.sources["a"].label == "a"
    entry = TextSourceEntry(key=["k"], label={"l": 1}, local_path=["/tmp"])
    assert entry.key == "" and entry.label == "" and entry.local_path is None


def test_override_poison_dropped_and_clamped():
    cfg = RuntimeConfig._from_dict(
        {
            "source_refresh_overrides": {
                BIG: {"mode": "interval", "interval_seconds": 60},
                "ok.example": {"mode": "interval", "interval_seconds": HUGE},
                "bad.example": {"mode": ["interval"], "interval_seconds": 60},
            }
        }
    )
    assert cfg.source_refresh_overrides.overrides == {
        "ok.example": {"mode": "interval", "interval_seconds": 31_536_000}
    }


def test_repos_non_entry_filtered():
    cfg = SourceReposConfig(
        repos=[{"url": "https://a.example"}, SourceRepoEntry(url="https://b.example")]
    )
    assert [r.url for r in cfg.enabled_repos] == ["https://b.example"]


def test_bool_not_accepted_as_interval():
    assert UpdateConfig(check_interval_hours=True).check_interval_hours == 24
    entry = SourceRepoEntry(url="https://a.example", refresh_ttl_seconds=True)
    assert entry.refresh_ttl_seconds == 86400
    assert OttConfig(route_probe_ttl_seconds=HUGE).route_probe_ttl_seconds == 31_536_000


def test_legit_config_unchanged():
    cfg = RuntimeConfig._from_dict(
        {
            "wenlai": {"strict_length": True, "length": 500, "username": "u"},
            "ott": {"cache_ttl_seconds": 7200, "max_content_bytes": 2_097_152},
            "ai": {"provider": "openai", "timeout": 45.0, "max_chars": 800},
            "typing_history_max_records": 5000,
            "source_repos": [{"url": "https://r.example", "trust_state": "verified"}],
            "text_sources": {"a": {"label": "本地", "local_path": "/tmp/x"}},
            "default_text_source_key": "a",
        }
    )
    assert cfg.wenlai.strict_length is True and cfg.wenlai.length == 500
    assert cfg.ott.cache_ttl_seconds == 7200
    assert cfg.ott.max_content_bytes == 2_097_152
    assert cfg.ai.provider == "openai" and cfg.ai.timeout == 45.0
    assert cfg.ai.max_chars == 800
    assert cfg.typing_history_max_records == 5000
    assert cfg.source_repos.repos[0].trust_state == "verified"
    assert cfg.text_source_config.sources["a"].label == "本地"
    assert cfg.text_source_config.default_key == "a"
