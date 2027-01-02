# ADR-851: Gitee/GitLab blob/tree 地址自动转 raw manifest 订阅

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ott_sdk 归一化纯核心、HubAddRepoDialog。
> 无界面布局变化（错误文案更新）。

## 盘点结论

ADR-850 只转 GitHub 仓库地址，并注明「Gitee 等其他托管
的 raw 形态与默认分支口径未实证，本轮不扩」。本轮查证：
Gitee raw 形为 `gitee.com/{owner}/{repo}/raw/{branch}/
{path}`，且**没有 HEAD 写法、必须写分支名**（公开项目
文档明说，2026-12-19 查证）；GitLab raw 形为
`gitlab.com/{project}/-/raw/{ref}/{path}`，blob/tree 形为
`/-/blob/{ref}/{path}`、`/-/tree/{ref}/{path}`，项目路径
可嵌套子组，地址栏常带 `?ref_type=heads` 与行号锚点。

两家 blob 形都以 `ott-repo.json` 结尾——旧校验放行，但
抓回的是 HTML 文件页不是 raw JSON，订阅必然解析失败，
比被拒更糟。tree 形则直接被拒。

## 决策

- **只转带显式 ref 的 blob/tree 形**：
  `normalize_repo_subscription_url` 新增 Gitee
  （`/{owner}/{repo}/blob|tree/{ref}...` → `/raw/...`，
  owner 认下划线、保留名不转）与 GitLab
  （`/{project...}/-/blob|tree/{ref}...` → `/-/raw/...`，
  项目段至少两段可嵌套子组，`?ref_type=heads|tags` 与
  `#L<n>` 行号锚点丢弃，其余查询串不转）。blob/tree
  段校验抽成 `_blob_tree_raw` 三家共用，GitHub 行为
  逐字不变。
- **主页/clone 形不猜**：Gitee 无 HEAD、默认分支未知，
  猜 master 会把 main 默认的仓转成 404；GitLab 主页形
  分不清子组与项目。两家主页/clone 原样返回交既有校验
  拒绝，错误文案补「Gitee/GitLab 文件页地址」给出可
  粘贴形态。
- **QML 同口径**：`HubAddRepoDialog._normalizeRepoUrl`
  镜像同一规则（提交前校验、`_awaitingUrl` 等待匹配、
  预览都按规范形），后端入口（addRepo/preview，ADR-850
  已接）兜底再转一次，订阅身份即 raw 形。
- 自托管 GitLab（非 gitlab.com）形态未实证，不扩。

## 验证

- `tests/test_adr851_gitee_gitlab_url_normalize.py`：
  Gitee/GitLab blob/tree 八形转 raw（含下划线 owner、
  嵌套子组、ref_type/行号锚点）、十八种不确定形态原样
  （主页/clone 不猜、非 manifest、保留名、自托管、
  凭据/端口、穿越段、已是 raw）、addRepo 入库 raw 形、
  预览 raw 形、QML 接线断言。
- 离屏探针（真 QML 对话框）与全量分片结果见提交信息。
