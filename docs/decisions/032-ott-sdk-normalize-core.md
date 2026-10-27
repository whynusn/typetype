# ADR-032: OTT SDK 抽取第十一批——通用归一化 / 脱敏纯核心（Phase 3b-part11）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-031 收尾时判断“解释器只剩网络/子进程/bs4 集成与执行管线，
3b 的纯核心抽取基本收尾，下一批再评估是否还有可抽的纯段”。
复查发现解释器之外仍有一整块纯段未抽：`integration/ott_normalization.py`
（114 行）全程只用标准库（hashlib / pathlib / urllib.parse），
却被 8 个集成模块（ott_cached_fetcher / ott_client /
ott_federation_provider / ott_repo_manifest / ott_rule_interpreter /
ott_script_client / smart_router / update_checker）直接依赖。
它不是解释器专属，而是 OTT 客户端各层的共享归一化口径，
整模块迁移比再拆解释器残段更符合“纯段先行”的绞杀顺序。

## 决策

- 新增 `src/backend/ott_sdk/normalize.py`，原样迁移全部 8 个函数，
  语义零改动：`_script_authority` / `_bridge_authority`（URL/endpoint
  指纹命名空间）、`local_path_from_file_uri`、`to_jsdelivr_url`、
  `redact_url`、`safe_int`、`normalize_summary` / `normalize_source`。
- `integration/ott_normalization.py` 收敛为薄转发（`__all__` 含两个
  私有 authority 名，供 federation / script_client 的旧导入继续工作）；
  其余 7 个集成模块与全部旧测试零改动。
- 新增测试 `tests/test_ott_sdk_normalize.py`（16 条纯函数测试，
  不引 integration、不做网络）：authority 前缀/长度与命名空间隔离、
  Windows 盘符与 POSIX 路径、jsDelivr 映射与非 raw/短路径回 None、
  脱敏丢端口/路径/查询与非法回 `<invalid-url>`、safe_int 的 bool
  回 default、summary/source 固定形状与双写 char_count；
  `tests/test_ott_normalization.py` 等原测试零改动。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- authority 指纹取 sha256 前 12 hex，前缀 `script:` / `bridge:` 不变；
  不同 URL/endpoint 指纹隔离，不跨命名空间复用。
- `local_path_from_file_uri` 只处理 `/C:...` 形盘符前缀；
  `file://host/path` 时 host 被丢弃，与原实现一致。
- `to_jsdelivr_url` 仅当剩余段 ≥4 段时映射，否则回 None；
  非 GitHub raw URL 一律不降级。
- `redact_url` 只保留 scheme://hostname，端口亦丢弃；
  无 scheme 或无 hostname 回 `<invalid-url>`。
- `safe_int` 的 bool 一律回 default；`normalize_summary` /
  `normalize_source` 的 tags 非 list 回 []，char_count 与 charCount 双写同值。

## 不做

- 网络与缓存读写未动：jsDelivr 映射只是纯 URL 改写，
  真正的降级重试仍在 ott_cached_fetcher / smart_router。
- DSL 求值、正则子进程/bs4 执行、DNS 解析、抓取循环、entry 时间戳
  拼装未动：属执行层或非纯函数。
- 3b 至此：解释器外共享纯段已抽完；下一批再评估是否宣告 3b 完成
  并转入 Phase 4，或继续绞杀 ott_script_safety 的 AST 纯判定段。
