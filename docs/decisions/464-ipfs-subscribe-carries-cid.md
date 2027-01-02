# ADR-464: 订阅携带注册表 hub 的 ipfs_cid，首次 manifest 拉取即可用 IPFS

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`config/runtime_config.py` / `integration/ott_repo_manifest.py` / `presentation/adapters/registry_adapter.py` / `tests/test_ott_ipfs_subscribe_carry.py`；无 QML 改动（发现页适配器从已加载的注册表缓存取 CID，不改桥接槽位与对话框）

## 背景

ADR-463 落地了 IPFS 第四镜像通道（客户端读取侧），但留了一个诚实
边界：首次 manifest 拉取时 CID 尚未知，无 IPFS 候选——manifest 里的
`ipfs_cid` 只有拉到 manifest 之后才知道。GitHub 三通道同时失效的恰
恰是新订阅最脆弱的时候：用户刚从发现页订阅了一个 hub，主地址与
jsDelivr 都不通，本地又没有任何缓存，订阅直接失败。

但 CID 在订阅那一刻其实已经在手里：发现页展示的注册表索引里，每个
hub 条目都可声明 `ipfs_cid`（hub ADR-010、协议层 `ipfs_cid` 字段，
ADR-463 已落地；注册表解析是严格口径，非法 CID 拒整份索引）。本轮
把订阅时已知的 CID 随订阅带进客户端，收口 ADR-463 §6 的首项后续。

本轮是 09:00 方向提问的“IPFS 作为第四镜像通道”选项的延续；用户截
至本轮未回复，未重问——沿提问选项自主推进。其余选项状态不变：带签
名注册表正式发布需维护者私钥、不在本机；52dazi 仍 backlog、需用户
4 个决定。

## 决定

### 1. 订阅存储：`SourceRepoEntry.ipfs_cid`（可选，只用于首次 manifest 拉取）

- 新字段 `ipfs_cid: str = ""`，空串 = 未声明；`__post_init__` 只保留
  真解析合法的 CID（`ott_sdk.normalize.is_valid_ipfs_cid`，ADR-463
  同款），非法/非字符串一律落空串——防御口径，与 manifest 归一化
  一致。
- 序列化沿用既有条件写出（只在非空时写键，与 `etag` / `pinned_ref`
  同款）；`_parse_source_repos` 解析，旧配置无该键自然为 `""`，
  无迁移。
- `RuntimeConfig.add_source_repo(url, *, ipfs_cid="")`：新建订阅携带
  CID；去重路径（同 url 已存在）改为启用，且传入合法 CID 与已存不同
  时更新已存 CID——发现页重订阅即刷新 CID；不带 CID 的重订阅不清除
  已存值。
- 新 `RuntimeConfig.set_source_repo_ipfs_cid(url, cid) -> bool`：合法
  设置/空串清除成功；非法 CID 或未知订阅拒绝、不写盘；与已存相同不
  写盘。调用方是注册表索引刷新后的 CID 同步（见 §3）。

### 2. 首次 manifest 拉取：订阅 CID 是最后降级，缓存 manifest 的 CID 优先

`integration/ott_repo_manifest.py`：

- 固定 failover（`_fetch_manifest_with_mirrors`）：无缓存分支在
  jsDelivr 失败后，用 `repo.ipfs_cid` 尝试三网关（新共用
  `_try_ipfs_gateways`，两分支同款循环：CID 为空或仓内路径不可派生
  时不发任何请求）；有缓存分支的 CID 取值改为“已缓存 manifest 声明
  的优先，缺失时退到订阅 CID”。
- 智能路由（`_fetch_manifest_routed`）：传给 `ordered_candidates`
  的 `ipfs_cid` 同样为“已缓存 manifest 的优先，首次拉取或 manifest
  未声明时退到订阅 CID”。
- 优先级铁律：已缓存 manifest 的 CID 永远优先于订阅 CID——前者与该
  manifest 内容同一棵树、最新鲜；订阅 CID 只在“尚未拉到过 manifest”
  或“manifest 未声明 CID”时兜底。

### 3. 发现页适配器：订阅时查缓存带 CID，索引刷新后同步 CID

`presentation/adapters/registry_adapter.py`：

- `addRepo(url)` 不改槽位签名：订阅时从最近一次加载的注册表索引
  缓存（`_registry_cache`，发现页打开时加载的同一份数据）中按
  `manifest_url` 查该 hub 声明的 CID，合法才传给 `add_source_repo`。
  未加载过索引、该 hub 未声明、CID 非法、手动输入地址时一律为空串，
  与 ADR-463 之前一致——无 QML / Bridge 改动。
- `_on_registry_index_loaded` 之后同步：索引刷新后，对每个声明了合法
  CID 的 hub，若其 `manifest_url` 已有订阅且 CID 变了，用
  `set_source_repo_ipfs_cid` 更新。订阅时携带的 CID 会随上游 re-pin
  变旧，注册表是 CID 的权威来源；hub 未声明 CID 时不清除已存值（pin
  可能仍在，只是注册表暂未声明）。
- 同步是机会性的（只在发现页加载索引时发生），不是后台任务；本轮不
  引入新的定时刷新。

### 4. 不做的事（边界，写死）

- **条目拉取不走订阅 CID**：联邦 `_build_clients` 保持 ADR-463 口
  径，只用 manifest 自身声明的 `ipfs_cid`。订阅 CID 可能滞后于上游
  树（re-pin 后未同步），用它拉条目会把旧树内容当新内容服务（旧版
  条目、新版 manifest 声明的来源对不上）；manifest 的 CID 与其内容
  同一棵树，是唯一可证明匹配的。订阅 CID 的使命在首次 manifest 拉取
  完成时即结束。
- **不 mint、不验证 pin 状态**：客户端只读，ADR-463 同款。
- **L3 脚本下载不接 IPFS**：ADR-463 同款，脚本 URL 无法派生仓内路径。
- **不改 QML / Bridge**：订阅入口的 `addRepo(url)` 槽位与两处调用方
  （发现页对话框、手动添加对话框）均不动。

## 验证

- 新 `tests/test_ott_ipfs_subscribe_carry.py` 18 则通过：
  - 存储 5 则：`__post_init__` 校验（合法保留/非法落空）、配置往返
    （条件写出、非法丢弃）、`add_source_repo` 携带与去重更新、
    `set_source_repo_ipfs_cid`（设置/清空/非法拒绝/未知拒绝）；
  - manifest 拉取 7 则：首次拉取主 → jsDelivr → 订阅 CID 网关（请求
    序列断言）、无订阅 CID 不碰网关、已缓存 manifest CID 优先于订阅
    CID、manifest 未声明时退到订阅 CID、路由版三则（订阅 CID 透传 /
    缓存 CID 优先 / 全无时传 None）；
  - 适配器 6 则：`addRepo` 带注册表 CID（含持久化重读）、无缓存无
    CID、非法 CID 忽略、未声明无 CID、索引刷新同步（已订阅更新 /
    未订阅不新建 / 未声明不清除 / 非法跳过）、无 runtime_config 时
    同步静默跳过。
- 相关既有套件 193 passed（ipfs 镜像 19 + runtime_config + registry
  adapter + repo manifest），零回归。
- ruff：改动文件 `ruff check` 全过；`ruff format --check` 全过
  （格式化顺带归一了 `runtime_config.py` 一处既有折行漂移，
  `slow_chars_limit` 单行化，HEAD 版该文件本身即未通过 format 检查）。
- 全量（clean env，剥离代理环境变量，330.72s）：6493 passed / 3 failed
  （上轮 6475/3，+18 = 本轮新增测试）；`compare_full_run.py` 比对基
  线新增失败 0（exit 0）；3 失败全在基线内（app_run 1 则 + scenario
  2 则，与上轮相同节点；场景套件 33/44，失败 11 个同名）。
- 本阶段无界面变化（后端订阅存储 + 读取通道，无 QML 改动），无截图。

## 遗留

- 认领中间态滞后（hub claims.json 只在 hub 侧，客户端拿不到“已被认
  领但 status 未改回”；ADR-462 遗留）。
- `test_scenarios_are_free_of_qml_noise` 仍因既有 deprecation 警告红
  在基线内（真正的参数声明修复是独立技术债）。
- 方向提问 09:00 已发，用户截至本轮未回复，未重问。
