# 更新日志

本文档记录 typetype 项目所有版本的变更。遵循 [Semantic Versioning](https://semver.org/)。

**维护规则**：
- 变更记录按**日期倒序**排列（最新的在前）
- 按版本号分组，每个版本号内按**功能类型分类**（Added/Changed/Fixed/Removed）
- 详细的实现细节应记录在此，架构相关内容通过 `@see ARCHITECTURE.md` 指向
- 请勿在 `ARCHITECTURE.md` 中维护版本历史（该文档专注当前架构事实）

---

## [Unreleased] - In Development

### Added
- 界面文字大小（ADR-815）：外观设置新增 100%/125%/150%/200% 四档，设置/文库/成绩等界面文字可独立放大（跟打字号仍走自己的 Ctrl+加/减），选择持久化。此前界面文字放大只能靠系统显示缩放
- 减少动态效果（ADR-803）：外观设置新增开关，打开后页面切换/弹窗/展开/悬停等动画全部瞬时完成（加载转圈保留），选择持久化。此前内部 reducedMotion 机制从未接通、动画无路可关

### Changed
- worker 与键盘监听信号盘点锁死、全仓 Signal 声明面收口（ADR-644，收口 ADR-643 已知局限）：worker 三文件与两键盘监听实现的 13 个信号逐个核发射点与承接、无真死信号，盘点断言锁死（按键信号两实现经工厂二选一、桥接一处多态承接，单独锁死同签名）；全仓每个 Signal 声明文件必须落在桥接/适配器/模型/worker/监听五面之一，新面出现必须先登记盘点。盘点发现键盘监听协议漏声明桥接实际承接的按键信号——照协议写新实现会漏掉整条按键通路，现协议补齐结构面声明（ports 层不引 Qt）；界面行为不变。附带修复场景验收时序噪声：交互动作（click/type/call/set）定位与 assert 求值改为默认轮询等待，异步列表在全量负载下晚到不再误报节点不存在

### Removed
- Python 死面收口（ADR-646，补齐 ADR-640–645 盘点链的 Python 私有面）：6 个只有测试在调、生产无调用方的私有函数删除（桥接随机片无守卫副本/恢复片算法/当前片重载转发、字符统计 CJK 分段、注册表刷新兼容 shim）；脚本沙箱 `allowed_modules` 参数从不生效（传更窄白名单收不紧任何东西）连同与 runner 重复的白名单常量删除，白名单只剩 runner 与 SDK 两处真源；2 个只写不读的私有属性删除；SDK 信任 verdict 与注册表签名状态两个取值集常量此前无人引用，现接真校验（非法值构造即抛错）。私有函数/模块常量/类/私有属性四面盘点断言锁死；界面行为不变
- QML 死面收口（ADR-645，补齐 ADR-640–644 Python 五面盘点的 QML 侧）：全仓 115 个 QML 文件四面盘点——4 个无读取方属性（载文页目录加载标志、键盘设备行路径/类型标志、输入区焦点别名）删除；工具栏「打开分片配置」信号的发射按钮早已删除、整条转发链接线却一直保留，现整链移除（分片配置活入口是快捷键一路，不受影响，工具栏转发六路变五路）；进度恢复对话框取消信号发射无人听、删除（取消本就是关窗）。QML property/function/signal/Connections handler 四面盘点断言锁死，新死面或删信号漏删 handler 即报红；界面行为不变
- 适配器内部信号盘点锁死、开源文库模型死面收口（ADR-643，收口 ADR-642 已知局限）：全部适配器信号逐个核发射点与承接、无真死信号，盘点断言锁死新信号必须有发射与承接；开源文库列表模型 4 个无界面读取方的计数/搜索活跃属性、只为它们存在的 2 个 notify 信号与 1 个无调用方展开查询槽删除（计数与展开态本就由行集与行 role 表达），模型属性/槽盘点断言一并锁死；界面行为不变
- 死属性收口（ADR-642，收口 ADR-640/641 盘点链的属性侧）：桥接 8 个无 QML 读取方的属性删除——载文忙碌、默认来源 key、来源选项、退格/回改计数、订阅加载、repo 级刷新、历史总字数均无界面承接（忙碌与动画本就由各面板自管状态与源级刷新集合承接）；只为它们存在的 6 个 notify 信号连同适配器信号与转发一并移除，下游状态与计数保留；界面行为不变，桥接属性盘点断言锁死新属性必须有读取方
- 死槽收口（ADR-641，收口 ADR-640 已知局限）：桥接 14 个无调用方的槽删除——成绩查询、片状态查询、聚合成绩、进度直查直写、注册表地址兼容占位（ADR-013 起待删）、repo 级刷新、历史手动刷新均无界面或内部分派承接；界面行为不变，桥接槽盘点断言锁死新槽必须有调用方或登记程序化白名单
- 死信号与死路径收口（ADR-640，收口 ADR-630/639 已知局限）：桥接 6 个无界面承接的信号删除——AI 生成完成信号从不发射、本地预览批量读取整链无调用方（槽/方法/信号/注入一并移除）、字提示导入成功与阅读字体 URL 与注册表加载三路发射无人听（反馈本就由既有回包与属性承接）；界面行为不变，桥接信号盘点断言锁死新信号必须有承接

### Fixed
- Windows 内置字体加载失败（ADR-893）：两份子集字体实为 WOFF2 容器，Windows Qt 加载不了、打字区默认字体静默回退；现无损转真 TTF，Windows 上与 Linux/macOS 同款加载。界面不变
- macOS 导航量宽字体别名警告（ADR-891）：导航栏量宽此前硬编码 Microsoft YaHei，macOS 无此字体刷 Qt 别名警告且量宽与标签实际字体不一致；现改读界面字体单点（Windows 仍为 Microsoft YaHei）。界面不变
- macOS 等宽回退字体族名校验（ADR-890）：系统等宽字体在 macOS 上解析出的族名本身是通用名 Monospace、字体库并无此族，打字区字体未就绪时仍刷 Qt 字体别名警告；现解析结果先与字体库核对，不在库则换成真实存在的等宽族（Menlo 等）。界面不变
- 内联状态/错误文案读屏静默（ADR-808）：保存失败、同步结果、载入错误、检查更新结果等操作后新出现的内联状态此前只有视觉变化，读屏用户无从得知；现 38 处单例状态区出现即播报（错误打断式、状态排队式，连续变化合并、旧状态不抢话）。界面视觉不变
- 悬停专属解释键盘/读屏拿不到（ADR-807）：开源文库组头刷新失败全文、缓存上限、条目新鲜度解释与发现页维护状态解释此前只有鼠标悬停能看到，信任/权利/分段徽章状态也不在键盘行播报里；现解释文案与悬停提示同源进列表行读屏补充说明，清除搜索/删除字体提示补焦点可见。界面视觉不变
- 上栏字符状态不只靠颜色（ADR-806）：已打字符此前正确灰底/错字红底两主题共用，对比度两主题都低于 WCAG AA 且对错只靠色相区分；现按主题配色（错字取系统 critical 令牌色）、错字加下划线作第二通道，打字中途切主题已打部分立即重着色
- 纯展示控件读屏假动作/裸数字（ADR-805）：成绩区 6 个数值此前读屏报「已勾选的按钮」、薄弱字卡错次徽章只报裸数字、订阅已下架徽章只有鼠标能直达；现成绩只报数值、徽章报「X 错 N 次」、有已下架源的订阅行键盘 Enter 直达已下架清单。界面视觉不变
- 自定义可聚焦项读屏静默（ADR-804）：文本信息卡、展开预览滚动区、上栏高度拖动柄此前是键盘 Tab 站却无读屏名/角色/状态，获焦静默、展开态与当前高度无从得知；现卡片报标题+字数+展开态、预览区报名、拖动柄报高度且键盘调高后播报新高度。界面视觉不变
- 键盘焦点行重建后缺席（ADR-789）：本地文章列表在键盘获焦后异步重建时焦点行被打回无行、焦点环消失且方向键从头起步，现重建保焦点行；订阅管理/开源文库/字体/发现页列表与历史表同款补模型晚到守卫。未获焦不自动选中口径不变
- macOS CI 残差收口（ADR-788）：macOS 正常启动不再刷进程数/栈上限两条假警告（默认软上限 1333–2000 / 栈 8176 KiB 本是系统默认，警告线改按真实余量判）；CPU 时间上限抬到无上限时不再印出 9223372036854775807 秒；配置与数据同目录不可写时警告明说两处同堵；venv 中继承坏 PYTHONEXECUTABLE 时自重启改走 venv 解释器、不再丢依赖包崩溃。界面不变
- CI 二轮残差（ADR-786）：打字区回退字体改用系统等宽字体真实族名（经上下文属性注入），macOS/Windows 启动不再刷 Qt 字体别名警告；信号忽略处置逃生开关的 launch 断言去除启动时序依赖。界面不变
- CI 三平台收口二轮（ADR-785）：大小写不敏感文件系统（macOS/Windows）上导入与既有方案只差大小写的字提示文件，此前落盘后变体清理把同一文件自己删掉、导入报成功却载入失败，现同文件判定单点只订正目录项大小写；本地文章只改自己大小写重命名此前被误判同名碰撞拒绝，现放行；打字区回退字体通用名 monospace 在 macOS/Windows 此前找不到字体刷别名警告，现登记为系统等宽字体替身。测试面播种计数不再把 Qt 缓存算进播满阈值（CI 三平台缓存不落盘恒假红），平台前提（单实例锁路径、不可写目录、ascii locale、内存/栈上限）按平台给齐或注明跳过；界面不变
- OTA 归档面收口（ADR-654）：更新侧打包判定此前只认 PyInstaller 式 `sys.frozen`、漏了 Nuitka 的 `__compiled__`，真实发布包里 OTA 永远走开发形态（macOS 不认 .app 包、updater 脚本按源码路径上溯不存在），现判定抽单点与 worker 启动共用；zip 解压此前不恢复 Unix 权限位，macOS 更新包主程序丢可执行位、更新后起不来，现恢复并剥 setuid/组其他写位，tar 显式 data filter 同口径；归档成员改为先全量校验再解压——重复/大小写碰撞、文件目录同名、Windows 保留设备名/ADS 冒号/段尾点空格/反斜杠一律解压前整体拒绝，不再半解压或静默覆盖。界面不变
- 日志面收口（ADR-653）：应用日志从硬编码 `~/.typetype/app.log` 迁到数据目录 `logs/app.log`（与配置/数据同根、跟随 XDG/APPDATA/Application Support，可用 `TYPETYPE_LOG_FILE` 覆盖，旧日志不迁移）；文件日志不再带 ANSI 颜色转义（彩色格式化此前污染同一条记录、文件里满是转义码且对齐失效），非终端输出（CI/重定向）自动纯文本；HOME 不可解析等环境下日志降级为仅控制台、不再让应用导入即崩；重装日志 handler 只替换自有并关闭旧文件，不再误删嵌入方 handler。去色同时揭开两条此前被 ANSI 转义掩盖的退出期警告并一并修复：主题管理器退出期已被清成 null 时设置页绑定对 null 调方法刷 TypeError、TextArea 背景锚定与隐式高度推导成环刷 anchor loop；界面不变
- Windows 文件系统面收口（ADR-650，预审计 ADR-649 点名的路径/文件锁/symlink 面）：仓库此前无 .gitattributes，Windows 检出把全部文本转 CRLF、updater.bat 反而 LF-only（cmd 标签解析不可靠），现行尾口径锁死（文本 LF、bat CRLF、二进制不转换；CRLF 模拟全量 0 失败，属口径锁死非救火）；config.json 写入文件锁此前只有 fcntl 一条路、Windows 上完全无锁并发写可丢更新，现抽单点助手双路（POSIX fcntl / Windows msvcrt，失败同级降级）；两则裸建 symlink 的测试在 Windows 无权限时改跳过不报红；上传文件名段截 60 字符，长标题不再逼近 255 字节/MAX_PATH 上限。收口断言 9 则扫描锁死；界面不变
- 非 UTF-8 locale 编码面收口（ADR-649，预审计 Windows CI 全量未跑完的下一批平台假设）：ASCII locale 全量实跑暴露 88 条失败，真问题三类——`scripts/` 八个 CLI 脚本与 mini-client 示例中文输出在 cp1252/ascii stdout 直接崩溃（主程序早有 UTF-8 stdio 保护、脚本群漏了），现每脚本 `main()` 首行同款切 UTF-8；seccomp 探测源码含中文注释经 argv 传递抛 UnicodeEncodeError 且未捕获、收集期掀翻会话，现探测纯 ASCII 且编码失败降级为不可用；`fc-list`/`loginctl` 子进程与测试面 123 处 text 读写不写 encoding 随 locale 漂移，现全面显式 UTF-8。收口断言全仓扫描隐式 encoding；界面不变
- PR CI 三平台红根因收口（ADR-648）：Linux CI 无显示器且未设 offscreen、第一个 QGuiApplication 直接 abort 全量没跑完，现三平台测试统一 offscreen 且 conftest 为无显示器 Linux 兜底；Windows 收集期三处 ImportError——两测试文件顶层 import fcntl 改假模块注入、RinUI 在 Windows 用的 win32* 此前未声明依赖（真机同样起不来）现补 pywin32（仅 Windows）；macOS 上 Landlock/seccomp 的 Linux 专属测试未钉平台致 25 条断言落空，现钉平台/可用性三平台真走被测分支不 skip。收口断言锁死并扫描测试顶层 POSIX 专属导入；界面不变
- 入口面盘点修正、Wayland 剪贴板空结果回退（ADR-647，更正 ADR-646 误判）：死面盘点此前漏扫根目录入口 `main.py`，把已在启动装配的 Wayland 剪贴板读取（wl-paste 优先、Qt 回退）误登记为未装配；现盘点口径补入口、装配链逐环锁死。顺带修读取回退两缺口——剪贴板只有图片等非文本内容时 wl-paste 成功返回空、此前把空串当全文丢弃本应用刚复制的文本，现回退读 Qt 剪贴板；无剪贴板后端时此前载文入口崩溃，现走既有载文失败路径。界面不变
- 假成功收口（ADR-639）：剪贴板复制此前静默失败也报成功——空文/无剪贴板/Wayland 写入不落地时，成绩、发文格式、历史行、预览、个人中心、薄弱字材料六处仍无条件提示「已复制」，用户粘贴到旧内容才发现；现复制回结果并读回验证，成功才报成功、失败报「复制失败」，材料按钮失败保持可重试，载文中心状态文案复制失败也不再静默。薄弱字无字符统计服务时此前回空列表/空材料冒充无记录与生成成功；现回失败信号进红色错误行（收口 ADR-629 已知局限）
- 错误文案统一治理（ADR-638，收口 ADR-631–637 已知局限）：失败错误行此前直显异常原文——文件不存在露出 `[Errno 2] … '/home/…'`、字符统计校验露出英文内部文案、字体/上传/联邦载文绕过统一处理。现失败文案只有一个出口：已知异常映射中文人话（文件不存在/无权限/内容损坏/超时等，子类同款），中文提示保留但脱敏（URL 只留域名、token 打码、家目录折叠、超长截断），纯英文或空文案回退「操作未完成，请稍后重试」；日志仍保留原文供诊断，晴发文登录过期判定不受影响
- 剩余无适配器静默写路径收口（ADR-637）：容器未就绪时晴发文自动换段带分载文此前静默绕过载文失败信号；AI 配置四路、晴发文配置/退出、源刷新频率覆盖、键盘设备选择写此前静默，输入框/下拉/开关/勾选停在未生效值不回滚。现写不进必回失败信号——先发状态变更让控件回滚到实际值，再进各区块/弹窗红色错误行（源详情下拉回滚到实际覆盖、键盘勾选回滚到实际选择）；在飞载文必有回包仍静默，同步查询回空值口径不变
- 注册表簇无适配器/无配置失败信号收口（ADR-636）：容器未就绪时添加订阅、发现页刷新、钉扎、启停、信任、联邦条目与载文此前静默无回包——添加弹窗与发现页永久停留、钉扎输入永久禁用、开关停在假状态、空列表冒充「没有条目」、载文 busy 不清；适配器内部配置未就绪或订阅不存在时移除/启停/信任还刷新冒充成功。现无适配器回失败信号进既有承接（源级刷新只报源状态不盖列表），「我的订阅」补红色错误行且开关回滚，管理弹窗失败按钉扎/通用分流，添加弹窗只承接自己发起的添加不再误弹
- 设置页字提示/字体无适配器失败信号收口（ADR-635）：容器未就绪时字提示刷新此前静默无回包，刷新按钮永久禁用、转圈永转；选方案下拉显示未生效新名不回滚，启用开关翻转后停在假状态；字体加载静默与「暂无字体」同貌、删除进行中标志永久停留；导入/添加选完文件无事发生。现无适配器回失败信号进既有卡下红色错误行，开关先回滚到实际值再报失败，文件对话框入口无适配器时不打开、直接报失败
- 本地长文/练单器/AI 失败信号收口（ADR-634）：删除/重命名在文章不存在、目标名已存在时此前恒报成功（界面刷新后文章还在、标题没变）；现认仓储返回结果发失败。本地/练单器预览读盘失败此前吞成空内容冒充空文章/空词库且写缓存永不重试；现走新增预览失败信号进载文页错误行、失败不写缓存，真空内容口径不变。无本地/练单器/AI 适配器时列表/预览/段/删除/重命名/AI 请求此前静默返回（旧列表停留、空态冒充空库、AI 点击无事发生）；现回失败信号，AI 失败空文案兜底
- 晴发文失败路由分流（ADR-633）：登录失败此前双发——对话框错误行之外还误报载文失败，文案含 401/token 时还会误登出既有会话并清当前文本；现登录失败只走登录结果。难度/分类刷新失败此前串到载文错误、设置页下拉只剩占位项；现进设置页卡下红色错误行（两路分开记、成功只清自己那路，认证失效仍登出）。无晴发文适配器时登录/载文/选项刷新此前静默返回致登录转圈永久停留，现回失败信号；登录错误空文案兜底
- 设置页更新检查手动/自动竞速（ADR-632）：启动自动检查在飞时点「检查更新」此前被静默丢弃，自动回包（失败静默/节流跳过与无新版同形）被当成手动结果误显「已是最新版本」；现手动请求排队、自动回包不冒充、落定后强制复查。无更新适配器时检查/下载此前静默返回致转圈永久停留，现回失败信号进既有错误卡；手动检查空异常消息与下载失败空文案兜底，防失败与成功同形；自动检查静默与节流口径不变
- 设置页键盘设备对话框空态门控（ADR-631）：空态「未发现输入设备」此前只看列表为空，首扫未回包、刷新在飞、扫描失败时都与转圈/红色错误行同屏，把“还没查完/查失败了”说成“没有设备”；现空态只认已落定且无失败的真空，首扫派发同步置刷新标志（在飞时打开对话框看到转圈），无监听器/无桥接未派发时直接落定显示真空，失败文案为空时兜底防只剩空白；Python 未动
- 设置页字体/字提示失败反馈收口（ADR-630）：六路失败此前静默或丢文案——字体加载失败与「暂无字体」同貌、字体增删失败无反馈、字提示刷新失败丢文案、选方案失败时下拉显示新名而实际未换、导入失败静默；现两卡各接卡下红色错误行（空文案兜底、成功/新派发清），字体对话框内同步错误行且空态只认无失败的真空，字提示加载失败回滚下拉到实际方案、加载成功同步下拉（修导入竞速）；信号链复用既有，Python 未动
- 薄弱字页加载三态（ADR-629）：查询失败此前只写日志、无信号到界面，首次加载未回包时空态先亮、失败与「暂无薄弱字记录」同貌；现适配器新增 `weakestCharsLoadFailed` 信号（只报最新请求）经桥接转发，页面拆 loading 转圈 / 红色错误行（失败时旧列表保留）/ 空态只在成功回包且为空时出现；无记录仍走空列表成功回包，口径不变
- 个人中心趋势图空态在无打字历史时真正出现（ADR-628，收口 ADR-627 已知局限）：`hasData` 由“列表非空”改为“区间内有场次”（任一桶 `sessions > 0`）——网关四路趋势恒返回定长零填列表，旧判据恒真、空态永不出现；改后新鲜用户直接看到居中「暂无趋势数据」，打满一段后图表正常出柱；网关零填口径不动，设置页两处趋势图 `hasData` 不动（其数据源不补 0，旧判据正确）；R4 第二/三遍与第一遍合并收口
- “布局自己会说话”重扫盘点 R4 第二遍（ADR-627）：删 4 处文字——趋势图空态后半句「，多打几局后自动生成」删（只剩「暂无趋势数据」）、文本信息卡折叠提示「点击展开查看全文」整句删（chevron + 整卡可点 + 键盘翻页承接）、打字页输入区占位「请输入内容...」删（连同占位色；获焦光标 + 上屏区文本承接，1024px 下复核通过）、订阅成功信任引导 toast 后半句「脚本类文本源需你确认信任后才启用。」删（只剩「已订阅%1。」；两动作按钮承接去向）；第三遍与第二遍合并收口；另发现趋势图空态在真实数据路径下不可达（趋势接口恒返回定长零填列表，`hasData` 恒真），`hasData` 语义修正列为后续候选
- 个人中心页：头区块副标题「打字历史与统计保存在本地」整句删、空态后半句「，打完一局后会自动记录」删（ADR-474，R4 第二遍 + 第三遍合并收口）：头区块只剩 Logo + 「本地打字统计」标题 + 场次计数，存储位置信息由标题里的「本地」承接；空态只剩「暂无历史记录」，1280/1024 下均居中、不与表头重叠；本页无可聚焦控件，第三遍只剩截图复核与焦点链确认，与第二遍合并收口
- 设置页：键盘设备刷新失败展示文案（ADR-471，收口 ADR-470 已知局限）：扫描失败时管理对话框按钮行下方出现红色错误行（失败信号自带“操作失败”文案），成功或新一轮刷新时清掉，对话框重开不主动清；`_resolve_cache` 加类级锁，`_resolve_stable_path` 整段解析持锁、get-then-set 原子化
- 设置页：键盘设备扫描走 worker（ADR-470，收口 ADR-451 I14a 已知局限）：「刷新」与首次填表不再在 GUI 线程同步跑 evdev 扫描，扫描在后台线程跑、完成后回包填表；刷新按钮进行中标志改由成功/失败两路信号清，未派发（无 key listener）时立即清；`listAvailableInputDevices` 只读缓存不再同步首扫
- 个人中心：趋势图分组切换移出标题行、单独成行（ADR-469，收口 ADR-468 已知局限）：指标条视口从约 276px 放宽到约 575px（1280px 窗口实测），1024px 下一次约见 7 项；五组仍全可见；分组按钮 Tab 一次直跳当前组条首项（KeyNavigation.tab 到 currentItem）
- 个人中心：趋势图指标条键盘跟随滚动——方向键/Tab 走到视口外的指标项时，指标条把当前项滚回视口内（收口 ADR-466 已知局限）
- 个人中心：趋势图 49 项指标条把「按月」等范围切换挤出 1024px 视口、鼠标点不到——指标条改横向滚动，范围切换固定在行尾可达
- 开源文库：目录预览在真机上不渲染（`repoManifestPreviewed` / `registryIndexLoaded` / `sourceStatusChanged` 与 bridge 转发三路的 dict payload 由 `Signal(object)` 改 `Signal(dict)` / `Signal(str, dict)`，否则 QML 读不到 dict 的键：目录行、发现页 hub 列表与源状态刷新后的健康文案均为空；另修非目录预览到达时不清上一次目录行残留的问题）
- 开源文库：离屏截图里 hub 弹窗背景透明、与下层列表重叠（RinUI Dialog 的 background 矩形挂了 `layer.effect: DropShadow`，离屏渲染画不出这一层，背景整体消失；真机不受影响）：阴影改成背景矩形后面的独立兄弟项（`Shadow { style: "dialog"; source: backgroundRect }`，z 在下），背景矩形不再挂 `layer.effect`，颜色/边框/圆角不动；改动记入 `RinUI/LOCAL_MODIFICATIONS.md` 修改 8
- Windows：启动时 stdout/stderr 切 UTF-8，修复 RinUI emoji 日志在 cp1252/GBK 控制台下抛 `UnicodeEncodeError` 导致启动失败
- Windows：自选阅读字体 URL 拼接错误（`file://D:\...`），改为规范的 `file:///` 形式
- macOS/Windows：Qt Quick Controls 统一 Fusion 样式，原生样式不支持 `background` 自定义
- macOS：非 cocoa 平台（offscreen 等）跳过原生标题栏处理，修复 winId 被当作 NSView 解引用导致的段错误
- OTT 脚本缓存 `ttl=0` 在时钟粒度粗的平台上可能误判为未过期
- ui-probe：相对路径统一 POSIX 分隔符、子进程输出按 UTF-8 解码、忽略离屏平台字体提示
- 进入开源文库时，随机源在条目缓存 TTL 过期后被后台 revalidate 悄悄换新（与"随机源仅手动刷新"的设计不符）
- 开源文库：先禁用再删除订阅会留下删不掉的"僵尸组"（清理改按快照归属，读取时顺带清掉已不在配置中的订阅残留）
- 开源文库：禁用订阅后条目仍显示；撤销信任后 L3 脚本源快照仍显示；屏蔽清单只拦新物化、已落盘的屏蔽内容仍可见可载入
- 开源文库：添加 / 重新启用 / 确认信任订阅后不立即物化，"添加成功"后列表里找不到新源
- 开源文库：上游 manifest 移除的源快照永久残留；源已不在启用订阅中时刷新失败误报"网络不可达"
- 开源文库：搜索命中被藏在收起的组里（有搜索词时命中组自动展开，仍可逐组收起，清空搜索回到原状态）

### Added
- 个人中心：趋势图 49 项指标条按统计口径分组（ADR-468：总量 10 / 速率 3 / 平均 16 / 峰值 17 / 平均峰值 3），组内顺序与旧扁平条一致，组切换记住各组上次位置；扁平下标仍为图表唯一键，图表派生逻辑不动
- 开源文库：订阅反馈闭环（HCI H1，ADR-425）：发现页 / 目录直加点「订阅」后不再静默关闭，行内转圈「正在订阅…」→ 成功变「已订阅 ✓」并有 4 秒成功 toast（「已订阅 X，正在拉取文本，稍后在开源文库列表里出现」），物化失败行内红字 + 「重试」按钮；后端新增 `repoMaterializeFailed(url, message)` 信号；信任模型、许可白名单与订阅协议均不动
- 开源文库：信任确认引导（HCI H2，ADR-426）：新订阅待确认信任（pending）时，订阅成功改发 4 秒 Warning toast「已订阅 X。脚本类文本源需你确认信任后才启用。」带「去确认信任」（直达该订阅配置弹窗的信任行，高亮 + 聚焦「信任」按钮）与「稍后在「我的订阅」里确认」两个动作；「我的订阅」里 pending 行状态文案改大白话（「还没确认信任：这个订阅里的脚本类文本暂时打不开，确认后就能用」），行下加引导小字与「去确认」快捷按钮；通知 API 扩展出动作按钮（`AppNotification` actions）；信任模型、TOFU 状态机与订阅协议均不动
- 开源文库：「载入跟打」禁用原因（HCI H4，ADR-428）：按钮灰掉时右栏状态文案区常驻一句未就绪原因（未选中→「先在左侧列表里点一条文本，再点「载入跟打」。」、custom 来源→输入框句、来源加载中→「正在加载条目，请稍候」、联邦载入中→「正在载入文本，请稍候…」、校验不通过→校验文案本身），优先级错误 > 原因 > 状态；禁用态按钮的悬停说明由覆盖层 MouseArea 提供（禁用控件收不到 hover）；`readyForLoad` 判定逻辑、后端信号与信任模型均不动
- 开源文库：添加订阅输入校验（HCI H3，ADR-427）：空输入点「确定」不再静默关窗，红字「请先粘贴订阅地址」；非法地址（不以 https:// 开头或不以 ott-repo.json 结尾）红字「地址格式不对……你粘贴的是不是仓库主页地址？」，对话框不关闭，「浏览注册表」作备选；`file://` 本地订阅与末尾斜杠不误拦；输入框回车与「确定」同一提交入口；后端 `addRepo` 校验与订阅协议均不动
- 开源文库：发现页可找（HCI H5，ADR-429）：搜索框（名字/标签/维护者，200ms 去抖，✕ 一键清除）+ tag 筛选下拉 + 「背书最多」/「名称」两档排序 + 计数行（筛选时「共 N 个 Hub（全部 M 个）」）+ 已订阅的 hub 行内显示禁用态「已订阅 ✓」不再能重复点；`Repeater` 换 `ListView`（只实例化可见行）；无匹配时给「清除筛选」回头路；过滤与排序只在展示层做，后端 `list_hubs` 口径、信任模型与订阅协议均不动
- 开源文库：首屏与入口（HCI H6，ADR-430）：没切换过的组默认只展开第一组、其余收起，首屏永远至少有一组文本可见（显式切换仍优先、搜索态仍自动展开命中组）；空态加「浏览注册表」按钮直达发现页（副文案「还没有订阅，不知道订什么？先去注册表里看看大家推荐的 Hub」），「添加订阅」对话框里的「浏览注册表」改成主按钮样式；信任模型、订阅协议与后端口径均不动
- 开源文库：钉扎可用性（HCI H7，ADR-431，退化方案）：后端无“列出可用 tag”接口，故不做 tag 下拉；钉扎输入框改为即时格式校验（与后端 `is_valid_repo_ref` 同口径：单段 git ref，禁 `/`、空白、`.. ~ ^ : ? * [ \ @{`、首字符禁 `-` / `.`、尾部禁 `.` / `.lock`、最长 128 字符），非法输入立刻在输入框下方出人话红字、点「钉扎」不调后端，改对即清；可钉扎地址下方给 Releases 指引（由订阅地址派生 `github.com/<owner>/<repo>/releases`，点链接走系统浏览器打开）；钉扎说明改 S-07 线框口径；钉扎后端、信任模型与许可白名单均不动
- 开源文库：文案大白话（HCI H8，ADR-432）：术语对照表全仓统一替换用户可见文案——源详情 tier 标签换成「静态文本 / 规则抓取 / 在线接口 / 脚本（需签名）」，发现页「背书」统一换成「推荐」（「被 N 个 Hub 推荐」「推荐最多」「由 X 推荐」），「未维护」换成「很久没更新」（悬停补「内容还能用，但可能过时」），刷新频率「跟随来源声明」换成「按这个源自己定的频率」，不可钉扎提示换成「只有地址是 raw.githubusercontent.com 开头的订阅才能钉版本，你这个订阅的地址不是这种，所以钉不了」，45 秒超时换成「载入超过 45 秒没回来，可能是网络慢或源没响应。已回到列表，你可以点组头「刷新该源」再试」，注册表加载失败与源级刷新失败只在展示层转述成人话（「注册表打不开。先检查网络……」「这次没刷到新内容，下面是上次缓存的旧内容」）；后端错误信号原文、信任模型与许可白名单均不动；「我的订阅」待确认信任长句（H2 已落地）核实仍在位
- 开源文库：P2 polish 上（HCI H10，ADR-434）：刷新三处改名——列表头「刷新全部源」、组头「只刷新这个源」、详情「立即刷新这个源」（ott-instance 组头保留「内容未变不刷新时间」说明；45 秒超时报错指向同步改名）；搜索框加 ✕ 一键清除（RinUI 内置 clearBtn 只在获焦时显示，故自备覆盖按钮）+ 无匹配态加「清除搜索」按钮；条目行悬停提示「双击直接载入跟打」、选中后右栏加「双击条目可直接载入」（ToolTip 挂 MouseArea 会吞点击，改挂行根 + HoverHandler 控可见）；「我的订阅」行可点（点空白处同「管理」入口）+ 已下架徽章直达管理弹窗的「已下架的源（N）」清单；点「拒绝」后信任行下方出现会话内说明小字（「已拒绝信任：脚本类文本不会启用，想改主意可随时点「信任」」），信任/拒绝按钮加悬停后果说明；信任模型、许可白名单与后端均不动
- 开源文库：P2 polish 下（HCI H11，ADR-435）：目标放大到 32 px——列表头「刷新全部源」与组头刷新/详情按钮 28 → 32 px，组头高 38 → 40 px（副行版 46 → 48 px）；发现页加载态改为 3 行灰条骨架 + 「正在加载注册表…」，联邦载文 Busy 旁加「已等 N 秒」（1 秒计时，结束清零）；右栏状态文案最多 2 行，超长截断悬停看全文，错误文案旁加「复制」按钮；添加订阅的成功 toast 与发现页统一 4 秒 + 「正在拉取文本，稍后在开源文库列表里出现」（失败无 toast，H1 行内红字 + 重试）；本地文库「导入文本」按钮不在本次范围，仍为 28 px；信任模型、许可白名单与后端均不动
- 文档：架构决策索引（`docs/decisions/README.md`）补全至 ADR-424，此前索引只到 ADR-016；索引现由各 ADR 文件头（标题/状态/决策日期）机械生成，4 处旧行标题按文件正标题补全
- 文档：ADR-415–424 补状态标记（`<!-- 状态: accepted | 决策日期 | 最后验证 -->`，日期取各文件自述日期），`scripts/verify-framework.sh` 状态标记警告由 24 项降至 14 项（余下为 skills/ 等既有警告，与本轮无关）
- 开源文库：「我的订阅」展示已下架源（D6 后续，ADR-424）：订阅摘要透传 `taken_down_sources`，订阅行亮「已下架」红徽章（多个时带个数），状态行报「N 个源 · M 个已下架」或「全部 N 个源已下架」；只做可见性提示，不改下架门禁与订阅/载入流程
- 和弦模式开关（`typing.chord_mode_enabled`，默认关，设置页「打字统计」区块，wllwwa）：开启后一次提交按实际提交字符数计逻辑击键，多个物理按键组成的和弦只计一次，退格单独计一次；击键、码长、键准按逻辑击键重算，开关实时生效，已完成会话不重新换算，绝不用延时/时间窗口检测
- 错一罚五开关（`typing.penalized_speed_enabled`，默认关，设置页「打字统计」区块，fork b2caded 重实现，ADR-147）：开启后速度改用有效字数（字数 − 错字数 × 5，最低为 0）计算，实时、峰值、历史、成绩文本口径一致，开关实时生效，已完成会话不重新换算
- 开源文库：组的展开/收起会被记住；没动过的组只有一个源时默认展开、多个源时默认收起
- ADR-016：源仓库与前端验收机制的架构收敛（评估结论与分阶段计划）
- ui-probe：`wait.until` / `assert.timeout_ms` 轮询断言（`no_new_messages` 只判一次，不被轮询吞掉）；场景自检覆盖轮询超时
- ui-probe：真机场景 `seed` 数据播种（`config.json` / `config:`、`data:` 语义根）与 `{{repo_root}}`、`{{builtin_repo_url}}` 占位符
- ui-probe：开源文库交互场景 `app_open_library`（订阅内置离线仓库：分组、展开/收起、不串组、选中、源级刷新）
- 开源文库关键控件增加 objectName 验收锚点（无行为变化）

### Changed
- CI：测试失败以 PR annotation 显示；多平台测试开启 `PYTHONFAULTHANDLER`
- ui-probe：既有场景的"固定等待 + 一次性断言"改为轮询断言
- 开源文库缓存收敛（ADR-016 B1）：联邦层移除条目内存缓存（`_EntryCache`）与列表 `force` 语义，变为无状态物化（`list_authorities` / `materialize`）；条目只在快照层持久化，"何时该抓"只由 `SnapshotCatalogService._is_due` 判定——无快照/上次失败 → 抓，随机源（on_demand）只在手动刷新时换新，interval 源按间隔，静态源按 `ott.cache_ttl_seconds` 后台复查
- catalog 自行统计物化成败，不再读取联邦私有字段；后台复查是真实检查，同样推进 `last_checked_at`
- 开源文库：双击条目直接载入跟打；去掉右栏与左栏重复的"刷新全部"按钮
- 开源文库：新增「我的订阅」订阅级列表——已禁用、待信任、清单拉取失败、空源的订阅没有条目组，此前找不到管理入口；组头合并"源详情 / 管理订阅"两个按钮为一个，订阅级操作从源详情进入
- 开源文库：分组、筛选、搜索移到 Python 列表模型，列表改为单个虚拟化 ListView（只创建可见行，展开/收起增量插删），条目多时首屏不再随条目数线性变慢
- 开源文库：组头降噪——订阅名只在多个订阅并存时显示，信任徽章只在待确认/验证失败时显示，tier 与上限细节移到源详情

### Added

- **前端验收场景库扩到 12 条 / 152 步（ADR-015）**：新增 `app-profile-stats`（打满范文 → `typingEnded` 落库 → 个人中心统计卡片/趋势范围切换/最近成绩列表拿到真数据，把"还没打过字"和"打完了但没入库"区分开）与重写 `app-weak-chars`（先在跟打页打一段带错字的文本造出字频记录，再验排序切换的异步往返）。同时暴露并修复一条此前一直被掩盖的隔离漏洞
- **前端验收工具 P1.2（ADR-015）：场景 DSL + 离屏交互 + 一键套件**：`tools/ui_probe/scenario.py` 执行 YAML 声明式场景（`wait/assert/click/type/key/call/set/snapshot/pump`），可驱动**真实客户端**（复用 `bootstrap()`）或隔离组件，产出 `ui-probe/scenario@1`；选择器与 DSL 只引用 a11y 语义（objectName/类型/文本/索引路径），不 import 任何 typetype 或 RinUI 类型——AI agent 可直接写场景、可评审可 diff。核心流程场景库（`scenarios/`：启动自检/打字统计/重打/书籍组件）随全量 pytest 必跑。离屏交互方面 PySide6 未绑 `QTest` 的 QQuickItem 重载，改由 `interact.py` 直接注入 `QKeyEvent` 与 `QInputMethodEvent`（中文上屏走输入法提交路径），QML 函数经 `QMetaObject.invokeMethod` 调用。`ui_probe/suite.py` 一键跑完冒烟/快照/真机/场景/静态规则，汇总成 `ui_report.json`（含 PASS/FAIL 判定）。配套三条防"永远绿灯"的措施：场景引擎 `--selfcheck`（合成必失败场景验证会报红）、汇总判定喂脏数据测判决、每个 app 场景跑独立子进程（真实客户端状态不串）
- **QML 静态验收规则**：`tools/ui_probe/lint.py` 拦 `Connections` 内引用 `Window.window` 这类 Item 附加属性——类型合法、qmllint 抓不到，但运行时每次信号分发报一条警告（实测一轮打字刷 986 条）
- **前端验收工具 P1.1 + P1.3（ADR-015）**：`tools/ui_probe/snapshot.py` 结构化对象树快照（`ui-probe/snapshot@1`：type/objectName/path/几何/可见性/文本/属性，全量 33 目标 12597 节点门禁）；`tools/ui_probe/app_run.py` **真机验收**（`ui-probe/app-run@1`）——复用 `main.bootstrap()` 起真实客户端（真 Bridge/真配置/真数据/真异步 worker），离屏跑一段事件循环后快照窗口树并捕获 QML 消息。`main.py` 启动序列相应抽为 `bootstrap()/shutdown()`（行为不变，但自动化可复用同一条真实启动路径而不被 `app.exec()` 阻塞）
- **前端验收自动化工具 P0（ADR-015）**：`tools/ui_probe/` + `tests/ui_probe/`——离屏加载 `src/qml/` 全部页面/组件，抓取加载错误（如 RinUI 模块外未解析类型）、QML 绑定环与 qWarning，产出结构化 `ui-probe/report@1` JSON 报告（AI agent 可 grep/diff 的验收反馈接口）。mock bridge 由 `ast` 解析 bridge.py API 面自动生成（list 属性默认 `[]`、Slot 按返回注解给类型化默认值）；依赖父级状态的组件经 `fixtures.json` 显式注入（如 FontManagerDialog 的 `fontModel`）；测试以子进程隔离运行（规避 Qt/shiboken 退出期与 daemon 线程的冲突），随全量 pytest 必跑，含绑定环检测器自检与发现覆盖度门禁
- **内置 OTT Repo 政策收口**：保留 OTT L1 声明式规则的协议与联邦能力；未完成来源权利、归属和稳定性审核的具体规则不随官方内置 manifest 分发，`ott-script` 继续不进入内置仓。
- **智能路由（SmartRouteSelector）**：刷新/拉取链路按**实时延迟与连通性**在候选路径间选路——候选 = 原始地址 → jsDelivr CDN → 配置的镜像/代理前缀（`ott.route_mirrors`，如 ghproxy 形态）→ manifest mirrors，纯动态派生不硬编码。短超时（2s）并发探测 + TTL 缓存（`ott.route_probe_ttl_seconds`，默认 300s）+ 失败指数退避冷却（30s→300s 封顶）+ 真实请求回写（延迟 EWMA）。接入 manifest 拉取（`RepoManifestCache`）、instance 条目/分段（`OttCachedFetcher`）、脚本下载（`ScriptCache`）；不可达候选不再消耗 10s 超时，修复「刷新一直转圈直到 45s 硬超时」；`router=None` 时保持原固定 failover，测试兼容
- **OTA 共用智能路由**：`UpdateChecker` 的 GitHub Releases API、`version.json` 清单和二进制下载候选接入同一个 `SmartRouteSelector`；API/清单请求按实时健康度排序，真实请求结果回写路由统计，清单仍先验签、下载仍强制 sha256 校验。GitHub API 仅保留经过独立 API JSON 实测的前置镜像，避免把只支持 raw/下载的代理误用于 API
- **内置默认文本源（ADR-011 Phase 4）**：首启自动注入 `file://` 内置 OTT Repo（经典中文短句 / 拼音声调练习 / 唐诗精选），完全离线可用；静态 profile 补齐 `sources.json` 与 `entries/{id}.json`，摘要不再嵌全文，entry_id 符合 schema pattern，逐条标注 rights/license/origin。内置仓允许 L0/L1 能力，但未经来源权利审核的规则源默认关闭，`ott-script` 不进入内置仓
- **默认内容独立仓库（ADR-011 Phase 4 收口）**：官方默认 OTT Repo 迁移到 `whynusn/typetype-default-ott-repo`；该仓后续归档，`resources/ott-repo` 作为客户端内置 file:// 仓唯一事实来源，不再依赖同步脚本
- **适配器包规范上移标准仓**：`docs/adapter-package.md` 与 `schemas/ott-adapter-v1.schema.json` 权威位置迁到 open-typing-texts，typetype SDK/测试引用兄弟仓，不再重复维护
- **OTT DSL 组合安全加固（ADR-011 Phase 1.5）**：整数纳入单值字节上限（`bit_length` 估算），超大位移直接拒绝，字面量/结果超限检查前置到求值器内部；新增组合矩阵 + 固定种子模糊测试，随机表达式只可能成功或抛 `DslError`
- **default_enabled 消费（ADR-011 Phase 3.4）**：联邦聚合按 manifest 声明的 `default_enabled` 启用/禁用 ott-instance 源，未声明时默认启用
- **manifest 条件请求与镜像 failover（ADR-011 Phase 3.1/3.2）**：拉取携带 `If-None-Match`，304 刷新缓存 mtime 不换内容；主地址失败时按已缓存 manifest 的 http(s) mirrors 依次回退，ETag 持久化到订阅
- **联邦客户端复用与结果缓存（ADR-011 Phase 3.9）**：rule/script 共用单个 `httpx.Client`，按订阅+manifest mtime 签名复用客户端实例；rule/script 条目结果按 `cache_ttl_seconds` 缓存，避免每次查询全量重抓
- **requires 协商（ADR-011 Phase 3.3）**：manifest 声明 `ott_core` 版本约束与 `client_features`，不满足整仓标记不兼容并跳过，订阅列表显示 `incompatible_reason`，不再静默部分启用
- **ott-bridge 决策落地（ADR-011 Phase 3.5）**：明确暂不实现 L2 provider；联邦跳过桥接源并在订阅面板显示"桥接源暂不支持"，ARCHITECTURE 同步为未落地
- **本地内容屏蔽清单（ADR-011 Phase 7.2）**：`blocked_content_hashes` 配置持久化，联邦按 `content_hash` 屏蔽条目详情，takedown 可即时生效；新增 OTT Repo 治理操作手册（贡献协议/收稿红线/takedown 流程）
- **L3 签名门槛（ADR-011 Phase 2.3）**：ott-script 仅允许 `trust_state=verified` 的仓库执行，未签名/未确认/签名失败仓库跳过；新增适配器签名方案设计文档（Phase 2.0，canonical JSON/裸 Ed25519/TOFU/撤销）

### Fixed

- **版本号漂移**：`pyproject.toml` 与 `APP_VERSION` 从 `0.1.0` 同步到已发布的 `0.4.5`，修复下次打 tag 时 `assert-version` 必败、OTA 以 0.1.0 比较版本的问题
- **ui_probe 场景依赖缺失**：`tools/ui_probe/scenario.py` 依赖 PyYAML 但未声明，干净环境下场景测试全部报错；已加入 dev 依赖组
- **场景硬编码日期**：`app_profile_stats.yaml` 断言写死 `2026-10-15`，次日起必失败；场景加载时支持 `{{today}}` 占位符
- **真机隔离其实一直没生效（场景子进程只拿到了标记）**：`run_scenario_isolated()` 给子进程只设了 `UI_PROBE_HOME` 标记，而 `enter_sandbox()` 见到标记就直接返回、**不套 HOME/XDG 覆盖**——子进程于是带着桌面会话预置的 `XDG_DATA_HOME` 跑真实客户端，每次验收都往用户真实的 `typing_history.json` / `char_stats.db` 里写数据（本机实测今天 16:00–19:00 被追加了 18 条成绩记录，而所有隔离门禁都是绿的：报告里的 home 字段确实指向沙箱）。现在 `enter_sandbox()` 复用外部沙箱时也一律套上四个 XDG 覆盖，`run_scenario_isolated()` 改用 `isolated_env()` 整套下发；新增两道回归门禁（复用分支的 env 改写 + 子进程 env 内容），`tests/ui_probe/test_isolation.py` 扩到 5 项
- **自定义文本敲完后「载入跟打」不亮（场景验收发现）**：`readyForLoad` 绑定里的 `canLoad()` 对 custom 来源走 `SrcBehav.customTextLen()`，而那是 `.pragma library` JS 文件里一个模块级 `var` 存的函数指针——QML 的绑定依赖跟踪穿不过这层间接，于是绑定抓不到 `contentText` 的依赖：粘贴/敲完文本后按钮**仍然是灰的**，只有切走再切回来（扰动 `currentSource`）才刷新。改为 hub 上的 QML 只读属性 `customTextLength`（直接读 `textLoadPanel.contentLength`），并删掉这条已成死代码的 JS 间接层
- **切回跟打页后快捷键失灵（场景验收发现）**：从别的页面切回时焦点仍停在导航项上，而 F2/F3/F4 挂在页面的 `Keys.onPressed`——焦点不在本页子树，事件到不了，用户必须先在输入区点一下才能用快捷键。`LowerPane` 新增 `focusInput()`，`TypingPage.onActiveChanged` 激活时（callLater，等布局稳定）把焦点交回输入区
- **练单器（词库）点选无反应（场景验收发现）**：`onTrainersLoaded` 绕过统一列表整形直接把 bridge 原始数据塞给 `trainerItems`，列表项缺 `title/subtitle/raw` 三件套——切换来源即刷 17 条「raw is undefined」警告，且 ListModel 不为 undefined 成员建 role，后续 `selectListItem` 取到的 raw 为空：状态栏显示「已选择：未选择文本」，按 732/740 行还会跟着报 `Unable to assign [undefined] to bool`。改为与其它来源一致走 `_syncToCurrentList(trainers)`
- **退出时线程未停导致的崩溃（真机验收发现）**：RinUI `ThemeListener` 是 `QThread` + `while True` 轮询，退出路径只有 `terminate()`；只要没显式调 `clean_up()`，进程退出时 Qt 会以 `qFatal("QThread: Destroyed while thread is still running")` 终止（实测创建过 RinUIWindow 后**每次正常退出都崩**，部分场景 SIGABRT）。改为可中断轮询 + `requestInterruption()/quit()/wait(3000)`，`start_listener` 注册 `atexit` 兜底，`clean_up()` 幂等；`main.shutdown()` 也显式调用一次
- **Connections 里引用 Window.window 的运行时刷屏**：`Connections` 不是 `Item`，`Window.window` 无从解析，运行时每次信号分发报一条 TypeError——打字一轮累积 986 条。页面内收敛出统一的通知辅助函数，`TypingPage.qml` 3 处 + `TextLoadHubPage.qml` 1 处修掉，并沉淀为静态规则防止复发
- **打字区域可稳定指认（可测性）**：`UpperPane`/`LowerPane` 的 TextArea 补 `objectName`（`textScreen` / `typingInput`），场景/辅助技术不必再靠位置或类型名定位
- **无密钥环后端时客户端无法启动（真机验收发现）**：`create_infra` 阶段读 token 时 `keyring` 抛 `NoKeyringError`（无头 Linux / 未装 gnome-keyring/kwallet / dbus 缺失），整个客户端直接崩掉、完全起不来。凭据存储是**可选**能力：改为能力探测 + 优雅降级（读不到即"未存储"，写失败告警返回，删除条目不存在视为幂等成功），并新增 `SecureStorage.is_available()` 供诊断。注意探测不能用真实读写——macOS 上会触发钥匙串解锁弹窗，改为识别 `keyring.backends.fail.Keyring`
- **键盘设备不存在时启动日志 ERROR 刷屏**：已拔出/换过 USB 口（by-id 路径变化）/容器内无 `/dev/input`/权限不足时，手动选择的设备打开失败会打 ERROR——但随后会回落自动发现，属可恢复场景。按 errno 分级：ENOENT/EACCES 降为带可操作提示的 WARNING（"设备路径不存在（可能已拔出或换过 USB 口）"/"权限不足（需加入 input 用户组）"），其余仍为 ERROR
- **开源文库分组精度到源（authority）级**：列表按**每一条规则/源**分组展示（一言 / 极速杯 / 今日诗词桥接 / 英文名言 / 内置静态源各一组），组头显示源名（manifest `source.label` 注入 `_source_label`，不硬编码）+ 所属订阅源标识（`_repo_name` 小字）+ 计数/上限；订阅源（repo）本身不再作为分组出现在列表中（管理按钮仍作用于所属订阅源弹窗）。存量旧快照缺 `_source_label` 时回退 `source_label` 原文，自愈逻辑同步补写
- **刷新作用域与分组一致（源级）**：组头刷新改为 `refreshFederatedSource(authority)` → 只物化该源并重发列表（旧 repo 级 `refreshRepoEntries` 保留后端能力）；刷新动画标记改为 `refreshingFederatedSource`（authority），成功/失败/超时三路都清除标记——修复「刷新动画无限显示、没有结束状态」
- **源级刷新动画不再随机永转（worker 生命周期 + 双定时器）**：`RegistryAdapter` 提交 `QRunnable` 后曾不持有 Python wrapper 引用，跨线程排队的「清标记」连接随机丢失——文本已更新但组头转圈直到 45s 超时；现统一 `_start_worker()`（`setAutoDelete(False)` + `_active_workers` 持有到 `finished`）、成功/失败各只连一个槽并在 `try/finally` 中清标记 + 序号守卫。手动刷新与后台 revalidate 拆成两个独立 45s 单发定时器，操作完成即停表——不再出现「源级刷新已成功，残留 revalidate 定时器到点误报刷新超时」
- **规则/脚本源断网也计入刷新失败**：`OttRuleInterpreter` 在「一条都没抓到且请求/域名解析失败」时返回 `None`（配置非法/成功但空仍 `[]`）；`ScriptSandbox.execute_strict()` 区分执行失败（`None`，脚本内网络不可达/非零退出/超时/非法输出）与成功但空；`_RuleClient`/`_ScriptClient` 将 `None` 透传为源不可用，刷新全部断网时能真正提示「刷新失败，当前显示缓存快照」。脚本非零退出的日志只保留最后一行异常摘要（截断 400 字符），不再把整段 Python traceback 打进 WARNING
- **快照时间语义拆分（captured_at / last_checked_at）**：手动总刷新与源级刷新不再无条件推进 `captured_at`——内容与归属元数据未变时保留原内容更新时间，只写 `last_checked_at`；静态源点「检查更新」后 UI 显示「刚检查，内容无变化」，不再虚刷「刚刚/最新」。`EntrySnapshotStore` 原子写两套时间，旧快照自动补写
- **源健康状态持久化（SourceStatusStore）**：per-authority 记录最近检查/成功/失败时间、错误信息与连续失败计数；`SnapshotCatalogService` 物化后回写，进入开源文库时经 `getFederatedSourceStatuses` 同步到源组健康芯片，重启后状态仍在
- **源级刷新错误不再盖全列表**：`RegistryAdapter` 新增 `sourceStatusChanged(authority, status)`——单源刷新失败只在该源组头显示「刷新失败 · 显示缓存」芯片与 tooltip，列表和其他源保持可交互；只有总刷新全部失败才进入全局错误页
- **并发源级刷新动画独立化**：`refreshing_authority` 单值标记改为 `refreshing_authorities` 集合（Bridge `refreshingFederatedSources`），多源同时刷新各播各的动画，序号守卫保证旧 worker 晚完成不清新一轮标记
- **manifest 公共字段消费与 refresh 策略**：rule/bridge/script 的 `tags/default_enabled` 归一化保留；`rule.schedule` / 公共 `refresh` 映射为 `RefreshPolicy`（manual→on_demand，hourly/daily/weekly→interval），用户 per-source override 优先级不变；快照指纹比对纳入 `_refresh_policy` 与 `_repo_trust_state`
- **源卡片信息升级**：组头新增 L0-L3 能力层级 badge、repo trust badge（已验证/待确认/未验证/失败）、源健康芯片；随机源（rule/script/bridge）默认只显示最新一条，可点历史按钮展开最近 N 条；搜索扩展覆盖 `_source_label`/category/tags
- **新增 SourceInfoDialog**：展示源类型、authority、最近检查/成功/错误时间、所属订阅源描述与 license、不兼容原因；提供「跟随声明 / 仅手动 / 每小时 / 每天 / 每周」刷新频率覆盖（接 `setSourceRefreshOverride`），并可直接刷新该源
- **添加订阅支持目录预览**：`previewRepoManifest` 拉取 manifest 识别 `directory`，列出 `repository-ref` 供用户显式选择添加（不自动订阅）；`RepoConfigDialog` 补充描述/维护者/license/不兼容原因/不支持源展示
- **开源文库筛选修正**：来源筛选统一使用 `_source_label || source_label`，修复 instance 源（组名来自 `_source_label`、条目 `source_label` 为空）筛选失效的问题
- **断网刷新明确反馈，不再静默回退快照**：federation 物化统计成功/失败 authority（`last_list_ok/failed`，client 返回 `None` 视为源不可用），手动刷新（全部/源级）完成后检查——**全部失败 → 明确报错「刷新失败（网络不可达或源不可用），当前显示的是缓存快照」**；部分失败 → 日志提示；后台 revalidate 失败仍静默（保持快照视图不打扰）
- **订阅源卡片展示「N / M 条」上限进度**：组头计数区升级——外部 manifest 声明 `max_entries` 时显示「N / M 条」+ 细进度条（接近上限 80% 转琥珀色、满格绿色），未声明（无上限）保持「N 条」；快照归属元数据比对扩展至 `_repo_max_entries` 等全部字段——manifest 调整上限后 revalidate 自动补写，卡片展示即时更新。内置混合仓不声明该字段，避免将静态源上限误套到可选动态规则源
- **开源文库组内条目不再串组**：`RepoEntriesPanel` 分组重建改为两遍构建（先按条目顺序收集有序组 + 组内条目，再按组顺序整组渲染）——旧实现单遍追加，同组条目在 entries 中不连续（随机源多次物化、新旧条目按 captured_at 交错）时，后到的条目会被追加到别的组头之下（实测 jisubei 的条目跑到「英文名言」组下面），展开组只显示部分条目；现组头与组内条目永远连续输出
- **开源文库源组头可正常展开/收起**：`toggleGroup` 折叠判定曾写为 `!(x === false)`（恒等于 `x !== false`）——展开态点击恒置回展开、折叠态点击恒置回折叠，状态永不变、点击无法收起；现改为真正的状态切换（缺省展开，首次点击即折叠，再点展开）
- **开源文库归类自愈（订阅源分组不再拆散）**：旧构建物化的快照缺 `_repo_id`/`_repo_name` 归属字段，且因内容指纹相同被 revalidate 永久跳过补写——同一订阅源的条目曾按 authority 回退拆成多个假源组（组名还来自 QML 硬编码的 source_label→中文映射）。现快照指纹比对同时校验归属字段（缺失/变化即补写，内容未变时保留原 `captured_at` 不虚刷 freshness），并删除 QML 硬编码映射（组名统一由 manifest `name` 提供）；存量旧快照在下次进入开源文库时后台自动补写归组
- **开源文库视图 = 当前快照存储（永久语义）**：每次进入开源文库都同步显示当前全部已存快照（零网络、即时渲染、不白屏），随后后台重新物化过期源并原地更新列表——不再每次进入都全量重新物化（旧实现 15s 超时空白等待），也不停留在「仅首屏」的陈旧视图；存储新鲜度由后台 revalidate + RefreshScheduler + 过期/prune 机制维护，手动刷新才强制换新
- **刷新不再让条目变少**：`refresh_and_list_all` 返回值改为当前全部已存快照（物化只更新存储）——曾因部分源网络失败/超时整源从视图消失（「点刷新后变少很多」），其快照明明还在存储里；失败源保留旧快照（可刷新/可载入），视图只随存储变化、不随单次物化成败波动
- **开源文库「载入跟打」闪退/无限加载修复**：联邦条目载文（segmented instance / inline 规则源）改为同步镜像本地文库链路——旧实现经 worker 子线程构建会话 + `textContentLoaded` 间接回传，instance 源实测 **double free or corruption**（共享 httpx client 跨线程并发）、规则源信号丢失导致「一直加载动画」（快照明明在却不载文）。现主线程同步建会话 + 直发 `textLoaded`，与「本地文库」同一条落地链路
- **开源文库刷新按钮真正生效且按层级作用域**：rule/script/bridge 条目内存缓存（TTL 默认 3600s）与 instance 文件缓存曾拦截手动刷新——TTL 内点刷新返回旧条目。现手动刷新一律 force 绕过缓存：右栏「刷新」/列表顶部总刷新（`refreshFederatedAll`）全部源强制换新，源组头刷新（`refreshFederatedRepo`）只物化该订阅源下的全部源（不再全量列所有源再过滤），on_demand 源点一次换新一篇；刷新完成后视图走 `list_cached()` 纯读已落盘快照（不重物化其他源、不重置其他源 freshness 徽章/相对时间）；刷新动画同层级：列表级刷新盖整列表 loading，repo 刷新仅对应源组头转圈（`refreshingFederatedRepo`），列表保持可交互
- **后台 revalidate 不再虚刷 freshness**：`refresh_and_list_all` 非 force 路径按内容指纹（`snap_fingerprint`）比对——内容未变的快照跳过落盘、保留原 `captured_at`（曾无条件 `save(captured_at=now)`，每次进入开源文库后台刷新后所有源徽章被重置成「刚刚/最新」，即使根本没重新抓取）；内容真正变化（TTL 过期源重抓）或手动刷新（force）才更新时间戳。指纹由 catalog 层按内容相关字段自算（instance 摘要与 rule/script/bridge 条目无统一 `content_hash`）；旧快照无指纹首次 revalidate 补写（一次性）
- **刷新动画不再卡死/永转**：`RegistryAdapter` 恢复条目物化/刷新硬超时兜底（45s，`loadFederatedEntries` 重构时曾把旧 15s QTimer 兜底删掉）——网络 hang 时 worker 永不完成、loading/动画永转；现在到点只清理状态并提示「刷新超时，请检查网络」（后台 revalidate 超时静默保持快照视图），不等待 worker 线程
- **开源文库按订阅源分组展示**：列表改为「源组头 + 组内条目」两级结构——条目物化时按**所属订阅源动态归组**（federation 注入 `_repo_id/_repo_name/_repo_url/_repo_max_entries`，不硬编码）；组头 = 展开/收起 + 源名 + 条目计数 + 源级刷新（动画只在组头播放一份，同源几千文本不会同时播几千份动画）+ 管理按钮；卡片只保留 freshness 徽章，刷新操作收敛到组头。修复 delegate 绑定 TypeError（不可见分支对 undefined role 求值报错，双组件 Loader 方案）
- **订阅源配置弹窗取代独立管理页**：`ReposManagementPage`/`ReposManagementPanel` 删除——组头「管理该源」打开 `RepoConfigDialog`（启用/信任确认/删除订阅）；「添加订阅」在开源文库列表头部弹窗输入 URL；**删除订阅连带清理该源全部已缓存文本**（`catalog.remove_repo` → `store.clear_authority`，不再残留孤儿快照目录），列表即时移除该源
- **文本计数 x / 上限**：manifest 新增可选字段 `max_entries`（订阅源声明文本上限，缺失/非正 = 无上限），组头显示「当前 N 条」或「N / M 条」；repo 级刷新（`refreshFederatedRepo`）只物化该订阅源下的全部源，其他订阅源零调用
- **脚本下载 GitHub raw 超时兜底**：`ScriptCache` 与 `OttCachedFetcher` 主地址失败时自动走 jsDelivr CDN 降级（raw.githubusercontent.com → cdn.jsdelivr.net，与 manifest 拉取同款），修复脚本源/instance 源在国内网络下 `read operation timed out`
- **占位订阅清理后补回内置源**：配置里只剩 `example.org` 测试占位时，清理后自动重新注入内置 OTT Repo，避免应用启动后源列表为空
- **薄弱字页崩溃（ItemDelegate 未限定导入）**：`WeakCharsPage` 排序下拉曾自定义 `delegate: ItemDelegate`，而 `QtQuick.Controls` 按规范限定导入为 `QQC`、RinUI 又不导出该类型，未限定引用导致整页加载失败（`ItemDelegate is not a type`）。RinUI ComboBox 的弹窗本就从模型自绘（经 `textRole` 读角色），删除该多余 delegate 即恢复
- **设置页 ott-script 开关绑定环**：`Switch.checked` 绑定 `appBridge.scriptsEnabled`，`onCheckedChanged` 又无条件写回 `setScriptsEnabled`，后端再无条件发射 `scriptsEnabledChanged` → 绑定重算形成反馈环（`Binding loop detected for property "checked"`）。QML 侧加等值守卫（仅状态确有不一致才写回），`setScriptsEnabled` 改为同值静默返回——同时消除每次打开设置页都重写 `config.json` 的冗余

### Removed

- **减法清理（typetype-server 移除后的残留）**：删除 `UploadStatus` 枚举与 `upload_status`/`can_submit_score()`/`get_eligibility_reason()`/`_text_id_resolved`；删除 `CharStatsRepository.get_all_dirty()/mark_synced()`（服务端同步残留，数据库列保留以兼容旧库）；删除 `score_retry_db_path()`、`ScoreGateway.build_history_record()` 与 `HistoryRecordDTO`；删除未接线的 `TextFilterService` 与 `text_filter` DTO；删除零引用的 `shuffle_segment`/`get_default_source`/`log_route_choice`/`delete_progress`/`STRICT_SCAN`/`PERMISSIVE_SCAN`
- **pyproject 清理**：移除未使用的 `kafka` 可选依赖（异步成绩提交随服务端一并移除）与过时的 `[tool.pyside6-project]` 文件清单（62 条中 14 条已不存在）；删除服务端专属设计文档 `docs/designs/bigdata-integration-design.md` 与 `docs/designs/impl/{kafka,redis}-*.md`
- **typetype 内 `public-ott-repo/`**：默认内容已由独立仓库接管，避免 GitHub main 旧版违规内容（hitokoto rule / daily_quote 脚本）继续随客户端分发
- **OTT Repo 控制面（ADR-010）**：去中心化文本源订阅生态。多 authority 联邦聚合（`OttFederationConfig`）、订阅管理 UI（`ReposManagementPanel`）、声明式规则源（L1 `OttRuleInterpreter`）、ott-script 脚本源（L3 子进程沙箱）、旧 `registry.primary_url` 自动迁移
- **打词率（word typing rate）指标**：统计会话中 CJK 字符被作为词组输入的比例。
  算法将间隔 ≤ 300ms 的连续 CJK 字符视为词组输入，打词率 = 词组字符数 / 总 CJK 字符数 × 100。
  - ：记录每个字符的提交时间戳
  - ：打词率计算核心逻辑
  - ：领域模型字段
  -  和 ：成绩展示和历史记录
  - 新测试文件 （10 个用例覆盖边界条件）
  - 对应 Issue #2: 用户反馈 "统计里能加上打词率"

### Fixed

- **内置源 Windows 无法加载**：`file://` URI 转本地路径兼容 Windows 盘符（`/D:/...` → `D:\...`），manifest 占位符展开使用正斜杠盘符形式，修复 CI Windows 上内置源 0 条目的问题
- **ott-script 沙箱逃逸（严重）**：原进程内 `exec()` + 模块注入可被 `json.__builtins__['open']` 单行逃逸。重写为独立 Python 子进程（`ott_script_runner.py`），资源限制（256MB 内存 / 30s CPU / RLIMIT_NPROC=0）+ AST 白名单 import + 别名解析 + `__builtins__` 检测
- **规则解释器 ReDoS 与 fetch 大小绕过**：正则匹配输入截断至 50KB 防灾难性回溯；`_fetch()` 改为 streaming 截断（不依赖 `content-length` 头，堵住 chunked 传输绕过）
- **用户配置写入路径污染**：`RuntimeConfig._save_to_file()` 尊重显式加载的 `_config_path`，避免测试或临时配置写入真实 `~/.config/typetype/config.json`
- **启动默认载文报错**：首次进入跟打页时优先使用本地可用来源自动载文，避免默认远程来源（如 `old`）在服务端不可用时每次启动弹出“无法获取网络文本”
- **启动默认网络载文误报失败**：远程文本解析兼容 `content`/`text`/`textContent`/`articleContent` 与顶层响应格式，避免 `/api/v1/texts/latest/{sourceKey}` 返回 200 时仍显示“无法获取网络文本”
- **个人中心趋势图横轴**：图表内部类目改用唯一索引，横轴标签按 `ChartView.plotArea` 中心点独立渲染，避免 Qt Charts 因重复空白类目导致刻度重叠、缺失或柱状数据错位
- **个人中心趋势粒度**：`按小时` 改为小时刻度，`按周` 改为 ISO 周刻度，`按月` 改为后端按月聚合，避免前端把日数据误折叠导致月图为空
- ** 重复项修复**：移除条目列表中多余的"用时"重复项
- **Niri/Wayland 剪贴板读取**：Linux Wayland 下优先通过 `wl-paste` 读取 QQ 等 XWayland 应用提供的剪贴板文本，失败时回退到 Qt 剪贴板接口
- **Fork 合并（m205k9b）**：段号修复与英文段号解析、重复粘贴段号丢失、生僻字 UTF-16 错乱、码长预编辑计数、退格回改单计、横向滚动条隐藏

- **文本排行页崩溃**：`TextLeaderboardPage.qml` 缺少 `DataCell` 类型引用导致页面无法打开；排行榜布局改为响应式（宽屏左右分栏、窄屏上下堆叠），列宽不再截断内容
- **开源文库加载状态**：开源文库列表不再错误复用 `typetype-server` 的 `textListLoading`，改为独立的 `catalogLoading` 属性

### Changed

- **个人中心趋势图**：趋势图改用 PySide6 Qt Charts 成品 `ChartView`/`BarSeries` 组件渲染，并沿用 RinUI 主题色与时间范围切换
- **统一载文中心**：极速杯、本地文库、开源文库、练单器、自定义 5 个载文入口合并为单一 `TextLoadHubPage.qml`，顶部 Segmented 切换来源，左侧列表/输入区与右侧切片设置/预览区统一；删除 `JisuBeiPage.qml`、`LocalArticlesPage.qml`、`TextLibraryPage.qml`、`CustomLoadTextPage.qml`、`TrainerPage.qml`
- **开源文库动态源快照机制**：联邦条目物化落盘（EntrySnapshotStore），选中载入从快照取（修复随机源选中失配）；RepoEntriesPanel 卡片新增新鲜度徽章/相对时间/单源刷新；订阅管理页支持 per-source 刷新间隔设置（用户覆盖 source_refresh_overrides）；常驻 RefreshScheduler 只自动刷新 interval 到期源
- **载文中心重构**：载文中心扩展为 6 个来源 tab（本地文库/开源文库/练单器/晴发文/AI 推荐/自定义，RinUI Segmented 切换）；开源文库 tab 直接浏览联邦聚合条目（选中即载入，删除独立条目列表页 `RepoEntriesPage.qml`）；晴发文/AI 推荐入口纳入载文中心（即时拉取面板）；订阅管理独立为 `ReposManagementPage.qml`；修复 F2 载文设置入口、OTT 分段大小 hint（`segment_size_hint`）丢失与 bridge 源 authority 缺失
- **顶部来源切换**：`SelectorBar` 替换为 RinUI `Segmented`/`SegmentedItem`，带背景容器与间距，视觉层次更清晰；无边框、紧贴下方组件的问题已解决
- **个人中心重构**：登录后展示用户信息卡片、6 项统计卡片（今日字数/总字数/平均速度/最高速度/平均键准/总场次）、最近 30 天打字趋势迷你柱状图、最近 50 条成绩列表（右键复制成绩）
- **全应用内部通知统一**：抽取 `AppNotification.qml` + `AppNotificationManager.qml`，替换 `HistoryArea`、`TextInfoCard`、`DailyLeaderboard`、`UploadTextPage` 中各页面硬编码的 `copyToast`/`InfoBar`
- **自定义载文去重**：统一载文中心内的自定义面板隐藏与顶部来源切换功能重叠的"从文本库选择"，仅保留纯文本输入 + 切片设置

### Added

- **打字历史记录持久化**：新增 `TypingHistoryStore` 端口、`JsonTypingHistoryStore` 实现、`TypingHistoryGateway` 业务网关；每次跟打完成自动持久化到 `~/.local/share/typetype/typing_history.json`，最多 5000 条；Bridge 暴露 `typingHistoryCount`/`typingHistoryAverageSpeed`/`typingHistoryMaxSpeed`/`typingHistoryAverageKeyAccuracy`/`typingHistoryTotalChars`/`typingHistoryRecords`/`typingHistoryDailyTrend`
- **Bridge `catalogLoading` 属性**：开源文库目录加载的独立状态信号

---

## [0.2.0] - 2026-06-04

### Changed

- **Bridge 架构重构**：分片载文业务逻辑下沉到 `TypingSessionContext`，Bridge 瘦身为薄适配层（属性代理/信号转发/Slot 入口）；删除 200+ 行业务逻辑代码
- **NavigationView 单实例重构**：移除 StackView 及 push/pop 动画，改用 `pageInstances` 字典缓存实例，通过 `visible` + `active` 属性切换页面；所有 QML 页面信号守卫迁移为 `page.active`
- **Bridge 类型合规**：`UploadTextAdapter` 和 `Bridge` 类型注解从 `integration.*` 改为 `ports.*`（消除 Presentation→Integration 违规）
- **Bridge 代码清理**：提取 `_clear_text_id()` 方法消除 4 处重复

### Added

- **TypingSessionContext 会话状态机**：集中管理会话阶段、来源模式、上传资格推导、分片载文
- **配置文件自动初始化**：启动时检查 `config.json` 不存在则从 example 复制
- **服务地址运行时配置**：SettingsPage 输入框 → Bridge.setBaseUrl() → 闭包传播到所有依赖对象 + 持久化
- **回改/退格统计指标**：`SessionStat` 新增 `backspace_count`/`correction_count`，Wayland 通过 evdev 检测
- **macOS 兼容**：新增 Quartz CGEventTap 全局键盘监听；配置和数据库写入用户可写目录
- **分片载文修复**：光标重置防越界、`_color_text` 边界检查、片段切换时达标次数归零
- **文档体系重构**：ARCHITECTURE.md 精简（去掉重复目录树，从 683→170 行）；AGENTS.md 精简（去掉重复导航卡，从 497→200 行）；7 个 ADR 覆盖核心架构决策；tutorials/ 和 guides/ 目录有实际内容

### Fixed

- **本地文本加载两阶段异步**：Worker 只读文件，HTTP 回查移至 daemon thread（消除主线程阻塞）
- **FluentPage OpacityMask 移除**：GPU 离屏渲染阻塞页面切换
- **ContextMenu height 动画修复**：`enter` transition 改为 `Behavior on height`（修复首次打开缩回 6px）
- **FluentPage anchors → x/y**：消除 ColumnLayout 与 anchors 冲突警告
- **TextAdapter 统一走 Worker**：所有文本加载后台执行，不再主线程同步 I/O

---

## [0.1.0] - 2026-04-13

### Changed

- 架构重构：只有服务端文本才能提交成绩；客户端移除 hash 计算；删除无感上传回调链路；source_key 不再进入成绩提交链路

### Added

- 新增 TextUploader Port、text_id 生成逻辑、无感上传链路；移除配置中 text_id 字段

---

## [0.0.1] - 2026-04-06

### Changed

- 基于当前源码重写：补充对象装配、QML 页面结构、真实数据流与边界判断
- 2026-04-03: 重写文本加载闭口后的边界规则

### Added

- 2026-03-21: 首次创建架构文档

---

**最后更新**: 2026-06-04  
**相关文档**: [@see docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) — 当前架构事实源
