# ADR-812: 错误预防/识别收口（字体删除确认 + 登录错误播报）

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-809–811 对比度/目标尺寸之后的
> 无障碍残差（WCAG 3.3 输入辅助未逐项验过）。

## 背景（实证）

盘点全仓破坏性动作的确认口径（WCAG 3.3.4 错误预防
+ Nielsen 防错）：

- **已有确认**：删除订阅（RepoConfigDialog 确认弹窗，
  ADR-442 焦点/Esc 三件套）、删除本地文章
  （HubDeleteArticleDialog）、按日明细删除/恢复/导入
  （预览 + 确认弹窗）。
- **唯一漏网：删除阅读字体**。行内删除按钮与焦点行
  Delete 键都直调 `removeFont`，后端
  `FileFontRepository.remove_font` 直接 unlink 本机
  字体文件（同主干双份一并删，ADR-686），不可撤销、
  无回收站——单击或单键即删，误触无挽回。附带两处
  同按钮残差：Accessible.name 多行同名「删除此字体」
  （读屏/语音控制分不清删哪行）；ToolTip `visible`
  用裸 `hovered`（ToolTip 作用域解析不到，离屏探针
  ReferenceError，提示从未显示，全仓其余 ToolTip
  都是 `parent.hovered`）。
- **可逆例外（不确认）**：退出晴发文登录（可重登）、
  清除固定 tag / 信任拒绝（可重固定/重信任）、重置
  键盘自动检测、清除源刷新覆盖——后果可逆，加确认
  只添摩擦，不符合 R3 三重收益。
- **错误识别漏网**：晴发文登录错误行是命令式赋值 +
  `visible` 切换，ADR-808 的 38 处单例状态区清单
  漏了它——读屏用户提交后只知焦点跳回输入框，
  不知为什么失败（WCAG 3.3.1 / 4.1.3）。

## 决策

- **字体删除改走嵌套确认弹窗**（RepoConfigDialog
  同款）：modal、Ok|Cancel、打开获焦、
  `CloseOnEscape` + 内容根 Keys 兜底；文案带字体
  标签并明示不可撤销（R2 例外：不可逆确认的文字
  布局顶不上，保留）。两条入口统一经
  `_requestDeleteFont(name, label)`（内置字体跳过、
  空名/无 bridge 不开弹窗）；确认后才置
  `_deletingFontName`（ADR-451 状态机不变）并调
  `removeFont`，全文件只剩这一处调用；取消/Esc 清
  待确认、焦点回字体列表（行内按钮不进 Tab 链，
  列表是两条路径共同的键盘落点）。
- 删除按钮 Accessible.name 改「删除字体「%1」」带
  标签（ToolTip 可见文案保留短名）；ToolTip
  `visible` 改 `parent.hovered` 形式。
- **登录错误行补播报**：`announceOnChange` +
  Assertive（ADR-808 清单 WenlaiSection 2→3、总数
  38→39，契约测试同步）；隐藏与重开时连文案一起
  清——机制只认文案变化，留旧文案同句错误再现
  不会再播，清掉也保证重开不带旧状态抢话。

## 后果

- 误触删除按钮/Delete 键先看到带字体名的确认，
  取消即无事发生；读屏能区分每行删的是哪款字体、
  登录失败即时听到原因。
- 契约测试 `test_adr812_error_prevention.py` 5 则：
  removeFont 只在确认后、两入口只开弹窗、确认弹窗
  形状、按钮名/ToolTip、其余不可逆删除确认基线、
  登录错误播报。离屏探针（真实 FontManagerDialog +
  记录型 mock bridge）实证：请求后确认可见且未删、
  取消清待确认且焦点回列表、确认恰删一次、空名
  不开弹窗；`hovered` ReferenceError 修复后消失。
- 截图 `hidden_files/screenshots/adr812/`：确认弹窗
  叠在字体管理弹窗上（OK 白字为离屏 OpacityMask
  层已知现象，与 ADR-811 同类）。
