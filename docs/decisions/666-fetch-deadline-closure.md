# ADR-666: 总时长 deadline 收口——空闲超时挡不住滴流

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `utils/http_body.py`（FetchDeadline 单点 + fetch_limited
> 总时长 + iter_response_bytes 逐原始块解码）、
> `ott_sdk/http_body.py`（同口径内联 + read_limited 分块
> 读）、hub 客户端 / 注册表默认抓取与分页、ApiClient
> 请求与 SSE、规则解释器 fetch、脚本下载、缓存抓取候选
> failover、更新包下载
> 前置：ADR-665 已知局限「总时长 deadline（慢速滴流）
> 仍未收口」；开轮查 CI：typetype PR #55 远端仍
> 75e2d28，三平台红为已知（ADR-648 已修、ADR-640–665
> 未推）；voyager SSH 会话消失，待推积压不变
> （typetype 75e2d28..a3cb303 + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限，
> 如实记录）。

## 背景

字节上限（ADR-663）、本地文件上限（ADR-664）、重定向
策略（ADR-665）收口后，抓取的时间维度仍无界：httpx 与
urllib 的 timeout 都是**单次读空闲超时**，服务器以小于
空闲超时的间隔滴流即可无限占用 worker 线程。探针实测
（本地滴流服务器，空闲超时 0.5s、每 0.2s 送 1 字节）：
httpx `fetch_limited` 30 字节读满 6.2s、urllib
`read_limited` 读满 6.0s，均永不超时。按 16 MiB 上限
外推，1 字节/9s 的滴流可占用数年；候选 failover、
分页、重定向跳还会把单次占用逐个叠加。规则解释器的
`TOTAL_FETCH_TIMEOUT_S` 更是名实不符——只是每阶段
空闲超时。

实现中另发现逐块检查的粒度陷阱：httpx
`iter_bytes(chunk_size=N)` 的 ByteChunker 攒满 N 字节
才 yield，`iter_lines` 攒满整行才 yield——滴流下
deadline 检查在 EOF 前根本跑不到（探针：deadline
0.55s 仍读满 6.05s 才抛）。`iter_text()`（chunk_size
缺省）逐原始块 yield，不受此限。

## 决策

- **单点 `FetchDeadline`**（`utils.http_body`，
  `ott_sdk.http_body` 零依赖内联同口径）：默认总时长
  30s（OTT 面空闲 10s、体量 ≤16 MiB，约 4.5 Mbit/s
  地板）；`deadline_s` 非正/非有限/非数值回落默认，
  远程抓取不再有无总时长形态。`capped_timeout()` 把
  httpx 各阶段空闲超时收紧为 min(原空闲, 剩余)——
  停滞读在 deadline 处结束，滴流由逐块 `check()` 在
  首个越界块结束（越界量小于一个滴流间隔）。
  `FetchDeadlineError` 子类化 `httpx.TimeoutException`，
  既有超时分类/吸收口径不变；空闲超时被收紧后在
  deadline 处以 ReadTimeout 收尾的，`fetch_limited`
  归一为 `FetchDeadlineError`（提前触发的
  ConnectTimeout 不转换）。
- **`fetch_limited`**：`deadline_s` 参数，全部重定向跳
  共享同一预算（跳数不重置）；测试替身保持旧调用形态
  （不注入 timeout），调用前后检查。
- **`iter_response_bytes`**：字节面改走 `iter_raw()`
  （逐 recv yield）+ 自带增量解码（identity/gzip/
  deflate 及多重编码，镜像 httpx 解码口径，zlib
  `max_length` 分片使解压输出块 ≤64 KiB，gzip 炸弹
  内存口径不回退 ADR-663）；已物化响应
  （MockTransport `content=`）回落 iter_bytes 切块；
  测试替身保持旧 iter_bytes 形态；br/zstd 等本环境无
  解码库的编码回落 httpx iter_bytes 保持其原有报错
  口径（deadline 粒度随之降级——该编码在本环境本就
  读不了，不新增暴露面）。
- **`read_limited`**（ott_sdk）：改分块读，`read1`
  优先（一次原始读即返回，滴流下逐块检查）；无
  read1 时短读即 EOF（http.client/本地文件口径）；
  读前把底层 socket 空闲超时收紧到剩余内（只收紧
  不放宽），到期/超时返回 `None` 与超限同口径。
  hub/注册表默认抓取在 urlopen 前建 deadline，连接/
  重定向/读体共享预算。
- **各面预算**：ApiClient 请求
  `max(60, 4×配置空闲)`（ai 默认 30s→120s、晴发文
  20s→80s，生成型面不误杀）；SSE `max(300, 4×空闲)`
  且改 iter_text 自行切行（`\r\n`/`\n`，半行缓冲受
  8 MiB 总量上限约束）；规则 fetch 的
  `TOTAL_FETCH_TIMEOUT_S` 改为名实相符的跨跳总时长
  （10s）；脚本下载单候选 ≤30s、多候选操作预算 90s；
  缓存抓取多候选操作预算 120s（单候选 ≤30s，预算
  耗尽即停）；hub 服务分页操作预算 120s（页间检查，
  注入 fetch 无法中途打断）；更新包下载 1800s
  （1 GiB 上限下约 0.5 MiB/s 地板）。
- **有意不改**：智能路由探测（仅响应头，空闲超时即
  界）；脚本 runner 门控 Client（子进程 30s 总超时
  兜底）；DNS 解析本身（规则面已有 pin 校验，其余面
  与起始 URL 同口径，系统 resolver 超时不在本轮）。

## 已知局限

- br/zstd 编码回落 iter_bytes 时 deadline 粒度降级
  （见上，本环境无解码库、httpx 本就报错）。
- 注入型 fetch 函数（hub 分页、更新 `fetch_bytes`）
  无法中途打断，只能页间/调用间检查。
- DNS 解析滴流/慢解析不在 deadline 内（httpx/urllib
  均无解析超时参数）。

## 验证

- 新增 `tests/test_adr666_fetch_deadline.py`：策略
  双处口径表、capped_timeout 阶段收紧、本地滴流
  服务器实测 httpx/urllib 两面 deadline 截断、重定向
  跳共享预算、gzip/deflate（zlib 包装与 raw）/多重
  编码解码、gzip 炸弹仍 capped、损坏 gzip 报错口径、
  socket 超时只收紧、脚本/规则/缓存/hub 分页迁移面、
  SSE 跨块切行、AST 盘点锁死流式读取面清单（新增
  `.stream/iter_*` 面必须登记并带 deadline）。
- 无界面变化（抓取层语义收口，QML 无改动）。
