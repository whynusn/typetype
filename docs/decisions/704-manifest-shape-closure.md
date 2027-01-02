# ADR-704: repo manifest 远端形状收口——priority 单点与有界清洗

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `src/backend/ott_sdk/manifest.py`（validate_repo_manifest 归一单点）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），Copilot 评审无新增；
> voyager SSH 连接关闭，待推积压不变，下轮先补推。

## 背景

ADR-703 后审计候选首选：订阅 manifest 的唯一归一单点自身
可被远端毒化击穿，探针实测：

- mirror priority 用 `str(v).isdigit()` 守卫后裸 `int()`：
  `"²"`（上标数字，isdigit 为真）抛 ValueError、
  `"9"*5000` 撞 int 转换上限。调用方均无兜底，一份毒化
  manifest 让联邦客户端构建整体崩；缓存存原始 dict、
  读时再 validate，毒化缓存每次读重崩、不自愈。
  endpoint priority 另一套口径（裸 int + 只设下界），
  `10**400` / True 原样透传。
- `max_entries: 10**400` 原样透传直达 QML（bool 也算
  int，True→1）；`min_api_level` 同款无上界。
- `license` / `updated_at` / `expires_at` / `description`
  / label 等 `str(x or "")` 把容器垃圾化成
  `"{\"a\": 1}"`、`"['x']"` 直达展示面。
- `default_enabled: "false"` / `"0"` 经 `bool()` 为 True，
  停用源照样启用；`requires_credentials`、
  `trust.required` 同病（与 ADR-703 晴发文 isActive 同族）。
- repo_id / authority / rule_id / source_id / checksum /
  trust 签名公钥 / revocations / permissions 条目 / 各类
  URL 均无长度界（8 MiB 字节上限兜底，但身份字段进
  分组键与快照）。

## 决策

1. **priority 单点** `_priority`（mirror 与 endpoint
   共用）：只认非 bool int / 有限 float / ASCII 数字串，
   钳 [1, 10^6]，非法回 1；超长数字串直接贴上界，
   不进 int()。
2. **布尔标志单点** `_bool_flag`：只认 bool、0/1、
   `"true"/"1"/"false"/"0"`，其余回各字段缺省
   （default_enabled 缺省 True、requires_credentials 与
   trust.required 缺省 False）。
3. **文本只认 str** `_text`：容器/数字回缺省（label 回
   身份字段），不 `str()` 垃圾化；展示字段按既有上限
   截断，license/updated_at/expires_at 补界。
4. **身份字段长度门** `_identity` / `_url`：repo_id
   （≤4096）/ version（≤64）超界整份拒绝；authority /
   rule_id / bridge_kind / source_id / checksum /
   snapshot_hash / revocations content_hash 超界丢源
   或丢字段，不截断防碰撞（ADR-670 口径）；URL ≤4096、
   trust 签名/公钥 ≤4096、permissions 条目 ≤4096。
5. **计数钳制**：max_entries 拒 bool、钳 [0, 10^15]；
   min_api_level 钳 [1, 10^6]。合法 manifest 逐字
   不变（验签走原始 dict，归一输出变化不影响签名）。

## 验证

- 收口测试 28 则
  （`tests/test_adr704_manifest_shape_closure.py`）：
  priority 十一形态（含两原崩点）、endpoint 同单点、
  布尔字符串形态、容器文本不垃圾化、label 回退、
  max_entries 钳制、身份超界拒绝、trust/revocations/
  URL/权限有界、合法 manifest 不变且输入不被改动。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 各封顶为防毒化口径而非业务配额；服务端若真有超限
  合法数据会被拒绝/丢弃，届时上调常量即可。
- 注册表索引解析（status 容器 unhashable 崩点）与条目
  详情/摘要归一为后续候选，本轮未动。
