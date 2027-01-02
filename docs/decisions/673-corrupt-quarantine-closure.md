# ADR-673: 损坏文件隔离收口——解析失败回空不等于可以销毁原件

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `utils/quarantine.py`（新叶子单点）、历史/汇总/分片进度/
> 分片偏好/文库视图状态/本地长文与练单器进度共 7 个 JSON
> store、`config/runtime_config.py`（加载/补全/保存合并三面）、
> `integration/sqlite_char_stats_repository.py`（损坏重建）
> 前置：ADR-656 原子写防写一半崩溃、ADR-661/662/664 解析与
> 体量有界；本轮收读失败之后的覆盖销毁面。开轮查 CI：
> typetype PR #55 远端仍 75e2d28，三平台红为已知（ADR-648
> 已修、ADR-640–672 未推）；voyager SSH Connection closed，
> 待推积压不变（typetype 75e2d28..f5f8715 + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

各用户数据 store 的损坏处理此前统一是「解析失败 → 返回空 /
默认值」，而下一次保存原子覆盖原文件。探针实测三条销毁链：

- **历史/配置一个坏字节全丢**：`history.json` 尾随逗号
  （其余记录完好、可手工修复）→ `load()` 回空 → `save()`
  覆盖，原件无任何副本；`config.json` 同款且更急——
  `load_from_file` 损坏分支当场写默认配置覆盖，
  `_ensure_config_sections` 同款。超 64 MiB 上限
  （ADR-664）、形状非法（records 非 list、顶层非 dict）
  同走此路。原子写只保证覆盖动作本身不撕裂，保不住被
  覆盖的内容。
- **SQLite 损坏启动即崩**：字统计库文件不是数据库时
  `init_db` 抛 `DatabaseError: file is not a database`，
  `CharStatsService.__init__` 无人承接——次次启动次次崩，
  用户只能手工删库（数据全丢且无提示）。
- **不可读被误判损坏**：配置两条加载路径把 `OSError`
  （权限/磁盘）与解析失败同等处理并写默认覆盖——文件
  明明完好只是暂时读不到，也会被默认配置顶掉（保存若
  成功）。进度文件两处 `UnicodeDecodeError` 则根本不在
  捕获口径内，非 UTF-8 字节直接穿透崩调用方。

缓存面（源状态/条目快照/manifest/分段索引）可从网络或
原文再生，损坏回空重建无数据损失，不在本轮口径内。

## 决策

- **`utils/quarantine.py` 单点**：`quarantine_corrupt_file`
  把损坏文件改名隔离为同目录 `<name>.corrupt-<时间戳>`
  （重名加序号），原路径空出，调用方按文件不存在走既有
  空/默认语义；原件保留可手工修复找回。每份文件最多留
  3 份隔离副本、更旧删除（超限历史单份 64 MiB+，不无界
  堆积）；修剪按隔离时刻 mtime 判新旧——同秒序号在旧
  副本被修剪后会被复用，按文件名排序会先删最新一份
  （测试实测抓到）。空文件不隔离（无数据可保）；不存在/
  改名失败静默返回 `None`，隔离失败退化旧覆盖行为，
  绝不让隔离本身打崩调用方。
- **判定口径收紧**：只隔离确证损坏——`JSONDecodeError`、
  `FileTooLargeError`（超限）、`UnicodeDecodeError`、形状
  非法（顶层非 dict / records 非 list）。普通 `OSError`
  只回空/默认、不隔离不覆盖：配置加载不可读时回默认
  配置但不写盘，补全路径不可读直接跳过。
- **接入面**：7 个 JSON store 的 load、配置加载/补全/
  保存合并（运行期被外部改坏的配置保存前先隔离；持锁
  改名在 Windows 可能失败，失败退化旧行为）三面。
- **SQLite 确证损坏才重建**：`init_db` 捕获
  `DatabaseError` 后只认损坏标记（`not a database` /
  `malformed` / `is corrupt`）——`database is locked` /
  readonly 等 `OperationalError` 同为子类，搬走活库会丢
  数据，必须原样抛。确证损坏则隔离库文件（含 `-wal`/
  `-shm` 先于关连接搬走，关最后一条连接会删 WAL）后
  空库重建一次；半开连接不在 `_connection` 泄漏。

## 已知局限

- `-wal` 在库头损坏时已被 SQLite 打开过程自行丢弃，
  隔离不到（探针实测）；未 checkpoint 数据此形态下
  本就不可恢复，隔离只保库文件本体供手工修复。
- 隔离副本无 UI 入口：用户需到数据目录手工找回
  `.corrupt-*` 文件。先保数据，恢复入口另议。
- 缓存面与加密存储（secure_storage）不在口径内：前者
  可再生，后者损坏语义（密钥丢失 vs 文件损坏）需单独
  设计，不在本轮顺手改。

## 验证

- 新增 `tests/test_adr673_corrupt_quarantine_closure.py`
  15 则：隔离改名保字节/空与缺失跳过/修剪留最新 3 份、
  历史损坏与形状非法先隔离后覆盖、5 个 store 参数化、
  长文/练单器进度、配置三面、SQLite 损坏重建与
  locked 不隔离。
- 全量 11601 passed / 3 failed，3 失败均为本轮新文件
  引入（ADR 索引未 --apply、测试 read/write_text 缺
  encoding 触发 ADR-649 扫描），修复后三文件 29 passed；
  合计 11604 = 上轮 11589 + 新增 15，基线空、新增
  失败 0。ruff/分层/动态执行/ADR 索引 --check 过。
- 无界面变化（持久化层收口，QML 无改动）。
