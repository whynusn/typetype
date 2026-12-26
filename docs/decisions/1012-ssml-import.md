# ADR-1012: SSML 语音合成 .ssml 导入

> 日期：2026-12-26 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> SSML 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

建模/语义侧已认 OWL 本体（ADR-985）、
Turtle RDF（ADR-986）、JSON-LD（ADR-987）、
N-Triples/N-Quads（ADR-988）、TriG
（ADR-989）、SPARQL（ADR-990）、GraphQL
（ADR-991）、Protobuf（ADR-992）、Thrift
（ADR-993）、Cap'n Proto（ADR-994）、
FlatBuffers（ADR-995）、Avro（ADR-996）、
XML Schema（ADR-998）、RELAX NG XML 形
（ADR-999）、Schematron（ADR-1000）、DTD
（ADR-1001）、RELAX NG 紧凑语法（ADR-1002）、
YANG 数据建模（ADR-1003）、ASN.1
（ADR-1004）、WSDL（ADR-1005）、XSLT
（ADR-1006）、XProc（ADR-1007）、XQuery
（ADR-1008）、SCXML 状态图（ADR-1009）、
VoiceXML 语音应用（ADR-1010）与 SRGS
语法（ADR-1011），唯 SSML 语音合成标记
.ssml 全路不认——朗读稿只能在文本编辑
器里逐行看。格式事实：.ssml 是 W3C
SSML（Speech Synthesis Markup
Language）标记（speak 根带 version，
p/s 是段落/句子，voice 是声音，
prosody 是韵律，emphasis 是强调，
say-as 是读法，phoneme 是发音，sub
是替代读法，break 是停顿，audio 是
音频，mark 是标记，lexicon 是发音词
典）。有界 XML 扫描，零新依赖，不跟
随外部 src/uri、不联网拉取、不运行语
音合成引擎。

## 决策

- **认的形**：.ssml 后缀（大小写两形，
  判定一律 name.lower().endswith）。根不
  对、命名空间不对、缺 version、
  emphasis level 不是 strong/
  moderate/none/reduced、break
  strength 不是 none/x-weak/weak/
  medium/strong/x-strong、voice
  gender 不是 male/female/neutral、
  say-as 缺 interpret-as、phoneme 缺
  ph、sub 缺 alias、audio 缺 src、
  mark 缺 name、lexicon 缺 uri、lang
  缺语言、lookup 缺 ref、元信息缺
  name/content、容器（段落/句子/声音/
  韵律/强调/语言切换/查词）为空、文字
  元素为空或混入 SSML 子元素、空元素
  （停顿/标记/词典/元信息）带内容、未
  知 SSML 元素、语法损坏整份拒绝，不
  按后缀猜。
- **正文口径**：根声明（版本/语言/基址）
  作首行；段落、句子、声音、韵律（语速/
  音高/音域/音量/轮廓/时长）、强调、语
  言切换、查词逐行，朗读文字逐行，读
  法、发音、替代、词、说明、停顿、标
  记、音频、词典、元信息逐行；外来元素
  （如 metadata 内）出文字。外部
  src/uri 只出文件名不跟随。
- **承接面**：顶层拖放/粘贴/命令行/单实例转
  发、文本对话框过滤器、文件夹内成员都认；
  抽成单个纯文本 .txt 进 typetype-import-
  ssml 缓存进同一文本预览队列。命令行至
  多 20 个、坏文件明说退出 2、usage 同步。
  压缩包内成员不递归（同既有建模格式口
  径）。行/字数封顶同 SRGS 语法（100000
  行 / 16000000 字），文件封顶 64MiB，
  XML 走 _parse_outline_xml 有界单点
  （ENTITY 声明拒绝、GBK 编码声明回
  落）。
- **没有朗读文字不认**：只有根声明、元信
  息、词典或音频、没有朗读文字的文档整
  份拒绝，调用方按空包承接。

## 验证

新增守卫（段落/声音/韵律/读法、音频/替
代/语言切换/外来说明/无命名空间、基址/
默认强调/基数读法、GBK 编码、坏形拒绝、
文件夹位置与去重、包内不递归、命令行接
受/坏文件/封顶、对话框过滤器与展开、桥
接导入地址与大写后缀）。目标与相关回归、
ruff check/format、ADR 索引/分层/动态
执行与全量分片结果见提交信息。本阶段无
可见界面变化（过滤器后缀除外），无截图。
