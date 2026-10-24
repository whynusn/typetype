# ADR-020: 分片进度存储下沉（Bridge 域拆分 3a，方案 B）

<!-- 状态: accepted | 决策日期: 2026-10-24 | 最后验证: 2026-10-24 -->

## 背景

AGENTS.md 已挂账的架构债：Bridge 直接持有 Integration 对象
TextSliceProgressStore，进度序列化/恢复/存储编排散落在 Bridge
（collectSliceResult / _update_progress_current_slice / _find_progress /
恢复与删除 Slot），违反“Bridge 直接持有 Integration 对象 ❌”。

## 决策

按 AGENTS.md 方案 B 下沉：

- 端口 `ports/slice_progress_store.py`（SliceProgressStore Protocol：
  load / save_progress / get_progress / delete_by_hash_key），实现类不变
  （integration.text_slice_progress_store）。
- 用例 `application/usecases/slice_progress_usecase.py`
  （SliceProgressUseCase，纯 Python 无 Qt）：key 解析 4 分支（原 collect
  与 update-current 两处重复实现合一）、collect 进度组装（下一片索引、
  advance_mode、shuffle_seed）、查找语义（hash 直查 + 标题前缀回退扫描，
  兼容旧格式 key）、存/取/删薄转发。
- `_compute_progress_key` 由 bridge 模块函数迁移为用例模块的
  `compute_progress_key`；bridge 以同名重导出，测试的
  `from bridge import _compute_progress_key` 不受影响。
- Bridge 构造参数由 `text_slice_progress_store` 改为
  `slice_progress_usecase`（main.py 装配处构造）；Bridge 保留全部 Slot
  与 coordinator/adapter 编排，`_find_progress` 收敛为用例委托（调用方
  不动）。全仓 grep 确认 Bridge 再无存储直引。

## 不做

- `slice_metrics_prefs_store` 仍由 Bridge 直持（纯 Slot 透传，无编排
  逻辑），不在本次下沉范围，留待后续批次评估。
- 存储文件格式、key 形态、查找回退语义全部原样保留；行为变更为零，
  全量 1247 passed，失败集与基线逐项一致。
