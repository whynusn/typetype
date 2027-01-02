# ADR-1150: CoNLL-2009 .conll09 导入

> 日期：2027-01-01 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> CoNLL-2009 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/
> 对话框全部复用既有口径，文本对话框过滤器
> 只多一个后缀。

## 盘点结论

语音/标注族已认至 CoNLL-X 依存标注形
.conllx（ADR-1149），唯 CoNLL-2009 语义
角色标注形 .conll09 全路不认：拖放/粘贴/
命令行/转发、文本对话框、文件夹成员都
不收。.conll09 以制表符十四列固定列加每
谓词一列 APRED 表示依存与语义角色，与
已认的 .conllx 十列形态不同，不能靠既有
口径冒充；.conll09 是区分该格式的独立
后缀。

## 决策

新增 CoNLL-2009 展开（与 CoNLL-X 同口
径）：严格解析 .conll09 的依存与语义角色
标注，抽成单个纯文本 .txt 进
typetype-import-conll09 缓存，首行
「CoNLL-2009 标注 文件名」，逐句渲染正文
与逐词元标注：

- 制表符十四列固定列（ID/FORM/LEMMA/
  PLEMMA/POS/PPOS/FEAT/PFEAT/HEAD/
  PHEAD/DEPREL/PDEPREL/FILLPRED/
  PRED）加每谓词一列 APRED，字段非空
  无空白；
- 句内列数一致且多出十四列的列数恰等
  于 FILLPRED 为 Y 的谓词数，ID 逐句从
  1 递增，FORM 与 DEPREL 非下划线，
  FEAT/PFEAT 为下划线或竖线分段；
- HEAD/PHEAD 在句内且不指向自身，每句
  恰一个 HEAD 为 0 的 root（DEPREL 为
  root/ROOT），PHEAD 与 PDEPREL 同有同
  无，PRED 与 FILLPRED 同有同无，APRED
  为下划线或大写角色标签；空格分列、列
  数不齐、谓词列对不上、ID 跳号、双根或
  无根整份拒绝。

只渲染不做语义分析；未知形态整份拒绝；
不调外部工具。编码走 decode_local_text
单点；文件封顶 64MiB，行/字数封顶同
CoNLL-X。

承接面与 CoNLL-X 同口径：顶层拖放/粘贴/
命令行/转发、文本对话框过滤器（*.conll09
在 *.conllx 后）、文件夹成员都认；命令行
至多 20 个、坏文件明说退出 2、kind="conll09"
标签「CoNLL-2009」，usage 同步；压缩包内
成员不递归。过滤器断言串同步更新既有测
试文件（计数见提交信息）。

## 验证

新增 8 则守卫（示例、GBK、坏形态整份拒
绝、文件夹位置/坏文件跳过/去重、压缩包
内不递归、命令行接受/坏文件/上限、文本
对话框展开与过滤器、大写后缀）。目标测
试、ruff check/format、ADR 索引/分层/动
态执行门禁与全量测试结果见提交信息。无
界面变化（过滤器后缀除外），无截图。
