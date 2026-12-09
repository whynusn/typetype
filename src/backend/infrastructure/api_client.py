from collections.abc import Mapping
from typing import Any
import time

import httpx

from ..utils.http_body import fetch_limited
from ..utils.logger import log_warning
from ..utils.safe_json import bounded_json_loads
from .network_errors import (
    NetworkDecodeError,
    NetworkError,
    NetworkRequestError,
    NetworkTimeoutError,
)


class ApiClient:
    """通用 HTTP 客户端，集中处理请求和异常。"""

    def __init__(self, timeout: float = 20.0):
        self._timeout = timeout
        timeout_config = httpx.Timeout(
            timeout=self._timeout, connect=min(self._timeout, 3.0)
        )
        self._client = httpx.Client(timeout=timeout_config, trust_env=False)
        self._last_error: NetworkError | None = None

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict[Any, Any] | None = None,
        json: dict[Any, Any] | None = None,
        data: dict[Any, Any] | None = None,
        files: Mapping[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any] | None:
        """
        发送通用 HTTP 请求并解析 JSON 响应。

        参数:
            method: HTTP 方法，如 GET/POST
            url: 请求地址
            params: 查询参数
            json: JSON 请求体
            data: 表单请求体
            headers: 请求头

        返回:
            解析后的 JSON 字典；失败时返回 None
        """
        started_at = time.perf_counter()
        try:
            # ADR-663：JSON 响应流式上限 8 MiB（晴发文/AI 正常体量
            # 远小于此），超限按解码失败吸收。
            response = fetch_limited(
                self._client,
                method,
                url,
                8 * 1024 * 1024,
                request_style=True,
                params=params,
                json=json,
                data=data,
                files=files,
                headers=headers,
            )
            result = bounded_json_loads(response.content)
            self.clear_last_error()
            return result
        except httpx.TimeoutException as e:
            self._last_error = NetworkTimeoutError(str(e))
        except httpx.RequestError as e:
            self._last_error = NetworkRequestError(str(e))
        except ValueError as e:
            self._last_error = NetworkDecodeError(str(e))
        except Exception as e:
            self._last_error = NetworkError(str(e))

        elapsed_ms = int((time.perf_counter() - started_at) * 1000)
        log_warning(
            "请求发生错误: "
            f"{method.upper()} {url} params={params or {}} "
            f"elapsed={elapsed_ms}ms error={self._last_error}"
        )
        return None

    @property
    def last_error(self) -> NetworkError | None:
        """返回最近一次请求错误，成功请求后会清空。"""
        return self._last_error

    def clear_last_error(self) -> None:
        """清除最近一次请求错误。"""
        self._last_error = None

    def stream(
        self,
        url: str,
        *,
        json: dict[str, str | int | float | bool | dict | list] | None = None,
        headers: dict[str, str] | None = None,
    ):
        """SSE 流式请求，逐行 yield data 行内容。

        用于 LLM 流式生成等场景。调用方负责解析每行 JSON。
        """
        try:
            with self._client.stream(
                "POST", url, json=json, headers=headers
            ) as response:
                response.raise_for_status()
                # ADR-663：SSE 总量上限 8 MiB，防无限流拖死生成线程。
                total = 0
                for line in response.iter_lines():
                    total += len(line)
                    if total > 8 * 1024 * 1024:
                        raise AiStreamError("AI 流式响应超限")
                    if line.startswith("data: "):
                        payload = line[6:]
                        if payload.strip() == "[DONE]":
                            break
                        yield payload
            self.clear_last_error()
        except httpx.TimeoutException as e:
            self._last_error = NetworkTimeoutError(str(e))
            raise AiStreamError(str(e)) from e
        except httpx.RequestError as e:
            self._last_error = NetworkRequestError(str(e))
            raise AiStreamError(str(e)) from e
        except Exception as e:
            if not isinstance(e, AiStreamError):
                self._last_error = NetworkError(str(e))
                raise AiStreamError(str(e)) from e
            raise

    def close(self) -> None:
        """关闭 HTTP 客户端并释放连接资源。"""
        self._client.close()


class AiStreamError(Exception):
    """AI 流式请求错误。"""
