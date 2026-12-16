# ADR-759: 坏 HTTP 响应与非法 URL 异常归一化——协议异常不再裸崩、截断不再假成功

<!-- 状态: accepted | 决策日期: 2026-12-14 | 最后验证: 2026-12-14 -->

> 日期：2026-12-14 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul 推送前预检（续 ADR-739–758）。
> PR #55 远端 head `8d1a345` 未变（PAT 实查
> check-runs 2 项 success、无新评审）、voyager
> 不在线，ADR-726–758 修复全在本地待推。本轮
> 从启动面转到抓取面：OTT 源是第三方服务器，
> 响应字节完全不可信，此前只按「连不上/超时/
> 状态码错」建模，没按「协议本身是坏的」建模。

## 背景（实证，本地坏服务器逐形态探针）

- urllib 侧（hub_client / registry 默认抓取，
  契约「失败返回 None」）：坏状态行
  （`HELLO WORLD`）、超长头行（>64KiB）、
  头数超限（>100）、坏 chunk 尺寸、chunk
  中途断流，全部抛 `http.client.HTTPException`
  家族（`BadStatusLine` / `LineTooLong` /
  `IncompleteRead`）——它不是 `OSError`，
  穿透调用方的
  `except (OSError, ValueError, URLError)`
  裸崩 worker。反向代理回错误页、源站半死、
  中间盒注入都可触发，不是理论形态。
- 截断假成功：`Content-Length: 1000` 只送
  5 字节就关连接，`read_limited` 的 read1
  短读当正常 EOF，截断正文原样返回——JSON
  面靠解析失败兜底，文本面直接把残篇当
  正文载入。
- httpx 侧：`utils.http_body._clean_url`
  漏检孤立代理（ott_sdk 侧 ADR-724 已拒），
  带代理主机名进 httpx 抛 `InvalidURL`
  （plain Exception，非 HTTPError/ValueError）；
  IDNA 非法标签抛 `UnicodeError` 家族。
  调用方三处漏接：cached_fetcher 文本路径
  连 ValueError 都不接（JSON 路径接了）、
  smart_router 探测、update_checker 下载
  只接 HTTPError/ValueError。script_client /
  rule_interpreter 早已接 InvalidURL，口径
  本就该统一。
- 同轮排除：`SSL_CERT_FILE`/`SSL_CERT_DIR`
  指向不存在路径时 urllib 照常抓取（OpenSSL
  自行忽略）；未知代理 scheme / 坏代理地址
  归一为 URLError 已被吸收；httpx 坏响应
  （h11）抛 RemoteProtocolError 属 HTTPError
  已被吸收；状态码 999 按失败返回 None。

## 决策

- `ott_sdk/http_body` 单点归一（零依赖内联
  口径不变）：
  - `urlopen_with_redirect_policy` 把
    `http.client.HTTPException` 归一为
    `URLError("响应协议非法")`；异常文本含
    服务器回显字节，不带入消息防日志注入。
  - `read_limited` 读块时协议异常与超时
    同口径返回 None（两条读路径都接）。
  - 读毕校验截断：`response.length`
    （剩余声明字节）为正 int 即截断返回
    None；本地文件/替身无此属性或毒化值
    不判定；chunked 截断走 IncompleteRead
    已吸收。恰好读满、close 定界响应逐字
    不变。
- `utils/http_body`：`_clean_url` 补孤立
  代理拒绝（与 ott_sdk 同口径）；真实
  client 路径 `httpx.InvalidURL` /
  `UnicodeError` 归一为 ValueError 不回显
  原值，调用方既有 `except ValueError`
  原样吸收。
- 调用方补齐：cached_fetcher 文本路径补
  `(ValueError, TypeError, OSError)` 与
  JSON 路径同口径；smart_router 探测与
  update_checker 下载补 `httpx.InvalidURL`。

## 影响

- 坏服务器六形态（坏状态行/超长头行/头数
  超限/坏 chunk/chunk 断流/Content-Length
  截断）hub 与 registry 两面均返回 None；
  正常响应逐字不变。界面无可见变化，无截图。
- 门禁 `tests/test_adr759_malformed_http_closure.py`
  20 则：本地坏服务器参数化六形态双面、
  正常响应回归、read_limited 协议异常四类、
  截断声明拒绝 + 毒化 length 不误判、
  fetch_limited 非法主机三形态归一
  ValueError、三处调用方接线断言。
- 全量另抓出 ADR-758 秒边界 flake 的另一处
  （test_phase11_daily_detail_qml 同款
  exported_at 整包比对），同法摘字段修复，
  单跑复核通过；总数口径 14864。
- CI 转绿仍须 voyager 在线推送后远端重跑
  确证；三仓积压待推不变（typetype 本轮
  提交、texts `4d58bff`、hub `e6e7c38`）；
  hub verify 无签名维持治理例外。
