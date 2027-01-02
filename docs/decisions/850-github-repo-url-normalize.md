# ADR-850: GitHub 仓库主页/clone/blob 地址自动转 raw manifest 订阅

<!-- 状态: accepted | 决策日期: 2026-12-19 | 最后验证: 2026-12-19 -->

> 日期：2026-12-19 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ott_sdk 归一化纯核心、RegistryAdapter
> 添加/预览、HubAddRepoDialog。无界面布局变化（错误
> 文案更新）。

## 盘点结论

添加订阅只认以 `ott-repo.json` 结尾的地址（HCI H3
ADR-427），但用户手里最常有的形态是浏览器地址栏复制的
GitHub 仓库主页 `https://github.com/{owner}/{repo}` 或
`git clone` 处的 clone 地址——粘进来只会被拒，错误文案
还反问「你粘贴的是不是仓库主页地址？」。能确定性转换的
形态不该让用户自己拼 raw 地址；且 raw 形正是 jsDelivr
降级（`to_jsdelivr_url`）与 tag 钉扎（ADR-416）认的
形态，转换后三条链路一并可用。

## 决策

- **纯函数单点**：`ott_sdk.normalize.
  normalize_repo_subscription_url`（标准库、无网络）认
  五种形态并转 `raw.githubusercontent.com` 形：
  主页（www/http/.git/尾斜杠/`?tab=`/`#` 锚点同认）、
  `git@github.com:` 与 `ssh://git@github.com/` clone 形
  ——默认分支未知用 `HEAD`（GitHub API `download_url`
  同形，服务端解析默认分支，2026-12-19 经 PAT API
  实证）；`blob/{ref}/{path}/ott-repo.json` 与
  `tree/{ref}[/{subdir}]` 保留显式 ref。
- **不确定不猜**：releases/issues 等子页、GitHub 保留
  路径（settings/login/…）、带凭据/端口、穿越段、
  非 GitHub 主机一律原样返回，交既有校验拒绝；非
  str/超长不抛异常。Gitee 等其他托管的 raw 形态与
  默认分支口径未实证，本轮不扩。
- **后端兜底 + QML 同口径**：`RegistryAdapter.addRepo`
  与 `previewRepoManifest` 入口先规范化再校验/入库，
  订阅身份即规范形（去重、钉扎、IPFS CID 匹配都按
  规范形走）；`HubAddRepoDialog._normalizeRepoUrl`
  镜像同一规则，提交前校验、`_awaitingUrl` 等待匹配、
  预览都按规范形——否则 reposChanged 里的规范形 URL
  与等待中的主页形对不上，成功信号永不发（ADR-725
  等待匹配）。错误文案改为给出两种可粘贴形态，不再
  反问。

## 验证

- `tests/test_adr850_github_repo_url_normalize.py`：
  主页/clone 七形转 HEAD raw、blob/tree 保 ref、
  十八种不确定形态原样、毒化输入不崩、addRepo 入库
  规范形、预览规范形、QML 接线断言；既有
  `test_qml_hub_add_repo_dialog` 与 ADR-814 错误建议
  断言同步新文案。
- 离屏探针（真 QML 对话框）：12 例 QML 与后端逐例
  一致，填主页地址提交后 bridge 收到规范形、
  `_awaitingUrl` 同为规范形；全量分片结果见提交信息。
