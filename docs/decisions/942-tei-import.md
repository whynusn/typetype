# ADR-942: TEI 学术文本 .tei 导入

<!-- 状态: accepted | 决策日期: 2026-12-23 | 最后验证: 2026-12-23 -->

> 日期：2026-12-23 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand TEI
> 展开 + cli_args/bridge 承接面。无新界面
> 文字（R2）：覆盖层角标/预览队列/对话框
> 全部复用既有口径，文本对话框过滤器加
> .tei 后缀。

## 盘点结论

导入线已认压缩包/电子书/办公/字幕/邮
件/数据库/结构化/平台条目/安装包/ISO/
Cabinet/XAR/7z/ar·cpio/.Z·LZMA/MDict
词典（ADR-936）/StarDict 词典
（ADR-937）/DSL 词典（ADR-938）/
dictd 词典（ADR-939）/XDXF 词典
（ADR-940）/TBX 术语库（ADR-941）
等，唯 TEI 学术文本全路不认——TEI P5
是学术编辑与语料交换的标准格式（数字
人文、古籍语料通用，teiHeader 元数据
+ text 正文两段、teiCorpus 装多篇），
正文正是跟打素材，却只能在编辑软件里
逐段复制。本轮探针实证 .tei 顶层分类
回 []（.tei.xml 只走 .xml 通用结构化
抽取，页眉元数据会混入正文）。格式是
单个 XML 文件，stdlib ElementTree 有
界解析即可展开，不新增依赖。只读本地
文件、不联网（零服务器铁律）。

## 决策

- **认的形**：.tei 单文件（后缀大小
  写两形，判定一律
  name.lower().endswith）。根元素不是
  TEI/teiCorpus 整份拒绝；带 ENTITY
  声明拒绝防实体膨胀（同大纲口径）；编
  码声明 expat 不认识（如 GBK）时回
  落网页解码单点（同大纲口径）。命名空
  间形同认，标签一律取 local 名。
  .tei.xml 仍走 .xml 结构化口径，不在
  此列（同 .pot 先例，后缀定类不抢）。
- **正文口径**：teiHeader 只取
  fileDesc 题名作卷首行，来源/版本/编
  码说明等其余元数据不进正文；
  teiCorpus 先出语料题名、再逐篇题名
  与正文。正文按 front/body/back 文
  档序走块元素（head/p/l/ab/item/
  speaker/stage/byline 等各成一行，表
  格 row 的 cell 以制表符连），行内标
  记剥掉留文字、ref 目标属性不进正
  文。编辑层不进正文：note 注释、del
  删除、fw 页眉页脚、figDesc 图注说
  明跳过；choice 取规范形
  （reg/corr/expan 优先）、app 校勘
  只取 lem 底本读法、subst 只剩 add；
  lb/pb 版面里程碑作空格后按中文无空
  格口径清洗（汉字/假名/谚文与中文标
  点旁的空格去掉，英文词间空格保留）。
  块序保真不去重（同电子书章节口径）。
  只有题名没有正文不认（同 TBX）；空
  块跳过不拖垮整份，嵌套块不重复计数。
- **有界**：entered 同步判定只取封顶
  前部；行 10 万、字数 1600 万、扫描
  64MiB 全封顶（同 TBX 口径）。XML 整
  份解析，超封顶整份拒绝不猜（同 TBX
  口径，截断的 XML 无从解析）；缓存
  typetype-import-tei 同口径。
- **全路同口径**：顶层拖放/粘贴/命令行/
  转发、文本对话框过滤器、文件夹内成
  员都认；命令行至多 20 个、坏文件明
  说退出 2、usage 同步；压缩包内
  .tei 是嵌套容器不递归（同 .tbx 先
  例，不进包内成员口径）。
- **不认的**：Babylon .bgl、ZIM 离线
  维基（现行文件多 zstd 簇、stdlib 无
  解码器）、Slob 等专有/无 stdlib 解码
  的词典容器仍不认，不引入新依赖；不
  写文字回 TEI 文件，不跟随
  xinclude/外部实体。

## 验证

新增守卫覆盖命名空间形题名/块序/编辑
层跳过/choice 规范形/app 底本读法/
lb 中文清洗、front 题名页/诗行/剧本
speaker·stage/列表/表格行/back 附
录、teiCorpus 多篇与大写后缀、GBK
编码声明回落、根不对/坏 XML/ENTITY
声明不认、只有题名/只有元数据/空文
件不认、空块跳过与嵌套块不重复及图
注跳过、文件夹位置与坏文件跳过及去
重、包内不递归、行数封顶保前部、命
令行接受/坏文件/封顶/usage、对话框
过滤器与展开、桥接转发；测试数据手写
TEI。目标与相关回归、ruff、ADR 索
引/分层/动态执行结果见提交信息。本阶
段无可见界面变化（过滤器后缀列表除
外），无截图。
