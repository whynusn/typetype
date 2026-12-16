# ADR-658: scripts 原子写收口——三脚本直写改走 atomic_write 单点

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：`scripts/char_stats_sync.py`、
> `scripts/gen_version_manifest.py`、`scripts/regen_adr_index.py`、
> `tests/test_atomic_write_closure.py` 盘点范围
> 前置：ADR-656 后续候选（scripts 独立 CLI 未走单点）；开轮查 CI：
> typetype PR #55 远端仍 75e2d28，三平台红为已知（ADR-640–657
> 修复未推）；voyager SSH Connection closed，待推积压不变
> （typetype 75e2d28..f5cc82f + 本轮、hub c525c27..f2fb7b6）。

## 背景

ADR-656 把 src 内写面收敛到 `utils.atomic_write` 并以 AST 盘点
锁死，但盘点只扫 `src/`，`scripts/` 三个脚本仍直写目标文件，
共 17 处 `write_text`：

1. **char_stats_sync 15 处**：10 处 `--out` 导出（全量/增量快照、
   报告、日汇总、榜单、轨迹、按日明细）、4 处 `--backup-to`
   备份（import/restore/daily-import/daily-delete 前）、1 处
   账本/回执载荷。直写写一半崩溃/磁盘满即截断原文件：备份
   场景尤其坏——「备份写失败则取消导入」只保住库，旧备份本身
   已被截断毁掉，安全网先于它要防的操作失效；增量导出两段
   提交（ADR-136）靠写盘成功才推进水位，直写半截文件会被
   当作成功推进，水位与文件内容对不上。
2. **gen_version_manifest 1 处**：CI 发版链写签名
   `version.json`。半截清单若被后续步骤当产物上传，客户端
   验签/解析全挂；覆盖旧清单时新旧一起丢。
3. **regen_adr_index 1 处**：`--apply` 重写索引 README，
   半截写入留损坏索引，且 `--check` 之后才发现。
4. **口径不一致**：全量导出写失败此前未捕获、裸抛 traceback；
   增量导出与其余子命令都是打印错误 + 返回码 2。

## 决定

1. **全量迁移**：17 处改走 `atomic_write_text`（同目录唯一名
   临时文件 → fsync → 权限对齐 → replace → 目录 fsync，失败
   清理且原文件完好，语义见 ADR-656）。char_stats_sync 本就
   导入 src 包，直接加一行导入；gen_version_manifest 与
   regen_adr_index 此前不导入 src，各按脚本自身位置把仓根
   插入 `sys.path` 再导入叶子模块 `src.backend.utils.
   atomic_write`（纯标准库依赖，`src`/`backend` 为命名空间包，
   不拉 Qt/第三方；regen 的导入根按脚本位置而非 `--repo`
   参数，合成仓测试不受影响）。系统 python3 跑
   `regen_adr_index.py --check` 实测通过，证明无新依赖。
2. **全量导出写失败收齐**：与增量导出同款 try/except，
   打印「无法写入快照」+ 返回码 2，不再裸抛 traceback。
3. **盘点扩围**：`test_write_surface_inventory` 扫描范围由
   `src/` 扩到 `src/` + `scripts/`，登记表不变（scripts 内
   不再有直写点），防回潮。

## 影响

- 备份/导出/清单/索引写失败时原文件完好、无 `.tmp` 残留；
  增量导出水位只在完整文件落盘后推进。7 则收口测试
  （`tests/test_adr658_scripts_atomic_write.py`：全量/增量/
  备份三处 replace 失败注入保原 + 返回码、覆盖成功无残留、
  gen 清单失败保原退出 1、regen apply 成功/失败两态）。
- 语义变化（与 ADR-656 src 侧同款，已知并接受）：目标是
  符号链接时 replace 替换链接本身而非跟随写入链接目标；
  目标只读但目录可写时由报错变为成功替换（权限位沿用）。
- 无界面变化，不附截图。
- 后续候选：推送积压后看三平台 CI 新暴露面；Feistel/文件
  分段组合符段界（ADR-657 已知局限）。
