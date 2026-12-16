# ADR-736: 发布通道正确性——预发布不进 OTA、单份变更说明

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> `.github/workflows/build-release.yml` release job。
> 起因：ADR-735 记为已知残留的预发布通道与双份说明；
> PR #55 远端 head 仍 `8d1a345`（本地 ADR-726–735
> 修复待 voyager 推送后远端重跑，voyager 本轮仍不在线）。

## 背景

探针实测（改前）：

- workflow 对任何 `v*` tag 一律 `prerelease: false`，
  且无条件把 `version.json` 推 main。客户端
  `update_checker._version_gt('0.5.0-rc1', '0.4.5')`
  实测为 True——打一个预发布 tag，全体稳定用户都会
  收到预发布版 OTA 提示，GitHub Release 还标正式版。
- changelog 的前一 tag 取全仓版本排序第 2 名
  （`git tag --sort=-v:refname | sed -n '2p'`）：当前
  tag 不是最高版本时（热修复旧版、预发布）区间选错，
  甚至选到未来版本；无前一 tag 时 Full Changelog
  链接退化为 `...vX` 坏链。
- `generate_release_notes: true` 与自有 `body` 并存，
  GitHub 在 body 后再拼一份自动说明，两份
  What's Changed / Full Changelog 重复。

## 决策

- 带连字符的 tag（`v0.5.0-rc1` 等 semver 预发布形）
  即预发布：`prerelease: ${{ contains(github.ref_name, '-') }}`，
  且「发布 version.json 到 main」步骤加
  `if: ${{ !contains(github.ref_name, '-') }}`——预发布
  只建 GitHub Release 供手动下载测试，不进 OTA 通道；
  正式版 tag 行为不变。
- changelog 前一 tag 改
  `git describe --tags --abbrev=0 --match 'v*' HEAD^`
  （最近可达、排除当前 tag 本身；无则全量日志）；
  Full Changelog 链接仅在有前一 tag 时输出；输出
  分隔符加双 `$RANDOM` 防提交标题撞分隔符。
- `generate_release_notes: false`，说明只保留自有
  changelog 一份。
- 新增守卫 `tests/test_adr736_release_channel.py`
  （5 则）：预发布标记、预发布不推清单、单份说明、
  前一 tag 选取方式、compare 链接条件输出。

## 影响

- 产品代码零改动，无界面变化。预发布从「误推全体
  用户」变为安全的手动测试通道。
- 已知残留：预发布 tag 仍须与 pyproject/APP_VERSION
  三处一致（assert-version），`0.5.0-rc1` 形版本在
  pyproject 的 PEP 440 规范化与 uv 接受度未实测，
  真打预发布 tag 前需先验证；正式版发布路径不变。
