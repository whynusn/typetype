"""全局异常处理器（ADR-638 错误文案统一治理）。

将基础设施层异常（网络错误等）转换为用户友好的提示消息。
类似于 Spring Boot 的 @ControllerAdvice / @RestControllerAdvice。

口径：
- 已知异常类型按 isinstance 判定（子类同款），映射为人话；
- 未知异常只保留含中文的用户向文案，并脱敏（URL 只留
  scheme://host、密钥赋值打码、家目录折叠、超长截断）；
- 纯英文/空文案一律回退到通用文案——英文原文多为内部
  校验/库异常，直显只会把行话、路径与服务端响应体推给用户。
  调用方的前缀（如「快照校验失败：」）已说明失败的是什么。

使用方式：
    from src.backend.application.exception_handler import GlobalExceptionHandler
    msg = GlobalExceptionHandler.handle(exception)
"""

import json
import re
from urllib.parse import urlparse

from ..infrastructure.network_errors import (
    CatalogServiceError,
    NetworkDecodeError,
    NetworkError,
    NetworkHttpStatusError,
    NetworkRequestError,
    NetworkTimeoutError,
    SubmitScoreError,
)

_DEFAULT_FALLBACK = "操作未完成，请稍后重试"
_MAX_MESSAGE_LEN = 160

# 顺序即优先级：子类在父类之前（NetworkTimeoutError 先于
# NetworkError、FileNotFoundError 先于 OSError）。
_EXCEPTION_MESSAGE_MAP: tuple[tuple[type[Exception], str], ...] = (
    (NetworkTimeoutError, "网络连接超时，请检查网络后重试"),
    (NetworkRequestError, "网络请求失败，请检查网络连接"),
    (NetworkDecodeError, "服务器响应异常，请稍后重试"),
    (SubmitScoreError, "提交成绩失败，请稍后重试"),
    (CatalogServiceError, "文本库服务异常，请稍后重试"),
    (NetworkError, "网络请求失败，请检查网络连接"),
    (FileNotFoundError, "文件不存在或已被移动"),
    (PermissionError, "没有权限访问该文件"),
    (IsADirectoryError, "所选路径是文件夹，不是文件"),
    (NotADirectoryError, "文件路径不正确"),
    (json.JSONDecodeError, "文件内容损坏或格式不正确"),
    (UnicodeDecodeError, "文件内容损坏或格式不正确"),
    (TimeoutError, "操作超时，请稍后重试"),
    (ConnectionError, "网络连接失败，请检查网络连接"),
    (KeyError, "数据不完整，无法继续"),
    (OSError, "文件读取失败，请检查文件是否存在"),
)

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_URL_RE = re.compile(r"https?://[^\s'\"）)]+")
_SECRET_ASSIGN_RE = re.compile(
    r"(?i)\b(token|api[_-]?key|password|passwd|secret|authorization)"
    r"(\s*[:=]\s*)\S+"
)
_BEARER_RE = re.compile(r"(?i)\bBearer\s+\S+")
_LONG_TOKEN_RE = re.compile(r"\b[A-Za-z0-9+/=_-]{32,}\b")
_ERRNO_RE = re.compile(r"\[Errno\s+\d+\]\s*")
_HOME_RE = re.compile(r"(?:/home|/Users)/[^/\s'\"]+/")
_WHITESPACE_RE = re.compile(r"\s+")


def _redact_url(match: re.Match[str]) -> str:
    try:
        parsed = urlparse(match.group(0))
    except ValueError:
        return "<链接>"
    if not parsed.scheme or not parsed.hostname:
        return "<链接>"
    return f"{parsed.scheme}://{parsed.hostname}"


class GlobalExceptionHandler:
    """全局异常处理器。"""

    @staticmethod
    def sanitize_message(message: str, fallback: str = _DEFAULT_FALLBACK) -> str:
        """净化一条已成文的失败文案（字符串型 error_message 同口径）。"""
        text = _WHITESPACE_RE.sub(" ", str(message or "")).strip()
        if not text or not _CJK_RE.search(text):
            return fallback
        text = _URL_RE.sub(_redact_url, text)
        text = _SECRET_ASSIGN_RE.sub(r"\1\2***", text)
        text = _BEARER_RE.sub("Bearer ***", text)
        text = _LONG_TOKEN_RE.sub("***", text)
        text = _ERRNO_RE.sub("", text)
        text = _HOME_RE.sub("~/", text)
        if len(text) > _MAX_MESSAGE_LEN:
            text = text[: _MAX_MESSAGE_LEN - 1].rstrip() + "…"
        return text

    @staticmethod
    def handle(exc: Exception, fallback: str = _DEFAULT_FALLBACK) -> str:
        """将异常转换为用户可读消息。"""
        if isinstance(exc, NetworkHttpStatusError):
            return f"服务器状态异常({exc.status_code})"
        for exc_type, msg in _EXCEPTION_MESSAGE_MAP:
            if isinstance(exc, exc_type):
                return msg
        return GlobalExceptionHandler.sanitize_message(str(exc), fallback)
