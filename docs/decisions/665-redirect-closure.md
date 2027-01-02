# ADR-665: 受控重定向收口——不跟随是假成功、无条件跟随是 SSRF

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `utils/http_body.py`（fetch_limited 受控跟随 +
> LimitedResponse 3xx 口径）、`ott_sdk/http_body.py`（同口径
> 策略 + urllib 受控 opener）、hub 客户端 / 注册表默认抓取、
> 脚本下载、规则解释器 fetch、更新检查下载与自建 Client
> 前置：ADR-663/664 已知局限外的新收口面（响应体量与本地
> 文件体量已收，重定向语义从未收口）；开轮查 CI：typetype
> PR #55 远端仍 75e2d28，三平台红为已知（ADR-648 已修、
> ADR-640–664 未推）；voyager SSH Connection closed，待推
> 积压不变（typetype 75e2d28..29f70ab + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限，
> 如实记录）。

## 背景

重定向在三条抓取路径上口径分裂，探针实证：

1. **httpx 侧一律不跟随且文本面假成功**：生产 Client 全部
   `follow_redirects=False`（ADR-011 0.A3 的 SSRF 守卫）。
   `fetch_limited` 原样返回 302，`LimitedResponse.
   raise_for_status` 只抛 ≥400——缓存抓取 `_fetch_text_once`
   把 302 正文（moved 页 HTML）当条目正文返回；JSON 面
   （manifest / 桥接 / 注册表条目）解析失败整源不可用。
   脚本下载、规则 fetch 走真实 httpx `raise_for_status`
   （3xx 即抛），源站迁址 / CDN 跳转即断。订阅一个会
   重定向的源（GitHub Pages 自定义域、http→https 升级、
   CDN 回源）是正常形态，此前全部不可用或假成功。
2. **urllib 侧无条件跟随**：`ott_sdk` 默认抓取
   （hub_client / registry）用默认 opener，探针实测
   https 可 302 降级 http、可跳 `127.0.0.1:2375`、
   `169.254.169.254`、带 userinfo 的目标、甚至
   `file:///etc/passwd`——`default_fetch_text` 会把本地
   文件内容当条目正文返回。这是订阅源服务器一跳即可
   触发的本地文件读 / 内网探测面。
3. **更新检查无条件跟随**：自建 Client
   `follow_redirects=True`（GitHub 资产 302 到签名 S3
   确实需要跟随），但同样可降级 / 跳内网；sha256 与
   Ed25519 验签在下载后兜底内容完整性，跳转目标本身
   无约束。

## 决策

受控跟随，策略单点、两处同口径内联（ADR-663 先例）：
`utils.http_body` 与 `ott_sdk.http_body` 各一份
`resolve_redirect` / `strip_sensitive_headers` /
`MAX_REDIRECTS=5` / `RedirectPolicyError(ValueError)`，
测试以参数表锁死两处口径一致。

策略：仅 301/302/303/307/308 且带 Location；相对
Location 按当前 URL 解析、去 fragment；目标仅
http/https；https 不降级；目标不带 userinfo；公网起始
URL 不得跳向私网/环回/链路本地/保留/CGNAT/组播字面量
（含非点分 IPv4 与 IPv4 映射 IPv6）与 localhost 名；
起始 URL 本身即私网字面量时视为用户自建 LAN 源，放行
私网跳转（不弄坏自托管 hub）；跨 origin 剥离
Authorization/Cookie/Proxy-Authorization/X-Api-Key/
Api-Key 与条件头 If-None-Match/If-Modified-Since
（ETag 是原 origin 语义，带过去换错误 304 或泄漏缓存
标识）；环路与超 5 跳拒绝。

各面迁移：

- `fetch_limited`：GET/HEAD 手工逐跳跟随，每跳强制
  `follow_redirects=False`（Client 级 True 不能绕过
  策略）；params/请求体只属首跳；非 GET/HEAD 不跟随
  （带凭据 POST 的跳转语义不由抓取单点决定）。
  `LimitedResponse.raise_for_status` 改为 3xx（304
  除外，manifest 条件请求口径不变）与 ≥400 同抛——
  未被跟随的 3xx 不再是成功。测试替身路径同口径跟随。
- `ott_sdk` urllib：`urlopen_with_redirect_policy`
  单点——起始 URL 仅 http/https（file/ftp 直接
  ValueError，本地 file:// manifest 有独立读取路径），
  自定义 redirect handler 每跳过策略、违规返回 None
  （→ HTTPError → 调用方按失败吸收）、跨 origin 剥头。
  hub_client / registry 默认抓取迁移至此；旧测试的
  urlopen 替身同步改 patch 新 seam。hub_client 的
  file:// 起始 URL 是本地静态实例既有形态（mini-client
  夹具实测，全量首跑因此 1 failed），显式走本地有界读
  ——起始 URL 由订阅配置给出、跳转目标由服务器给出，
  后者跳 file:// 仍拒绝。
- 脚本下载 `_download_once`：逐跳受控跟随，checksum /
  AST 校验在下载后不变；违规按下载失败回退缓存。
- 规则解释器 `_fetch`：逐跳受控跟随且**每跳重新
  `_pin_url`**（DNS 校验 + HTTP pin 与首跳同口径，
  跳转不能绕过 SSRF 守卫）；POST 在 301/302/303 转
  GET 并丢请求体，307/308 保留；跨 origin 剥头。
- 更新检查：自建 Client 改 `follow_redirects=False`；
  `_stream_download` 逐跳受控跟随（GitHub→S3 跨 origin
  https 正常放行），sha256 校验不变；`_get_json` 经
  `fetch_limited` 自动受控。

有意不改：智能路由探测（任意状态码=可达，口径本就
如此）；脚本 runner 门控 Client（ADR-570 已逐跳校验
白名单）；ApiClient SSE POST（自建 Client 不跟随 +
httpx raise_for_status 对 3xx 抛错，fail-closed）。

## 已知局限

- 域名解析到私网（DNS rebinding）不在纯策略内：与起始
  URL 同口径，只有规则解释器做 DNS 校验 + pin；其余
  面起始 URL 本就可指向任意域名，跳转不新增该面。
- 起始即私网字面量时放行私网跳转：自托管 LAN 源的
  信任域由用户配置决定，公网源无法借此进入内网。
- 总时长 deadline（慢速滴流）仍未收口：httpx/urllib
  超时是单次读空闲超时，滴流可长期占用 worker；
  与本轮重定向面正交，留待后续里程碑。

## 验证

- 新增 `tests/test_adr665_redirect_closure.py`：策略
  双处口径参数表（降级/file/ftp/私网各形态/userinfo/
  LAN 放行）、fetch_limited 跟随与剥头、Client 级
  True 不可绕过、环路/超跳、POST 不跟随、304 口径、
  替身跟随、urllib handler 与本地服务器实跳、脚本/
  更新/规则三面迁移、AST 盘点锁死裸 urlopen 与
  follow_redirects=True 回潮。
- 旧替身同步：adr550/592/661/663 的 urlopen patch 改
  新 seam，断言不变。
- 无界面变化（抓取层语义收口，QML 无改动）。
