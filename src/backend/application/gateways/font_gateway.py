from ...models.dto.font_entry import FontEntry
from ...ports.font_repository import FontRepository
from ...utils.safe_numbers import is_valid_identity_text

# ADR-719：与 font adapter（ADR-718）同界限——身份整串拒绝不截断，
# 毒化入参不派发仓储。
_MAX_NAME_CHARS = 512
_MAX_PATH_CHARS = 4096


class FontGateway:
    """字体资源应用网关。"""

    def __init__(self, repository: FontRepository) -> None:
        self._repository = repository

    def list_fonts(self) -> list[FontEntry]:
        result = self._repository.list_fonts()
        return result if isinstance(result, list) else []

    def get_font_path(self, name: str) -> str | None:
        if not is_valid_identity_text(name, _MAX_NAME_CHARS):
            return None
        result = self._repository.get_font_path(name)
        return result if is_valid_identity_text(result, _MAX_PATH_CHARS) else None

    def add_font(self, source_path: str) -> FontEntry:
        if not is_valid_identity_text(source_path, _MAX_PATH_CHARS):
            raise ValueError("invalid font path")
        return self._repository.add_font(source_path)

    def remove_font(self, name: str) -> bool:
        if not is_valid_identity_text(name, _MAX_NAME_CHARS):
            return False
        return self._repository.remove_font(name) is True
