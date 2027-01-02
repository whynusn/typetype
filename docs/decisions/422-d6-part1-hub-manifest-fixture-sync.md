# ADR-422: D6-part1 客户端侧：vendored hub manifest 同步（源级 rights 暂丢弃）

<!-- 状态: accepted | 决策日期: 2026-11-13 | 最后验证: 2026-11-13 -->

> 日期：2026-11-13 ｜ 状态：已接受 ｜ 范围：`tests/fixtures/hub/ott-repo.json`（测试固件）

## 背景

D6-part1 在协议仓与 hub 仓落地了源级 `rights`（license / provenance / status）：
协议仓 `ott-repo.schema.json` 新增 `$defs.sourceRights`（commit 776f462），
hub `build` 后 `ott-repo.json` 六源全部带 `rights`（hub ADR-008）。
typetype 的 `tests/fixtures/hub/ott-repo.json` 是 live hub manifest 的
vendored 副本，`test_live_hub_manifest_matches_vendored_fixture` 要求
两者全等——该 fixture 自 D5-part2（jokeapi 入库）起已过期，本轮一并同步。

## 决定

1. `tests/fixtures/hub/ott-repo.json` 从 live 产物原样同步（含 jokeapi 源、
   六源 `rights`、刷新后的 `updated_at`）。同步后
   `test_ott_repo_manifest.py` 与 `test_ott_hub_integration.py` 全过。
2. 本轮不改 typetype 生产代码：`ott_sdk/manifest.py` 的 `_normalize_source`
   目前丢弃未知的源级键——新 manifest 的 `rights` 在当前客户端上被静默丢弃，
   加载与订阅不受影响（已用上述两组测试实测）。`rights` 不是信任判定输入，
   丢弃它不改变任何信任行为。
3. 客户端对 `rights.status` 的落地（`taken-down` 源停用、`disputed` 源警告
   展示、列表行权利信息）是 D6-part2 的工作，届时扩展 `_normalize_source`
   保留源级 rights 并接线到订阅/展示层。

## 未决 / 后续

- D6-part2：客户端 rights 落地 + 收口演练 + 收口 ADR。
- 每次 hub 侧 manifest 变化后，须同步更新本 fixture（测试本身会报红提醒，
  按其提示同步即可，不要放宽断言）。
