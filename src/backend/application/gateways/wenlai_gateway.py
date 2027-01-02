from ...config.runtime_config import RuntimeConfig, WenlaiConfig
from ...models.dto.wenlai_dto import (
    WenlaiCategory,
    WenlaiDifficulty,
    WenlaiLoginResult,
    WenlaiText,
)
from ...ports.token_store import TokenStore
from ...ports.wenlai_provider import WenlaiProvider
from ...utils.logger import log_warning
from ...utils.safe_numbers import (
    clamp_integral,
    clean_bounded_text,
    is_valid_identity_text,
)

# ADR-719：界限与 WenlaiConfig 值域 / wenlai adapter（ADR-718）
# 对齐——凭据与 fetch 参数校验在派发 provider 之前，update_config
# 任一字段毒化整包拒绝（不先改内存配置再崩、不落盘），登录回包
# 清洗后才进密钥环/config，bool 只认真 bool。
_MAX_URL_CHARS = 4096
_MAX_LABEL_CHARS = 512
_MAX_PASSWORD_CHARS = 4096
_MAX_TOKEN_CHARS = 8192
_MAX_LENGTH = 1_000_000
_MAX_DIFFICULTY = 1000
_MAX_USER_ID = 10**15


def _valid_category(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) <= _MAX_LABEL_CHARS
        and "\x00" not in value
    )


def _clean_fetch_params(
    difficulty_level: object, length: object, strict_length: object, category: object
) -> tuple[int, int, bool, str] | None:
    difficulty = clamp_integral(difficulty_level, 0, _MAX_DIFFICULTY, -1)
    clean_length = clamp_integral(length, 0, _MAX_LENGTH, -1)
    if difficulty < 0 or clean_length < 0:
        return None
    if not isinstance(strict_length, bool) or not _valid_category(category):
        return None
    return difficulty, clean_length, strict_length, category  # type: ignore[return-value]


class WenlaiGateway:
    """晴发文应用层网关。"""

    TOKEN_KEY = "wenlai_user"

    def __init__(
        self,
        runtime_config: RuntimeConfig,
        provider: WenlaiProvider,
        token_store: TokenStore,
    ) -> None:
        self._runtime_config = runtime_config
        self._provider = provider
        self._token_store = token_store

    @property
    def config(self) -> WenlaiConfig:
        return self._runtime_config.wenlai

    def is_logged_in(self) -> bool:
        token = self._token_store.get_token(self.TOKEN_KEY)
        username = getattr(self.config, "username", "")
        return bool(
            is_valid_identity_text(token, _MAX_TOKEN_CHARS)
            and isinstance(username, str)
            and username
        )

    def login(self, username: str, password: str) -> WenlaiLoginResult:
        if not is_valid_identity_text(
            username, _MAX_LABEL_CHARS
        ) or not is_valid_identity_text(password, _MAX_PASSWORD_CHARS):
            raise ValueError("invalid wenlai credentials")
        result = self._provider.login(username, password)
        token = getattr(result, "token", None)
        if not is_valid_identity_text(token, _MAX_TOKEN_CHARS):
            raise ValueError("invalid wenlai login result")
        clean = WenlaiLoginResult(
            token=token,
            user_id=clamp_integral(
                getattr(result, "user_id", 0), -_MAX_USER_ID, _MAX_USER_ID, 0
            ),
            username=clean_bounded_text(
                getattr(result, "username", ""), _MAX_LABEL_CHARS
            ),
            display_name=clean_bounded_text(
                getattr(result, "display_name", ""), _MAX_LABEL_CHARS
            ),
        )
        if self._token_store.save_token(self.TOKEN_KEY, clean.token) is False:
            # ADR-674：登录本身成功、会话内有效，但 token 未持久化，
            # 重启后需重新登录——留痕，不假装已保存。
            log_warning("晴发文 token 未能持久化到密钥环，重启后需重新登录")
        self._runtime_config.update_wenlai_user(
            username=clean.username,
            display_name=clean.display_name,
            user_id=clean.user_id,
        )
        return clean

    def logout(self) -> None:
        try:
            if self._token_store.delete_token(self.TOKEN_KEY) is False:
                # ADR-674：会话内已登出，但密钥环旧 token 未清掉，
                # 重启后可能复活——留痕。
                log_warning("退出晴发文登录时密钥环 token 未能清除，重启后可能复活")
        except Exception as e:
            log_warning(f"退出晴发文登录时清除 token 失败: {e}")
        self._runtime_config.clear_wenlai_user()

    def update_config(
        self,
        *,
        base_url: str | None = None,
        length: int | None = None,
        difficulty_level: int | None = None,
        category: str | None = None,
        segment_mode: str | None = None,
        strict_length: bool | None = None,
    ) -> None:
        clean_length = (
            None if length is None else clamp_integral(length, 0, _MAX_LENGTH, -1)
        )
        clean_difficulty = (
            None
            if difficulty_level is None
            else clamp_integral(difficulty_level, 0, _MAX_DIFFICULTY, -1)
        )
        if (
            (
                base_url is not None
                and not is_valid_identity_text(base_url, _MAX_URL_CHARS)
            )
            or (clean_length is not None and clean_length < 0)
            or (clean_difficulty is not None and clean_difficulty < 0)
            or (category is not None and not _valid_category(category))
            or (segment_mode is not None and segment_mode not in ("manual", "auto"))
            or (strict_length is not None and not isinstance(strict_length, bool))
        ):
            return
        self._runtime_config.update_wenlai_config(
            base_url=base_url,
            length=clean_length,
            difficulty_level=clean_difficulty,
            category=category,
            segment_mode=segment_mode,
            strict_length=strict_length,
        )
        self._provider.update_base_url(self.config.base_url)

    def fetch_random_text(
        self,
        *,
        difficulty_level: int,
        length: int,
        strict_length: bool,
        category: str,
    ) -> WenlaiText:
        params = _clean_fetch_params(difficulty_level, length, strict_length, category)
        if params is None:
            raise ValueError("invalid wenlai fetch params")
        difficulty, clean_length, strict, clean_category = params
        return self._provider.fetch_random_text(
            difficulty_level=difficulty,
            length=clean_length,
            strict_length=strict,
            category=clean_category,
        )

    def fetch_adjacent_text(
        self,
        *,
        book_id: int,
        sort_num: int,
        direction: str,
        category: str,
        end_sort_num: int,
        end_chars: str,
        start_chars: str,
        length: int,
        strict_length: bool,
    ) -> WenlaiText:
        params = _clean_fetch_params(0, length, strict_length, category)
        clean_book = clamp_integral(book_id, 0, _MAX_USER_ID, -1)
        clean_sort = clamp_integral(sort_num, 0, _MAX_USER_ID, -1)
        clean_end_sort = clamp_integral(end_sort_num, 0, _MAX_USER_ID, -1)
        if (
            params is None
            or clean_book < 0
            or clean_sort < 0
            or clean_end_sort < 0
            or direction not in {"next", "prev"}
            or not _valid_category(end_chars)
            or not _valid_category(start_chars)
        ):
            raise ValueError("invalid wenlai fetch params")
        _, clean_length, strict, clean_category = params
        return self._provider.fetch_adjacent_text(
            book_id=clean_book,
            sort_num=clean_sort,
            direction=direction,
            category=clean_category,
            end_sort_num=clean_end_sort,
            end_chars=end_chars,
            start_chars=start_chars,
            length=clean_length,
            strict_length=strict,
        )

    def get_difficulties(self) -> list[WenlaiDifficulty]:
        result = self._provider.get_difficulties()
        return result if isinstance(result, list) else []

    def get_categories(self) -> list[WenlaiCategory]:
        result = self._provider.get_categories()
        return result if isinstance(result, list) else []
