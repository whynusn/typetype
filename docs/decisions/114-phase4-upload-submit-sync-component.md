# ADR-114: Phase 4 上传页提交校验与桥接回流组件化——part38 剩余逻辑本体清零，页面只留状态、表单清空、通知与信号接线（Phase 4-part43）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part38（ADR-109）把上传页四组视觉区块（标题卡片 /
内容卡片 / 内容显示区 / 按钮行）全部组件化后，UploadTextPage
仍持有两处逻辑本体未抽取：submitUpload() 三段校验与两路桥接
分发、AppBridge Connections 三路处理器。part42（ADR-113）收尾
载文中心布局后点名下一轮评估分发瘦身或薄转发收敛；评估结论
是先收上传页的尾：这两处是上传页最后的逻辑本体，且与四组区块
同属一页、边界清晰（校验只读标题 / 内容 / 文件路径 / 字数上限，
回流只写 uploading / 表单 / 预览 / 文件路径），抽取后上传页在
逻辑层正式收口，六个页面至此均不再持有逻辑本体（跟打页与载文
中心页只剩实例与接线，设置 / 个人中心 / 薄弱字页只剩编排与接线）。
分发瘦身（Nuitka 打包体积）与载文中心薄转发函数区收敛留待后轮
单独评估，不与本轮混做。

## 决策

- 新增 `src/qml/upload/UploadSubmitHandler.qml`（qmldir 注册
  `module upload`，根为 Item 处理器）：原 submitUpload() 整体迁入
  submit() 函数，三段校验顺序与文案逐字保留（标题空 → 无文件且
  无内容 → 无文件且手动输入超限；长度取未 trim 的原文本，trim 只
  用于判空与上传文本）；通过后按有无文件二选一、绝不双发：
  uploadFromFileRequested(title, filePath) /
  uploadFromTextRequested(title, text)，失败只发
  validationFailed(title, text)。组件内不调桥接、不弹通知、不碰
  页面与卡片实例；输入（titleText / contentText / filePath /
  maxContentLength）由页面以绑定供给，提交时现取、直接 QML 属性
  读取，不经 JS 库函数指针（AGENTS.md 陷阱）。
- 新增 `src/qml/upload/UploadBridgeSync.qml`（qmldir 注册，根为
  Item 处理器）：原 AppBridge Connections 三路处理器整体迁入，
  bridge 属性只作 Connections target，不调桥接方法；三路信号与原
  处理器一一对应（uploadResultReceived(success, message) /
  textFileLoadedReceived(preview) / textFilePathLoadedReceived(path)）。
  页面接线执行原处理体：上传结果先清 uploading 再按成败分支
  （成功清空表单并弹成功提示、message 为空回退「文本已成功导入」），
  文件内容按有无分支（有内容写预览并弹「文件已导入」，无内容弹
  导入失败），文件路径写 filePath。
- UploadTextPage 143 行 → 138 行：submitUpload() 与 Connections
  块删除，改为两组件实例与信号接线；按钮行 onUploadRequested 改
  调 uploadSubmitHandler.submit()。页面只留状态（uploading /
  filePath / maxContentLength）、onActiveChanged 清空、clearForm、
  showInfo（Severity/Error 5000ms 规则不变）与信号接线，不再持有
  任何逻辑本体与 Connections 处理体。

## 陷阱与修正（本轮实测，须逐字保留）

- 桥接调用与上传中置位的顺序不可调换：原 submitUpload() 先置
  uploading = true 再判 appBridge 非空，即使桥接为空 uploading
  也会置 true。页面接线必须保持“先置 uploading、再 if (appBridge)
  调桥接”的顺序，不可把置位收进组件或移到判空之后。
- 回流开关不可误加 active 守卫：原 Connections 只有
  `enabled: appBridge !== null`，没有 active 开关（上传回流发生在
  上传操作之后、页面仍在前台）。组件等价条件为
  `enabled: root.bridge !== null`，与 HubBridgeSync 的 active 开关
  不同，不可照搬。
- textId 在组件边界处丢弃：原 onUploadResult(success, message,
  textId) 的 textId 从未使用，UploadBridgeSync 只向页面透传
  (success, message)，不再把无用参数带过边界；测试以
  textId 在组件代码中仅出现一次（即 Connections 处理器签名处）
  锁死该约定。
- 信号参数名会遮蔽同名页面属性：页面接线
  onUploadFromFileRequested 的 filePath 参数即信号携带的文件路径，
  与 uploadPage.filePath 同值但作用域不同；接线内凡指页面属性一律
  写 uploadPage.filePath 限定，凡指信号参数用裸名，不可混淆。
- 字数上限的两种读法不可混淆：判空用 trim 后的文本，超限判定用
  未 trim 的 contentText.length（原实现即如此：粘贴文本首尾空白
  计入长度但不计入“有内容”判定）；组件内两处必须各用各的读法。

## 不做

- 不改校验顺序、文案、分支条件、桥接调用参数（"custom"/true/
  false 兼容参数保留在页面调用处）与通知时长规则；
- 不改四组视觉区块本体与 UploadContentCard 的文件对话框接线；
- 不碰跟打页、载文中心页与三仓（open-typing-texts /
  ott-source-hub）；分发瘦身与载文中心薄转发收敛留待后轮。

## 验证

- ui_probe 冒烟：93 个目标（91 → 93，两个新组件各 +1），加载失败
  0、绑定环 0、警告 0。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_upload_submit_sync.py（组件与 qmldir 注册、
  校验顺序与分发、回流三路与开关、页面实例与接线、页面零提交本体
  与零 Connections）；既有 tests/test_qml_upload_page.py 的页面契约
  断言同步迁移（提交与回流断言改指新组件，状态 / 清空 / 通知断言
  不变）。目标测试合跑 11 过。
- 新增测试文件与改动测试文件 ruff check / format 通过。
- 全量 pytest：26 failed、1794 passed、4 skipped、3 errors
  （合计 1827 测，较 part42 合计 1823 测 +4，即本轮新增 4 测）；
  与 fail_after.txt 基线 34 节点逐项比对：失败节点现为 29 个——
  其中 5 个基线节点完全消除（含 test_no_unexpected_warnings，随冒烟
  警告清零而转绿），1 个节点（场景测试）由基线中的 ERROR 变为
  FAILED，其余 28 个节点与基线一致；场景测试的状态变化经干净树
  （git stash -u）复测，同一 InvalidURL 装配失败在 HEAD 上已存在，
  属既有环境性失败，非本轮回归。细节见
  hidden_files/fail_run_part43.txt。

## 后续

- 上传页逻辑层收口；六个页面至此均不再持有逻辑本体。
- Phase 4 下一轮评估分发瘦身或载文中心薄转发函数区收敛，不与
  本轮混做。
