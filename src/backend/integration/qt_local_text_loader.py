from pathlib import Path

from PySide6.QtCore import QFile, QIODevice

from ..ports.local_text_loader import LocalTextLoader
from ..utils.file_read import (
    MAX_LOCAL_TEXT_BYTES,
    decode_local_text,
    ensure_regular_file,
)
from ..utils.packaging import resource_path


class QtLocalTextLoader(LocalTextLoader):
    """基于 Qt QFile 的本地文本加载器，支持 qrc 与文件路径。"""

    def load_text(self, path: str) -> str | None:
        file_path = self._resolve_path(path)
        # ADR-747：QFile 打开 FIFO 同样阻塞；qrc 资源（: 前缀）
        # 不是文件系统路径，跳过预检。其余先 stat 验普通文件，
        # 特殊文件按无法读取处理（与 open 失败同口径）。
        if not file_path.startswith(":"):
            try:
                ensure_regular_file(file_path)
            except FileNotFoundError:
                pass  # 缺失走 QFile open 失败口径（return None）
            except OSError:
                return None
        text_file = QFile(file_path)
        if not text_file.open(
            QIODevice.OpenModeFlag.ReadOnly | QIODevice.OpenModeFlag.Text
        ):
            return None

        try:
            # ADR-664：分块读 + 上限，超限按无法读取处理
            # （本地长文超限走分段会话，不在此全量物化）。
            chunks: list[bytes] = []
            total = 0
            while not text_file.atEnd():
                chunk = bytes(text_file.read(64 * 1024).data())
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_LOCAL_TEXT_BYTES:
                    return None
                chunks.append(chunk)
            data = b"".join(chunks)
            # ADR-688：编码口径单点（BOM 嗅探 → utf-8 → gb18030）。
            return decode_local_text(data)
        except IOError:
            raise
        finally:
            text_file.close()

    def _resolve_path(self, path: str) -> str:
        if path.startswith("qrc:/"):
            return f":{path[4:]}"
        if Path(path).is_absolute():
            return path
        # 相对路径按打包资源根解析（ADR-655）：argv[0] 为裸命令名
        # 时旧拼法按当前目录 resolve 出假路径，macOS .app 的
        # Resources 落点也恒错。
        return str(resource_path(*Path(path).parts))
