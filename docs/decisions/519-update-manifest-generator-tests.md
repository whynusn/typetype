# ADR-519: 更新签名链生成侧目标测试收口 + UPDATE_OUT 环境回退修复

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/gen_version_manifest.py` 生成侧目标测试收口（新测试 `tests/test_gen_version_manifest.py` 35 则）+ `--out` 默认值修复（`UPDATE_OUT` 环境回退此前被 argparse 默认值掩盖而失效）+ CI 接线锁定；客户端验签、QML、运行时门禁一字未动
> 前置：ADR-014（OTA 更新链路：`version.json` Ed25519 签名 + 客户端验签 + 镜像下载）。两条门禁链已于 ADR-518 闭合（478→518），本轮从全仓另找自洽子系统级收口点：OTA 更新签名链的生成侧是 CI 发版链上唯一零目标测试的安全关键环节。

## 背景

- 生成侧零目标测试：`scripts/gen_version_manifest.py`（181 行，CI 发版时生成并签名 `version.json`）此前没有任何目标测试，只有 `tests/test_builtin_default_source.py` 断言文件名存在。它签发的清单是客户端认新版本的唯一凭证——签名对象口径一旦与客户端验签口径脱节（分隔符、键序、ensure_ascii），CI 全绿但客户端静默拒收新版本；sha256 规范化、URL 校验、资产集合对账一旦出错，坏清单同样在发版时才暴露。
- 验签侧自签、生成侧从未对账：`tests/test_update_checker.py` 用手写 canonical JSON 自签（`_make_manifest` 复制了一份签名逻辑），生成脚本的真实产物从未进过真实 `UpdateChecker` 的验签路径。两端各有一份 canonical 口径定义，漂移无测试可抓。
- 写测试时抓到一个真 bug：`--out` 的 argparse 默认值是 `"version.json"`（truthy），`main()` 里 `out = args.out or os.environ.get("UPDATE_OUT", "version.json")` 于是永远取默认值——文档字符串承诺的 `UPDATE_OUT` 环境回退实际失效。`--version` / `--assets` / `--sha256` 三个参数无默认值，回退正常；只有 `--out` 被默认值掩盖。CI 每次都显式传 `--out`，所以线上未暴露，但文档承诺与行为不一致。

本轮先写测试、再修 bug：环境回退测试先按文档承诺写，跑红后定位到默认值掩盖，修一字（默认值改为 `None`）后全绿；变异探针确认两类回归（canonical 口径漂移、`--out` 默认值回退）都会被测试抓到。

## 决定

1. **新测试 `tests/test_gen_version_manifest.py`（35 则）**，分六组：
   - `_normalize_sha256` ×10（参数化）：小写原样、大写折小写、`sha256:` 前缀、前缀 + 大写、两端空白、62/66 字符、非 hex、空串、`None`。
   - `_parse_pairs` ×5：正常两对、值内含 `=`（URL 查询串）、空项跳过、无 `=` / 空名 / 空值 / 重名各报 `SystemExit`。
   - `_canonical_bytes` ×1：键序无关（sort_keys）、紧凑分隔符、中文不转义（ensure_ascii=False 的原始 UTF-8 字节）。
   - `_load_private_key` ×5：缺环境变量 / 非 hex / 31 字节 / 33 字节各 `SystemExit`；`ed25519:` 前缀接受且派生公钥一致。
   - `main()` 正常路径 ×3：在进程内跑 `main()`（monkeypatch argv + 环境变量），断言输出形状 `{version, assets:[{name,url,sha256}], signature}`、signature 128 hex、stderr 打印派生公钥；sha256 输入大写 + `sha256:` 前缀时输出归一化为小写裸 hex；环境变量回退（`UPDATE_VERSION` / `UPDATE_ASSETS` / `UPDATE_SHA256` / `UPDATE_OUT`）与 CLI 优先于环境变量。
   - `main()` 报错路径 ×8：缺 `--version` / `--assets` / `--sha256`、http URL、相对 URL、sha256 集合缺资产 / 多资产、非法 sha256 值、写不出的 `--out`，各 `SystemExit(1)` 且 stderr 有对应文案。
   - 端到端 ×2：子进程按 CI 调用形态跑脚本生成清单 → 真实 `UpdateChecker`（注入派生公钥）验签通过，`_build_manifest_info` 返回 `UpdateInfo(version="0.5.0", source="manifest")`；篡改版本 / 篡改资产 URL / 错公钥三者均验签失败（`_build_manifest_info` 返回 `None`）。
   - CI 接线锁定 ×1：`build-release.yml` 含 `python scripts/gen_version_manifest.py` 及 `--version` / `--assets` / `--sha256` / `--out` 四参，且含私钥派生公钥与 `UPDATE_PUBKEY` 的一致性核对（否则 CI 生成的清单客户端验不过）。
2. **修 `--out` 默认值**：`parser.add_argument("--out", default="version.json")` 改为 `default=None`（help 同步注明默认 version.json）。`main()` 里 `args.out or os.environ.get("UPDATE_OUT", "version.json")` 的回退链至此真正生效；CI 显式传 `--out`，行为不变；无参调用仍默认写 `version.json`。
3. **生成脚本其他行为一字不动**：不下载、不算哈希（CI 传入）、签名对象仍是剔除 `signature` 键的 canonical JSON、私钥仍只来自环境变量 `UPDATE_SIGNING_SECRET_KEY`。
4. **CI 不用改**：`build-release.yml` 已显式传全部四参并核对派生公钥与 `UPDATE_PUBKEY` 一致；本轮只把这条接线锁进测试。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/gen_version_manifest.py` | `--out` 默认值 `"version.json"` → `None`（1 行，`UPDATE_OUT` 回退生效） |
| `tests/test_gen_version_manifest.py`（新） | 35 则：sha256 归一化×10、键值对解析×5、canonical 字节×1、私钥加载×5、main 正常路径×3、main 报错路径×8、端到端×2、CI 接线锁定×1 |
| `docs/decisions/519-update-manifest-generator-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 519 行） |
| `docs/ARCHITECTURE.md` | “OTA 更新”节：`gen_version_manifest.py` 行补目标测试与 `UPDATE_OUT` 回退说明 |

## 验证

- 目标测试：`tests/test_gen_version_manifest.py` **35 passed**；与验签侧合跑（`tests/test_update_checker.py`）**57 passed**。
- 变异探针（新测试对回归的抓获能力，改后恢复、恢复后 35 全过）：
  - 变异 1：`_canonical_bytes` 分隔符改为 `(", ", ": ")`（模拟生成侧口径漂移）→ 3 则失败（canonical 字节断言、main 自验、端到端验签），其余 32 则通过。
  - 变异 2：`--out` 默认值改回 `"version.json"`（复现本轮修掉的 bug）→ 环境回退测试 1 则失败，其余 34 则通过。
  - 首次跑通前：`--out` 掩盖问题由环境回退测试直接跑红定位（输出写到 `version.json` 而非 `UPDATE_OUT` 指向的路径），不是事后复盘发现。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（519 行，0 行差异；编号 001–519 连续；全部链接可达）。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr519.txt`）：**7661 passed / 0 failed**（上轮 7626/0，+35 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `UPDATE_PUBKEY` 仍是测试密钥占位（ADR-014 决策：正式发布前换正式发布 key，私钥存 GitHub secret `UPDATE_SIGNING_SECRET_KEY`）；本轮测试用现生 keypair，与占位符解耦，换 key 不影响测试。
- 生成脚本不下载、不计算文件哈希：sha256 由 CI 在构建完成后先算好再传入；传入非法值时脚本报错退出，不静默放行。
- 私钥只认环境变量，不认文件与命令行参数；缺失 / 非法时报错退出 1，不生成无签名清单。
- 端到端测试覆盖“生成 → 验签 → 识别新版本”链，不覆盖真实下载（`download` 的 sha256 流式校验由 `test_update_checker.py` 的 mock fetch 覆盖）。
