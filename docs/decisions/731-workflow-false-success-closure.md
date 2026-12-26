# ADR-731: GitHub workflow 层假成功收口——没验收到不许绿灯

<!-- 状态: accepted | 决策日期: 2026-12-13 | 最后验证: 2026-12-13 -->

> 日期：2026-12-13 ｜ 状态：已接受 ｜ 范围：`.github/workflows/`
> 三个 workflow（`ci.yml`、`multi-platform-tests.yml`、
> `build-release.yml`）。起因：PR #55 CI 三平台测试仍红（远端
> head `8d1a345` 未变，本地 ADR-726–730 修复待 voyager 推送后
> 远端重跑，voyager 本轮仍不在线）；Copilot 评审仍为
> 2026-12-08 一条 COMMENTED（额度不足，无实质意见），comments
> 空；texts/hub PR 公开 API 本轮可查（head 分别 `52f9bb3` /
> `c525c27` 未变，hub 本地 `f2fb7b6` schema 修复待推、verify
> 无签名维持治理例外）。本轮把假成功审计从 scripts 门禁层
> （ADR-730）延续到 workflow 层本身：门禁脚本再严，workflow
> 不等它、吞掉它的失败，CI 照样说谎。

## 背景

探针实测（改前，解析三 workflow YAML）假绿成组存在：

- `build-release.yml` 的 `assert-version` job 无人 `needs`：
  三个 build job 与 release job 都不等它。tag 与
  `pyproject.version` / `APP_VERSION` 不一致时断言 job 变红，
  但打包与发布照常进行——版本断言从落地起就没有挡过任何事。
- `actions/upload-artifact` 未设 `if-no-files-found`（缺省
  `warn`）：压缩包没生成只警告、job 绿灯；
  `softprops/action-gh-release` 未设 `fail_on_unmatched_files`
  （缺省 `false`）：Release 缺资产照样发布成功。
- 三 workflow 全部 job 无 `timeout-minutes`：挂死跑满 GitHub
  默认 6 小时才失败。
- `ci.yml` / `multi-platform-tests.yml` 无 `permissions`（走
  仓库默认宽权限）；`build-release.yml` 顶层
  `contents: write` 覆盖全部 job，包括只读的打包 job。
- 未钉版安装漂移：ruff / pytest 已在 `uv.lock` dev 依赖里、
  `uv sync --frozen` 已装钉版，lint/format/multi 却再
  `uv pip install ruff` / `uv pip install pytest` 未钉版重装，
  实际跑的版本随 PyPI 当天最新版漂移，与本地基线脱钩；
  Nuitka `--upgrade`、annotate 插件 `--with`、release 的
  cryptography 同样未钉版。
- 打包产物验收只查 `ott-repo.json` / updater 两个小文件，
  不查可执行本体：dist 里没有主程序也能打包上传；Windows
  的 WebEngine 检查只 `Write-Host` 列印、混入不失败，
  Linux/macOS 根本不查。
- ci/multi 无 `concurrency`：同一 ref 的过期运行不取消，
  白烧额度且旧红绿结果与新提交对不上号。
- `assert-version` 的 sed 抓取为空时只靠 `!=` 顺带挡下，
  报错信息不指出是抓取失败。

## 决策

口径与 ADR-726–730 一致：没验收到不许绿灯、失败必须出声。

- `build-linux` / `build-windows` / `build-macos` /
  `release` 全部 `needs: [assert-version, ...]`，版本不一致
  真挡打包与发布；断言脚本对抓取为空显式报错 exit 1。
- upload-artifact 设 `if-no-files-found: error`；
  gh-release 设 `fail_on_unmatched_files: true`。
- 全部 job 设 `timeout-minutes`（断言/索引/分层 10、lint/
  format 15、配置兼容 20、三平台测试 90、打包 120、发布 30）。
- 三 workflow 顶层 `permissions: contents: read`；仅
  release job 提升 `contents: write`（发 Release + 推
  version.json 到 main 需要）。
- 删 ruff / pytest 未钉版重装（lock 已钉版，`uv sync
  --frozen` 即装）；钉版 ruff 0.15.12 下 `ruff format
  --check .` 暴露 11 个既有未格式化测试文件，一并格式化
  （纯格式、零语义），否则 format-check 门禁必红；annotate 插件钉 `==0.4.3`、Nuitka 钉
  `==4.4.3`、cryptography 钉 `==46.0.5`（与 uv.lock 一致）。
  升级走改钉版提交，不走浮动最新版。
- 三平台打包验收补可执行本体（Linux `main`/`main.bin`、
  Windows `main.exe`、macOS `Contents/MacOS/main(.bin)`，
  缺失即失败）与 WebEngine 混入检查（find/Get-ChildItem
  命中即失败，不再只列印）。
- ci/multi 加 `concurrency` + `cancel-in-progress: true`
  （同 ref 新运行取消旧运行）；release 维持
  `cancel-in-progress: false` 不变。

## 不做

- actions 仍按大版本 tag 引用（`actions/checkout@v4` 等），
  未改 SHA 钉版：SHA 需逐个核对上游、且每次升级都要人工
  换 SHA，本轮不引入无法本地验证的引用；记为已知残留。
- 不改触发分支、job 集合、测试命令本体（ADR-481/648 的
  契约测试继续锁死）；产品代码零改动，无界面变化。

## 验证

- 新增 `tests/test_adr731_workflow_false_success.py` 守卫：
  全 job timeout、顶层只读权限、仅 release 可写、
  assert-version 真挡四 job、空抓取拒绝、artifact/release
  缺文件报错、无未钉版安装、三平台可执行+WebEngine 检查、
  concurrency 口径。
- 三 workflow YAML 解析 + 非 Windows run 块 `bash -n` 通过；
  Windows PowerShell 块无本地 pwsh，未能语法实测（改动为
  与既有 throw 形态一致的最小增补，待推送后 CI 实证）。
