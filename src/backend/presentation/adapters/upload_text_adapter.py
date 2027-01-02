"""上传文本适配层。"""

import os
import re
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ...application.exception_handler import GlobalExceptionHandler
from ...config.app_paths import user_texts_dir
from ...config.runtime_config import RuntimeConfig
from ...utils.atomic_write import atomic_write_bytes, atomic_write_text
from ...utils.file_read import (
    MAX_LOCAL_TEXT_BYTES,
    decode_local_text,
    read_bytes_limited,
)
from ...utils.logger import log_info
from ...utils.safe_numbers import clean_bounded_text, clean_identity_text

# 本地文本写入路径与配置文件路径
LOCAL_TEXTS_DIR = str(user_texts_dir())

# ADR-717：直达面有界口径。to_local/to_cloud 只认真 bool——
# "false" 字符串此前照样写文件并更新配置；title 是展示文本
# 截断 512 再落盘（此前十万字整串进 config label）；source_key
# 是身份 ≤512 整串拒绝；file_path 身份 ≤4096 整串拒绝。
_MAX_TITLE_CHARS = 512
_MAX_SOURCE_KEY_CHARS = 512
_MAX_PATH_CHARS = 4096


def _valid_upload_args(title: object, source_key: object) -> bool:
    return isinstance(title, str) and (
        source_key == ""
        or clean_identity_text(source_key, _MAX_SOURCE_KEY_CHARS) == source_key
    )


class UploadTextAdapter(QObject):
    """上传文本 Qt 适配层。

    职责：
    - 本地写入文本文件并通过 RuntimeConfig 更新 text_sources 配置
    - 信号通知上传结果

    云端上传（TextUploader）已随 typetype-server 耦合移除（ADR-013）。
    """

    uploadFinished = Signal(bool, str, int)  # (success, message, server_text_id)
    configUpdated = Signal()

    def __init__(
        self,
        runtime_config: RuntimeConfig,
        texts_dir: str | None = None,
    ):
        super().__init__()
        self._runtime_config = runtime_config
        self._texts_dir = os.path.abspath(texts_dir or LOCAL_TEXTS_DIR)

    def upload(
        self, title: str, content: str, source_key: str, to_local: bool, to_cloud: bool
    ) -> None:
        """保存文本到本地并更新配置（兼容旧签名，to_cloud 不再使用）。"""
        if (
            not isinstance(to_local, bool)
            or not isinstance(to_cloud, bool)
            or not _valid_upload_args(title, source_key)
            or not isinstance(content, str)
        ):
            self.uploadFinished.emit(False, "本地上传失败: 上传参数非法", 0)
            return
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)
        if to_local:
            try:
                self._do_upload_local(title, content, source_key)
            except Exception as e:
                self.uploadFinished.emit(
                    False, f"本地上传失败: {GlobalExceptionHandler.handle(e)}", 0
                )
                return
        self.uploadFinished.emit(True, "上传成功", 0)

    def upload_from_file(
        self,
        title: str,
        file_path: str,
        source_key: str,
        to_local: bool,
        to_cloud: bool,
    ) -> None:
        """从文件路径保存文本到本地（兼容旧签名，to_cloud 不再使用）。"""
        if (
            not isinstance(to_local, bool)
            or not isinstance(to_cloud, bool)
            or not _valid_upload_args(title, source_key)
            or not file_path
            or clean_identity_text(file_path, _MAX_PATH_CHARS) != file_path
            or "\x00" in file_path
        ):
            self.uploadFinished.emit(False, "本地上传失败: 上传参数非法", 0)
            return
        title = clean_bounded_text(title, _MAX_TITLE_CHARS)
        if to_local:
            try:
                self._do_upload_local_from_file(title, file_path, source_key)
            except Exception as e:
                self.uploadFinished.emit(
                    False, f"本地上传失败: {GlobalExceptionHandler.handle(e)}", 0
                )
                return
        self.uploadFinished.emit(True, "上传成功", 0)

    def _do_upload_local(self, title: str, content: str, source_key: str) -> None:
        """写文件到本地并更新 config.json 的 text_sources 配置。"""
        # ADR-676：与下游加载口径对齐（32MiB，ADR-664）——
        # 旧实现空内容/超限内容都报成功，超限文本永远加载不了。
        if not content:
            raise ValueError("文本内容为空")
        if len(content.encode()) > MAX_LOCAL_TEXT_BYTES:
            raise ValueError("文本内容超过 32MiB 上限")
        Path(self._texts_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
        safe_source_key = self._safe_filename_part(source_key, "custom")
        safe_title = self._safe_filename_part(title, "untitled")
        filename = f"{safe_source_key}_{safe_title}.txt"
        file_path = os.path.join(self._texts_dir, filename)

        atomic_write_text(Path(file_path), content, mode=0o600)

        config_key = f"{safe_source_key}_{safe_title}"
        self._runtime_config.update_text_source(config_key, title, file_path)
        self.configUpdated.emit()
        log_info(f"[UploadTextAdapter] 本地保存成功: {file_path}")

    @staticmethod
    def _safe_filename_part(value: str, fallback: str) -> str:
        cleaned = value.strip().replace("/", "_").replace("\\", "_")
        cleaned = cleaned.replace("..", "_")
        cleaned = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff._-]+", "_", cleaned)
        cleaned = re.sub(r"_+", "_", cleaned).strip("._-")
        # 长度上限（ADR-650）：文件名 = key_title.txt，两段各截 60 字符
        # 使整名远离单分量 255 字节与 Windows MAX_PATH 上限；截断后
        # 再 strip 一次，避免尾随 ._- 落在 Windows 不接受的尾随点上。
        # 前缀 + .txt 后缀使整名永不等于 CON/PRN 等保留设备名。
        cleaned = cleaned[:60].strip("._-")
        return cleaned or fallback

    def _do_upload_local_from_file(
        self, title: str, file_path: str, source_key: str
    ) -> None:
        """从文件路径复制到本地并更新配置。"""
        Path(self._texts_dir).mkdir(parents=True, exist_ok=True, mode=0o700)
        safe_source_key = self._safe_filename_part(source_key, "custom")
        safe_title = self._safe_filename_part(title, "untitled")
        filename = f"{safe_source_key}_{safe_title}.txt"
        dest_path = os.path.join(self._texts_dir, filename)

        # ADR-676：导入前校验与下游同口径——≤32MiB、非空、
        # 可解码（与 QtLocalTextLoader 同一单点，ADR-688 含
        # UTF-16/32 BOM 形态，预览能看的上传不再拒绝）；
        # 校验即落盘写已读字节。旧实现二进制/40MiB/空文件
        # 都报「上传成功」，超限或不可解码者永远加载不了。
        raw = read_bytes_limited(Path(file_path), MAX_LOCAL_TEXT_BYTES)
        if not raw:
            raise ValueError("文件为空")
        decode_local_text(raw)  # 不可解码在此抛错，报失败
        atomic_write_bytes(Path(dest_path), raw, mode=0o600)

        config_key = f"{safe_source_key}_{safe_title}"
        self._runtime_config.update_text_source(config_key, title, dest_path)
        self.configUpdated.emit()
        log_info(f"[UploadTextAdapter] 本地保存成功（从文件复制）: {dest_path}")
