# ADR-732: workflow actions SHA 钉版——浮动 tag 不再决定 CI 跑什么

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：`.github/workflows/`
> 三个 workflow + 新增 `.github/dependabot.yml`。起因：ADR-731
> workflow 假成功收口时把「actions 仍按大版本 tag 引用」记为
> 已知残留（SHA 需逐个核对上游）；PR #55 CI 三平台仍红
> （远端 head `8d1a345` 未变，本地 ADR-726–731 修复待
> voyager 推送后远端重跑，voyager 本轮仍不在线）；Copilot
> 评审仍为 2026-12-08 一条 COMMENTED（额度不足，无实质
> 意见）。本轮收口该残留。

## 背景

探针实测（改前，GitHub 公开 API 逐个解析浮动 tag）：

- 三 workflow 共 41 处 `uses:` 全部引用浮动大版本 tag，
  涉及 6 个 action：`actions/checkout@v4`、
  `actions/setup-python@v5`、`astral-sh/setup-uv@v4`、
  `actions/upload-artifact@v4`、
  `actions/download-artifact@v4`、
  `softprops/action-gh-release@v2`。
- 浮动 tag 由上游随时移动：CI 实际执行的第三方代码随 tag
  漂移、与本地测试基线脱钩（ADR-731 删未钉版 pip 安装是
  同一类问题，actions 这一层当时没收）；tag 或上游账号被
  攻陷时，恶意提交会直接在 CI 里执行，而 release job 持有
  `contents: write`（ADR-731 已把写权限收窄到该 job，
  但它跑的 checkout/download/gh-release 仍是浮动 tag）。
- 每个浮动 tag 当时指向的 commit 上都有对应 semver tag
  （checkout v4.4.0、setup-python v5.6.0、setup-uv v4.2.0、
  upload-artifact v4.6.2、download-artifact v4.3.0、
  action-gh-release v2.6.2），钉到这些 commit 行为与改前
  完全一致，零功能变化。setup-uv 的 v4 是 annotated tag，
  已解引用到其指向的 commit 再钉。

## 决策

- 41 处 `uses:` 全部改钉 40 位 commit SHA，行尾注释标明
  对应 semver（`actions/checkout@<sha> # v4.4.0` 形态）；
  同一 action 全仓只许一个 SHA，不许各 workflow 各钉一份。
- 新增 `.github/dependabot.yml`：只开 `github-actions`
  生态、每周检查、`open-pull-requests-limit: 5`。钉版的
  代价是不会自动跟进上游安全修复，更新通道就是 Dependabot
  开 PR 改 SHA+注释、人工审过再合——升级是显式提交，
  不是浮动 tag 的静默漂移。Python 依赖不在此列（走
  `uv.lock`，升级节奏由发版决定）。
- 守卫 `tests/test_adr732_actions_sha_pinning.py` 锁死：
  uses 总数与 action 清单、每处 SHA+semver 注释形状、
  同 action 单一钉版、无浮动 tag 残留、三 workflow job
  集合不变、Dependabot 配置形状。清单漂移（新增 action
  或改钉版）必须同步改守卫的 EXPECTED 表，逼升级留痕。

## 不做

- 不顺带升级任何 action 的大版本（如 checkout v5/v6）：
  本轮只把「现在跑的」钉死，升级走 Dependabot PR 逐个审。
- 不给 texts / hub 两仓做同样处理：本轮范围 typetype；
  两仓 workflow 现状未盘点，留待其 PR 推送后另行审计。
- 产品代码零改动，无界面变化。

## 验证

- 探针经 GitHub API 解析 6 个浮动 tag → commit → 同
  commit 的 semver tag，三段互相印证后才写入 workflow。
- 新增 5 则守卫 + ADR-731 守卫同跑 24 passed；三
  workflow YAML 解析与 job 集合不变；ruff check/format、
  分层/动态执行/打包/ADR 索引/verify-framework 过；
  全量六分片与空基线比对新增失败 0（数字见提交信息）。
