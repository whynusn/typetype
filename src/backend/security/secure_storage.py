import logging

import keyring
import keyring.backends.fail
import keyring.errors

from ..utils.safe_numbers import is_valid_identity_text

logger = logging.getLogger(__name__)

# ADR-723：user_id 是身份（≤512 整串拒绝不截断，容器 str() 不
# 冒充）；token 是秘密身份（非空 str、无 NUL、≤16384 整串拒绝，
# JWT / API key 远不及此，十万字不直达 keyring）。
_MAX_USER_ID_CHARS = 512
_MAX_TOKEN_CHARS = 16384
_MAX_REASON_CHARS = 512


def _valid_user_id(value: object) -> bool:
    return is_valid_identity_text(value, _MAX_USER_ID_CHARS)


def _valid_token(value: object) -> bool:
    return is_valid_identity_text(value, _MAX_TOKEN_CHARS)


def _bounded_reason(exc: BaseException) -> str:
    # 异常 str() 本身可能抛错 / 十万字：有界化后才驻留与打日志。
    try:
        detail = str(exc)
    except Exception:
        detail = ""
    return f"{type(exc).__name__}: {detail}"[:_MAX_REASON_CHARS]


class SecureStorage:
    SERVICE_NAME = "TypeType"

    # 密钥环不可用的原因（探测一次即缓存，避免每次调用都打日志）
    _unavailable_reason: str | None = None
    _probed: bool = False

    @staticmethod
    def _clean_reason_state() -> str | None:
        # ADR-723：驻留原因形状自愈——非 str / 空视为无原因，
        # 超长截断驻留（直写类属性毒化不原样回显）。
        reason = SecureStorage._unavailable_reason
        if not isinstance(reason, str) or not reason:
            SecureStorage._unavailable_reason = None
            return None
        if len(reason) > _MAX_REASON_CHARS:
            reason = reason[:_MAX_REASON_CHARS]
            SecureStorage._unavailable_reason = reason
        return reason

    @staticmethod
    def is_available() -> bool:
        """密钥环后端是否可用。

        无头 Linux / 未装 gnome-keyring/kwallet / dbus 缺失等环境下
        keyring 无可用后端，读写都会抛异常——凭据存储是**可选**能力，
        不可用时应降级而非让应用起不来。

        探测要点：无后端时 ``get_keyring()`` **不抛异常**，返回的是
        ``keyring.backends.fail.Keyring``（其读写一律抛 NoKeyringError）；
        不能用真实读写去探测——macOS 上会触发钥匙串解锁弹窗。
        """
        if SecureStorage._clean_reason_state() is not None:
            return False
        if SecureStorage._probed is not True:
            SecureStorage._probed = True
            try:
                backend = keyring.get_keyring()
            except Exception as exc:
                SecureStorage._unavailable_reason = _bounded_reason(exc)
            else:
                if isinstance(backend, keyring.backends.fail.Keyring):
                    SecureStorage._unavailable_reason = (
                        "无可用密钥环后端（keyring.backends.fail）"
                    )
        return SecureStorage._unavailable_reason is None

    @staticmethod
    def unavailable_reason() -> str | None:
        """密钥环不可用的原因（可用时返回 None），供诊断/日志使用。"""
        SecureStorage.is_available()
        return SecureStorage._clean_reason_state()

    @staticmethod
    def _mark_reachable() -> None:
        # 一次成功读写证明后端此刻可达：清掉此前瞬时故障留下的
        # 不可用标记，is_available() 不再被一次锁定/超时永久毒化。
        SecureStorage._unavailable_reason = None
        SecureStorage._probed = True

    @staticmethod
    def _warn_unavailable(exc: BaseException) -> None:
        if SecureStorage._clean_reason_state() is None:
            # 实测到不可用：记录下来，此后 is_available() 直接返回 False
            SecureStorage._unavailable_reason = _bounded_reason(exc)
        reason = SecureStorage._unavailable_reason
        logger.warning(
            "系统密钥环不可用（%s）：凭据无法持久化/读取，"
            "已降级为「未存储」——登录态在本次会话内仍有效，重启后需重新登录",
            reason,
        )

    @staticmethod
    def _handle_backend_error(exc: Exception) -> None:
        # ADR-723：TypeError 是坏输入 / 编程错误，不是后端不可用
        # 证据——不误标 unavailable（输入已在派发前校验，能到
        # 这里的 TypeError 来自后端内部）；其余异常按不可用记录，
        # 原因有界。两者都不把十万字异常驻留。
        if isinstance(exc, TypeError):
            logger.warning(
                "系统密钥环调用参数错误（%s）：本次凭据操作已拒绝",
                _bounded_reason(exc),
            )
            return
        SecureStorage._warn_unavailable(exc)

    @staticmethod
    def save_jwt(user_id: str, jwt_token: str) -> bool:
        """存储到系统密钥环（macOS Keychain/Windows Credential/Linux SecretService）。

        返回是否写入成功：密钥环不可用时返回 False 并告警，不抛出——
        登录流程不该被"没有密钥环后端"打断。

        ADR-723：user_id / token 校验在派发前——非法整动作拒绝，
        不调 keyring、不改可用性状态。
        """
        if not _valid_user_id(user_id) or not _valid_token(jwt_token):
            return False
        try:
            keyring.set_password(
                SecureStorage.SERVICE_NAME, f"jwt_{user_id}", jwt_token
            )
        except Exception as exc:
            SecureStorage._handle_backend_error(exc)
            return False
        SecureStorage._mark_reachable()
        return True

    @staticmethod
    def get_jwt(user_id: str) -> str | None:
        """读取 token；密钥环不可用或不存在时返回 None（不抛出）。"""
        if not _valid_user_id(user_id):
            return None
        try:
            value = keyring.get_password(SecureStorage.SERVICE_NAME, f"jwt_{user_id}")
        except Exception as exc:
            SecureStorage._handle_backend_error(exc)
            return None
        # ADR-723：回包只认合法 token str 或 None（不存在）——
        # 非 str / 空 / 超长不透传冒充 token，也不据此改可用性。
        if value is None:
            SecureStorage._mark_reachable()
            return None
        if not _valid_token(value):
            return None
        SecureStorage._mark_reachable()
        return value

    @staticmethod
    def delete_jwt(user_id: str) -> bool:
        """删除 token；条目本就不存在视为成功（幂等），密钥环不可用返回 False。"""
        if not _valid_user_id(user_id):
            return False
        try:
            keyring.delete_password(SecureStorage.SERVICE_NAME, f"jwt_{user_id}")
        except keyring.errors.PasswordDeleteError:
            # 条目不存在：删除语义已满足，不算失败；后端可达
            SecureStorage._mark_reachable()
            return True
        except Exception as exc:
            SecureStorage._handle_backend_error(exc)
            return False
        SecureStorage._mark_reachable()
        return True
