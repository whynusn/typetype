# ADR-038: OTT SDK 抽取第十七批——ott-script 下载校验纯核心（Phase 3b-part17）

<!-- 状态: accepted | 决策日期: 2026-10-28 | 最后验证: 2026-10-28 -->

## 背景

ADR-037 收尾时留给下一批的归属评估仍未终结（联邦装饰段与
解释器执行层残段），但复查 `ott_script_client.py` 发现一块更
小、更干净的纯计算段先行可抽：脚本缓存键、下载 URL 最小
校验、期望 checksum 归一化与比对——全部只读输入参数、只做
字符串/数值判定与哈希比对，不碰网络、缓存读写、AST 检查
与沙箱执行。它与 AST 安全检查（ADR-034）的性质不同：不是
源码内容判定，而是下载前与缓存命中时的准入校验，理应进
ott_sdk。

## 决策

- 新增 `ott_sdk/script_download.py`，原样迁移以下内容（判定
  逻辑、容错口径与返回形状零改动）：
  - `script_cache_key`（URL 的 UTF-8 sha256 前 16 位 hex，
    加 `script-` 前缀）；
  - `validate_script_url`（仅 http/https，host 非内网 IP 字
    面量；域名形式放行，公网性由 manifest 审核保证——本地
    实现，不复用规则解释器的 `validate_url`，后者做 DNS 解
    析且限 80/443 端口，下载路径不需要这么重，也避免测试
    依赖真实 DNS）；
  - `normalize_expected_checksum`（容忍 `sha256:` 前缀与
    大小写，返回小写 hex）；
  - `checksum_matches`（期望为空视为放行，否则比对源码
    UTF-8 sha256）。
- `integration/ott_script_client.py` 原定义删除，改为薄转发：
  `script_cache_key` 与 `_validate_script_url` /
  `_checksum_matches` 为 ott_sdk 的导入别名，调用点零改动；
  `_normalize_expected_checksum` 在原模块内仅被
  `_checksum_matches` 内部使用，随实现迁移后不再由调用方
  导入，故不在薄转发中保留（SDK 侧仍公开，供纯函数测试
  与后续调用方直接使用）。
- `ott_script_client.py` 因此删去已无他用的 `ipaddress` 与
  `urlparse` 导入及 `_CGNAT_NETWORK` 常量（CGNAT 判定随
  校验实现迁入 ott_sdk）；`hashlib` 仍被文件内其余位置使用，
  予以保留；ruff 导入顺序按 isort 整理（标准库与第三方之间
  补空行）。
- 新增测试 `tests/test_ott_sdk_script_download.py`（6 组纯函数
  测试，不引 integration、不做网络）：缓存键形状与确定性、
  公网域名/IP 放行、scheme 与 host 形态拒绝、内网/CGNAT/
  组播/未指定/IPv4-mapped 环回 IP 字面量拒绝、checksum
  前缀与大小写归一化、空期望放行与错误摘要拒绝。
- `ott_sdk/__init__.py` 包说明与 ARCHITECTURE.md 目录树、
  函数归属表同步更新。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- `validate_script_url` 对域名形式 host 一律放行：不做 DNS，
  公网性由 manifest 审核保证，与规则解释器的重校验策略有
  意区分。
- `validate_script_url` 对非字符串输入返回 False 而非抛异常，
  与原实现 `isinstance` 守卫一致。
- `checksum_matches` 期望为空视为放行：无 checksum 声明的
  旧缓存与旧脚本仍可服务，校验只在声明存在时生效。
- `normalize_expected_checksum` 不校验 hex 长度与字符集：
  非法期望只会在比对时自然不匹配，本批不收紧。

## 不做

- 流式下载未动：`_download_limited` / `_download_once` 的
  路由降级与字节上限仍在 `ScriptCache`。
- 缓存读写未动：TTL、原子写与离线回退仍在 `ScriptCache`。
- AST 检查与沙箱执行未动：已在 ott_sdk.script_safety，
  子进程执行仍在 `ScriptSandbox` / `ott_script_runner.py`。
- 联邦装饰段与解释器执行层残段的归属评估仍留给后续批次；
  本批只完成 ott-script 下载校验纯核心的抽取。

## 验证

- ruff format 通过；新增文件与薄转发导入段 ruff check 通过，
  薄转发文件剩余 3 项均在未动区域（与 HEAD 基线同一集合：
  UP037 引用注解、SIM102 嵌套 if 两处）。
- 定向测试 95 通过（新 SDK 测试 6 + test_ott_script_client +
  test_ott_sdk_script_safety + test_ott_client）。
- 全量测试：1412 通过、4 跳过、28 失败 + 6 错误，失败集
  按测试 ID 与 hidden_files/fail_after.txt 基线逐项一致
  （34 项全同），无新增失败；通过数较 part16 的 1406 增加
  6 条新测试。
