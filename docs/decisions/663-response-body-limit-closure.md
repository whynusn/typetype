# ADR-663: 响应体流式上限收口——边读边停，远程响应不再无上限

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：新建
> `utils/http_body.py` 与 `ott_sdk/http_body.py`（零依赖同口径
> 内联）、OTT 缓存抓取 / manifest / 桥接 / 规则解释器、更新
> 检查与下载、通用 API 客户端（JSON + SSE）、hub / 注册表
> urllib 默认抓取
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（ADR-648 已修、ADR-640–662 未推）；voyager SSH
> Connection closed，待推积压不变（typetype 75e2d28..7012ce3
> + 本轮、hub c525c27..f2fb7b6）。texts/hub PR 未查（PAT
> 无权限，如实记录）。

## 背景

ADR-660–662 收了外部数值的有限性、JSON 深度与值域，但响应
体的**体量**从未收口，探针实证：

1. **上限是事后检查**：`OttCachedFetcher` 用 `client.get()`
   全量下载后才比 `len(response.content) > max_bytes`。
   上限设 1024 字节时，一份无 `content-length` 的 chunked
   64 MiB 响应被完整消费（1000 个 64 KiB chunk）后才拒绝。
   gzip 炸弹同理：httpx 解压后全量进内存。`max_bytes` 只
   决定事后丢不丢，不决定读多少——恶意或故障的订阅源 /
   镜像 / IPFS 网关一份大响应即可把内存吃满。
2. **多处连查都不查**：Repo manifest、generic-http 桥接、
   更新检查 `_get_json`、通用 API 客户端（晴发文 / AI）
   直接 `response.content` 全量解析；hub / 注册表 urllib
   默认抓取 `response.read()` 无参全量，1 MB / 条目上限
   同样只是事后丢弃。
3. **截断语义也救不了内存**：规则解释器 `_fetch` 先
   `get()`/`post()` 全量下载，再 `accumulate_response_text`
   截断——省的是解析，不是内存。
4. **下载填盘**：更新包 `_stream_download` 流式写盘但无
   总量上限，镜像无限流可填满磁盘后才因 sha256 不匹配
   被丢弃；AI SSE `stream()` 无总量上限，无限流拖死生成
   线程。

脚本下载（`ott_script_client` 流式 + 256 KB）与智能路由
探测（`smart_router` stream 不读 body）此前已正确，不动。

## 决定

1. **单点**（`utils/http_body.fetch_limited`，`ott_sdk`
   零依赖内联 `read_limited` 同口径）：
   - 真实 `httpx.Client` 走 `stream()` 边读边累计，超限
     立即停读抛 `ResponseTooLargeError`（`ValueError`
     子类，既有解析失败处理原样吸收）；内存占用上限 ≈
     上限 + 一个 chunk。`content-length` 声明超限时不读
     body 直接拒绝；声明撒谎（chunked / 实际更长）由边读
     累计兜底。
   - `max_bytes <= 0`（调用方未给上限）回落默认 16 MiB：
     远程响应不再有无上限形态。正常体量在 1 MiB 量级
     （条目上限默认 1 MiB、注册表 1 MB），16 MiB 给大仓
     manifest 与长文留足余量。
   - 状态码不由单点判定：返回 `LimitedResponse`
     （status/headers/content/text），调用方调
     `raise_for_status()`；304 先于抛错处理的旧口径不变。
     `text` 复用 httpx charset 判定，不自己猜编码。
   - 测试替身保持旧 `get`/`post`/`request` 调用形态、读
     后按同一上限校验，且先行触发替身配置的
     `raise_for_status` 副作用。判定用精确类型
     `type(client) is httpx.Client`——
     `MagicMock(spec=httpx.Client)` 能骗过 `isinstance`，
     首版因此 76 则既有测试走错路径，实测后修正。
   - urllib 版只读 `上限 + 1` 字节（多出的 1 字节区分
     恰好等于上限与超过），超限回 `None`；替身 `read()`
     不接受参数时回落无参读后同口径校验。
2. **各面迁移与上限**：OTT 缓存抓取沿用调用方 `max_bytes`
   （注册表 1 MB、条目 1 MiB）；Repo manifest 远程 + 本地
   `file://` 同为 8 MiB（本地先 stat）；generic-http 桥接
   `max(条目上限, 16 MiB)`；更新检查 JSON 4 MiB；通用 API
   JSON 与 SSE 总量各 8 MiB（SSE 超限抛 `AiStreamError`）；
   更新包下载总量 1 GiB，超限按写失败吸收并删临时文件；
   hub 默认抓取沿用 `max_content_bytes`（未给回落默认）、
   注册表沿用 1 MB，均为边读边停。
3. **规则解释器**保留截断语义（不改拒绝）：真实 Client 改
   `stream()` 边读边截断，探针口径下 1000 字节上限只消费
   1 个 chunk；替身旧形态不变。
4. **盘点锁死**：AST 测试断言 `response.read()` 无参形态
   只许出现在 `ott_sdk/http_body.py` 替身回落处、
   `response.content` 只许出现在已迁移面（读的是
   `LimitedResponse.content`）与单点替身回落处。

## 已知局限

- 本地文件面（缓存文件、本地长文 / 练单器 / 字提示）仍
  全量读：属用户自有文件，非远程攻击面；manifest 本地
  路径已同上限 stat 拦截（订阅可指向 `file://`）。
- L3 脚本在沙箱子进程内用门控 httpx 下载，体量由
  `RLIMIT_AS` / `RLIMIT_FSIZE` 兜底，本轮不改脚本面。
- 上限均为内存 / 磁盘保护口径，不做内容合法性判定；
  超限一律按既有失败路径吸收（返回 None / 降级镜像），
  不新增用户可见错误形态，无界面变化。
