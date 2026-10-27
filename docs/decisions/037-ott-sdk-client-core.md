# ADR-037: OTT SDK 抽取第十六批——OTT Core v1 客户端路由纯核心（Phase 3b-part16）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-036 收尾时留给下一批的归属评估仍未终结（联邦装饰段与
解释器执行层残段），但复查 `OttClient` 发现一块更小、更干净
的纯计算段先行可抽：Service / Static 双 profile 的试探顺序、
primary + mirror 候选 URL 列表、静态分段 dict 拼装——全部只
读输入参数、只做字符串/数值判定与哈希拼装，不碰网络、缓存
与分页循环。它与联邦装饰段的性质不同：不是有状态的聚合，
而是客户端每次请求前都会走的路由决策，理应进 ott_sdk。

## 决策

- 新增 `ott_sdk/client.py`，原样迁移以下内容（判定逻辑、
  容错口径与返回形状零改动）：
  - `profiles_to_try`（声明 service/static 只试其一，未声明/
    非法声明两者都试；构造层把非法声明归一为 None，本函数
    对非法输入同样返回两者都试，与原构造 + 方法组合语义一致）；
  - `profile_base_urls`（primary 在前，mirror 去重追加，空
    primary 不入列；调用方已做 `rstrip("/")`，本函数不再改写
    URL 形态）；
  - `build_static_segment`（`start_char` / `end_char` /
    `char_count` 按 Python 字符数计，`segment_size_hint` 小于 1
    时按 1 计，内容哈希为 UTF-8 sha256 带 `sha256:` 前缀）；
  - `DEFAULT_STATIC_SEGMENT_SIZE = 1000` 常量。
- `integration/ott_client.py` 原定义删除，改为薄转发：
  `_profiles_to_try` / `_profile_base_urls` / `_get_static_segment`
  的纯段分别委托给 ott_sdk，抓取回调、分页循环与归一化仍在
  客户端；`DEFAULT_STATIC_SEGMENT_SIZE` 由 ott_sdk 重导出，
  联邦与分段模块从 ott_client 的既有导入路径零改动。
- `ott_client.py` 因此删去已无他用的 `hashlib` 导入，ruff
  导入顺序按 isort 整理（`..utils.logger` 在 `.ott_normalization`
  之前）。
- 新增测试 `tests/test_ott_sdk_client.py`（5 组纯函数测试，
  不引 integration、不做网络）：声明/未声明/非法声明的试探
  顺序、候选 URL 排序与去重（含空 primary/mirror）、分段
  偏移与哈希、hint 钳制、中文按字符数而非字节数计。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `profiles_to_try` 对非法声明不抛异常，返回两者都试。
- `profile_base_urls` 不做 `rstrip("/")`：URL 形态归一化是
  构造层的职责，纯函数只做列表逻辑。
- `build_static_segment` 不校验 `segment_index`：index 为 0
  时 `start_char` 为负是原实现的算术结果，本批不修正。
- `char_count` 与 `end_char` 按字符数计：中文内容哈希仍用
  UTF-8 字节，长度与哈希口径不同是原实现的有意区分。

## 不做

- Service Profile 分页循环未动：`safe_int` 页数判定与“任一页
  失败则整列表失败”的半截拒绝仍在 `_list_service_entries`。
- `normalize_summary` / `normalize_source` 未动：已在
  ott_sdk.normalize，客户端继续复用。
- 联邦装饰段与解释器执行层残段的归属评估仍留给后续批次；
  本批只完成客户端路由纯核心的抽取。

## 验证

- ruff format 通过；新增文件与薄转发 ruff check 通过。
- 定向测试 39 通过（新 SDK 测试 5 + test_ott_client +
  test_ott_cross_repo_compatibility + test_ott_source_catalog +
  test_ott_text_provider_entries + test_ott_text_provider_segments +
  test_ott_static_from_legacy）。
- 全量测试：1406 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part15 的 1401 增加
  5 条新测试。
