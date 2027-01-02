# ADR-674: 凭据持久化真相收口——会话缓存不等于已保存

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `ports/token_store.py`（save/delete 返回 bool）、
> `integration/secure_token_store.py`（真相回传 + 空读不缓存）、
> `security/secure_storage.py`（成功清不可用标记、删加密死面）、
> `presentation/adapters/ai_text_adapter.py`、
> `application/gateways/wenlai_gateway.py`（承接真相）
> 前置：ADR-639 假成功收口、ADR-673 明示遗留「加密存储损坏
> 语义单独设计」。开轮查 CI：typetype PR #55 远端仍 75e2d28，
> 三平台红为已知（ADR-648 已修、ADR-640–673 未推）；voyager
> SSH Connection closed，待推积压不变（typetype
> 75e2d28..525f742 + 本轮、hub c525c27..f2fb7b6）。
> texts/hub PR 未查（PAT 无权限）。

## 背景

`SecureStorage.save_jwt/delete_jwt` 本就返回 bool，但
`SecureTokenStore` 把返回值丢弃、无条件写会话缓存，端口
协议也声明返回 None。探针实测三条假成功/毒化链：

- **写失败假报已保存**：密钥环不可用时 `save_token` 仍把值
  进缓存，`AiTextAdapter.updateApiKey` 无条件返回 True，
  设置页显示「已保存」且清空输入框——重启后 key 消失，
  用户无从知道。QML 本就有「保存失败」分支，只是永远
  走不到。晴发文登录同款：token 未持久化无任何留痕。
- **删失败假装已清除**：`delete_token` 失败仍缓存 None，
  会话内像已登出，密钥环里的旧 token 重启后复活——
  登出语义被静默破坏。
- **空读毒化会话**：`get_token` 把 None 永久缓存。「条目
  不存在」与「密钥环暂时读不到」在下层同为 None，启动期
  预读（container 必读 current_user/晴发文 token）一次失败
  即毒化整个会话：密钥环解锁、外部补录凭据后仍读不到。
  附带：一次瞬时故障把 `_unavailable_reason` 永久置位，
  `is_available()` 此后永假，诊断口径失真（实际读写仍在
  重试）。空字符串值同款被缓存为「有值」。
- **加密落盘死面**：`save_encrypted_data` 用固定盐
  （源码自注「生产环境用随机盐」）派生密钥，
  `load_encrypted_data` 是返回 None 的桩（注解却声明
  `-> dict`），全仓无任何调用方（ADR-600 只锁了现状）。
  留着它等于留一个看起来能用、实际固定盐且读不回的
  凭据存储入口。

## 决策

- **端口回传持久化真相**：`TokenStore.save_token /
  delete_token -> bool`。会话缓存保留既有降级语义（写
  失败值仍在会话内可用、登录态本次有效；删失败会话内
  已登出），但返回值如实报告持久层结果，调用方必须承接：
  `updateApiKey` 返回该 bool（设置页走既有「保存失败」
  分支、输入框不清空，`configChanged` 仍发以刷新
  「已配置」会话态）；晴发文登录/登出未持久化/未清除时
  `log_warning` 留痕（重启需重新登录 / 旧 token 可能复活）。
- **空读不缓存**：`get_token` 只缓存非空值；None 与空串
  归一为 None 且不进缓存，下次读取重试下层。代价是无凭据
  时每次查询多一次密钥环调用——查询点为属性绑定/登录
  判断，非热路径，可接受。
- **成功清标记**：任一成功读写（含删除不存在条目的幂等
  成功，后端可达已证）清 `_unavailable_reason`，
  `is_available()` 随真实状态恢复。
- **删加密死面**：`save_encrypted_data /
  load_encrypted_data` 整对删除，连同 json/Fernet/
  atomic_write 导入；ADR-600 的 E/F 三则改为缺席断言。
  真需要口令加密落盘时另行设计（随机盐 + 格式版本 +
  损坏语义），不复活固定盐实现。

## 已知局限

- 密钥环条目名仍为历史 `jwt_<key>` 前缀（任意秘密同用）：
  改名会让已存凭据全部读不到，需迁移设计，不在本轮。
- 写失败时设置页同时显示「保存失败」与「已配置」（会话
  态）：文案未区分会话/持久两态，先报真相，文案另议。
- `get_token` 仍不区分「不存在」与「读失败」：两者对
  调用方同为未配置；区分需端口改结果类型，收益不足。

## 验证

- 新增 `tests/test_adr674_credential_persistence_closure.py`
  15 则：写/删失败真相 + 会话语义 + 重启复活、空读不缓存
  两路、有值仍缓存、成功清标记三路、AI/晴发文调用方承接
  三路、死面缺席与端口口径。
- 目标面 129 passed（含 secure_storage/ADR-600/AI 适配器/
  ADR-489/606/545）；全量 11616 passed / 1 failed，失败为
  ADR-667 缓存写面盘点的 secure_storage 豁免登记过期（其
  唯一 atomic_write 面随死面删除），删登记后该文件与本轮
  测试 31 passed；合计 11617 = 上轮 11604 - ADR-600 合并
  减 2 + 新增 15，基线空、新增失败 0。ruff/分层/动态
  执行/ADR 索引 --check 过。
- 无界面变化（QML 无改动；「保存失败」为既有分支首次可达）。
