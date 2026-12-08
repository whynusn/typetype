# ADR-118: Phase 4 分发瘦身——子集字体发版 + 清单门禁（Phase 4-part47）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

ADR-117 收口页面层后点名下一轮做分发瘦身。本轮实测（`scripts/packaging_inventory.py`
对三个打包任务的 `--include-data-*` 展开求和，Qt 运行时除外）：

- 发版数据总量中字体占绝对大头：两份全量字体合计 33,748,060 字节
  （约 32.2 MiB），其余数据（RinUI / QML / 文本 / 词库 / 字提表 /
  updater / logo）合计仅约 3.3 MiB（改动后总量 4.59 MiB
  减子集 1.32 MiB）。
- 历史链（git 实查，非推测）：2026-03-20 `6cfd546` 创建子集字体
  （GB2312 + ASCII + 标点，合计 1,384,616 字节约 1.3 MiB）并随包发布；
  2026-05-06 `7acc0c7` 以“删除多余字体”为由删掉两份子集文件；
  随后 `538767a` / `6d89f0d` 把代码与 workflow 的引用改回全量字体
  以匹配删除后的现实——分发包字体体积由此从约 1.3 MiB 回弹到约
  32.2 MiB。与此同时 AGENTS.md §1、README、skill 文档至今仍写着
  “打包时使用 `*-subset.ttf`”：文档与代码已经脱节两个版本周期。

## 决策

- 恢复历史子集字节：从 git 历史原样取出 `6cfd546` 的两份子集文件
  （blob `2a54ca76` / `b10c9c62`，504,096 / 880,520 字节，与
  2026-03 发版物逐字节一致），放回 `resources/fonts/`。不重新生成
  更大覆盖的子集：未经 Qt 验证的新字体文件风险高于恢复已知发版字节。
- 三个打包任务的 workflow、 `src/backend/config/font_setup.py`、
  `src/qml/typing/TypingFontConfig.qml` 的字体引用一律切回子集文件；
  全量字体保留在仓库内作为子集源，不再被运行期或打包引用。
- 新增 `scripts/packaging_inventory.py`（纯标准库）：解析 workflow
  三任务的 Nuitka 数据包含项，展开求和、报告缺失项、跨任务漂移
  与 `resources/` 未进包文件；新增 `tests/test_packaging_inventory.py`
  与 `tests/test_packaging_fonts.py` 锁死门禁（包含项一致且存在、
  三任务都排除 Qt 翻译、发版字体只能是子集、未进包文件只能是两份
  全量子集源）。
- 顺带清理清查工具发现的死文件：`resources/images/` 下
  `TypeTypeLogo_v1.png` 与两张 `swappy-*.png` 截图（合计约 1.61 MB）
  全仓零引用、且 workflow 只打包 `TypeTypeLogo.png`，一并删除。
  它们只占检出体积，不影响包体积，ADR 中不夸大其收益。

## 实测验证（本轮逐项跑过，非推断）

- 子集文件虽然后缀是 `.ttf`，实际是 WOFF2 容器（魔数 `wOF2`）；
  fontTools 读出的族名与全量一致（`HarmonyOS Sans SC` /
  `LXGW WenKai`），子集 cmap 是全量子集。
- Qt 实测（PySide6，offscreen）：`QFontDatabase.addApplicationFont`
  对两份子集文件均返回有效 id，族名与全量一致——WOFF2 子集可被
  本项目 Qt 加载，不是损坏文件。测试中两种魔数都接受，并注释了
  这一反直觉点，防止后人误修。
- 覆盖面实测（fontTools 对比 cmap 与随包文本）：内置文本
  （`resources/texts/`）仅 3 个 CJK 字在子集外（貢 / 嵥 / 峵）；
  练单词库与字提表分别有 1,723 / 4,278 个 CJK 字在子集外——这部分
  在子集发版下走 Qt 回退字体渲染，与 2026-03 至 05 发版行为一致，
  不是本轮新引入的风险；只有在“系统无任何回退 CJK 字体”的裸系统
  上才会显示 tofu。若日后收到 tofu 反馈，回退路径极短：workflow
  三任务与两处代码引用改回全量文件名即可（门禁测试需同步改）。
- 清查工具输出（改动后）：三任务各 265 个文件、4.6 MiB、缺失 0 项、
  包含项无漂移；`resources/` 未进包文件只剩两份全量字体（32.18 MiB，
  即子集源）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不删全量字体：它们是子集源；删了则下次无法复原或重做子集。
- 不碰 Qt 运行时：PySide6 本身约 628 MB（site-packages 实测），
  是独立产物的大头，但 Nuitka `--follow-imports` + 已排除 WebEngine
  与 Qt 翻译已是现有收敛手段，进一步裁 Qt 模块未经构建验证。
- 不动 `pycryptodome` 依赖：首方代码不 import `Crypto`（仅出现在
  第三方脚本白名单字符串中），Nuitka 按导入追踪本就不应纳入；但
  “包内第三方脚本 import Crypto 是否可用”未经 Nuitka 构建验证，
  不凭猜测删依赖。
- 不把子集覆盖面扩大到随包全部字符：那是新字体文件，需 Qt 渲染
  验证；本轮目标是恢复已知发版状态，扩大覆盖留待有真实 tofu
  反馈或真机验证能力时再做。

## 收益口径（诚实口径）

- 分发包数据：约 35.5 MiB → 约 4.6 MiB，省约 30.9 MiB，全部来自
  字体一项（32.18 MiB → 1.32 MiB）；Qt 运行时体积不在此口径内，
  整包缩减比例不得用这两个数宣称。
- 检出体积：删图省约 1.61 MB，子集恢复增约 1.38 MB，净省约 0.2 MB——
  检出瘦身不是本轮收益重点。
