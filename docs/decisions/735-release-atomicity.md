# ADR-735: 发布原子性——先建 Release 再发布 OTA 清单

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：
> `.github/workflows/build-release.yml` release job。
> 起因：ADR-731–734 审计 workflow 假成功/漂移面后，
> 继续查发布链的失败顺序；PR #55 远端 head 仍
> `8d1a345`（本地 ADR-726–734 修复待 voyager 推送后
> 远端重跑，voyager 本轮仍不在线）。

## 背景

探针实测（改前，解析 release job 步骤顺序）：

- 顺序为「生成并验证签名 version.json → **发布
  version.json 到 main** → 生成变更说明 → **创建
  Release**」：OTA 清单先推 main，Release 后建。
- `version.json` 是客户端 OTA 入口：`update_checker`
  从 `raw.githubusercontent.com/whynusn/typetype/main/
  version.json` 拉取（jsDelivr/ghproxy 降级链同源
  main），清单内资产 URL 指向
  `releases/download/<tag>/...`。
- 若清单已推 main 而创建 Release 失败（资产上传
  失败、API 限流、action 异常），全部客户端立刻
  拉到新版清单、下载指向不存在的 Release 资产
  （404）；main 上清单已覆盖旧版，无自动回滚，
  只能人工再推一次旧清单或等下次发布。

## 决策

- 步骤重排为「生成并验证签名 version.json →
  生成变更说明 → 创建 Release → **发布
  version.json 到 main**」，清单发布为 release job
  最后一步；步骤内容零改动（纯重排 + 3 行注释）。
- 反向失败（Release 已建、推清单失败）只延迟 OTA
  通知：客户端继续看到旧清单，Release 页可手动
  下载；重跑 workflow 即可补推——清单推送本身
  幂等（diff 为空跳过提交），action-gh-release 对
  已存在 tag 为更新语义。
- 新增守卫 `tests/test_adr735_release_atomicity.py`
  （3 则）：创建 Release 在发布清单之前、发布清单
  为最后一步、生成清单在创建 Release 之前
  （version.json 也是 Release 资产）。

## 影响

- 产品代码零改动，无界面变化。发布失败的最坏
  结果从「全客户端 OTA 指向不存在资产」降为
  「OTA 通知延迟、可重跑补推」。
- 已知残留：`prerelease: false` 对 `v*-rc*` 类
  标签同样发布为正式版并推 OTA 清单，是否需要
  预发布通道待产品决策；changelog 与
  `generate_release_notes` 双份说明并存。
