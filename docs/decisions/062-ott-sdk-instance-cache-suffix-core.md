# ADR-062: OTT SDK 抽取第四十一批——实例缓存目录后缀纯核心（Phase 3b-part41）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

`integration/ott_federation_provider.py` 里
`OttFederationProvider._instance_cache_dir` 只有两步：
读 `registry_cache_dir()` 并在其下拼 `instances/<后缀>`，
后缀是 authority UTF-8 编码的 sha256 hexdigest 前 12 位。
该指纹计算不碰网络、缓存读写与客户端构造，只做一次
确定性哈希截断，符合 ott_sdk 收敛口径；抽成纯函数后，
“实例缓存目录名”口径由一处承载，不再散落在目录拼接里。

## 决策

- `ott_sdk/federation.py` 新增 `instance_cache_suffix(authority)`，
  返回 authority UTF-8 编码的 sha256 hexdigest 前 12 位；
  纯计算，不读配置、不拼目录。
- `integration/ott_federation_provider.py` 改为薄壳：
  `_instance_cache_dir` 只剩 `registry_cache_dir()` 读取与
  `instances/<后缀>` 拼接；`hashlib` 导入随之删除（本模块
  内已无其他 `hashlib` 用处）。
- `tests/test_ott_sdk_federation_instance_cache.py` 新增纯函数测试
  （不引 integration、不做磁盘 IO 与网络）：两组硬编码已知
  指纹值 / 12 位 hex 形状 / 不同 authority 指纹不同 /
  同 authority 确定性 / 空 authority 指纹（sha256 空串前 12 位）。
- 调用方另以一次性冒烟脚本验证（未入仓）：用
  `object.__new__` 绕开 `OttFederationProvider.__init__`
  构造最小对象，断言 `_instance_cache_dir("example-authority")`
  的目录名为 `6bdec0dfae1a` 且父目录为 `instances`，与原
  拼接结果一致。

## 有意保留的边界口径（仅边缘输入，勿“修正”）

- 数值上与快照存储 `authority_dir_name` 相同（同为
  sha256 前 12 位），但不复用该函数：此处只服务
  `instances/` 下的 instance 缓存目录，两类目录的命名空间
  在语义上不得耦合；任一处改口径都不应静默牵连另一处。
- 空 authority 仍按 sha256 空串出指纹：调用方在
  `_build_instance_client` 已先判空 authority 拦截，
  本函数不另加空值分支，与原指纹段一致。
- 目录创建（`mkdir(parents=True, exist_ok=True)`）仍在
  `_build_instance_client` 调用点，不随指纹函数迁移。
