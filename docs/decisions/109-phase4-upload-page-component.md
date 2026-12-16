# ADR-109: Phase 4 上传页整页组件化——标题/内容/显示区/按钮行四组抽成组件，页面只留状态与接线（Phase 4-part38）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part37（ADR-108）收尾薄弱字页时已在“后续”中点名上传页为
下一轮：UploadTextPage 244 行内联，标题卡片、内容卡片、内容显示区
（文件提示 / 文件预览 / 手动输入与字数统计）、取消 / 导入按钮行四组
自洽（各只消费页面状态与桥接信号，不直引其它页面状态）；全仓 grep
已证实四组内部标识（titleField/contentArea/previewArea/uploadBtn）
除 UploadTextPage 本身外无任何外部引用（载文中心仅按文件名
`UploadTextPage.qml` push 该页，文件名不变，故抽取不影响导航）；
四组是上传页的全部视觉区块，整页收尾后 Phase 4 已组件化的页面再添
一页。

## 决策

- 新增 `src/qml/upload/UploadTitleCard.qml`（qmldir 注册
  `module upload`，根为 SettingCard，与原页面标题卡片一致），行为
  逐字保留：标题 / 显示名称描述 / 文字图标 + 宽 260 的标题输入框
  （占位“请输入文本标题”）；标题文本以别名转发，页面以别名读写
  与清空——与原页面 titleField.text 读写等价。
- 新增 `src/qml/upload/UploadContentCard.qml`（根为 SettingCard，与原
  页面内容卡片一致），行为逐字保留：内容标题 / 文件导入无大小限制、
  手动输入限 N 字描述（N 由页面传入的 maxContentLength 派生）/
  文档图标 + “从文件导入”按钮；按钮点击只发 importRequested 信号，
  页面负责调 appBridge.openTextFileDialog——与原页面 onClicked 分支
  等价。
- 新增 `src/qml/upload/UploadContentArea.qml`（根为 ColumnLayout，与原
  页面内容显示区一致），行为逐字保留：文件导入提示（filePath 非空
  可见）+ 文件预览 Frame（只读、高 200、文件时可见）+ 手动输入区
  （无文件时可见，输入框高 200、字数统计行与 0.9 阈值提示文案）；
  文件路径与字数上限由页面传入，手动输入与预览文本以别名转发；
  字数截断逻辑整体迁入（超限截断至上限、光标取 min(原光标, 上限）），
  截断时只发 limitReached 信号，页面负责弹字数限制提示——与原页面
  onTextChanged 分支等价（原分支在组件 Item 作用域内直接调页面
  showInfo，改走信号后提示仍由页面 Item 作用域的 showInfo 发出，
  不触 AGENTS.md 所述 Connections 内 Window.window 陷阱）。
- 新增 `src/qml/upload/UploadActionBar.qml`（根为 RowLayout，与原页面
  按钮行一致），行为逐字保留：右侧填充 + 取消按钮 + 高亮导入按钮
  （禁用与上传中绑定）；两按钮点击只发 cancelRequested /
  uploadRequested 信号，页面负责清空与提交——与原页面 onClicked
  分支等价。
- 页面改动只做机械替换：UploadTextPage 由 244 行缩为 143 行，只留
  uploading/filePath/maxContentLength 状态、clearForm（标题别名 /
  内容别名 / 文件路径三路清空）、showInfo（验证类错误 5000ms、其余
  2500ms）、submitUpload（三段校验：标题空 / 无文件且无内容 / 手动
  输入超限，与有文件走 uploadTextFromFile、否则走 uploadText 且目标
  恒为本地的桥接调用）、上传进度条、按钮区填充项与三路桥接信号处理
  （uploadResult / textFileLoaded / textFilePathLoaded）；页面不再
  直接导入 QtQuick.Controls（QQC，随显示区迁入组件）。

## 不做

- 不改标题 / 内容 / 预览 / 统计文案、字数上限 10000、预览高度 200、
  截断与光标规则、校验顺序与桥接参数（信号化与别名化为等价替换，
  语义不变）；
- 不改上传进度条与按钮区填充项归属（仍在页面，因其直接依赖
  uploading 状态，非独立子系统）与桥接接线；
- 不碰跟打页（TypingPage，539 行核心画布）与载文中心页
  （TextLoadHubPage，691 行核心编排）——二者剩余内联为核心本体而非
  可独立抽取的子系统，留待 Phase 4 后段评估。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，86 个目标（82 → 86，随 part38 +4），
  加载失败 0、绑定环 0、警告 0（四新组件与 UploadTextPage 均加载成功
  且无消息）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_upload_page.py 7 测通过；与
  tests/test_qml_weakchars_page.py、tests/test_qml_profile_page_complete.py、
  tests/test_qml_pages.py 合跑 28 项均通过；ruff 新测试文件
  check 与 format check 均通过。
- 全量 pytest：26 failed、1774 passed、4 skipped、3 errors（合计
  1807 测，较 part37 合计 1800 测 +7，即本轮新增 7 测）；失败 /
  错误节点 29 个全部属于 fail_after.txt 基线 34 个，无新增失败
  节点；基线中 5 个 ui_probe 节点本轮通过，属既有 ui_probe 环境
  波动（part37 全量亦记 29 个节点），不是可比口径变化。细节见
  hidden_files/full_run_phase4_part38.txt。

## 后续

- 上传页整页组件化至此完成；Phase 4 下一轮按同一模式评估 Main.qml
  （87 行，导航壳）是否值得组件化，或按 ADR-108 的后续转入分发瘦身
  （Phase 4 后段）；二者不在同一轮内混做。
