# ADR-1129: 钉扎同步回写与刷新补刷

> 日期：2026-12-31 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，RegistryAdapter 钉扎/刷新
> 路径。无新界面文字（R2），无截图。

## 起因

ADR-1127 推送后 PR #55 一组事件 Linux 与
macOS 检查红：ui_probe 场景
app-open-library-dialogs-keyboard 钉扎
v1.2.3 后等清除钉扎按钮可见，15 秒超时
（96 次尝试），后续 Tab 焦点断言连锁失
败；同 head 另一组事件全绿、本地 ui_probe
全绿，是竞态不是形态错误。

## 根因

两处叠加：

- 钉扎是本地配置（写盘即生效），但弹窗的
  已钉扎状态与清除按钮只靠 refreshRepos
  联网摘要回包更新——慢网下回包迟到，界面
  长时间停在未钉扎态；
- refreshRepos 在加载中直接 return：弹窗
  打开触发的摘要加载未完成时点钉扎，刷新
  请求被吞；在飞摘要若读的是变更前配置，
  回包不带新钉扎值，且无人补刷，清除按钮
  永不出现（不只是慢）。

## 决策

- setRepoPinnedRef 成功后同步回写
  _repos_cache 中该订阅的 pinned_ref 并
  emit 深拷贝，弹窗即时更新；随后照常
  refreshRepos + 后台物化。缓存无该条目
  时不 emit，靠刷新回包。
- refreshRepos 加载中到达的请求记
  _repos_refresh_pending（多次合并为一
  次），_on_repos_loaded /
  _on_repos_load_failed 回包后补刷一次。
  启停、信任、删除等同走 refreshRepos 的
  变更一并受益。

只改适配层时序，不改协议与界面；失败路
径（非法 ref 等）不变。

## 验证

新增 6 则守卫（钉扎同步 emit + 深拷贝、
清除钉扎 emit 空值、无缓存条目不 emit
但仍刷新、加载中请求记 pending 且回包后
补刷、失败回包同样补刷、无 pending 不多
刷）。目标测试、ruff、ADR 索引/分层/动
态执行门禁与全量测试结果见提交信息。
