# ADR-478: ui_probe `scroll_into_view` 横向收口 + 嵌套纵向收口

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`tools/ui_probe/interact.py`（`Driver.scroll_into_view` / `_scroll_flickable_into_view`）+ 新测试 `tests/test_adr478_scroll_into_view.py`
> 前置：ADR-015（ui_probe 分层验收，交互原语）；ADR-466（场景噪声门禁）；ADR-467（趋势图指标条键盘跟随滚动）；ADR-468（趋势图指标条分组，其“已知局限与遗留”列出本轮收口的两项）；ADR-469（分组切换移出标题行单独成行）。

## 背景

ADR-468 收口“49 项扁平指标条过长”时，在“已知局限与遗留”里留下两项与探针滚动有关的后续：

1. `scroll_into_view` 的修复只覆盖纵向越界：横向越界仍取第一个可横滚祖先（与改前一致）；
2. 内外双层纵向可滚且内层已含目标、外层仍裁掉的情形仍未处理（本轮未遇到）。

本轮是“布局自己会说话”主线收口（ADR-477）后自找的后续工作：探针是验收的底座——横向远端条目点不到，意味着趋势图 49 项指标里只有视口内约 3 项能被 `click()` 点中，其余 46 项的交互断言根本跑不起来（`click()` 视口守卫会报“目标不在视口内，点击会落空”）。先复现、再修，不做假设。

## 实测发现：两项各有一真一假

复现脚本（`/tmp/repro_scroll.py`，合成 QML 树，离屏进程内跑；改前 HEAD 7fbca40）：

- **横向是真缺口**：纯横向 Flickable（400 宽、内容 1600 宽），目标 cell15 在 x=1500..1600。改前 `scroll_into_view` 返回 False，`contentX` 恒为 0——`_scroll_flickable_into_view` 一见 `contentHeight <= height` 就返回 False，横向根本没算过。`click()` 随后必在视口守卫处落空。
- **嵌套纵向是真缺口，但只在一半情形**：外层纵向 Flickable（高 300）+ 内层纵向 Flickable（在外层内容 y=500 处，高 200、内容 800），深层目标在内层内容 y=700。改前内层 `contentY` 滚到 600 后 `scroll_into_view` 立即返回 True，外层 `contentY` 恒为 0——目标 scene y=600，仍在 300 高窗口之外。**滚完一层就返回，是 bug**：内层滚完、内层整体仍在外层折叠区下时，外层也要滚。
- **“内层已含目标、外层仍裁掉”是假缺口**：同一嵌套树，浅层目标（在内层视口内、内层整体在外层折叠区下）改前即正常——内层返回 False 后循环继续往上，外层 `contentY` 滚到 508，目标 scene y=192，进视口。ADR-468 的措辞是谨慎记录，实测证明逐层上找本就覆盖这一情形。本轮不改该路径，只加回归测试锁死。

## 决定

1. **横向与纵向同款处理**（`_scroll_flickable_into_view` 改写为双轴循环）：每轴各算各的——视口尺寸、内容尺寸、内容偏移、目标起止；该轴不可滚（内容 ≤ 视口）或目标已在该轴视口内时跳过该轴；出界时按同一公式贴边滚（上沿 `start - margin` / 下沿 `start + span - view + margin`），两端钳制到 `[0, content - view]`。双轴可滚时一次调用可同时滚两轴；只滚了一轴也返回 True。`mapToItem(content_item)` 的原点只取一次：内容坐标不随 `contentX`/`contentY` 变，两轴共用同一原点正确。
2. **滚完一层继续往上找**（`scroll_into_view` 不再首滚即返）：沿祖先链逐层判断，累计 `scrolled` 标志，全部祖先走完才返回。每层判断时都重新 `mapToItem`——内层滚完会改变目标在外层内容里的坐标，重算才对。外层仍可能裁掉目标的情形至此收口。
3. **不改 `click()` 的视口守卫**：守卫仍是最后一道防线——坐标还在窗口外就报“目标不在视口内”，不静默点空。本轮只是让守卫之前的滚动真正把目标送进视口。
4. **不碰产品 QML**：本轮只改探针工具（`tools/ui_probe/`）与测试，不改任何产品代码与界面；趋势图指标条自身的键盘跟随（ADR-467 的 `ensureMetricVisible`）一字不动——产品侧横向跟随已有，缺的是探针侧的横向滚动。

## 改动清单

| 文件 | 改动 |
|---|---|
| `tools/ui_probe/interact.py` | `scroll_into_view`：首滚即返 → 累计 `scrolled`、走完祖先链才返回；`_scroll_flickable_into_view`：单纵向 → 双轴循环（x/y 各算各的，可同时滚两轴）；docstring 补 ADR-478 说明 |
| `tests/test_adr478_scroll_into_view.py`（新） | 6 则：横向远端滚 `contentX`（钳制 1200）/ 横向已在视口内不滚 / 纵向回归（`contentY` 1008）/ 嵌套深层两层都滚（内 600 + 外 408）/ 嵌套浅层外层滚（内 0 + 外 508，ADR-468 假缺口锁死）/ 真窗口 `click()` 端到端（远端条目点中，`wasClicked` 真） |
| `docs/decisions/478-scroll-into-view-horizontal-nested.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引 |

## 验证

- 目标测试：`tests/test_adr478_scroll_into_view.py` **6 passed**（合成 QML 树进程内跑；`QQuickView` 真窗口一则 `wasClicked` 真）。
- ui_probe 全套：**23 passed**（258.37s）。
- `ruff check` 与 `ruff format --check`（改动文件）全过；全仓 `ruff check` 全过、`ruff format --check` 734 文件已格式化。
- docs 校验：`scripts/verify-framework.sh` **13 通过 / 14 警告 / 0 错误**（与基线数一致）。
- 全量测试：**6598 passed / 0 failed**（clean env，337.12s；上轮 6592/0；总数 6598 = 上轮 6592 + 本轮新增 6 则，6 则新测试全部通过）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr478.txt`）：**6598 passed / 0 failed**。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 截图

- 本阶段无界面变化（只改探针工具与测试，产品 QML 一字未动），无截图。

## 已知局限与遗留

- 方向提问 09:00 已发（2026-11-25），用户截至本轮未回复，未重问；下一轮方向仍待用户定。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- 推送导出已刷新到本提交（5 批 4 MiB，见 hidden_files/push-manifests/），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。
- ADR-468 的两项已知局限至此全部收口（横向 + 嵌套纵向；其中“内层已含目标、外层仍裁掉”实测为假缺口，回归测试已锁死）。
- 预存漂移（本轮未动）：`docs/decisions/README.md` 的 15 行标题与生成脚本口径不一致（脚本生成的标题含 `` `Repeater` `` 等反引号代码段，README 里是去反引号的纯文本），`regen_adr_index.py --check` 报 15 行差异；行数 477 行与 ADR 文件数一致，无缺失。生成器与 README 的转义口径以哪边为准，留待后续轮次单独处理。

## ARCHITECTURE.md 同步

- 本轮不同步：未新增/删除 `src/backend/` 文件，未改目录结构；`ARCHITECTURE.md:127` 的 `tools/ui_probe/interact.py` 条目（“离屏交互原语（pump / click / type / key / call / set）”）未列 `scroll_into_view`，函数清单口径不变，无需改。
