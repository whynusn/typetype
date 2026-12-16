"""更新检查结果 DTO（ADR-491）。

原属 ``integration/update_checker.py`` 的纯数据类：字段只含版本、资产
列表、来源与发布说明，无任何 I/O 与网络行为。移到 ``models/dto`` 后，
``workers/update_worker.py`` 可直接以类型引用它，不必再
``TYPE_CHECKING`` 导入 integration 层；``update_checker.py`` 仍从这里
重导出 ``UpdateInfo``，既有导入方一字不用改。
"""

from __future__ import annotations

from dataclasses import dataclass

from .._shape import dict_list, display, identity

# 发布说明有界：与 update_checker 既有截断同界（128 KiB）。
_MAX_RELEASE_NOTES_CHARS = 128 * 1024


@dataclass
class UpdateInfo:
    """更新检查结果。

    ``assets`` 为 dict 列表，每条含 ``name`` / ``url`` / ``sha256``。
    GitHub API 不返回资产 sha256 时该字段为空串，调用方需从已验签
    manifest 补全后再下载（下载强制校验 sha256）。
    """

    version: str
    assets: list[dict]
    source: str  # "github_api" | "manifest"
    release_notes: str = ""

    def __post_init__(self) -> None:
        # ADR-723：version 身份整串拒绝（截断冒充另一版本）、
        # assets 深拷贝断别名、source 展示截断、发布说明有界。
        self.version = identity(self.version, 128)
        self.assets = dict_list(self.assets)
        self.source = display(self.source, 128)
        self.release_notes = display(self.release_notes, _MAX_RELEASE_NOTES_CHARS)
