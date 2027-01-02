# ADR-028: OTT SDK 抽取第七批——规则请求 URL 纯语法校验（Phase 3b-part7）

<!-- 状态: accepted | 决策日期: 2026-10-27 | 最后验证: 2026-10-27 -->

## 背景

ADR-027 抽出快照目录读取模型后，3b 在解释器里剩下的纯部分
只剩一处：`integration/ott_rule_interpreter.py` 的
`validate_url` 前半段——scheme、端口、host 形态、localhost
字面量与字面量 IP 拦截，全程不碰网络；后半段域名分支依赖
DNS 解析（socket），是网络行为，不可纯化。`_url_dns_failed`
与 `_pin_url` 的 DNS 段同样属网络层，本批不动。

## 决策

- 新增 `src/backend/ott_sdk/url.py`，边界与 rule 相同：仅标准库，
  无 Qt、无网络（含 DNS）、无日志、无 httpx。它 import
  `ott_sdk.rule` 的 `parse_numeric_ip_literal` /
  `is_blocked_address`（rule 不 import url，无循环依赖）。
- `classify_url(url) -> UrlSyntax`（frozen dataclass，
  `kind` / `allowed` / `hostname` 三段），口径与原实现逐字一致：
  - rejected：非字符串、空白、`urlparse` 抛错、scheme 非
    http/https、端口解析抛错或不在 None / 80 / 443、host 为空、
    含 `%`、含非 ASCII、host 小写去尾点后为 localhost /
    localhost.localdomain。
  - literal：非点分 IPv4 字面量先按 rule 口径判，任一字面量
    IP（含 IPv4 映射 IPv6）按 `is_blocked_address` 判，
    `allowed` 即最终 verdict，无 DNS 环节。
  - domain：`hostname` 为小写去尾点后的 host，调用方须自行
    DNS 解析并对全部解析结果逐一做地址拦截；解析失败一律拒绝。
- 调用方收敛为薄壳，语义零改动：解释器的 `validate_url`
  按 `classify_url` 结果分流——rejected → False、literal →
  `allowed`、domain → 原 DNS 循环（解析失败拒绝、任一解析
  结果被拦截即拒绝）；`_url_dns_failed` 与 `_pin_url` 不动。
- 新增 `tests/test_ott_sdk_url.py`（12 条纯函数测试，不引解释器、
  不做 DNS，覆盖 scheme / 端口 / 编码与 IDN host / localhost
  四变体 / 字面量拦截 / 公网字面量放行 / domain 归一化）；
  `tests/test_ott_rule_interpreter.py` 等原集成测试零改动。

## 有意的微小偏离（无）

- 本批无偏离：超 32 位纯数字串（如 4294967296）不进字面量分支、
  `ipaddress` 亦不认，落入 domain——与原实现逐段一致，调用方
  DNS 段再定其生死，新测试将其锁定为口径而非修正。

## 不做

- `_url_dns_failed` 未动：它只在 `validate_url` 已拒绝后被调用，
  且其判定含调用点上下文（区分“配置非法 []”与“域名暂时解析失败
  None”），不宜随纯函数改动；它内部的 `%` / 非 ASCII / 字面量
  复核仍保留原样。
- `_pin_url` 未动：请求时重解析 + 内网拦截，属网络层。
- 正则提取（regex_worker 子进程）与 CSS 提取（bs4）未动：非纯函数。
- 抓取循环、DSL 求值、entry 拼装未动：属执行层。

## 验证

- 目标测试：`test_ott_sdk_url.py` 12 passed；SDK 相关目标测试
  （rule / pipeline / execution / snapshot / trust / manifest /
  解释器）共 186 条，184 passed，失败 2 条与
  `hidden_files/fail_after.txt` 基线逐项相同（既有环境性失败：
  `TestJsonDepthGuard` 两条）。
- 本轮 ruff 告警中解释器文件的 3 条为 HEAD 已有旧代码
  （bs4 裸 `except Exception`、导入块排序、`timezone.utc`，
  对 HEAD 原文件复核同样 3 条）；新增文件 ruff check/format 干净。
- 全量测试见提交信息（须与基线逐项比对，新增失败为零）。
