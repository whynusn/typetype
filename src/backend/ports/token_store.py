from typing import Protocol


class TokenStore(Protocol):
    """JWT/token 持久化端口。"""

    def get_token(self, key: str) -> str | None: ...

    def save_token(self, key: str, token: str) -> bool:
        """保存凭据；返回是否已持久化（False = 仅本次会话可用）。"""
        ...

    def delete_token(self, key: str) -> bool:
        """删除凭据；返回持久层是否已清除（False = 重启后可能复活）。"""
        ...
