from collections.abc import Mapping
from typing import Any
import time

import httpx

from ..utils.http_body import FetchDeadline, deadline_chunks, fetch_limited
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
                # ADR-666：生成型面总时长按配置空闲超时放宽
                # （默认 ai 30s→120s、晴发文 20s→80s），滴流
                # 仍有界；FetchDeadlineError 是 TimeoutException
                # 子类，下方超时分类不变。
                deadline_s=max(60.0, 4.0 * self._timeout),
                params=params,
                json=json,
                data=data,
                files=files,
                headers=headers,
            )
            result = bounded_json_loads(response.content)
            # ADR-703：契约是 dict | None。远端返回 JSON 数组/
            # 字符串/数字/布尔/null 时原样返回会让调用方 .get
            # 抛 AttributeError（晴发文 _data 实测）；非对象
            # 一律按解码失败吸收，last_error 供调用方上抛。
            if not isinstance(result, dict):
                raise ValueError("响应不是 JSON 对象")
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
        # ADR-666：SSE 总时长预算（默认 300s）；空闲超时
        # 收紧到剩余内，逐行检查，滴流不能无限占用生成线程。
        deadline = FetchDeadline(max(300.0, 4.0 * self._timeout))
        stream_kwargs: dict[str, object] = {"json": json, "headers": headers}
        if type(self._client) is httpx.Client:
            stream_kwargs["timeout"] = deadline.capped_timeout(self._client.timeout)
        try:
            with self._client.stream("POST", url, **stream_kwargs) as response:
                response.raise_for_status()
                # ADR-663：SSE 总量上限 8 MiB，防无限流拖死生成线程。
                # ADR-666：不用 iter_lines——LineDecoder 攒满整行
                # 才 yield，无换行滴流下 deadline 检查跑不到；
                # iter_text 逐原始块 yield，自行切行（\r\n/\n，
                # 行尾 \r 剥离），半行缓冲受总量上限约束。
                total = 0
                buffer = ""
                done = False
                # 测试替身只有 iter_lines：补换行后走同一拆行
                # 逻辑（生产恒为真实 Response 的 iter_text）。
                texts = (
                    response.iter_text()
                    if type(response) is httpx.Response
                    else (line + "\n" for line in response.iter_lines())
                )
                for text in deadline_chunks(texts, deadline):
                    total += len(text)
                    if total > 8 * 1024 * 1024:
                        raise AiStreamError("AI 流式响应超限")
                    buffer += text
                    while "\n" in buffer:
                        line, buffer = buffer.split("\n", 1)
                        line = line.rstrip("\r")
                        if line.startswith("data: "):
                            payload = line[6:]
                            if payload.strip() == "[DONE]":
                                done = True
                                break
                            yield payload
                    if done:
                        break
                if not done and buffer.rstrip("\r").startswith("data: "):
                    payload = buffer.rstrip("\r")[6:]
                    if payload.strip() != "[DONE]":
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
