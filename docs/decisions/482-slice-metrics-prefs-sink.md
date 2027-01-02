# ADR-482: 分片指标偏好存储下沉到 Port + UseCase

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`SliceMetricsPrefsStore` 下沉——新端口 `ports/slice_metrics_prefs_store.py` + 新用例 `application/usecases/slice_metrics_prefs_usecase.py` + `Bridge` 改持 UseCase + `main.py` 装配改线 + 新测试 `tests/test_adr482_slice_metrics_prefs_sink.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-020（分片进度存储下沉，方案 B；明确把 `slice_metrics_prefs_store` 留在 Bridge 直持、“留待后续批次评估”）。本轮就是那个后续批次。

## 背景

ADR-020 落地时，`slice_metrics_prefs_store` 是 Bridge 直持的最后一个存储
例外：当时判断它是“纯 Slot 透传、无编排逻辑”，不在下沉范围。但实地核对
后，透传里其实藏着一处编排——`Bridge.saveSliceMetricsPrefs` 的 9 个 QML
入参要在 Bridge 里组装成偏好 dict 再 `save()`。9 个字段的键名、顺序与
缺省语义散在 Presentation 层，改字段要同时改 Bridge 与 QML 两处，Application
层拿不到这份组装逻辑；`loadSliceMetricsPrefs` 的“无存储返回 `{}`”兜底也
是 Bridge 的临场判断。ADR-020 的 Port + UseCase 模式（方案 B）已在分片
进度上跑通，同一模式套到偏好存储上是等价操作，不引入新模式。

## 实测发现：改前先确认直持的范围

- `grep` 全仓：`slice_metrics_prefs_store` 只出现在三处——`main.py` 装配
  （构造 `SliceMetricsPrefsStore` 并以关键字传入 Bridge）、`bridge.py`
  （TYPE_CHECKING 导入、构造参数、两个 Slot 内各一处调用）；测试仓无
  一处向 Bridge 传该参数，QML 只调两个 Slot 名（`TextLoadHubPage.qml`
  调 `saveSliceMetricsPrefs`，`HubLoadDispatcher.qml` 调
  `loadSliceMetricsPrefs`），Slot 签名是唯一对外契约。
- 改前行为基线（MagicMock 适配器实测）：无存储的 Bridge，
  `loadSliceMetricsPrefs()` 返回 `{}`，`saveSliceMetricsPrefs(...)` 静默
  无操作——下沉后这两条必须原样保留。

## 决定

1. **新端口 `ports/slice_metrics_prefs_store.py`**：Protocol
   `SliceMetricsPrefsStore`（`load() -> dict[str, Any]` /
   `save(prefs: dict[str, Any]) -> None`）。实现类
   `integration.slice_metrics_prefs_store.SliceMetricsPrefsStore` 一字不改——
   它已按此形态实现 load/save，结构化类型直接满足协议，不必继承。
   端口与实现同名、不同模块，各导入点均显式写模块，本 ADR 注明以防误读。
2. **新用例 `application/usecases/slice_metrics_prefs_usecase.py`**：
   `SliceMetricsPrefsUseCase`（纯 Python，不依赖 Qt）：`load_prefs()` 薄转发；
   `save_prefs(*, 9 个关键字参数)` 承接原先在 Bridge 里的 9 参数 → dict
   组装。关键字-only 入参，与 Slot 的 9 个位置入参一一对应，组装逻辑只此一处。
3. **Bridge 改持 UseCase**：构造参数由 `slice_metrics_prefs_store` 改为
   `slice_metrics_prefs_usecase`（`main.py` 装配处构造
   `SliceMetricsPrefsUseCase(slice_metrics_store)`）；两个 QML Slot 签名与
   行为不变——有 UseCase 时委托，无 UseCase 时 load 返回 `{}`、save 静默
   无操作。全仓 grep 确认 Bridge 再无存储直引（静态契约测试锁死）。
4. **存储文件格式、键名、默认值全部原样保留**；行为变更为零。
5. **不改 QML**：两个 Slot 名与参数表不变，`TextLoadHubPage` 与
   `HubLoadDispatcher` 的调用方一字不动。

## 改动清单

| 文件 | 改动 |
|:---|---|
| `src/backend/ports/slice_metrics_prefs_store.py`（新） | Protocol `SliceMetricsPrefsStore`：load / save |
| `src/backend/application/usecases/slice_metrics_prefs_usecase.py`（新） | `SliceMetricsPrefsUseCase`：load_prefs / save_prefs（9 参数组装） |
| `src/backend/presentation/bridge.py` | TYPE_CHECKING 导入改 UseCase；构造参数改 `slice_metrics_prefs_usecase`；两 Slot 改委托 |
| `main.py` | 装配 `SliceMetricsPrefsUseCase(slice_metrics_store)` 注入 Bridge |
| `tests/test_adr482_slice_metrics_prefs_sink.py`（新） | 8 则：UseCase 组装/往返/原样透传、真实存储往返与缺省、Bridge 委托/无 UseCase 兜底、两则静态契约 |
| `docs/decisions/482-slice-metrics-prefs-sink.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 482 行） |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：例外改为已下沉（ADR-482） |

## 验证

- 目标测试：`tests/test_adr482_slice_metrics_prefs_sink.py` **8 passed**
  （静态契约在改前 HEAD 上必红：旧 `bridge.py` 含 7 处
  `slice_metrics_prefs_store`；行为测试覆盖委托与无 UseCase 兜底）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（482 行，0 行差异；编号 001–482 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr482.txt`）：**6626 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6618/0，+8 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 截图

- 本阶段无界面变化（只改存储下沉、加测试与文档，产品 QML 一字未动），无截图。

## 已知局限与遗留

- ADR-020 的已知遗留至此全部收口（`slice_metrics_prefs_store` 已下沉；Bridge 不再直持任何 Integration 存储对象——`open_library_view_state_store` 是 ViewState 存储，属 Presentation 层自有状态，不在此列）。
- 端口 Protocol 与 integration 实现类同名（`SliceMetricsPrefsStore`），属有意为之的结构化类型同名；若将来重命名实现类，须同步本 ADR 的说明，不改行为。
- 方向提问（2026-11-25）用户截至本轮未回复，未重问；下一轮方向仍待用户定。
- 推送导出需刷新到本提交（5 批 4 MiB，见 hidden_files/push-manifests/），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。
- CI 实际跑起来才能证明 ADR-481 的触发生效：推送后第一次 push 到远端 `dev/overhaul` 时复核 CI 日志（ADR-481 遗留，仍待推送）。

## ARCHITECTURE.md 同步

- 目录树只列到 `ports/` 与 `application/usecases/` 两级目录（ADR-020 同款：新增文件不逐项进树），两级目录均已在树内，无需改动；依赖规则表“Bridge 直接持有 Integration 对象 ❌”一行已是现行规则，本轮是该规则的又一次落实，不改表。
- 未新增/删除 `src/backend/` 目录，未改其他函数归属；其余章节不动。
