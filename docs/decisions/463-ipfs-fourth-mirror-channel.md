# ADR-463: IPFS 作为第四镜像通道（客户端读取侧）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`ott_sdk/normalize.py` / `ott_sdk/client.py` / `ott_sdk/manifest.py` / `ott_sdk/registry.py` / `integration/ott_client.py` / `integration/ott_cached_fetcher.py` / `integration/smart_router.py` / `integration/ott_repo_manifest.py` / `integration/ott_federation_provider.py` / `integration/ott_normalization.py` / `tests/test_ott_ipfs_mirror.py`；注册表侧见 hub ADR-010，协议层见 open-typing-texts（`ipfs_cid` 字段，commit aafdaa7）

## 背景

去中心化设计文档定下的镜像是三通道（Pages / jsDelivr / raw），并写明
“后续可加 IPFS CID 作为第四通道”。三条通道全系于 GitHub：raw 与
jsDelivr 都是 GitHub 内容的两种取法，Pages 也是 GitHub 托管——GitHub 不
可用时三条同时失效。IPFS 内容寻址（CID = 内容哈希）不依赖任何一家托管
方，公开网关只读、无账号、不花钱，与“零服务器铁律”兼容。

本轮是 09:00 方向提问的“IPFS 作为第四镜像通道”选项（其余选项状态：
I15a 已做 ADR-459；L0 + 认领已做 ADR-009/462；带签名注册表正式发布需
维护者私钥、不在本机；52dazi 仍 backlog、需用户 4 个决定）。“布局自己
会说话”主线已在 ADR-452 彻底收口，载文中心三遍 ADR-455–458 收口，
其后遗留 ADR-459–462 亦已收口；方向提问 09:00 已发，用户截至本轮未
回复，未重问——本轮沿提问选项自主推进。

## 决定

### 1. `ipfs_cid` = 仓库树目录 CID（一个字段，两处声明）

- Repo manifest（`ott-repo.json`）顶层可选 `ipfs_cid`；注册表 hub 条目
  可选 `ipfs_cid`。语义相同：该 hub 仓库树的目录 CID。网关 URL 形如
  `https://<网关>/ipfs/<cid>/<仓内相对路径>`。
- CID 由维护者 pin 后写入（`ipfs add -r --cid-version=1 <仓库树>`；
  见 hub ADR-010）。客户端只读、不 mint CID、不验证 pin 状态；没人 pin
  的 CID 网关找不到内容，自然失败、落到“无候选”。

### 2. 候选顺序：网关永远最后

主地址 → jsDelivr → 前缀镜像（`ott.route_mirrors`）→ 调用方显式镜像
→ **IPFS 网关**。网关最慢、最不可靠，只当其余全灭时的兜底。失败冷却
（SmartRouter）与固定 failover（无路由器时）都保持这一顺序；网关失败
不影响既有候选的成功路径。

### 3. 仓内路径只从 GitHub 形 URL 派生，不猜映射

- `ipfs_path_from_github_url`：`raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}`
  或 `cdn.jsdelivr.net/gh/{owner}/{repo}@{ref}/{path}` → `{path}`；恰到
  ref 根返回 `""`（目录 CID 本身即根）；Pages 等其余 URL 返回 None，
  不走 IPFS 通道。
- 与 `to_jsdelivr_url` 同款前缀解析口径；网关列表
  `DEFAULT_IPFS_GATEWAYS = (ipfs.io, dweb.link, cf-ipfs.com)` 是派生
  常量（与 jsDelivr 映射同款处理，不进 `ott.route_mirrors` 配置——网关
  是协议寻址的一部分，不是用户自选镜像）。

### 4. CID 校验是真解析，不是正则

`is_valid_ipfs_cid`（`ott_sdk/normalize.py`，纯标准库）：

- CIDv0：46 字符 base58btc，解码后恰为 34 字节 sha2-256 multihash
  （`0x12 0x20` + 32 字节摘要）；
- CIDv1：multibase base32（`b` 开头），解码后首字节 `0x01`、codec 仅
  dag-pb（`0x70`）/ raw（`0x55`）、multihash 仅 sha2-256（`0x12`）/
  sha2-512（`0x13`）且摘要长度与声明一致、全长恰好耗尽。
- 校验向量用 IPFS 官方文档 hello-world 同一内容的两种编码
  （`QmYwAPJ…` / `bafybei…`），真实 CID，非编造。

口径分层（与 rights.status 的防御口径一致）：

- 注册表解析是严格口径：声明了非法 CID 即拒绝整份索引（与
  mirrors/status 一致）；
- manifest 归一化是防御口径：非法 CID 只丢弃该字段，不拒绝整个
  manifest（坏 CID 只是通道不可用，不是信任违规）；
- JSON Schema（协议仓 / hub 仓）的 pattern 只做形状守门，严格校验
  在各自的 Python 校验器。

### 5. 接入点（只改读取链，不动订阅存储）

- `ott_sdk/client.py`：`profile_base_urls(primary, mirror, ipfs_cid=None)`，
  网关 base 去重追加在最后；`integration/ott_client.py` 的 `OttClient`
  加 `ipfs_cid` 参数透传。
- `integration/ott_cached_fetcher.py`：`fetch_*_with_cache` 与
  `_fetch_*` 加 `ipfs_cid` 参数；固定 failover 在候选循环后追加网关
  尝试，路由器分支把 CID 传给 `ordered_candidates`。
- `integration/smart_router.py`：`ordered_candidates(..., ipfs_cid=None)`，
  `_derive` 把网关候选追加在派生末尾。
- `integration/ott_repo_manifest.py`：manifest 拉取用**已缓存**
  manifest 声明的 CID（固定路径在镜像循环后追加网关 manifest URL；
  路由路径传给 `ordered_candidates`）。首次拉取时 CID 尚未知，无
  IPFS 候选——这是先有鸡还是先有蛋的诚实边界，已写进 spec 与 hub
  README。
- `integration/ott_federation_provider.py`：`_build_clients` 把归一化
  后 manifest 的 `ipfs_cid` 传给 `_InstanceClient`，再经 `_client_for`
  与 fetch 回调落到 OttClient 与 fetcher。合并路径（同 authority 已
  存在）不覆盖已有 CID。
- `ott_sdk/registry.py`：`RegistryHub.ipfs_cid`（可选，None = 未声明），
  解析、第二遍背书重建、`registry_hub_to_dict` 三处贯通（重建处漏传
  会导致字段丢失，已用往返测试锁死）。

### 6. 不做的事（后续轮次）

- 订阅时把注册表 hub 的 `ipfs_cid` 随订阅带进客户端（首次 manifest
  拉取即可用 IPFS）：需改订阅存储（`SourceRepoEntry`）与发现页适配器，
  本轮不动。
- 真实 CID 的生成、pin 与两处写入：维护者发布动作（hub ADR-010）。
- L3 脚本下载（`ott_script_client.py` 的 jsDelivr 直降级）不接 IPFS：
  脚本 URL 不是仓库树相对路径，无法派生。

## 验证

- 新 `tests/test_ott_ipfs_mirror.py` 19 则通过（CID 校验含篡改向量、
  网关顺序与去重、路径派生、manifest/registry 解析与往返、OttClient
  base、fetcher 固定 failover 逐网关尝试、无 CID 不碰网关、路由器派生
  末尾、联邦 CID 落到 instance 客户端）。
- 相关既有套件 168 passed（sdk client / normalization / registry /
  repo manifest / smart router / ott client / 联邦 unmaintained /
  registry adapter / 发现页对话框）。
- 全量首跑 6472 passed / 6 failed：其中 3 个是本轮新增——
  `test_validate_*_conforms_to_*_schema` 三则（归一化输出恒带
  `"ipfs_cid": ""`，正式 schema 的 pattern 不接受空串）。已修：
  `validate_repo_manifest` 只在 CID 合法时才出现该键（缺失/非法 =
  键不出现），跨仓对齐测试正是为抓这类漂移而设；修后三则全过。
- 全量重跑 6475 passed / 3 failed（330.97s；上轮 6456/3，+19 =
  本轮新增测试），`compare_full_run.py` 比对基线新增失败 0
  （exit 0）；3 失败全在基线内（app_run 1 则 + scenario 2 则，
  与上轮相同节点）。
- 本阶段无界面变化（后端读取通道，无 QML 改动），无截图。
- ruff：改动文件 `ruff check` 仅剩 1 处 E402
  （`ott_federation_provider.py:470`，HEAD 已有，diff 未动该行）；
  `ruff format --check` 全过。
- hub 侧：`tools/` 全量 117 passed（基线 113 + 4）；validate /
  build --check / fixtures 全过；verify 与基线一致（manifest 无签名，
  exit 1，维护者发布时重签）。
- 协议仓：全量 91 passed / 59 subtests passed，与基线一致；新
  fixture `valid-ipfs-cid.json` 过 schema、`invalid-ipfs-cid.json`
  被 schema 拒绝（已单独复核）。

## 遗留

- 认领中间态滞后（hub claims.json 只在 hub 侧，客户端拿不到“已被认
  领但 status 未改回”；ADR-462 遗留）。
- `test_scenarios_are_free_of_qml_noise` 仍因既有 deprecation 警告红
  在基线内（真正的参数声明修复是独立技术债）。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问。
