# ADR-115: Phase 4 上传页通知与上传进度组件化——页面具名函数只剩 clearForm，上传页组件化收口（Phase 4-part44）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part43（ADR-114）把上传页最后的逻辑本体（提交校验与桥接
回流）抽取后，UploadTextPage 仍持有两处页面级本体未抽取：showInfo()
通知辅助函数、内联不确定进度条与撑满填充。part43 点名下一轮评估
分发瘦身或载文中心薄转发函数区收敛；评估结论是先收上传页的尾：
这两处与 part38 / part43 的六组上传组件同属一页、边界清晰（通知
只读级别 / 标题 / 消息并按规则定时长，进度区只读 uploading 一个
布尔值），抽取后上传页在页面层正式收口——具名函数只剩 clearForm
（表单清空触及三组卡片别名与页面属性，收进组件反而要把卡片实例
穿过边界，不符合组件不直引页面对象的约定，故刻意保留），其余
全部为组件实例与信号接线。载文中心薄转发函数区与分发瘦身留待后轮
单独评估，不与本轮混做。

## 决策

- 新增 `src/qml/upload/UploadNotifier.qml`（qmldir 注册
  `module upload`，根为 Item）：原 showInfo() 整体迁入 show(severity,
  title, text) 函数，时长规则逐字保留（验证类错误 5000ms、其余
  2500ms），无窗口或无通知管理器时静默丢弃。Item 作用域内解析
  Window.window，与 TypingNotifier.qml（Phase 4-part5）的惯例一致；
  组件不碰 appBridge，不读页面属性与卡片实例。
- 新增 `src/qml/upload/UploadProgressSection.qml`（qmldir 注册，根为
  Item、内层 ColumnLayout 撑满父项，与 HubMainLayout /
  TypingMainLayout 的根结构同构）：原不确定进度条与撑满填充整体
  迁入，进度条仍为不确定模式、可见性仍绑定 uploading（隐藏时在
  布局中不占位），填充仍为 Layout.fillHeight 的空 Item。页面实例
  以 Layout.fillWidth / Layout.fillHeight 参与外层列布局——填充的
  语义仍是“把其后的按钮行顶到底部”，上传中与否按钮行位置与原
  页面一致；组件只读 uploading 一个输入，不碰 appBridge 与页面属性。
- UploadTextPage 138 行 → 135 行：showInfo() 函数、内联
  ProgressBar 与填充 Item 删除，改为两组件实例与六处通知调用点
  改道（字数限制 / 校验失败 / 导入成功 / 导入失败 / 文件已导入 /
  无法读取文件内容，文案与级别逐字不变）。页面不再引用
  QtQuick.Window（通知的 Window 解析已随函数迁入组件），导入随之
  删除；UploadSubmitHandler 与 UploadBridgeSync 文件头中“通知规则
  仍在页面”的旧注释同步改指 UploadNotifier。

## 陷阱与修正（本轮实测，须逐字保留）

- 进度区实例必须同时给 Layout.fillWidth 与 Layout.fillHeight：根
  Item 自身无隐式尺寸，只给 fillWidth 时内层 ColumnLayout 撑满的
  父项高度为 0，进度条会被裁掉、填充也推不动按钮行；HubMainLayout
  只给 fillWidth 能成立是因为其内层 GridLayout 自带高度兜底，本组
  件没有兜底，故填充语义必须由页面实例的 fillHeight 供给。
- 通知调用点改道时不可把 Severity 判断收进页面：时长规则是组件
  内唯一的分支，页面六处调用只传级别 / 标题 / 消息；若在页面先
  算时长再传参，规则就又散回两处。
- onLimitReached 接线里的裸名 maxContentLength 不可“顺手”改成
  uploadPage.maxContentLength 之外的限定：原接线即用页面属性裸名，
  与本轮无关的改动只会扩大 diff；改道仅替换 showInfo 为
  uploadNotifier.show，其余逐字不动。

## 不做

- 不改通知文案、级别、时长规则、进度条模式与可见性条件、按钮行
  位置、表单清空语义与六组既有上传组件本体；
- 不碰跟打页、载文中心页与三仓（open-typing-texts /
  ott-source-hub）；载文中心薄转发收敛与分发瘦身留待后轮。

## 验证

- ui_probe 冒烟：95 个目标（91 → 93 → 95，两个新组件各 +1），加载失败
  0、绑定环 0、警告 0。
- `tools/ui_probe/lint.py` 全树扫描：Connections 内 Window 附加属性
  引用 0 条。
- 新增 tests/test_qml_upload_notifier_progress.py（组件与 qmldir 注册、
  通知时长规则与静默丢弃守卫、进度区布局等价性、页面六处调用点改道
  与页面零通知 / 零进度本体）；既有 tests/test_qml_upload_page.py
  与 tests/test_qml_upload_submit_sync.py 的页面契约断言同步迁移
  （showInfo / 进度条断言改指新组件，状态 / 清空 / 提交 / 回流断言
  不变）。目标测试合跑 15 过。
- 新增与改动测试文件 ruff check / format 通过。
- 全量 pytest：26 failed、1798 passed、4 skipped、3 errors（合计
  1831 测，较 part43 合计 1827 测 +4，即本轮新增 4 测）；失败节点
  29 个，与 part43 失败集逐项一致（仅 pytest 截断后缀不同），与
  fail_after.txt 基线 34 节点比对无新增失败（基线中已消除的 5 个
  节点仍保持消除，场景测试仍为既有环境性 FAILED）。细节见
  hidden_files/full_run_phase4_part44.txt。

## 后续

- 上传页组件化收口；六个页面与主壳至此均只剩实例、接线与页面
  自有状态，Phase 4 的 UI 组件化在页面层基本完成。
- Phase 4 下一轮评估载文中心薄转发函数区收敛或分发瘦身，不与
  本轮混做。
