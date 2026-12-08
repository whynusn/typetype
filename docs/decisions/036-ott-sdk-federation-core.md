# ADR-036: OTT SDK 抽取第十五批——联邦层纯决策核心（Phase 3b-part15）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-035 收尾时把解释器残段收敛为全非纯层（DNS / httpx /
DSL / 正则子进程 / bs4 / 抓取循环），并留待下一批评估宣告
3b 完成。复查 3b 外围发现联邦层仍有一块成建制的纯计算段
未抽：`integration/ott_federation_provider.py` 里的客户端能力
协商与源声明提取——版本约束判定、requires 不兼容原因、
脚本 permissions/rights 声明、刷新策略映射，全部只读输入
dict、只做字符串/数值判定与容错缺省，不碰网络、缓存、
客户端构造与健康度状态。它与解释器残段的性质不同：不是
执行层，而是联邦聚合时复用的纯决策，理应进 ott_sdk。

## 决策

- 新增 `ott_sdk/federation.py`，原样迁移以下函数（公开名，
  判定逻辑、容错口径与返回文案零改动）：
  - `compare_versions` / `satisfies_ott_core` / `repo_incompatibility`
    （含 `CLIENT_OTT_CORE_VERSION` / `CLIENT_FEATURES` 常量、
    版本约束正则与运算符表）；
  - `declared_script_secrets` / `declared_script_network` /
    `declared_script_api_level`（permissions / rights 容错提取）；
  - `declared_refresh_policy`（source 公共 `refresh` 优先，
    `rule.schedule` 兼容，含 mode → interval 映射表）。
- 联邦模块原定义删除，改为薄转发：公开名直引 ott_sdk，
  旧私有名（`_compare_versions` 等）与两个常量保留为兼容
  别名——旧测试（`test_ott_requires.py`、`test_ott_rule_federation.py`）
  仍从 integration 模块导入，零改动通过；常量上的
  `noqa: F401` 即重导出标记。
- 联邦模块因此删去已无他用的 `re` 与 `Callable` 导入；
  其余 ruff 项（I001 / BLE001 / TRY004 / UP037）均在未动
  区域，与干净树逐项相同，属既有。
- 新增测试 `tests/test_ott_sdk_federation.py`（5 组纯函数测试，
  不引 integration、不做网络）：版本比较边界、约束运算符与
  非法约束、requires 三类不兼容与容错、脚本声明容错
  （含 bool 不是合法 api_level）、刷新策略映射与优先级
  （公共 refresh 合法 dict 时不回退 schedule、非 dict 时回退、
  cache_ttl_seconds 不映射）。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 非法版本约束返回 False 而非抛异常；`requires` 非 dict
  视为无声明，直接兼容。
- `client_features` 缺失列表按字母序输出，非 str 项忽略，
  空串不计入缺失。
- `declared_script_api_level` 拒绝 bool（bool 是 int 子类）
  与 ≤ 0 值；`declared_script_network` 过滤空白串但保留
  原串不 strip（与原实现一致）。
- `declared_refresh_policy`：`refresh` 为合法 dict 时即使
  mode 非法也不回退 `rule.schedule`；只有 `refresh` 非 dict
  时才回退；`cache_ttl_seconds` 不是刷新间隔，不映射。

## 不做

- endpoint priority 排序与健康度 failover 未动：`_InstanceClient`
  的失败计数与指数退避是有状态的调度，非纯函数，仍在联邦层。
- `_decorate_entries` / `_decorate_with_repo_meta` 未动：条目
  装饰依赖客户端类型与 manifest 上下文，留待后续批次评估。
- 3b 完成宣告仍未做：联邦装饰段与解释器执行层残段的
  归属评估留给下一批；本批只完成纯决策段的抽取。

## 验证

- ruff format 通过；新增文件与薄转发 ruff check 通过，
  联邦模块剩余 12 项均在未动区域（既有，非本批引入）。
- 定向测试 36 通过（新 SDK 测试 + test_ott_requires +
  test_ott_rule_federation）。
- 全量测试：1401 通过、4 跳过、28 失败 + 6 错误，失败集
  与 hidden_files/fail_after.txt 基线逐项一致（34 项全同），
  无新增失败；通过数较 part14 的 1396 增加 5 条新测试。
