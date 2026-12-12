from ...models.dto.ziti import ZitiScheme, ZitiSchemeData
from ...ports.ziti_repository import ZitiRepository
from ...utils.safe_numbers import is_valid_identity_text

# ADR-719：与 ziti adapter（ADR-718）同界限。
_MAX_NAME_CHARS = 512
_MAX_PATH_CHARS = 4096


class ZitiGateway:
    """字提示方案应用网关。"""

    def __init__(self, repository: ZitiRepository) -> None:
        self._repository = repository

    def list_schemes(self) -> list[ZitiScheme]:
        result = self._repository.list_schemes()
        return result if isinstance(result, list) else []

    def load_scheme(self, name: str) -> ZitiSchemeData:
        if not is_valid_identity_text(name, _MAX_NAME_CHARS):
            raise ValueError("invalid ziti scheme name")
        return self._repository.load_scheme(name)

    def import_scheme(self, source_path: str) -> str:
        if not is_valid_identity_text(source_path, _MAX_PATH_CHARS):
            raise ValueError("invalid ziti scheme path")
        result = self._repository.import_scheme(source_path)
        return result if is_valid_identity_text(result, _MAX_NAME_CHARS) else ""
