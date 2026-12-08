# ADR-521: 下载侧目标测试收口 + 候选构造容错锁定

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`src/backend/integration/update_checker.py` 下载侧目标测试收口（`tests/test_update_checker.py` 新增 20 则）+ 文档同步；生成侧（ADR-519）、验签侧（ADR-520）、QML、运行时门禁一字未动
> 前置：ADR-014（OTA 更新链路：`version.json` Ed25519 签名 + 客户端验签 + 镜像下载）。ADR-519 收口了 OTA 签名链的生成侧，ADR-520 收口了验签侧的镜像降级链；本轮收口 OTA 链的第三条腿：下载侧（`download` / `_stream_download` / `build_download_candidates`）此前只有 6 则 happy path 测试，失败分支与候选构造容错均无目标测试。

## 背景

- 下载失败分支无测试：`download()` 的 `fetch_bytes` 抛错（`httpx.HTTPError` / `OSError`）、目标父目录建不出来、`.part` 临时文件 `replace` 失败三条失败分支此前均无断言——一旦某次重构把 `except OSError` 收窄或把失败清理漏掉，全量仍绿，但一次失败的下载就会在磁盘上留下脏 `.part`、或把“下载失败”误报成“下载成功”。
- sha256 口径在下载入口无测试：`_normalize_sha256`（`sha256:` 前缀 + 大小写归一化、无 hash 拒绝）只在 manifest / API 两条发现路径上有断言，下载入口 `download()` 自己同样调它——若下载入口改成“原样比对”，带前缀的 hash 会次次校验失败，更新永远装不上；无效 hash 是否在联网前就拒绝（不烧一次请求）也无断言。
- 路由统计不得反噬下载：`download()` 成功时 `_record_route(ok=True)`、路由器 `record` 抛错时下载不受影响，两条此前均无测试——统计失败一旦抛到下载主流程，一次遥测异常就会挡住正常更新。
- 边界语义无锁定：空载荷 `b""` 是合法内容（`fetch_bytes` 返回 `None` 才表示拉取失败）；上轮崩溃留下的脏 `.part` 下次成功下载要被覆盖；流式下载多 chunk 的 sha256 须是增量累加；以上均无测试锁定，`is None` 一旦被顺手改成 falsy 判定，空文件更新就再也下不下来。
- 候选构造容错无测试：`build_download_candidates()` 的路由器异常回退（与 `_ordered_candidates` 同款 `try/except`，ADR-520 只锁了检查侧）、显式空镜像列表、空白镜像串跳过、仅直链时路由器 `mirrors=None` 调用形，均无断言。
- `download_mirrors=[]` 的语义须与 `manifest_urls=[]` 区分锁定：ADR-520 修掉的是 manifest 侧 `or` 掩盖（显式空列表应禁用链）；下载侧 `or` 是有意的——`update.mirrors` 默认 `[]` 在配置层即表示“用内置链”（`docs/reference/config.md`），生产调用方 `container.py` 已显式 `mirrors or None`。本轮把这条有意的 `or` 锁进测试，防止后人照着 ADR-520 把它也“修”成 `is not None` 区分。

## 决定

1. **新测试 `tests/test_update_checker.py` +20 则**（61 则：原 41 则 + 新增 20 则），分两组：
   - 下载失败分支与边界 ×14：`fetch_bytes` 抛 `httpx.ConnectError`→False + 清理 + 路由记 `ok=False`；`fetch_bytes` 抛 `OSError`→False + 清理；目标父目录是既有文件（`mkdir` 抛 `FileExistsError`）→False；目标已是目录（`replace` 抛 `OSError`）→False + `.part` 清理 + 目录本身保留；`sha256:` 前缀 + 大写 hash 在下载入口归一化接受；无效 hash（非 hex / 长度不足 / 非字符串 / 空白）联网前拒绝且 `fetch_bytes` 一次不调；成功下载路由记 `ok=True`；路由器 `record` 抛错不影响下载成功；嵌套父目录自动创建；空载荷 `b""` 在 hash 匹配时接受（锁 `is None` 而非 falsy 判定）；脏 `.part` 残留被下次成功下载覆盖；流式多 chunk 增量 sha256；流式写盘 `OSError`→False + 清理；`stream()` 本身抛 `ConnectError`→False + 清理。
   - 下载候选构造 ×6：路由器 `ordered_candidates` 抛错→退回固定顺序（直链 + 镜像）；显式空镜像列表→仅直链；空白镜像串跳过；仅直链时路由器以 `mirrors=None` 被调用；`download_mirrors=[]` 构造即用默认内置链（锁 ADR-520 注明的有意 `or` 语义，候选数 `1 + len(DEFAULT_DOWNLOAD_MIRRORS)`）；构造器传入的实例默认镜像列表在 `mirrors=None` 时生效。
2. **生产代码一字不动**：下载逻辑、校验口径、候选构造、路由回退均未改；本轮只加测试与文档同步。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_update_checker.py` | +20 则：下载失败分支与边界×14、下载候选构造×6 |
| `docs/decisions/521-download-side-target-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 521 行） |
| `docs/ARCHITECTURE.md` | “OTA 更新”节：`UpdateChecker` 行补下载侧目标测试与 `download_mirrors=[]` 用默认链语义说明 |

## 验证

- 目标测试：`tests/test_update_checker.py` **61 passed**（原 41 则 + 新增 20 则）。
- 变异探针（`hidden_files/probe_adr521_download_side.py`，改后恢复、恢复后 61 全过）：
  - 变异 M1：`download()` 的 sha256 校验改成恒通过→错 hash 测试 1 则失败，其余 60 则通过。
  - 变异 M2：`build_download_candidates()` 的路由异常回退去掉→路由异常测试 1 则失败，其余 60 则通过。
  - 变异 M3：`fetch_bytes` 返回值判定 `is None` 改成 falsy→空载荷测试 1 则失败，其余 60 则通过。
  - 变异 M4：`download_mirrors` 的 `or` 改成 `is not None` 区分→空列表用默认链测试 1 则失败，其余 60 则通过。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（521 行）；编号 001–521 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr521.txt`）：**7700 passed / 0 failed**（上轮 7680/0，+20 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `_get_json` 的真实 httpx 客户端路径（`client.get` 抛错 / `response.json()` 抛 `ValueError` / 非 dict 响应）仍只有 `fetch_json` 注入路径的测试，未直接覆盖——下轮候选 ADR-522（检查侧收口）。
- `_check_github_api` 的 tag 缺失/非字符串续试下一候选、API 报“版本不新”后降级 manifest 链、`_parse_api_assets` 的 `url` 键回退与非 list 资产，同样未覆盖——下轮候选 ADR-522。
- `_verify_manifest_signature` 的空公钥 / 畸形公钥 hex / 畸形签名 hex 拒绝分支未单独锁定（现有坏签名测试用的是合法 hex 但错 key 的签名）——下轮候选 ADR-522。
- `download()` 的 dest 已存在且为普通文件时 `replace` 原子覆盖成功是既有行为，本轮未单独立项（成功路径测试已覆盖 dest 写盘）。
