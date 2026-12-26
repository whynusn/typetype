# ADR-790: 个人中心历史表键盘可达（最后一个 ListView 收口）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-789 焦点行守卫盘点的同类残差收口
> （CI 三轮推送前的本地修复）。

## 背景（实证）

ADR-789 后全仓 6 处 ListView 盘点：订阅管理、开源文库
组列表、字体管理、发现页、载文库列表均已进 Tab 链带
焦点行守卫，HistoryArea（TableView，ADR-449）亦然；
唯独个人中心 `ProfileRecentResults.historyList` 例外——
不在 Tab 链、方向键移不了行、成绩复制只有右键一条
鼠标路径。键盘用户在个人中心够不着最近成绩表，
与 HCI 键盘可达口径（H9）不一致。

## 决策

- **historyList 进 Tab 链**：`activeFocusOnTab` +
  `keyNavigationEnabled`，上下键移焦点行；获焦补首行、
  模型晚到补首行、缩短钳末行（ADR-789 同款守卫，
  未获焦不自动选行）。
- **键盘复制当前行**：Enter/Space/Ctrl+C 与右键共用
  `_copyRowData`（含 ADR-639「复制真落地才报成功」
  与 scoreText 长度上限），右键口径逐字不变。
- **焦点环**：当前行 2px 主色描边，只在列表持有键盘
  焦点时描（ADR-448/449 同款），边框画在行内不推
  布局；无选中态，焦点行与斑马纹底色分离。
- **点行同步焦点行**：左/右键点行先同步
  `currentIndex` 并获焦，点后方向键从该行继续走
  （ADR-448 同款）；右键同步后复制该行。

## 后果

- 全仓 ListView 无一键盘不可达，契约测试
  `test_adr790_profile_history_keyboard.py` 锁死盘点
  结论（新增 ListView 不进 Tab 链即红）。
- 鼠标路径不变：滚轮/滚动条/右键复制原样；左键点行
  新增同步焦点行（此前左键无动作）。
- 无文案增删，布局零变化（焦点环为行内描边）。
