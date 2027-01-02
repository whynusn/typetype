# ADR-723: workers/models/utils/security 直达面形状收口——校验在登记/删除/spawn/派发之前、毒化不驻留

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `workers/` 全层 + `security/secure_storage.py` +
> `models/` DTO/entity 全层（新增清洗单点
> `models/_shape.py`）+ `utils/` 全层。承接
> ADR-715~722 直达面系列，此前未收口的四层
> 一次收完。

## 背景

探针实测（`adr723_probe_misc.py`，程序化直达面）：

- workers/security：`retain_worker(None)` /
  `start_worker(pool=None)` 先登记后崩、登记泄漏
  驻留；release 双重回调、回调抛错跳过
  deleteLater；UpdateWorker interval 毒化裸崩/
  巨数/True/'5' 强转、force='false' 绕节流、
  version 十万字回显；weak 两 worker 参数毒化
  派发、weights 别名；TextLoadWorker
  success='false' 冒充成功；error_prefix 容器
  str() 冒充、十万字驻留。SecureStorage
  user_id/token 零校验直达 keyring（容器 str()
  冒充身份、空串、十万字 token）、get 回包非
  str 透传、后端因坏输入抛错误标 unavailable
  且十万字异常回显驻留。
- models：CatalogEntry.from_dict 非 dict 裸崩、
  raw 嵌套别名、preview 十万字、tags 串逐字；
  Score DTO 毒化驻留、to_html 未转义、
  value_format='>100000' 填充爆炸、enabled 串
  逐字；Wenlai/Fetched/UpdateInfo/Ziti/Font
  别名与毒化裸崩、is_bundled='false' 为真；
  SessionStat 构造毒化裸崩/驻留（speed NaN、
  accuracy -100、penalized 'false' 罚速）；
  CharStat/Daily accumulate is_error='false'
  计错、merge/add 毒化部分写后崩。
- utils IO/HTTP：prune_cache now=NaN 绕宽限
  删文件、recursive='false' 递归删、suffixes
  串逐字误匹配、maybe_prune 先打节流戳后崩；
  atomic mode True→0o1、-1 全权限；merge_changed
  别名 existing、深 2000 RecursionError；
  InflightKeys unhashable 裸崩、十万字 key
  驻留；packaging resource_path 绝对路径/../
  逃逸；resolve_max_bytes inf 变无界；stream
  内层 TypeError 被误当签名不符整流重读；
  deadline clock NaN 绕守卫、fetch_limited
  毒化先派发、回包 content=5 变零字节。
- utils 安全清洗：finite_*/clamp_* 的 default
  本身毒化透传、max_len inf 变无界；
  json_depth limit NaN 绕深检、孤立代理驻留；
  sanitize 未知键/巨列表无界驻留、base 毒化
  别名；text_normalize 全线非 str 裸崩、
  None==None 误判匹配；run_bounded 毒化
  spawn 后才崩、args=str 逐字当命令、input
  str 静默丢；logger use_color='false' 为真。

## 决策

沿用 ADR-715~722 口径：身份整串拒绝不截断、
展示截断、bool 只认真 bool、计数/指标钳界、
校验在登记/写状态/删除/spawn/派发/落盘之前、
失败不写状态、回包非 dict/list 不冒充、拷贝
断别名、毒化不裸崩。合法语义逐字保留（正文
无上限、finite_int 的 bool/字符串数字解析按
ADR-660 锁定、clamp_integral 界外哨兵保留、
UpdateWorker 失败不推进节流戳的既有正确
行为不改坏）。删除面额外 fail-safe：形状
非法一律不删，不回落可能误删的默认值。

1. **workers/security**：error_prefix 共享
   clean_error_prefix（非 str 回默认、截 512）；
   WorkerReleaseProxy 幂等、deleteLater 在
   finally 必达；retain/start 校验在登记前、
   失败回滚登记并返回 bool。UpdateWorker
   interval 钳 [1, 24×366]、force 只认真 True、
   version 身份校验、节流戳只在成功后推进。
   weak 两 worker 构造期清洗快照断 weights
   别名、回包形状校验。TextLoad success 只
   认真 True。AiText 非 str chunk 丢弃、单块
   截 100000。SecureStorage user_id ≤512、
   token 非空 ≤16384 整串拒绝且校验在派发
   前；get 回包只认合法 token；后端 TypeError
   不误标 unavailable；不可用原因有界 512。
2. **models**：新增 `_shape.py` 清洗单点
   （identity/display/content/true_bool/count/
   metric/deep_copy_json/str_tuple/slow_chars）。
   DTO 构造即清洗、渲染/读侧再验防直写毒化；
   CatalogEntry raw 深拷贝、preview 截 512；
   Score value_format 白名单、to_html 转义；
   entity 整组清洗后整组写回，merge/add
   校验在写前、跨实体/异字 ValueError，
   accumulate is_error 只认真 bool。
3. **utils IO/HTTP**：atomic mode 只认
   0..0o777 真 int、校验在写前；cache_quota
   毒化不删、suffixes 整串拒绝/generator 一遍
   物化、节流戳校验后打且异常回滚；file_scan
   同口径；merge_changed 迭代实现（深拷贝、
   NaN 未改不误判、环安全）；inflight key 只
   认 ≤1024 非空 str、非法 fail-closed；
   packaging 绝对/../ 逃逸拒绝（调用方全为
   字面量相对段）；file_read/http 上限钳
   64MiB、inf 不变无界；stream 签名判定防
   内层 TypeError 误重读；deadline clock
   毒化 fail-closed；fetch_limited 派发前
   校验、回包毒化干净 ValueError。
4. **utils 安全清洗**：default/界限参数本身
   先清洗封顶，毒化不透传不变无界；身份含
   NUL/孤立代理整串拒绝、展示换 U+FFFD；
   json 深检 limit 封顶、钩子解析前校验；
   slice sanitize 未知键/列表封顶、base
   清洗断别名；text_normalize 非 str 安全
   默认；run_bounded 全参数 spawn 前校验、
   毒化抛错且不启动子进程；logger use_color
   只认真 bool、非 str 只记类型名。

## 验证

- 收口测试 273 则（workers/security 94、
  models 72、utils IO 89、utils safe 18，
  `tests/test_adr723_*_shape_closure.py`）。
- 旧断言按新口径更新：update_checker 替身
  补真 status_code/headers（MagicMock status
  此前靠 int() 冒充）、adr660 私有 _int 改指
  _shape.count 且非整数 float 不截断、adr722
  FontEntry 构造清洗后毒化条目保留、adr543
  max_entries 非整数 float 回 0、adr609
  logger 替身补 log()、adr720 trainer 毒化
  groups 边界前移到 DTO 构造（清洗为空组，
  与空白词库同形态；None/身份毒化仍整动作
  拒绝不写 session 不落盘）、phase83–133
  成绩峰值/摘要项静态表达式改 metric()/
  getattr 鸭子读口径（51 处）。
- 全量首轮 13734 passed / 61 failed（均为
  上述旧静态/行为断言，无实现回归），修正
  后失败集 156 passed，合计 13795
  （13522+273）passed 口径新增失败 0，与
  空基线一致。ruff/分层/动态执行/ADR 索引
  过。无界面变化。

## 已知局限

- ott_sdk 零依赖内联的 http_body/json_guard
  副本不在本轮范围，未同步同口径。
- CatalogEntry.preview 截 512 后 matches
  搜不到 inline 全文 512 字之后（全文仍在
  raw 载入协议）；token 上限 16384、AiText
  单 chunk 截 100000、各类封顶值均为量级
  取舍，合法调用方远在界内。
- retain/start 失败静默返回 False 不抛错，
  调用方需感知须看返回值；run_bounded /
  bounded_json 毒化参数抛错（编程错误口径）。
- 直达面系列至此覆盖全层；下一候选为 QML
  侧参数形状复查，或回到「布局自己会说话」
  主线未尽项（父级定方向）。
