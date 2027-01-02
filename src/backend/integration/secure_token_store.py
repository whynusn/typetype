from ..ports.token_store import TokenStore
from ..security.secure_storage import SecureStorage


class SecureTokenStore(TokenStore):
    """基于系统密钥环的 token 存储适配。

    支持按名存取任意秘密（key 即名字）：``save_token(name, value)`` /
    ``get_token(name)``。供 ott-script 凭据注入（ADR-011 Phase 5.4）使用：
    仅父进程调用 ``get_token`` 取值，随后经一次性 fd 传给沙箱子进程
    （pass_fds），值不进环境变量、不写入沙箱文件系统。

    会话缓存与持久化真相分开（ADR-674）：密钥环写失败时值仍留
    会话缓存（登录态本次会话有效、重启需重新登录），但
    ``save_token`` 返回 False，调用方必须把「未持久化」报给
    用户，不得假报已保存；删除失败同理返回 False（会话内已
    登出，密钥环里的旧值重启后可能复活）。读到的空值不进
    缓存——「不存在」与「暂时读不到」在下层同为 None，缓存它
    会让启动期一次失败毒化整个会话（密钥环解锁/外部补录后
    仍读不到）。
    """

    def __init__(self) -> None:
        self._cache: dict[str, str | None] = {}

    def get_token(self, key: str) -> str | None:
        if key in self._cache:
            return self._cache[key]
        value = SecureStorage.get_jwt(key) or None
        if value is not None:
            self._cache[key] = value
        return value

    def save_token(self, key: str, token: str) -> bool:
        persisted = SecureStorage.save_jwt(key, token)
        self._cache[key] = token
        return persisted

    def delete_token(self, key: str) -> bool:
        cleared = SecureStorage.delete_jwt(key)
        self._cache[key] = None
        return cleared
