# ADR-523: 下载编排侧目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/presentation/adapters/update_adapter.py` 下载编排侧目标测试收口（`tests/test_update_adapter.py` 新增 71 则）+ 文档同步；生成侧（ADR-519）、验签侧（ADR-520）、下载侧（ADR-521）、检查侧（ADR-522）、QML、运行时门禁一字未动
> 前置：ADR-014（OTA 更新链路：`version.json` Ed25519 签名 + 客户端验签 + 镜像下载）。ADR-519 收口了 OTA 签名链的生成侧，ADR-520 收口了验签侧的镜像降级链，ADR-521 收口了下载侧（`UpdateChecker.download`），ADR-522 收口了检查侧；本轮收口 OTA 链的最后一段：下载编排侧（`UpdateAdapter` 的镜像重试调用方循环、下载→解压→updater 编排、解压安全边界、进度回调、版本解析回退）此前只有 19 则 happy path 与抽查测试，编排语义与边界均无目标测试。

## 背景

- 镜像重试编排无直接测试：`_download_with_fallback` 的“异常换源 / 校验失败换源 / 全灭报错”此前只有经 `_do_download_and_install` 的间接覆盖，没有对循环本身的断言——若有人把 `if ok` 取反或把 `continue` 改成 `return`，首源 False 就直接返回 dest，全量仍绿，但用户会拿到未校验的包。
- 安装编排状态序列无测试：`_do_download_and_install` 的 downloading→extracting→installing→done 状态机此前只有零散断言，没有“无 sha256 / 无源时不进解压、失败时状态停在 downloading”的断言——若有人把状态发射挪到下载之前，QML 会先显示解压中再报错。
- 版本清单解析语义无测试：`_info_for_version` 的“缓存命中不重查 / 缓存失配重查并更新 / 重查失败返回 None / 空白版本直接拒绝”与 `_asset_sha256` 的“assets 为 None / 无名 / 缺 sha256 键返回空串”此前均无断言——若有人把缓存命中改成恒重查，每次下载都多一次 API 请求；若把版本号归一化删掉，`v2.0.0` 的缓存永远命中不了。
- 进度回调形态无测试：`_on_progress` 的“单参百分比 / 双参 (downloaded, total) / 总量为 0 时退回单参 / 非数字归 0 / 0–100 钳制”与 `_download` 的“支持时透传 `on_progress`、不支持时不传”此前只有 `(50, 200) → 25` 一则——若有人把钳制删掉，进度条会冲到 150%。
- 解压安全只有抽查：`_extract_archive` 此前只有 zip 越界、tar 符号链接、盘符路径 3 则，没有 tar.gz / zip 正常解压的 happy path、zip 符号链接、tar 硬链接 / 设备文件、tar 越界 / 绝对路径、zip 绝对路径的断言——若有人把 zip 的符号链接检查删掉，恶意归档可在用户目录外写链接。
- updater 调用无测试：`_run_updater` 的“脚本缺失报错 / 复制到独立临时目录再 detach / Linux 走 `/bin/bash` + `start_new_session` / Windows 走 `COMSPEC /d /c call`”与 `_install_dir` / `_updater_script_path` 的“非冻结走 `sys.argv[0]` / 冻结走可执行文件目录 / macOS 返回 `.app` 包”此前均无断言——若有人把复制步骤删掉直接启动安装目录内的脚本，Windows 上脚本自身被占用时替换会失败。
- 版本解析回退无测试：`_resolve_app_version` 的“`APP_VERSION` → 包元数据 → `0.1.0`”三级回退此前无断言——若有人把兜底改成抛错，无包元数据的开发环境连 adapter 都建不起来。

## 决定

1. **新测试 `tests/test_update_adapter.py` +71 则**（90 则：原 19 则 + 新增 71 则），分九组：
   - `_version_key` / `_info_for_version` ×8：归一化（`v`/`V` 前缀、空白）、缓存命中跳过重查、缓存失配重查并更新缓存、无缓存调检查器、重查返回 None / 版本不匹配 / 抛错均返回 None、空白版本直接拒绝且不调检查器。
   - `_asset_sha256` ×4：无清单、assets 为 None、资产名不匹配、缺 sha256 键均返回空串。
   - `_build_candidates` / `_mirrors` ×3：检查器返回 None→`[]`、过滤 falsy 项并把非字符串项 `str()` 化、无配置时传 `None`（用 Lane E 内置默认链）。
   - `_download_with_fallback` / `_download` ×6：按序重试（异常→False→成功，三源依次调用）、空源列表直接报“所有下载源均失败”、全抛错同样报错；支持进度回调时透传 `on_progress`、不支持时按位置调用、签名不可解析时探测为 False。
   - `_do_download_and_install` 编排 ×9：无 sha256 报错且不下载、无源报错且不下载、直接调用状态序列 extracting→installing→done、全灭时不发射后续状态、经 worker 的完整状态序列 downloading→extracting→installing→done、经 worker 的失败状态 `error:下载更新失败：所有下载源均失败` 且 `_downloading` 复位、已在下载中时跳过、`_on_download_error` / `_on_download_worker_finished` 直调。
   - `_on_progress` ×9（参数化 1 则→9 例）：单参、双参、总量为 0 时退回单参、无参归 0、非数字归 0、超限钳制到 100、负数钳制到 0。
   - `_extract_archive` / `_validate_archive_member` ×13：tar.gz / zip 正常解压落盘、zip 符号链接拒绝、tar 硬链接 / 设备文件拒绝、tar 越界 / 绝对路径拒绝、zip 绝对路径拒绝、NUL 路径拒绝、`a/../b` 段拒绝、反斜杠越界拒绝、盘符路径拒绝、嵌套正常路径放行。
   - `_install_dir` / `_updater_script_path` / `_run_updater` ×10：非冻结走 `sys.argv[0]` 父目录、冻结走可执行文件父目录、冻结 macOS 返回 `.app` 包、非冻结返回仓内 `resources/updater/updater.sh`、冻结定位可执行文件目录下脚本、win32 用 `updater.bat`、脚本缺失报 `FileNotFoundError`、复制到独立临时目录后 detach 调用（Linux `/bin/bash` + `start_new_session` + DEVNULL）、复制失败报“复制更新器失败”、win32 走 `COMSPEC /d /c call`。
   - `_resolve_app_version` / 检查流收尾 ×9：`current_version` 与 `APP_VERSION`（0.4.5）一致、三级回退（包元数据、`0.1.0`）、检查中重复触发跳过（手动/自动）、无新版时清除 `_available_info`、worker 完成复位 `_checking`、无配置时检查间隔默认 24h。
2. **生产代码一字不动**：下载编排、解压安全、updater 调用、版本解析逻辑均未改；本轮只加测试与文档同步。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_update_adapter.py` | +71 则：版本解析×8、sha256 取值×4、候选构造×3、重试编排×6、安装编排×9、进度回调×9、解压安全×13、updater 调用×10、版本回退与检查流×9（含 `_build_adapter_with` / `_info` / `_run_install_with_statuses` / `_tar_with_member` / `_progress_adapter` 五个局部 helper） |
| `docs/decisions/523-download-orchestration-target-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 523 行） |
| `docs/ARCHITECTURE.md` | “OTA 更新”节：`UpdateAdapter` 行补下载编排侧目标测试说明 |

## 验证

- 目标测试：`tests/test_update_adapter.py` **90 passed**（原 19 则 + 新增 71 则）。
- 变异探针（`hidden_files/probe_adr523_download_orchestration.py`，改后恢复、恢复后 90 全过）：
  - 变异 M1：`_info_for_version` 缓存匹配 `==` 改 `!=`→缓存命中/失配测试 2 则失败，其余 88 则通过。
  - 变异 M2：`_download_with_fallback` 成功判定 `if ok` 改 `if not ok`→重试编排测试 1 则失败，其余 89 则通过。
  - 变异 M3：`_do_download_and_install` 去掉 extracting 状态发射→状态序列测试 2 则失败，其余 88 则通过。
  - 变异 M4：`_on_progress` 去掉 0–100 钳制→钳制参数化用例 3 则失败，其余 87 则通过。
  - 变异 M5：`_extract_archive` zip 符号链接检查去掉→zip 链接拒绝测试 1 则失败，其余 89 则通过。
  - 变异 M6：`_validate_archive_member` 去掉盘符路径检查→盘符拒绝测试 2 则失败（含既有抽查 1 则），其余 88 则通过。
  - 变异 M7：`_run_updater` win32 分支去掉 `/d`→win32 调用形态测试 1 则失败，其余 89 则通过。
  - 变异 M8：`_resolve_app_version` 兜底改为空串→兜底测试 1 则失败，其余 89 则通过。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`.venv`）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（523 行）；编号 001–523 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr523.txt`）：**7787 passed / 0 failed**（上轮 7716/0，+71 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `download()` 的镜像重试编排在 `UpdateAdapter` 侧已收口；OTA 链五段（生成 ADR-519、验签 ADR-520、下载 ADR-521、检查 ADR-522、编排 ADR-523）至此全部闭合。
- `scripts/debug_rule.py`（102 行，无目标测试）与 `scripts/char_stats_sync.py`（1222 行，脚本入口形态）等剩余无测试脚本——后续自洽收口点候选。
- 无路由器时 API 镜像候选不启用（ADR-522 已知局限，待后续决策）。
- `_check_github_api` 的非字符串 `body` → `release_notes` 为 `""` 的分支未单独立项（ADR-522 已知局限）。
