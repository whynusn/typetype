# ADR-557: 三处近失模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：三处近失模块剩余单点盲区目标测试收口（`tests/test_adr557_src_gaps.py` 新增 46 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-556（其“已知局限”点名下一处缺口为 18% 的 `qt_local_text_loader.py`、77% 的 `refresh_scheduler.py`、74% 的 `entry_snapshot_store.py`；本轮收口这三处）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-556 轮，`hidden_files/coverage_adr556_src.txt`）显示 `src/` 整体 85%（19780 句、2705 缺失、5950 分支、498 未走完弧），其中三处模块缺口全部可在进程内无网络收口：
- `integration/qt_local_text_loader.py` 18%（30 句 / 23 缺失 / 0 未走完弧）：`load_text`（13–29 行）与 `_resolve_path`（32–41 行）整函数未调用——此前没有任何测试调用过该加载器，只有 `container.py` 的 `create_infra` 构造过它。
- `integration/refresh_scheduler.py` 77%（35 句 / 8 缺失 / 1 未走完弧）：`start` 重入返回（27 行）、Qt 不可用降级（36–39 行）、`stop` 容错（47–48 行）、`tick` 容错（54–55 行）四条容错/重入弧未覆盖——既有 `tests/test_refresh_scheduler.py` 只走了主弧。
- `integration/entry_snapshot_store.py` 74%（142 句 / 35 缺失 / 13 未走完弧）：`save` 写容错（75、103–104 行）、`get` 非 dict（120 行）、`list` 遍历容错（132、134->130、136–137 行）、`list_all` 遍历容错（152、155、160–161、163、166、168->153、170–171 行）、`prune`/`prune_stale` 删容错（185–186、197–198 行）、`due_for_refresh` 遍历容错（205、208、214–215、217、232–233 行）、`clear_cache` 整函数（237–244 行）、`clear_authority` 容错（252->exit、254–255 行）——既有 `tests/test_entry_snapshot_store.py`（9 则）只走了主弧。

## 决定

1. **新测试 `tests/test_adr557_src_gaps.py` +46 则**，分三组（loader 12 则；scheduler 6 则；store 28 则）：
- loader `_resolve_path` ×4：qrc 前缀去 `qrc:` 留 `:`（`qrc:/texts/a.txt` → `:/texts/a.txt`）、绝对路径原样返回、bundle 候选存在时优先（`sys.argv[0]` 桩到 tmp bin 目录）、bundle 不存在时回退工程根（`pyproject.toml` 解析到仓根）。
- loader `load_text` ×6：绝对路径 utf-8 文件原样解码、gb18030 字节回退解码为“你好”、绝对路径缺失返回 None、缺失 qrc 资源返回 None、相对路径走 bundle 分支、相对路径走工程根回退分支（内容与仓根 `pyproject.toml` 逐字相等）。
- loader QFile 替身 ×2：`readAll` 抛 IOError 时重抛且 `close` 被调用（`finally` 语义）、`open` 失败时返回 None 且不调用 `close`（早返语义）。
- scheduler ×6：start 两次第二次直接返回（替身 QTimer 的 `start` 只调用 1 次、interval 钉死 60000、timeout 接的是 `scheduler.tick` 本身）；`interval_ms` 下限钳制 1000（100→1000、5000→5000）；QTimer 构造抛错时降级手动刷新（`_timer` 为 None、`_running` 保持 True、警告含“降级手动刷新”与原错）；`stop` 调用定时器的 `stop`（记录替身断言调用 1 次）；定时器 `stop` 抛错时吞掉且 `_timer` 置 None；`tick` 里 service 抛错时吞掉且警告含“tick 失败”与原错。
- store `save` ×5：非 dict 入参直接返回且不建快照根目录、缺 entry_id 或 authority 时不写盘（`list`/`list_all` 皆空、authority 目录不存在）、显式 `last_checked_at` 跳过旧快照读盘（写盘值即显式值）、无显式值时沿用旧快照的检查时间（900.0 不被第二次 save 的 captured_at 2000.0 虚刷）、写盘 OSError（authority 目录被占成文件）吞掉且 `get` 为 None。
- store `get` ×1：写盘 JSON 为非 dict（`[1, 2]`）时返回 None。
- store `list` ×4：缺目录返回 []、跳过非 `.json` 文件与 `.json` 目录（只剩真实条目）、跳过损坏 JSON 条目（`get` 返回 None 后循环继续）、`iterdir` 抛 OSError 时返回 []。
- store `list_all` ×7：缺根返回 []、跳过根下杂文件、跳过 `.json` 目录、跳过损坏 JSON/非 dict JSON/无 `_authority` 记录、幽灵条目（无 `_authority` 但 entry_id 指向已落盘的 `("", "e1")` 快照）仍被跳过、`iterdir` 抛 OSError 时返回 []。
- store `prune` ×1 / `prune_stale` ×1：`unlink` 抛 OSError 时吞掉（4 条全留）。
- store `due_for_refresh` ×3：缺根返回 []、跳过根下杂文件与损坏/非 dict JSON（只剩到期的 interval 条目）、`iterdir` 抛 OSError 时返回 []。
- store `clear_cache` ×3：缺根时无操作（根仍不存在）、有快照时删除并重建空根目录、`rmtree` 抛 OSError 时吞掉（快照仍在）。
- store `clear_authority` ×3：删除目标 authority 目录且只删它、缺目录时无操作、`rmtree` 抛 OSError 时吞掉（快照仍在）。
2. **平台桩**：与 ADR-556 同款——monkeypatch 打到被测函数实际取值的命名空间（模块顶层导入的 `QFile` 打 `qt_local_text_loader` 命名空间、函数内导入的 `QTimer` 打 `PySide6.QtCore` 属性、`log_warning` 打 `refresh_scheduler` 命名空间、`shutil.rmtree`/`Path.iterdir`/`Path.unlink` 打标准库属性）；真实 QFile 只读 tmp 真实文件（无需 QApplication 实例）；QTimer 全程替身（真实 QTimer 在无事件循环下只建不触发，断言不可靠）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr557_src_gaps.py` **46 passed**（首轮 40 passed + 1 失败：`_resolve_path` 的 qrc 期望值写错——`path[4:]` 含前导 `/`，应为 `":/texts/a.txt"`，系测试期望错误非生产问题；补 5 则后 46 passed：`clear_cache` 缺根弧、`save` 沿用旧检查时间、幽灵 authority、`clear_authority` 删目录、`stop` 调定时器；ruff check / format --check 过）。
- 覆盖率：定向覆盖跑（46 则 + 既有 `tests/test_refresh_scheduler.py`、`tests/test_entry_snapshot_store.py`、`tests/test_container_adapters.py` 与 `tests/test_adr550–556_src_gaps.py` 共 356 则）后三模块全部 100%——`qt_local_text_loader.py` 100%（30 句、0 缺失、0 未走完弧）、`refresh_scheduler.py` 100%（35 句、0 缺失、0 未走完弧）、`entry_snapshot_store.py` 100%（142 句、0 缺失、0 未走完弧）。
- 变异探针（`hidden_files/probe_adr557_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr557_src_gaps.log`）：
- 变异 **42 个：抓获 41，预期无操作 1，问题 0**。首轮 39 抓获、3 未抓获（Q2、R6、E2），补测试后重跑 41 抓获、1 预期无操作：Q2 为等价变异（见已知局限）；R6 补“stop 必须调定时器 stop”测试（记录替身断言调用 1 次）；E2 补 `list_all` 为空与 authority 目录不存在的断言（原只断言 `list` 为空时漏网——entry_id 为空写盘产物 `.json` 的 `Path.suffix` 为空，被 `list` 的后缀过滤静默跳过，见已知局限）。
- 全量：**8772 passed / 0 failed**（上轮 8726/0，+46 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：三模块 100%；`src/` 整体 85%（19780 句、2639 缺失、5950 分支、484 未走完弧）。与 ADR-556 轮相比：缺失行 2705→2639（−66，恰为本轮收口的 23 + 8 + 35 行）、未走完弧 498→484（−14，恰为三模块的 0 + 1 + 13 条未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/346/406/176/146/214 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `qt_local_text_loader._resolve_path` 的 `is_absolute` 分支不可观测（等价变异 Q2）：绝对路径时 `bundle_root / path` 与 `project_root / path` 都等于 path 本身，该分支只是可读性捷径；本轮只锁定语义，未改生产代码。
- `entry_snapshot_store.list` 的 `.json` 后缀判断对 `.json` 点文件不生效：`Path(".json").suffix` 为空（点文件无后缀）；entry_id 为空时写盘产物正是 `.json`，会被 `list` 的后缀过滤静默跳过（变异 E2 首轮漏网即因此）；`save` 的缺字段守卫已拦截空 entry_id，该路径只在守卫被绕过时出现；`list_all` 的 glob 不受此影响（`*.json` 能匹配 `.json`），本轮已用 `list_all` 断言锁定；未改生产代码。
- `refresh_scheduler` 的真实 QTimer 路径（真实 QApplication 事件循环下定时触发 `tick`）未覆盖——真实路径由 ui_probe 真机验收覆盖；本轮用替身定时器锁定接线（interval、connect、start/stop 调用）。
- `qt_local_text_loader` 的 qrc 真实资源路径（`":/..."` 能打开的 qrc 资源）未覆盖——缺失 qrc 资源返回 None 已锁定；真实 qrc 资源由打包后真机验收覆盖。
- 下轮候选：`runtime_config.py` 81%/144 行（缺口最大但语义杂，按段收口）；或 `_evaluate` 遗留包装删除（另立清理 ADR）。
