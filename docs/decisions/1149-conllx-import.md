# ADR-1149: CoNLL-X .conllx 导入

> 日期：2027-01-01 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> CoNLL-X 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音/标注族已认至 MRG 括号树标注形
.mrg（ADR-1148），唯 CoNLL-X 依存句法
标注形 .conllx 全路不认：拖放/粘贴/
命令行/转发、文本对话框、文件夹成员都
不收。.conllx 以制表符十列表示依存树
（ID/FORM/LEMMA/CPOSTAG/POSTAG/FEATS/
HEAD/DEPREL/PHEAD/PDEPREL），与已认的
.conll 列式、.conllu 的 CoNLL-U 形态
不同，不能靠既有口径冒充；.conllx 是
区分该格式的独立后缀。

## 决策

新增 CoNLL-X 展开（与 MRG 同口径）：严格
解析 .conllx 的十列依存标注，抽成单个
纯文本 .txt 进 typetype-import-conllx
缓存，首行「CoNLL-X 标注 文件名」，逐句
渲染正文与逐词元标注：

- 制表符恰十列、字段非空无首尾空白；
- ID 逐句从 1 递增，FORM 与 DEPREL 非
  下划线，FEATS 为下划线或竖线分段；
- HEAD/PHEAD 在句内且不指向自身，每句
  恰一个 HEAD 为 0 的 root（DEPREL 为
  root/ROOT），PHEAD 与 PDEPREL 同有同无；
  空格分列、列数不齐、ID 跳号、双根或
  无根整份拒绝。

只渲染不做句法分析；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点；文件封顶 64MiB，行/字数封顶同
MRG。

承接面与 MRG 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.conllx
在 *.mrg 后）、文件夹成员都认；命令行
至多 20 个、坏文件明说退出 2、kind="conllx"
标签「CoNLL-X」，usage 同步；压缩包内成员
不递归。过滤器断言串同步更新既有测试文
件（计数见提交信息）。

## 验证

新增 8 则守卫（示例、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳过/去重、压缩包
内不递归、命令行接受/坏文件/上限、文本
对话框展开与过滤器、大写后缀）。目标测
试、ruff check/format、ADR 索引/分层/动
态执行门禁与全量测试结果见提交信息。无
界面变化（过滤器后缀除外），无截图。
