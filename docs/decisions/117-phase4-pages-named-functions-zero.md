# ADR-117: Phase 4 全部页面根级具名函数清零（Phase 4-part46）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

ADR-116 收口载文中心页时点名下一轮评估分发瘦身；评估结论是先
收页面层的最后一项。实地核对（git log / status + 全页扫描）确认：
part45 之后全仓仅剩两个根级具名函数——上传页 clearForm() 与薄弱字
页 reloadWeakChars()，其余页面（含 Main.qml、跟打页、载文中心页、
设置页、个人中心页）根级具名函数已为零。分发瘦身（Nuitka 打包体
积度量与瘦身）是另一类里程碑、与本轮无关，留待后轮单独做，不与
本轮混做。

口径：本轮「具名函数」指直接挂在页面根下的 `function <name>(`
（4 空格缩进）。Connections 内的信号处理器（如薄弱字页的
`function onTypingEnded()`，8 空格缩进）与匿名回调（如跟打页
`Keys.onPressed: function (event)`）是信号接线，不是页面函数，
不计入——与 ADR-116「剩余 function 均为信号接线内的回调」的口径
一致。

## 决策

- 上传页：删除 clearForm()，三处调用点（页面激活 / 取消按钮 /
  上传成功分支）各直写标题 / 内容 / 文件路径三赋值，接受重复。
  不新建立表单清空组件：ADR-115 已定论，清空触及标题卡片别名、
  内容区别名与页面 filePath 三处归属不同的状态，收进组件反而要
  把卡片实例穿过边界，违反组件不直写页面属性的约定；本轮沿用
  ADR-116 载文中心薄转发收敛的同一取舍——转发层本身就是最后一层
  可删的间接层，删转发、不建组件。赋值一律写显式前缀
  `uploadPage.filePath`（原函数体内裸写 `filePath`，在页面作用域
  内等价；显式前缀避开 ADR-116 记录的信号参数遮蔽同名属性类
  陷阱，见下文陷阱）。
- 薄弱字页：新增 `src/qml/weakchars/WeakCharsReloader.qml`（qmldir
  注册，根为 Item，与 UploadSubmitHandler 同构）：原
  reloadWeakChars() 整体迁入 reload()，桥接空守卫、取前 10 条、
  weighted 时传权重对象否则传空对象、参数顺序
  loadWeakChars(10, sortBy, w) 逐字保留。页面只做实例化、输入供给
  （bridge / sortBy / sortWeights 均以绑定供给，调用时现取；权重
  对象与 WeakCharsWeightPanel 共享同一 var 对象，组件不复制、不
  归一化）与四处调用点（排序切换 / 权重变化 / 打字结束 / 页面
  激活）改调 weakCharsReloader.reload()。组件不碰 appBridge（只经
  bridge 属性）、不引页面对象与薄弱字模型。
- 测试迁移（与 ADR-116 同例）：新增
  tests/test_qml_pages_named_functions.py（全页根级具名函数清零
  断言、上传页三处直写计数各 3、重载组件本体与接线契约、组件不碰
  页面对象）；既有 4 个上传 / 薄弱字测试文件的页面契约断言同步迁移
  （clearForm / reloadWeakChars 断言改为直写 / 组件接线断言）。

## 陷阱与修正（本轮实测，须逐字保留）

- 上传页激活接线里原函数体裸写 `filePath = ""` 与页面属性同名，
  直写时若写进带同名参数的信号接线会踩 ADR-116 的参数遮蔽陷阱；
  本轮三处调用点均无同名参数，仍统一写 `uploadPage.filePath = ""`
  显式前缀，与页内 `uploadPage.filePath = path` 的既有写法一致。
- 薄弱字页权重对象是共享 var：组件 sortWeights 绑定只持有对象引用，
  字段变化不触发绑定重算；但 reload() 在调用时现取属性值，读到
  的仍是权重面板改过的同一对象，与原页面调用时现取 sortWeights
  等价——不可误改为在组件内缓存权重快照。
- 冒烟目标数随组件文件数变化：本轮新增 1 个组件文件，冒烟目标
  95 → 96，不是回归；门禁以加载失败 / 绑定环 / 警告数为准。

## 不做

- 不改清空三赋值的顺序与内容（标题 / 内容 / 文件路径，含上传成功
  分支先置 uploading = false 再清空的顺序）、重载的取数、权重选择、
  桥接守卫与参数顺序；
- 不碰跟打页、载文中心页、设置页、个人中心页、主壳与三仓
  （open-typing-texts / ott-source-hub）；分发瘦身留待后轮。

## 验证

- ui_probe 冒烟：96 个目标（新增 1 个组件文件，数量 +1），加载失败 0、
  绑定环 0、警告 0。
- `tools/ui_probe/lint.py` 全树扫描：退出 0（Connections 内 Window
  附加属性引用 0 条）。
- 新增 tests/test_qml_pages_named_functions.py 5 测；目标测试合跑
  （新测试 + 上传 / 薄弱字 / 载文中心选择处理器 5 文件）33 过，
  ruff check / format 通过。
- 全量 pytest：26 failed、1804 passed、4 skipped、3 errors（合计 1837 测，
  较 part45 的 1832 测 +5，即本轮新增 5 测且通过）；失败节点 29 个，
  全部在 fail_after.txt 基线 34 节点内、无新增失败（基线内 5 个
  ui_probe 抖动节点本轮通过，属既有环境性波动，见上文陷阱）。
  细节见 hidden_files/full_run_phase4_part46.txt。

## 后续

- 至此全部页面（含 Main.qml）根级具名函数清零，Phase 4 的 UI 组件化
  在页面层全部收口；页面层再无可抽取的函数区。
- Phase 4 下一轮评估分发瘦身（Nuitka 打包体积），不与本轮混做。
