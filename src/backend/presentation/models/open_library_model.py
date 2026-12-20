"""开源文库分组列表模型（ADR-016 B2 / open-library review P2）。

把原先 RepoEntriesPanel.qml 里的 JS 分组（rebuild / fillInnerModel /
_expanded 字典 + _innerVersion 版本号）收到 Python：

- **扁平行**：header / entry / history 三种行同在一个 QAbstractListModel，
  QML 用单个 ListView 渲染——只实例化可视区内的行（虚拟化）。原结构是
  「Column + Repeater 全量实例化每组每条」，条目多时首屏成本线性增长。
- **增量更新**：展开/收起、历史切换只对该组的行做 beginRemoveRows /
  beginInsertRows，其余行与 delegate 不动；条目集合 / 筛选 / 搜索变化才整表
  reset。
- **展开状态**：用户显式切换的组持久化（OpenLibraryViewStateStore）；
  没切换过的组走智能默认——第一组展开，其余收起（HCI H6，ADR-430：
  首屏永远至少有一组文本可见）。搜索时命中组一律展开（用户仍可在搜索
  态逐组收起，搜索词变化即恢复）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from PySide6.QtCore import (
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    Property,
    Qt,
    Signal,
    Slot,
)

from ...models.dto.catalog_entry import CatalogEntry
from ...utils.safe_numbers import clean_bounded_text, clean_identity_text
from ...utils.text_normalize import search_tokens

# ADR-716：模型直达面有界口径（与 view-state store / ott_sdk.limits
# 一致）：group key ≤4096、展开状态 ≤500 条、条目 ≤20000
# （MAX_INSTANCE_ENTRIES 同量级）、搜索词截断 512（查询非身份）。
_MAX_KEY_CHARS = 4096
_MAX_EXPLICIT = 500
_MAX_ENTRIES = 20_000
_MAX_SEARCH_CHARS = 512
_MAX_FILTER_CHARS = 512


def _deep_copy(value: Any) -> Any:
    """plain 容器深拷贝（ADR-722）：断 data()/入参嵌套别名。

    dict/list/set 迭代复制（毒化深嵌套不递归爆栈、循环引用经
    memo 保持拓扑）；tuple/frozenset 逐元素复制；bytearray 复制；
    其余对象（str/int 等不可变标量与非 plain 对象）原样返回——
    条目 raw 是 JSON 形数据，嵌套 dict/list mutate 不再污染模型。
    """
    if isinstance(value, bytearray):
        return bytearray(value)
    if isinstance(value, tuple):
        return tuple(_deep_copy(item) for item in value)
    if isinstance(value, frozenset):
        return frozenset(_deep_copy(item) for item in value)
    if not isinstance(value, (dict, list, set)):
        return value
    memo: dict[int, tuple[Any, Any]] = {}
    stack: list[Any] = [value]
    while stack:
        current = stack.pop()
        if id(current) in memo:
            continue
        copied: Any = (
            {}
            if isinstance(current, dict)
            else []
            if isinstance(current, list)
            else set()
        )
        memo[id(current)] = (current, copied)
        children = (
            list(current.keys()) + list(current.values())
            if isinstance(current, dict)
            else list(current)
        )
        stack.extend(
            child for child in children if isinstance(child, (dict, list, set))
        )

    def _resolve(child: Any) -> Any:
        if isinstance(child, (dict, list, set)):
            return memo[id(child)][1]
        return _deep_copy(child)

    for source, copied in memo.values():
        if isinstance(source, dict):
            for key, item in source.items():
                copied[_resolve(key)] = _resolve(item)
        elif isinstance(source, list):
            copied.extend(_resolve(item) for item in source)
        else:
            copied.update(_resolve(item) for item in source)
    return memo[id(value)][1]


def _clean_explicit(raw: object) -> dict[str, bool]:
    """store 返回清洗（ADR-716，与 clean_expanded_state 同口径）。

    协议直达面：store 返回 list/str 时旧实现首次 .get 裸崩，
    {"a": "false"} 让 expanded 角色把字符串发给 QML。只留
    {有界非空 str 键: bool}，超量保最后写入的。
    """
    if not isinstance(raw, dict):
        return {}
    cleaned = {
        k: v
        for k, v in raw.items()
        if clean_identity_text(k, _MAX_KEY_CHARS) and isinstance(v, bool)
    }
    if len(cleaned) > _MAX_EXPLICIT:
        cleaned = dict(list(cleaned.items())[-_MAX_EXPLICIT:])
    return cleaned


KIND_HEADER = "header"
KIND_ENTRY = "entry"
KIND_HISTORY = "history"


class ExpandedStateStore(Protocol):
    def load_expanded(self) -> dict[str, bool]: ...

    def save_expanded(self, expanded: dict[str, bool]) -> bool: ...

    def flush_pending(self) -> bool: ...


@dataclass
class _Group:
    key: str
    name: str
    subtitle: str
    repo_id: str
    url: str
    source_type: str
    trust_state: str
    on_demand: bool
    max_entries: int
    # D6：组内首条条目的源级 rights 状态（disputed 时组头亮警告徽章；
    # unmaintained 时组头亮弱化徽章（ADR-462）；taken-down 的源无条目，
    # 不会成组）
    rights_status: str = "active"
    # ADR-465：组内首条条目的认领人（注册表 claims 注入；空串 = 未认领）。
    # 只在 rights_status == unmaintained 时改变组头显示（“已认领”）。
    claimed_by: str = ""
    entries: list[CatalogEntry] = field(default_factory=list)


@dataclass(frozen=True)
class _Row:
    kind: str
    group: _Group
    entry: CatalogEntry | None = None


_ROLE_NAMES = (
    "kind",
    "groupKey",
    "name",
    "subtitle",
    "repoId",
    "repoUrl",
    "sourceType",
    "trustState",
    "onDemand",
    "count",
    "maxEntries",
    "expanded",
    "entry",
    "entryId",
    "historyCount",
    "historyExpanded",
    "rightsStatus",
    "claimedBy",
)
_ROLES = {Qt.ItemDataRole.UserRole + 1 + i: n for i, n in enumerate(_ROLE_NAMES)}
_ROLE_OF = {n: r for r, n in _ROLES.items()}


class OpenLibraryListModel(QAbstractListModel):
    sourceLabelsChanged = Signal()

    def __init__(
        self,
        state_store: ExpandedStateStore | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = state_store
        # ADR-722：store 抛错/缺 load_expanded/非可调用时降级为空
        # 展开状态，不裸崩构造；合法 store 行为不变。
        loaded: object = {}
        load = getattr(state_store, "load_expanded", None)
        if callable(load):
            try:
                loaded = load()
            except Exception:
                loaded = {}
        self._explicit: dict[str, bool] = _clean_explicit(loaded)
        self._entries: list[CatalogEntry] = []
        self._groups: list[_Group] = []
        self._rows: list[_Row] = []
        self._source_filter = ""
        self._search = ""
        self._search_collapsed: set[str] = set()
        self._show_history: set[str] = set()
        self._source_labels: list[str] = []
        self._repo_count = 0

    # ------------------------------------------------------------------
    # QAbstractListModel
    # ------------------------------------------------------------------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: B008
        if not isinstance(parent, QModelIndex):
            return len(self._rows)
        return 0 if parent.isValid() else len(self._rows)

    def roleNames(self) -> dict[int, QByteArray]:
        return {r: QByteArray(n.encode()) for r, n in _ROLES.items()}

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not isinstance(index, QModelIndex) or isinstance(role, bool):
            return None
        if not isinstance(role, int):
            return None
        if not index.isValid() or not (0 <= index.row() < len(self._rows)):
            return None
        name = _ROLES.get(role)
        if name is None:
            return None
        row = self._rows[index.row()]
        g = row.group
        if name == "kind":
            return row.kind
        if name == "groupKey":
            return g.key
        if name == "name":
            return g.name
        if name == "subtitle":
            # 全部源来自同一个订阅时，组头不重复显示订阅名（降噪）
            return g.subtitle if self._repo_count > 1 else ""
        if name == "repoId":
            return g.repo_id
        if name == "repoUrl":
            return g.url
        if name == "sourceType":
            return g.source_type
        if name == "trustState":
            return g.trust_state
        if name == "onDemand":
            return g.on_demand
        if name == "count":
            return len(g.entries)
        if name == "maxEntries":
            return g.max_entries
        if name == "expanded":
            return self.is_expanded(g.key)
        if name == "entry":
            # ADR-722：深拷贝，嵌套 dict/list mutate 不污染模型。
            if row.entry is None or not isinstance(row.entry.raw, dict):
                return {}
            return _deep_copy(row.entry.raw)
        if name == "entryId":
            return row.entry.entry_id if row.entry is not None else ""
        if name == "historyCount":
            return max(0, len(g.entries) - 1)
        if name == "historyExpanded":
            return g.key in self._show_history
        if name == "rightsStatus":
            return g.rights_status
        if name == "claimedBy":
            return g.claimed_by
        return None  # pragma: no cover - ADR-551 已证不可达

    # ------------------------------------------------------------------
    # 输入
    # ------------------------------------------------------------------

    def set_entries(self, entries: list[dict[str, Any]] | None) -> None:
        # ADR-716：None 保持既有清空语义；非 list（dict/str/bool/int）
        # 忽略不毁现有状态——旧实现 dict/str 静默清空、True 裸崩。
        if entries is not None and not isinstance(entries, list):
            return
        # ADR-722：入参深拷贝，调用方事后 mutate 嵌套结构不污染模型。
        self._entries = [
            CatalogEntry.from_dict(_deep_copy(e))
            for e in (entries or [])[:_MAX_ENTRIES]
            if isinstance(e, dict)
        ]
        labels: list[str] = []
        for e in self._entries:
            if e.source_label and e.source_label not in labels:
                labels.append(e.source_label)
        if self._source_filter and self._source_filter not in labels:
            self._source_filter = ""
        if labels != self._source_labels:
            self._source_labels = labels
            self.sourceLabelsChanged.emit()
        self._rebuild()

    @Slot("QVariantList")
    def setEntries(self, entries: list) -> None:  # noqa: N802 - QML 入口
        self.set_entries(entries)  # 非 list 由 set_entries 忽略/None 清空

    @Slot(str)
    def setSourceFilter(self, label: str) -> None:  # noqa: N802
        # ADR-716：非 str / 超长忽略（保现有筛选）；空串 = 清除筛选。
        if not isinstance(label, str) or len(label) > _MAX_FILTER_CHARS:
            return
        if label == self._source_filter:
            return
        self._source_filter = label
        self._rebuild()

    @Slot(str)
    def setSearch(self, text: str) -> None:  # noqa: N802
        # ADR-691：存折叠后的规范形（全角/大小写/多余空白同查
        # 同值，早退不重建）；matches 侧折叠幂等，结果不变。
        # ADR-716：非 str 忽略（旧实现 search_tokens 裸崩）；
        # 超长截断（查询非身份，截断不冒充）。
        if not isinstance(text, str):
            return
        text = " ".join(search_tokens(text[:_MAX_SEARCH_CHARS]))
        if text == self._search:
            return
        self._search = text
        self._search_collapsed.clear()
        self._rebuild()

    # ------------------------------------------------------------------
    # 展开 / 历史
    # ------------------------------------------------------------------

    def default_expanded(self, key: str) -> bool:
        """没被用户切换过的组：第一组展开，其余收起（HCI H6，ADR-430）。

        第一组 = ``_groups`` 顺序的首位（条目首次出现顺序）；组为空时
        False。单源时第一组即唯一组，旧行为（单源展开）保持不变。
        """
        # ADR-722：非 str 键（unhashable 容器/生成器）直接 False，
        # 不进相等比较。
        if not isinstance(key, str):
            return False
        return bool(self._groups) and self._groups[0].key == key

    def is_expanded(self, key: str) -> bool:
        if not clean_identity_text(key, _MAX_KEY_CHARS):
            return False
        if self._search:
            return key not in self._search_collapsed
        return self._explicit.get(key, self.default_expanded(key))

    @Slot(str, result=bool)
    def isExpanded(self, key: str) -> bool:  # noqa: N802 - QML 入口
        # ADR-899：展开态真值只在模型。delegate 的 expanded 角色是
        # 展示缓存，行移除/插入的清理时序在平台间不一致（macOS CI
        # 实测：Left 收起后立刻 Right，当前行读到的仍是旧展开态或
        # 当前行已消失，Right 被吞）；键盘判定一律问模型，不问行。
        return self.is_expanded(key)

    @Slot(str, str, result=int)
    def groupRowIndex(self, key: str, kind: str) -> int:  # noqa: N802 - QML 入口
        # ADR-899：组头/历史行的当前行号，供键盘切换后把焦点行
        # 确定地落回该行（不依赖 delegate 是否已创建/已清理）。
        # 未知组、毒化键、非 header/history 种类一律 -1。
        if kind not in (KIND_HEADER, KIND_HISTORY):
            return -1
        if not clean_identity_text(key, _MAX_KEY_CHARS):
            return -1
        for i, r in enumerate(self._rows):
            if r.kind == kind and r.group.key == key:
                return i
        return -1

    @Slot(str)
    def toggleGroup(self, key: str) -> None:  # noqa: N802
        # ADR-716：只认当前已知组——未知/毒化键不建幽灵条目、
        # 不落盘（QML 容器转字符串的幽灵键旧实现真实写盘）。
        if not clean_identity_text(key, _MAX_KEY_CHARS):
            return
        if key not in {g.key for g in self._groups}:
            return
        if self._search:
            if key in self._search_collapsed:
                self._search_collapsed.discard(key)
            else:
                self._search_collapsed.add(key)
        else:
            self._explicit[key] = not self.is_expanded(key)
            # 最近切换的放最后：store 截断时丢最老的
            self._explicit[key] = self._explicit.pop(key)
            save = getattr(self._store, "save_expanded", None)
            if callable(save):
                # ADR-683：落盘失败 store 内暂存待重试、返回
                # False，不抛穿槽函数，展开状态不丢。
                # ADR-722：传拷贝，store mutate 不污染模型；
                # store 抛错同样不抛穿槽函数（展开状态保留）。
                try:
                    save(dict(self._explicit))
                except Exception:
                    pass
        self._update_group_rows(key)

    def flush_pending_expanded(self) -> bool:
        """重试暂存的展开状态落盘（ADR-683，退出前调用）。"""
        if self._store is None:
            return True
        flush = getattr(self._store, "flush_pending", None)
        if flush is None:
            return True
        if not callable(flush):
            return False
        # ADR-716：只认真 True（"false" 等真值字符串不算已落盘）。
        # ADR-722：store 抛错按未落盘计，不裸崩退出路径。
        try:
            return flush() is True
        except Exception:
            return False

    @Slot(str)
    def toggleHistory(self, key: str) -> None:  # noqa: N802
        if not clean_identity_text(key, _MAX_KEY_CHARS):
            return
        if key not in {g.key for g in self._groups}:
            return
        if key in self._show_history:
            self._show_history.discard(key)
        else:
            self._show_history.add(key)
        self._update_group_rows(key)

    # ------------------------------------------------------------------
    # 只读属性
    # ------------------------------------------------------------------

    def _get_source_labels(self) -> list[str]:
        # ADR-722：拷贝 + 展示截断，驻留毒化不回显。
        if not isinstance(self._source_labels, list):
            return []
        return [
            clean_bounded_text(label, 512)
            for label in self._source_labels[:_MAX_ENTRIES]
            if isinstance(label, str) and label
        ]

    sourceLabels = Property(
        "QVariantList", _get_source_labels, notify=sourceLabelsChanged
    )

    # ------------------------------------------------------------------
    # 内部
    # ------------------------------------------------------------------

    def _group_rows(self, g: _Group) -> list[_Row]:
        rows = [_Row(KIND_HEADER, g)]
        if not self.is_expanded(g.key):
            return rows
        show_all = not g.on_demand or g.key in self._show_history
        visible = g.entries if show_all else g.entries[:1]
        rows.extend(_Row(KIND_ENTRY, g, e) for e in visible)
        if g.on_demand and (len(g.entries) > 1 or g.key in self._show_history):
            rows.append(_Row(KIND_HISTORY, g))
        return rows

    def _rebuild(self) -> None:
        groups: list[_Group] = []
        by_key: dict[str, _Group] = {}
        repos: set[str] = set()
        for e in self._entries:
            if self._source_filter and e.source_label != self._source_filter:
                continue
            if self._search and not e.matches(self._search):
                continue
            # 两遍构建：先按首次出现收集组，再整组输出——同组条目在输入中
            # 不连续（随机源多次物化交错）时也不会串组
            g = by_key.get(e.authority)
            if g is None:
                g = _Group(
                    key=e.authority,
                    name=e.source_label or "开源文本",
                    subtitle=e.repo.name or e.repo.url or e.authority,
                    repo_id=e.repo.repo_id,
                    url=e.repo.url,
                    source_type=e.source_type,
                    trust_state=e.repo.trust_state,
                    on_demand=e.on_demand,
                    max_entries=e.repo.max_entries,
                    rights_status=e.rights_status,
                    claimed_by=e.claimed_by,
                )
                by_key[e.authority] = g
                groups.append(g)
            g.entries.append(e)
            repos.add(e.repo.url or e.repo.repo_id)
        self.beginResetModel()
        self._groups = groups
        self._repo_count = len(repos)
        self._rows = [r for g in groups for r in self._group_rows(g)]
        self.endResetModel()

    def _update_group_rows(self, key: str) -> None:
        start = next(
            (
                i
                for i, r in enumerate(self._rows)
                if r.kind == KIND_HEADER and r.group.key == key
            ),
            -1,
        )
        if start < 0:
            return
        g = self._rows[start].group
        old_end = start + 1
        while old_end < len(self._rows) and self._rows[old_end].kind != KIND_HEADER:
            old_end += 1
        body = self._group_rows(g)[1:]
        if old_end > start + 1:
            self.beginRemoveRows(QModelIndex(), start + 1, old_end - 1)
            del self._rows[start + 1 : old_end]
            self.endRemoveRows()
        if body:
            self.beginInsertRows(QModelIndex(), start + 1, start + len(body))
            self._rows[start + 1 : start + 1] = body
            self.endInsertRows()
        idx = self.index(start)
        self.dataChanged.emit(
            idx, idx, [_ROLE_OF["expanded"], _ROLE_OF["historyExpanded"]]
        )
