"""ADR-600: secure_storage.py 剩余单点盲区目标测试收口。

覆盖 ADR-599 轮全量报告中 secure_storage.py 的 23 行缺失
（66% -> 100%）：is_available() 探测整块（get_keyring 抛错 /
fail 后端 / 可用后端三路 + 已探测缓存三路）/ save_jwt 成功路 /
delete_jwt 通用异常路 / save_encrypted_data 整方法（固定盐
PBKDF2 + Fernet 加密落盘）/ load_encrypted_data 桩（返回 None）。
另锁两条报告未列为缺失、但分支未锁死的行为：get_jwt 成功取值 /
_warn_unavailable 首次原因胜出 / unavailable_reason() 可用时
返回 None。全部以 monkeypatch 注入 keyring 函数驱动，无真实
密钥环、无网络；加密落盘以 tmp_path 真实文件系统驱动，解密用
独立派生的同一参数 KDF 校验，不改生产代码。
"""

import base64
import json

import keyring.backends.fail
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from src.backend.security.secure_storage import SecureStorage


@pytest.fixture(autouse=True)
def _reset_probe_state():
    SecureStorage._probed = False
    SecureStorage._unavailable_reason = None
    yield
    SecureStorage._probed = False
    SecureStorage._unavailable_reason = None


def _derive_key(password: str) -> bytes:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"fixed_salt_should_be_random",
        iterations=480000,
    )
    return base64.urlsafe_b64encode(kdf.derive(password.encode()))


# A. is_available() 探测整块


def test_a1_probe_get_keyring_raises_marks_unavailable(monkeypatch):
    def boom():
        raise RuntimeError("dbus boom")

    monkeypatch.setattr("src.backend.security.secure_storage.keyring.get_keyring", boom)

    assert SecureStorage.is_available() is False
    assert SecureStorage._probed is True
    assert SecureStorage._unavailable_reason == "RuntimeError: dbus boom"


def test_a2_probe_fail_backend_marks_unavailable(monkeypatch):
    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.get_keyring",
        lambda: keyring.backends.fail.Keyring(),
    )

    assert SecureStorage.is_available() is False
    assert SecureStorage._unavailable_reason == (
        "无可用密钥环后端（keyring.backends.fail）"
    )


def test_a3_probe_usable_backend_is_available(monkeypatch):
    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.get_keyring",
        lambda: object(),
    )

    assert SecureStorage.is_available() is True
    assert SecureStorage._unavailable_reason is None
    assert SecureStorage.unavailable_reason() is None


def test_a4_cached_reason_short_circuits_without_probing(monkeypatch):
    calls: list[str] = []

    def boom():
        calls.append("get_keyring")
        raise AssertionError("must not probe when reason is cached")

    monkeypatch.setattr("src.backend.security.secure_storage.keyring.get_keyring", boom)
    SecureStorage._probed = True
    SecureStorage._unavailable_reason = "cached: no backend"

    assert SecureStorage.is_available() is False
    assert calls == []


def test_a5_already_probed_and_available_skips_probe(monkeypatch):
    calls: list[str] = []

    def boom():
        calls.append("get_keyring")
        raise AssertionError("must not re-probe")

    monkeypatch.setattr("src.backend.security.secure_storage.keyring.get_keyring", boom)
    SecureStorage._probed = True

    assert SecureStorage.is_available() is True
    assert calls == []


def test_a6_probe_runs_once_and_caches(monkeypatch):
    calls: list[str] = []

    def counting_get_keyring():
        calls.append("get_keyring")
        return object()

    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.get_keyring",
        counting_get_keyring,
    )

    assert SecureStorage.is_available() is True
    assert SecureStorage.is_available() is True
    assert calls == ["get_keyring"]


def test_a7_cached_reason_short_circuits_before_probe_flag(monkeypatch):
    calls: list[str] = []

    def boom():
        calls.append("get_keyring")
        raise AssertionError("must not probe when reason is cached")

    monkeypatch.setattr("src.backend.security.secure_storage.keyring.get_keyring", boom)
    SecureStorage._probed = False
    SecureStorage._unavailable_reason = "cached: no backend"

    assert SecureStorage.is_available() is False
    assert calls == []


# B. save_jwt 成功路


def test_b1_save_jwt_success_returns_true_and_uses_key(monkeypatch):
    saved: list[tuple[str, str, str]] = []

    def fake_set_password(service: str, username: str, token: str) -> None:
        saved.append((service, username, token))

    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.set_password",
        fake_set_password,
    )

    assert SecureStorage.save_jwt("u1", "tok-1") is True
    # 服务名写死字面量（不用 SecureStorage.SERVICE_NAME 自比），
    # 否则 SERVICE_NAME 本身的变异无法被抓获（P23 教训）。
    assert saved == [("TypeType", "jwt_u1", "tok-1")]


# C. get_jwt 成功取值（锁行为，报告未列缺失）


def test_c1_get_jwt_success_returns_token(monkeypatch):
    calls: list[tuple[str, str]] = []

    def fake_get_password(service: str, username: str):
        calls.append((service, username))
        return "tok-123"

    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.get_password",
        fake_get_password,
    )

    assert SecureStorage.get_jwt("u1") == "tok-123"
    # 服务名写死字面量，见 B1（P23 教训）。
    assert calls == [("TypeType", "jwt_u1")]


# D. delete_jwt 通用异常路


def test_d1_delete_jwt_generic_error_returns_false(monkeypatch):
    def boom(*_args, **_kwargs):
        raise RuntimeError("backend down")

    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.delete_password", boom
    )

    assert SecureStorage.delete_jwt("u1") is False
    assert SecureStorage._unavailable_reason == "RuntimeError: backend down"


# E. save_encrypted_data 整方法


def test_e1_save_encrypted_data_round_trips(tmp_path):
    data = {"k": "v", "n": 1}
    target = tmp_path / "sub" / "data.enc"

    SecureStorage.save_encrypted_data(data, target, "pw-1")

    assert target.parent.is_dir()
    raw = target.read_bytes()
    assert b'"k": "v"' not in raw
    decrypted = Fernet(_derive_key("pw-1")).decrypt(raw)
    assert json.loads(decrypted.decode()) == data


def test_e2_save_encrypted_data_empty_dict_round_trips(tmp_path):
    target = tmp_path / "empty.enc"

    SecureStorage.save_encrypted_data({}, target, "pw-2")

    decrypted = Fernet(_derive_key("pw-2")).decrypt(target.read_bytes())
    assert json.loads(decrypted.decode()) == {}


# F. load_encrypted_data 桩


def test_f1_load_encrypted_data_stub_returns_none(tmp_path):
    assert SecureStorage.load_encrypted_data(tmp_path / "x.enc", "pw") is None


# G. _warn_unavailable 首次原因胜出


def test_g1_warn_keeps_first_unavailable_reason(monkeypatch):
    def boom_first(*_args, **_kwargs):
        raise RuntimeError("first")

    def boom_second(*_args, **_kwargs):
        raise ValueError("second")

    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.set_password", boom_first
    )
    assert SecureStorage.save_jwt("u1", "tok") is False
    assert SecureStorage._unavailable_reason == "RuntimeError: first"

    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.get_password", boom_second
    )
    assert SecureStorage.get_jwt("u1") is None
    assert SecureStorage._unavailable_reason == "RuntimeError: first"


# H. unavailable_reason() 可用时返回 None


def test_h1_unavailable_reason_none_when_available(monkeypatch):
    monkeypatch.setattr(
        "src.backend.security.secure_storage.keyring.get_keyring",
        lambda: object(),
    )

    assert SecureStorage.unavailable_reason() is None
