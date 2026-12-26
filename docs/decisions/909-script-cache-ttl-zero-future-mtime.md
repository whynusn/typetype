# ADR-909: CI 收口（七）——脚本缓存 ttl=0 时 mtime 略在未来也不回退旧脚本

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，OTT 脚本缓存过期判定纯核心
> （ott_sdk/cache_expiry.is_cache_expired 的 inclusive
> 口径），无界面变化。

## 背景（实证）

PR #55 head eec026d0（ADR-908 推送后）CI 十六项检查
十五绿，Windows 一事件失败（另一事件同 head Windows
全过），唯一失败
`test_oversized_script_does_not_fall_back_to_existing_cache`：
旧缓存刚写入、ttl_seconds=0 强制刷新、新下载超大脚本
应被安全拒绝且不回退旧脚本，实际返回旧脚本。无新评审
（Copilot 仍为 2026-12-08 一条）。texts/hub 公开 API
本轮限流未复核（hub verify 无签名为既有治理例外，等
用户三选一拍板）。

根因：inclusive 口径只比 `age >= ttl`，注释假设 ttl=0
时 age 恒 >= 0。Windows 上文件 mtime 与 time.time()
时钟粒度不同，刚写入文件的 mtime 可略在未来、age 为
负，ttl=0 也判未过期——连下载都不发生。本地以未来
mtime 确定性复现：is_cache_expired(now+0.01, now, 0,
inclusive=True) 返回 False。影响不止测试：用户把
cache_ttl_seconds 设为 0（总是刷新）时，超大 /
checksum 不匹配 / AST 不安全三类安全拒绝都会被未来
mtime 的旧缓存绕过。

## 决策

- **inclusive 且 ttl <= 0 无条件过期**：在 age 比较
  之前直接返回 True，「总是刷新」不再依赖 age 符号。
- **其余口径不变**：ttl > 0 时时钟回拨（age 为负）
  仍不过期（两种口径）；默认口径 ttl=0、age=0 恰
  到期不过期的边界区分保留（fetcher / repo manifest
  两处调用方不改）；毒化时间量视为过期（ADR-724）
  不变。
- ott_script_client 薄壳注释与 ARCHITECTURE 缓存过期
  行同步新口径。

## 验证

- 新增 tests/test_adr909_script_cache_ttl_zero_future_mtime.py
  4 则：未来 mtime + ttl 0/负数 inclusive 必过期、
  ttl>0 时钟回拨与默认口径边界不变、未来 mtime 下
  超大下载与 checksum 拒绝均不回退旧缓存且确实
  发起下载（Windows 失败的确定性复现）。
- 目标 + 相关回归与全量比对见提交信息。
- 无界面变化、无截图。推送后三平台 CI 复核
  Windows 转绿。
