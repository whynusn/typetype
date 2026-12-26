# ADR-733: checkout 不持久化凭据——GITHUB_TOKEN 不落盘

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：`.github/workflows/`
> 三个 workflow。起因：ADR-731/732 收口 workflow 假成功与
> actions 浮动 tag 后，继续审计 workflow 凭据面；PR #55 CI
> 三平台仍红（远端 head `8d1a345` 未变，本地 ADR-726–732
> 修复待 voyager 推送后远端重跑，voyager 本轮仍不在线）；
> Copilot 评审仍为 2026-12-08 一条 COMMENTED（额度不足，
> 无实质意见）。

## 背景

探针实测（改前，解析三 workflow YAML）：

- 共 13 处 `actions/checkout`（ci 5 / multi-platform 3 /
  build-release 5）均未设 `persist-credentials`，默认
  `true`：`GITHUB_TOKEN` 被写进工作区 `.git/config` 的
  extraheader，后续每个步骤都能读到——包括 pip 安装的
  第三方包、打包脚本与全量测试代码。
- release job 的 token 有 `contents: write`（ADR-731 已
  收窄到该 job），且同 job 还持有签名私钥 secret；token
  落盘意味着 job 内任何被攻陷的依赖都能直接推仓库。
- 其余 job 虽只读，落盘 token 仍扩大暴露面，且无任何
  步骤需要它：三 workflow 里唯一的联网 git 操作是
  release 发布 `version.json` 的 fetch + push，push 本就
  走显式 token URL，只有 fetch 还在依赖落盘凭据
  （`git fetch origin main`）。

## 决策

- 13 处 checkout 全部加 `persist-credentials: false`
  （release 的 `fetch-depth: 0` 保留，变更说明仍需完整
  历史）。
- release 发布步骤的 fetch 改走与 push 同形的显式 token
  URL，worktree 基于 `FETCH_HEAD`，不再依赖 `.git/config`
  里的凭据。
- 新增守卫 `tests/test_adr733_checkout_credentials.py`
  （4 则）：checkout 总数与逐处 `persist-credentials:
  false`、release 全历史保留、无 `git fetch/push origin`
  残留且 token URL 恰两处、其余 workflow 无联网 git 操作。

## 影响

- 产品代码零改动，无界面变化。CI 行为不变：checkout 本身
  仍用 token 拉取（只是不落盘），release 的 fetch/push
  凭据来源从落盘 extraheader 换成显式 URL。
- 新增 checkout 步骤时守卫会因总数变化失败，迫使显式
  决定是否关凭据持久化，而不是默认落盘。
