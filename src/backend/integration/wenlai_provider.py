from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from ..models.dto.wenlai_dto import (
    WenlaiCategory,
    WenlaiDifficulty,
    WenlaiLoginResult,
    WenlaiText,
)
from ..ports.wenlai_provider import WenlaiAuthRequiredError, WenlaiServiceError
from ..utils.safe_numbers import clamp_count, clamp_metric, finite_int

# ADR-703：远端字段有界口径（防毒化封顶，远高于合法体量）。
# 正文超限拒绝而非截断（截断会静默改写跟打文本与发文字数）；
# token 超限拒绝（截断必致鉴权失败且无从定位）；其余短字段
# 截断，列表只扫前 _MAX_ITEMS 条并按身份去重。
_MAX_CONTENT_CHARS = 1_000_000
_MAX_TOKEN_CHARS = 16_384
_MAX_FIELD_CHARS = 4_096
_MAX_NAME_CHARS = 256
_MAX_MESSAGE_CHARS = 512
_MAX_ITEMS = 1_000

if TYPE_CHECKING:
    from ..infrastructure.api_client import ApiClient


class WenlaiProvider:
    """晴发文 HTTP API 适配。"""

    _LABEL_TO_LEVEL = {"淼": 1, "水": 2, "易": 3, "普": 4, "难": 5, "虐": 6}

    def __init__(
        self,
        api_client: "ApiClient",
        base_url: str,
        token_provider: Callable[[], str],
    ) -> None:
        self._api_client = api_client
        self._base_url = base_url.rstrip("/")
        self._token_provider = token_provider

    def update_base_url(self, base_url: str) -> None:
        self._base_url = base_url.rstrip("/")

    def _url(self, path: str) -> str:
        if not path.startswith("/"):
            path = f"/{path}"
        return f"{self._base_url}{path}"

    def _auth_headers(self) -> dict[str, str]:
        token = self._token_provider()
        if not token:
            return {}
        return {"Authorization": f"Bearer {token}"}

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any] | None:
        url = self._url(path)
        return self._api_client.request(
            method,
            url,
            params=params,
            json=json,
            headers=headers,
        )

    @staticmethod
    def _parse_code(value: Any) -> int | None:
        """信封 code 归一（ADR-703）：int / 整值 float / 数字串
        认值；bool、容器、非数字串、超长数字串返回 None 表示
        「有 code 但不可解析」，与缺 code 区分（调用方判定）。"""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if abs(value) <= 10**9 else None
        if isinstance(value, float):
            return int(value) if value.is_integer() and abs(value) <= 10**9 else None
        if isinstance(value, str):
            text = value.strip()
            digits = text[1:] if text[:1] in "+-" else text
            if digits and len(digits) <= 10 and digits.isascii() and digits.isdigit():
                return int(text)
        return None

    def _data(self, response: dict[str, Any] | None) -> Any:
        if response is None:
            if self._api_client.last_error:
                raise self._api_client.last_error
            raise WenlaiServiceError("晴发文服务请求失败")
        # ADR-703 第二道防御：ApiClient 已保证 dict，替身/直调
        # 仍可能给非 dict，.get 抛 AttributeError 不可达用户。
        if not isinstance(response, dict):
            raise WenlaiServiceError("晴发文返回的数据格式错误")
        if "code" in response and response.get("code") is not None:
            code = self._parse_code(response.get("code"))
            if code == 401:
                raise WenlaiAuthRequiredError("请先在设置页登录晴发文")
            if code != 200:
                message = self._safe_str(response, "msg", _MAX_MESSAGE_CHARS) or (
                    self._safe_str(response, "message", _MAX_MESSAGE_CHARS)
                )
                raise WenlaiServiceError(message or "晴发文服务请求失败")
        return response.get("data", response)

    @staticmethod
    def _safe_int(data: dict[str, Any], *keys: str) -> int:
        # ADR-703：id/片号/计数统一钳 [0, MAX_SAFE_COUNT]，
        # 巨数/负数不再直达 QML 与落盘（0 = 未知既有口径）。
        for key in keys:
            value = data.get(key)
            if value is None:
                continue
            return clamp_count(finite_int(value, 0))
        return 0

    @staticmethod
    def _safe_float(data: dict[str, Any], key: str) -> float:
        return clamp_metric(data.get(key))

    @staticmethod
    def _safe_str(data: dict[str, Any], key: str, limit: int = _MAX_FIELD_CHARS) -> str:
        value = data.get(key)
        return value[:limit] if isinstance(value, str) else ""

    def login(self, username: str, password: str) -> WenlaiLoginResult:
        response = self._request(
            "POST",
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        data = self._data(response)
        if not isinstance(data, dict):
            raise WenlaiServiceError("晴发文登录响应格式错误")
        token = self._safe_str(data, "token", _MAX_TOKEN_CHARS + 1) or (
            self._safe_str(data, "accessToken", _MAX_TOKEN_CHARS + 1)
        )
        if not token:
            raise WenlaiServiceError("晴发文登录响应缺少 token")
        if len(token) > _MAX_TOKEN_CHARS:
            raise WenlaiServiceError("晴发文登录响应格式错误")
        parsed_username = self._safe_str(data, "username", _MAX_NAME_CHARS) or username
        display_name = self._safe_str(data, "displayName", _MAX_NAME_CHARS)
        return WenlaiLoginResult(
            token=token,
            user_id=self._safe_int(data, "userId", "id"),
            username=parsed_username,
            display_name=display_name,
        )

    def fetch_random_text(
        self,
        *,
        difficulty_level: int,
        length: int,
        strict_length: bool,
        category: str,
    ) -> WenlaiText:
        params: dict[str, Any] = {}
        if difficulty_level > 0:
            params["difficultyLevel"] = difficulty_level
        if length > 0:
            params["length"] = length
            params["strictLength"] = str(strict_length).lower()
        if category:
            params["category"] = category

        response = self._request(
            "GET",
            "/api/texts/random",
            params=params,
            headers=self._auth_headers(),
        )
        return self._parse_text(self._data(response))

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
        params: dict[str, Any] = {
            "bookId": book_id,
            "sortNum": sort_num,
            "direction": direction,
            "category": category or "wangwen",
        }
        if end_sort_num > 0:
            params["endSortNum"] = end_sort_num
        if end_chars:
            params["endChars"] = end_chars
        if start_chars:
            params["startChars"] = start_chars
        if length > 0:
            params["length"] = length
            params["strictLength"] = str(strict_length).lower()

        response = self._request(
            "GET",
            "/api/texts/adjacent",
            params=params,
            headers=self._auth_headers(),
        )
        return self._parse_text(self._data(response))

    def get_difficulties(self) -> list[WenlaiDifficulty]:
        response = self._request(
            "GET",
            "/api/segments/stats",
            headers=self._auth_headers(),
        )
        data = self._data(response)
        if isinstance(data, list):
            return self._parse_difficulty_list(data)
        if not isinstance(data, dict):
            return []

        level_stats = data.get("levelStats")
        if isinstance(level_stats, dict):
            # ADR-703：count 走 clamp_count——旧 int(count or 0)
            # 对字符串/容器/NaN/inf 抛错让难度面整体崩。
            result = [
                WenlaiDifficulty(
                    id=self._LABEL_TO_LEVEL.get(label, 0),
                    name=label,
                    count=clamp_count(count),
                )
                for label, count in level_stats.items()
                if self._LABEL_TO_LEVEL.get(label, 0) > 0
            ]
            return sorted(result, key=lambda item: item.id)

        return []

    def _parse_difficulty_list(self, items: list[Any]) -> list[WenlaiDifficulty]:
        result: list[WenlaiDifficulty] = []
        seen: set[int] = set()
        for item in items[:_MAX_ITEMS]:
            if not isinstance(item, dict):
                continue
            difficulty_id = self._safe_int(item, "id")
            if difficulty_id in seen:
                continue
            seen.add(difficulty_id)
            result.append(
                WenlaiDifficulty(
                    id=difficulty_id,
                    name=self._safe_str(item, "name", _MAX_NAME_CHARS),
                    count=self._safe_int(item, "count"),
                )
            )
        return sorted(result, key=lambda item: item.id)

    def get_categories(self) -> list[WenlaiCategory]:
        response = self._request(
            "GET",
            "/api/categories",
            headers=self._auth_headers(),
        )
        data = self._data(response)
        if not isinstance(data, list):
            return []
        result: list[WenlaiCategory] = []
        seen: set[str] = set()
        for item in data[:_MAX_ITEMS]:
            if not isinstance(item, dict):
                continue
            # ADR-703：isActive 的 0 / "false" / "0" 与 False
            # 同为停用（旧口径只认 False，停用分类照样入列）。
            active = item.get("isActive", True)
            if active is False or active == 0 and not isinstance(active, str):
                continue
            if isinstance(active, str) and active.strip().lower() in ("false", "0"):
                continue
            code = self._safe_str(item, "code", _MAX_NAME_CHARS)
            name = self._safe_str(item, "name", _MAX_NAME_CHARS)
            if code and code not in seen:
                seen.add(code)
                result.append(WenlaiCategory(code=code, name=name or code))
        return result

    def _parse_text(self, data: Any) -> WenlaiText:
        if not isinstance(data, dict):
            raise WenlaiServiceError("晴发文返回的数据格式错误")

        title = self._safe_str(data, "bookName") or self._safe_str(data, "name")
        if not title:
            title = "未知标题"
        title = title.split("#", 1)[0]

        raw_content = data.get("content")
        content = raw_content if isinstance(raw_content, str) else ""
        if not content:
            raise WenlaiServiceError("晴发文返回的文章内容为空")
        if len(content) > _MAX_CONTENT_CHARS:
            raise WenlaiServiceError("晴发文返回的文章内容过长")

        return WenlaiText(
            title=title,
            content=content,
            mark=self._safe_str(data, "mark"),
            book_id=self._safe_int(data, "bookId", "book_id"),
            sort_num=self._safe_int(data, "sortNum", "sort_num"),
            end_sort_num=self._safe_int(data, "endSortNum"),
            end_chars=self._safe_str(data, "endChars"),
            start_chars=self._safe_str(data, "startChars"),
            category=self._safe_str(data, "category"),
            difficulty_level=self._safe_int(data, "difficultyLevel"),
            difficulty_label=self._safe_str(data, "difficultyLabel"),
            difficulty_score=self._safe_float(data, "difficultyScore"),
        )
