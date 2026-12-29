# ADR-1100: gperf .gperf 导入

> 日期：2026-12-29 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/import_expand 新增
> gperf 展开 + cli_args/bridge 承接面。
> 无新界面文字（R2）：覆盖层角标/预览队列/对
> 话框全部复用既有口径，文本对话框过滤器加
> 一个后缀。

## 盘点结论

Ragel .rl/.rh（ADR-1099）已认，
唯同为代码生成器输入的 GNU
gperf 完美哈希关键词表 .gperf
全路不认——关键词表文件只能改
扩展名才进来。格式事实（gperf
手册核对）：文件为声明段、%%
、关键词段、可选 %% 与函数段，
声明段为空时首个 %% 可省、直
接写关键词；声明段含 %{ %}
原样 C 代码、% 声明三形（无
参形 %compare-lengths、带参
形 %switch=数、命名形
%define 名 值，名单按手册全
表：delimiters/struct-type/
ignore-case/language/slot-
name/initializer-suffix/hash-
function-name/lookup-
function-name/class-name/7bit/
compare-lengths/compare-
strncmp/readonly-tables/enum/
includes/global-table/pic/
string-pool-name/null-strings/
constants-prefix/word-array-
name/length-table-name/switch/
omit-struct-type）、用户
struct 为声明段最后一件（首
字段为 slot-name 指定的
char * 字段、%pic 时为 int，
缩写形 struct 名; 表示已在别
处声明），其前可有 enum/
typedef/前置 struct 类型件；
关键词行首列起写、无前导空白，
简单名或 C 语法双引号串（转义
对账），其后以分隔符（默认逗
号、%delimiters 可改）带属性
字段至行尾，# 首列行为注释，
% 首列行不得出现在关键词段。
有界构造级对账，零新依赖，不
调外部工具。只认专用扩展名
.gperf；形不符整份拒绝。

## 决策

- **认的形**：.gperf 后缀（大小写两
  形，判定一律
  name.lower().endswith）。声
  明不许重复、未知声明拒绝；
  %language 只认 KR-C/C/ANSI-
  C/C++，%switch 须正整数，
  %delimiters 不许字母数字与
  引号/反斜杠/#/%，%define 名
  值逐项校验（initializer-
  suffix 须逗号起头、class-
  name 可带 ::、constants-
  prefix 可空）。struct 须为声
  明段最后一件，首字段名须等
  slot-name（默认 name）、类
  型与 %pic 对账（无 %pic 的
  int 首字段可能靠命令行 -P、
  放行）；依赖 struct 的声明
  无 struct 时拒绝。关键词不
  许重复（%ignore-case 时
  ASCII 大小写等同），%7bit
  时须全 ASCII，串内 NUL 转义
  须有 %compare-lengths；属性
  按顶层分隔符切分并对账引号/
  字符字面量/括号配平，中间空
  字段拒绝、尾随分隔符容忍，
  struct 全定义时属性数不得
  超过字段数减一。至少一个关
  键词；原样块未闭合/为空、未
  知件整份拒绝。
- **正文口径**：首行「gperf 关键词表
  文件名」，原样代码与函数段
  只标「{ 代码 }」不渲染正文、
  不执行，声明/struct/enum/
  关键词逐行带中文类别标签。
- **承接面**：顶层拖放/粘贴/命令行/单实
  例转发、文本对话框过滤器、文件夹内
  成员都认；抽成单个纯文本 .txt 进
  typetype-import-gperf 缓存进同
  一文本预览队列。命令行至多 20
  个、坏文件明说退出 2、usage 同
  步。压缩包内成员不递归（同既有
  形式化格式口径）。行/字数封顶同
  Ragel（100000 行 /
  16000000 字），文件封顶
  64MiB，编码走
  decode_local_text 单点（GBK
  照收）。

## 验证

新增守卫（演示月份表、声明全
表与引号关键词、省略声明段与
自定义分隔符、GBK 编码、坏形
拒绝、文件夹位置与去重、包内
不递归、命令行接受/坏文件/封
顶、对话框过滤器与展开、桥接
导入地址与大写后缀）。目标与
相关回归、ruff check/format、
ADR 索引/分层/动态执行与全量
分片结果见提交信息。本阶段无
可见界面变化（过滤器后缀除
外），无截图。
