# ADR-803: 减少动态效果落地（死代码 reducedMotion 接通全链）

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793–802 无障碍线同类残差
> （读屏面已收，运动面未收）。

## 背景（实证）

- `RinUI/themes/utils.qml` 早有 `reducedMotion` 属性与
  `animationDuration(duration)`（开启时归零），但全仓
  grep 实证：`reducedMotion` **从未被赋值**——无设置项、
  无持久化、无系统偏好检测，恒为 `false`，是死代码。
- 且路由覆盖只有 6 处：src+RinUI 共 184 处动画
  `duration:`，178 处直写 `Utils.animationSpeed` 等
  常量或裸数字，就算把开关打开也关不掉绝大多数动画。
- 前庭敏感 / 晕动用户（WCAG 2.3.3 / 2.2.2 相关）在
  设置里找不到任何关动画的入口。

## 决策

- **持久化**：ui 段新增 `reduced_motion`（默认 `false`），
  `clean_ui_config` 只认严格 bool（`1`/`"true"` 等毒化值
  回默认关，不让手改配置意外全关动画）；RuntimeConfig
  双写 ui 段时未知键有界保留，bool 不被抹掉（测试锁死）。
- **后端槽**：`ThemeManager.get/set_reduced_motion` +
  `reducedMotionChanged(bool)` 信号；set 只认严格 bool
  （Python 直调 `1`/`"true"` 拒绝、不落盘不发信号，
  ADR-714 直达面口径），等值不重复落盘/发信号。
- **QML 同步**：`theme.qml` 启动时把持久化值同步进
  `Utils.reducedMotion`，信号变化再同步；新增
  `Theme.get/setReducedMotion` 入口（无 ThemeManager 时
  退化为只改 Utils，组件预览不崩）。
- **设置开关**：外观区块新增「减少动态效果」SettingCard
  + Switch（`checked: Utils.reducedMotion` 响应式绑定，
  等值守卫防反馈环，Accessible.name 同名）。不新增
  说明文字（R2：标题 + 开关布局自明）。
- **全量路由**：src+RinUI 全部动画 `duration:` 经
  `Utils.animationDuration(...)`（新增 166 处，共 172
  处；三元式整体包裹，如 backdrop 条件归零与
  reducedMotion 归零叠加不冲突）。绑定实证：开关翻转
  后已创建动画的 duration 即时 250→0→250。
- **例外不归零**（逐项锁死，共 12 处）：
  - 不确定态 ProgressBar/ProgressRing 无限循环 5 处——
    加载指示是本质信息（ADR-795 忙碌播报同理），且
    `duration: 0` 的无限循环会空转烧 CPU；
  - ScrollBar `PauseAnimation` 淡出延迟 4 处——延迟
    不是运动，归零只会让滚动条闪烁；
  - 通知自动关闭时长 3 处——不是动画。

## 后果

- 开关打开后页面切换、弹窗、展开、悬停、颜色过渡等
  全部瞬时完成；加载转圈保留。关闭时行为与此前逐字
  一致（animationDuration 原样透传）。
- 契约测试 `test_adr803_reduced_motion.py` 5 则锁死
  配置清洗、槽落盘/信号/拒毒、全仓 duration 路由盘点
  （172 路由 + 12 例外逐项判定，新动画漏路由即红）、
  QML 接线；离屏探针实证 duration 绑定即时跟随。
- RinUI 改动记 LOCAL_MODIFICATIONS 19。设置页新增一
  张卡（可见变化），其余界面零变化。
- 未做：跟随系统偏好（Qt 无跨平台 reduced-motion
  API，Windows/macOS/Linux 各自为政）；手动开关先行，
  系统检测留待有真实需求时再评估。
