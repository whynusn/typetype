# ADR-467: 个人中心趋势图指标条键盘跟随滚动

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：`src/qml/profile/ProfileTrendChart.qml`（指标 Flickable 跟随滚动）；`tests/test_adr467_trend_metric_keyboard_follow.py`（静态契约）；`tools/ui_probe/scenarios/app_profile_stats.yaml`（键盘两段右移断言）

## 背景

ADR-466 把趋势图 49 项指标条（约 4400px）包进横向 Flickable，修好了「按月」等范围切换在 1024px 视口内可达（鼠标），但留了一个已知局限：键盘 Tab/方向键走到视口外的指标项时 Flickable 不自动跟随滚动。本轮收口该局限。

实测改前行为（探针，`a28a6dd` worktree）：点首项「字数」→ Tab 进按钮 → 方向键右移 16 次，`currentIndex` 0 → 16、焦点跟到第 17 项，但 Flickable `contentX` 恒为 0——当前项在视口外不可见，键盘用户走到第 7 项之后就在“盲打”。选中与焦点本身是好的（TabBar 内部 ListView 的方向键导航正常），缺的只是滚动跟随。

## 决定

### 1. Flickable 加 `ensureMetricVisible(index)`，选中项变化与 Tab 进入时跟随

- `ProfileTrendChart.qml`：指标 Flickable 得 `id: trendMetricFlickable` + `objectName`，内加 `ensureMetricVisible(index)`：已在视口内不动；左侧出界贴左沿，右侧出界贴右沿；两端钳制在 `[0, contentWidth - width]`；布局未就绪（`width <= 0` / 条未超宽 / `itemAt` 取不到或无宽）时直接返回，不碰 `contentX`。
- 坐标经 `trendMetricSelector.itemAt(index).mapToItem(contentItem, 0, 0)` 换算到 Flickable 内容系，穿过 TabBar 内部 ListView，不手算偏移。
- 触发点两处，都调 `ensureMetricVisible(currentIndex)`：
  - `trendMetricSelector.onCurrentIndexChanged`：方向键与鼠标点击改选中即跟随；
  - `trendMetricSelector.onActiveFocusChanged`（`activeFocus` 为真时）：Tab 回到指标条时把当前项滚回视口（先鼠标滚轮把条移走、再 Tab 回来仍可见）。
- 不动选中、焦点、图表联动；不给 Flickable 加滚动动画（断言与跟随都要即时值）。

### 2. 键盘路径只认按钮焦点（探针结论，写进场景注释）

TabBar 的方向键导航走其内部 ListView，焦点必须落在 TabButton 上才生效；以下两条路都走不通，场景不得用：

- `forceActiveFocus` 直接打在 TabBar 本体上：焦点落在 TabBar 自身，方向键无反应；
- 点条目文本：`Driver.click` 会把焦点先打在条目内部的 `Text` 上，`Text` 会吞掉方向键（焦点不离开该 `Text`，`currentIndex` 不动）。

真实键盘路径是点首项（选中第 0 项）→ Tab 一次进按钮 → 方向键逐项右移。场景 `app-profile-stats` 即按此路径：16 次 Right 后断言 `currentIndex == 16` 且 `contentX > 0`，再 16 次后断言 `currentIndex == 32` 且 `contentX > 800`（视口 575px，条 4274px）。

### 3. 定位陷阱：指标条与范围切换不在同一父级（探针教训）

标题行 RowLayout 的直属子项是标题文本、指标 Flickable、**范围切换**（4 项）；指标 Segmented（49 项）是 Flickable 的子项，不是 RowLayout 的子项。按「RowLayout 下找 Segmented」定位会悄悄拿到范围切换（`currentIndex` 恒为 1，`count` 为 4），断言与探针读数全错——本轮探针初版即踩中，靠 `count == 49` 区分才定位到真。截图脚本与后续探针一律按 `count == 49` 认指标条，不按类型名认。

## 验证

- 目标测试：新 `tests/test_adr467_trend_metric_keyboard_follow.py` 4 则全过（Flickable/Segmented 的 id 与 objectName、跟随函数六处守卫与钳制逻辑、两处触发接线、新增处理函数过 ADR-466 门禁规则 3）；既有 `tests/test_qml_profile_trend_chart.py` 4 则不动全过。
- 场景：`app-profile-stats` 单跑 55/55，错误 0、警告 0、绑定环 0（改前 15 步，本轮 +40 步：点首项 + Tab + 32 次 Right + 5 断言）。
- 截图：`hidden_files/screenshots/adr467/` before/after 各 2 张（全窗 + 指标条裁剪，脚本 `capture_adr467.py`；before 用改前 HEAD `a28a6dd` worktree 跑同一脚本，截图后已删 worktree）。目视复核通过：16 次 Right 后改前 `currentIndex 16 / contentX 0`（条头 7 项，当前项在视口外）；改后 `currentIndex 16 / contentX 908.68`（条滚到第 17 项「平均码长」在右沿可见、下划线选中态在位；范围切换仍在行尾；其余布局一致）。
- ruff：改动的 Python 文件（新测试 1 个）`ruff check` / `ruff format --check` 全过；QML 改动 1 个文件。
- docs 校验：`scripts/verify-framework.sh` 13 通过 / 14 警告 / 0 错误（与基线数一致）。
- 全量测试：clean env，6524 passed / 0 failed（上轮 6520/0，+4 恰为新增测试），耗时 349.22s；`compare_full_run.py` 基线比对新增失败 0（基线为空）。

## 已知局限与遗留

- 指标条 49 项本身过长，是否改下拉/分组仍是后续设计问题，不在本轮（ADR-466 同款）。
- `onActiveFocusChanged` 只在焦点进入指标条时跟随当前项；鼠标滚轮把条移走后、焦点仍在条内时不强制滚回（滚轮是用户主动行为，不抢）。
- 遗留：新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；方向提问 09:00 已发，用户截至本轮未回复，未重问。
