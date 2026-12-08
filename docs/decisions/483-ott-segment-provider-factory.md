# ADR-483: OttSegmentProvider 工厂下沉到 Port

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`OttSegmentProvider` 工厂下沉——新端口 `ports/ott_segment_provider_factory.py` + 新实现 `integration/ott_segment_provider_factory.py` + `Bridge` 改持工厂 + `container.py` / `main.py` 装配改线 + 新测试 `tests/test_adr483_ott_segment_provider_factory.py` + `AGENTS.md` §8 陷阱条目收口
> 前置：ADR-482（分片指标偏好存储下沉；明确把 `bridge.py:2629` 的 `OttSegmentProvider` 懒加载定性为“provider 类兜底，非存储对象”而留在此轮之外）。本轮就是那个后续批次。

## 背景

ADR-482 收口时，Bridge 已不再直持任何 Integration **存储**对象，但
`grep` 全仓确认 presentation/ + application/ 里还剩最后一处 Integration
直引：`Bridge._make_ott_segment_provider` 持有 `ott_segment_provider_cls`
（Integration 类，由 container 注入），未注入时在方法内懒加载
`src.backend.integration.ott_segment_provider.OttSegmentProvider` 兜底。
这是 ARCHITECTURE.md 依赖规则表“Bridge 直接持有 Integration 对象 ❌”
的最后一处违反——类与存储对象只是持有形态不同，规则本身不区分。

## 实测发现：改前先确认直持的范围

- `grep` 全仓：`ott_segment_provider_cls` 只出现在五处——`container.py`
  装配（`Adapters` 字段 + `create_adapters` 传入类对象）、`main.py`
  装配（以关键字传入 Bridge）、`bridge.py`（构造参数、赋值、工厂方法内
  各一处）；测试仓两处（`test_bridge_injection.py` 锁注入类 + 懒加载兜底、
  `test_container_adapters.py` 锁 `Adapters` 携类）。QML 不直接碰该类，
  唯一调用方是 Bridge 的 `loadFederatedEntrySegment` Slot。
- 改前行为基线：有注入类时按 5 参数实例化；无注入时懒加载默认实现兜底。
  调用方已处理 `provider is None`——`TextAdapter.buildProviderTextSession`
  在 `provider is None` 时返回 `None`，`loadFederatedEntrySegment` 随即发
  `textLoadFailed("无法加载联邦文本分段")`——故“无工厂返回 None”是现成
  的失败路径，不必新造。
- 工厂形态的选择：创建本身是纯构造、无编排逻辑可收进 UseCase（与 ADR-482
  的 9 参数组装不同），故不新设 UseCase；Port + 工厂实现是 ADR-020/482
  模式在“纯工厂”上的等价套用，不引入新模式。

## 决定

1. **新端口 `ports/ott_segment_provider_factory.py`**：Protocol
   `OttSegmentProviderFactory`（`create(source, entry_id, revision_id,
   total_chars, source_segment_size) -> TextSegmentProvider`），另附源协议
   `OttSegmentSource`（`fetch_ott_segment(...) -> dict | None`，与
   integration 内既有的 `_SegmentSource` 同形、默认值同为 1000，与
   `DEFAULT_STATIC_SEGMENT_SIZE` 一致）。实现类
   `integration.ott_segment_provider_factory.OttSegmentProviderFactory`
   每次 `create` 新建一个 `OttSegmentProvider`；无状态，由 container
   装配一次复用。端口与实现同名、不同模块（ADR-482 同款有意为之的结构化
   类型同名），各导入点均显式写模块，本 ADR 注明以防误读。
2. **Bridge 改持工厂**：构造参数由 `ott_segment_provider_cls` 改为
   `ott_segment_provider_factory`（`container.py` 的 `Adapters` 字段同步
   改名，`create_adapters` 改为装配 `OttSegmentProviderFactory()` 实例；
   `main.py` 装配改线）；`_make_ott_segment_provider` 只调
   `factory.create(...)`，未注入时返回 `None`——**懒加载兜底删除**，
   Bridge 不再有任何 Integration 直引（静态契约测试锁死）。
3. **失败路径不变**：未注入工厂时 `loadFederatedEntrySegment` 走既有
   `built is None → textLoadFailed("无法加载联邦文本分段")`；直接构造
   Bridge（测试/独立使用）不再自动获得默认实现——有意为之：默认实现
   本就是被移除的耦合，调用方须经 container 装配。
4. **不改 QML**：`loadFederatedEntrySegment` 的 Slot 签名与行为不变；
   `OttSegmentProvider` 实现类一字未改，分段拼接/缓存语义原样保留。

## 改动清单

| 文件 | 改动 |
|:---|---|
| `src/backend/ports/ott_segment_provider_factory.py`（新） | Protocol `OttSegmentProviderFactory` + `OttSegmentSource` |
| `src/backend/integration/ott_segment_provider_factory.py`（新） | `OttSegmentProviderFactory`：`create` 新建 `OttSegmentProvider` |
| `src/backend/presentation/bridge.py` | TYPE_CHECKING 导入改 Port；构造参数改 `ott_segment_provider_factory`；`_make_ott_segment_provider` 改调工厂、删懒加载兜底 |
| `src/backend/config/container.py` | `Adapters` 字段改名；`create_adapters` 装配工厂实例 |
| `main.py` | 装配 `ott_segment_provider_factory=adapters.ott_segment_provider_factory` |
| `tests/test_adr483_ott_segment_provider_factory.py`（新） | 6 则：真实工厂可用性/每次新建实例、Bridge 委托/无工厂返回 None、两则静态契约 |
| `tests/test_bridge_injection.py` | 注入测试改工厂形态；懒加载兜底测试改为无工厂返回 None |
| `tests/test_container_adapters.py` | `Adapters` 携工厂实例断言 |
| `docs/decisions/483-ott-segment-provider-factory.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 483 行） |
| `AGENTS.md` §8 | “进度持久化编排残留”陷阱条目：补 ADR-483 收口 |

## 验证

- 目标测试：`tests/test_adr483_ott_segment_provider_factory.py` +
  `tests/test_bridge_injection.py` + `tests/test_container_adapters.py` +
  `tests/test_ott_text_provider_segments.py` **20 passed**（静态契约在改前
  HEAD 上必红：旧 `bridge.py` 含 `from src.backend.integration...` 懒加载
  与 `ott_segment_provider_cls` 共 4 处）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（483 行，0 行差异；编号 001–483 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr483.txt`）：**6632 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6626/0，+6 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 截图

- 本阶段无界面变化（只改工厂下沉、加测试与文档，产品 QML 一字未动），无截图。

## 已知局限与遗留

- ADR-482 的已知遗留至此全部收口（Bridge 不再直引任何 Integration 对象——`bridge.py` 内已无 `integration` 导入；`open_library_view_state_store` 是 ViewState 存储，属 Presentation 层自有状态，不在此列；`TextAdapter` 仍持有 `FileSegmentProvider` / `InMemorySegmentProvider` 两个实现类——那是 Adapter 层的既有形态，不在 Bridge 规则范围内，不属本轮遗留）。
- 端口 Protocol 与 integration 实现类同名（`OttSegmentProviderFactory`），属有意为之的结构化类型同名；若将来重命名实现类，须同步本 ADR 的说明，不改行为。
- 方向提问（2026-11-25）用户截至本轮未回复，未重问；下一轮方向仍待用户定。
- 推送导出需刷新到本提交（5 批 4 MiB，见 hidden_files/push-manifests/），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。
- CI 实际跑起来才能证明 ADR-481 的触发生效：推送后第一次 push 到远端 `dev/overhaul` 时复核 CI 日志（ADR-481 遗留，仍待推送）。

## ARCHITECTURE.md 同步

- 目录树只列到 `ports/` 与 `application/usecases/` 两级目录（ADR-020 同款：新增文件不逐项进树），两级目录均已在树内，无需改动；依赖规则表“Bridge 直接持有 Integration 对象 ❌”一行已是现行规则，本轮是该规则的最后一次落实（此后 Bridge 零 Integration 直引），不改表。
- 未新增/删除 `src/backend/` 目录，未改其他函数归属；其余章节不动。
