# 打字指标定义
<!-- 状态: active | 最后验证: 2026-07-06 -->

本文档定义 Typetype 打字练习应用中所有核心统计指标的含义与计算方式。

## 基础数据（原始采集值）

以下数据在打字过程中被直接采集：

| 指标 | 说明 |
|------|------|
| 总按键数 | 打字过程中所有按键被按下的总次数（含正确输入、退格、回改产生的按键） |
| 字数 | 已正确输入的字符数（不含错字） |
| 错字数 | 输入过程中产生错误的字符总数 |
| 退格数 | 退格键（Backspace）被按下的次数 |
| 回改数 | 输入错误后被删除（通过退格或选删）的字数 |
| 用时 | 打字持续时间（秒）。由 TypingService 按单调时钟 time.monotonic() 实测（首次按键到打完的真实经过时间），暂停/失焦期间不计入；与 UI 刷新定时器频率无关（ADR-144） |

## 衍生指标（计算值）

### 速度（CPM）
每分钟输入的字符数。

```
速度 = 字数 × 60 / 用时
```

### 击键
每秒的按键次数。

```
击键 = 总按键数 / 用时
```

### 码长
平均每个字需要按多少下键。

```
码长 = 总按键数 / 字数
```

### 准确率
正确字符占总输入字符的比例。

```
准确率 = (字数 − 错字数) / 字数 × 100%
```

### 有效速度
按准确率加权后的速度，反映实际有效输出。

```
有效速度 = 速度 × 准确率 / 100
```

### 键准
反映按键效率的核心指标，衡量按键中有多少是"有效按键"（未用于修正错误的按键）。

#### 错键的定义

跟打器中的"错键"不是指"按错的某个字母键"，而是指所有用于修正错误的按键，分为两类：

| 类别 | 定义 | 计入错键的方式 |
|------|------|----------------|
| 退格 | 退格键（Backspace）被按下的次数 | 每按 1 次退格，计为 1 个错键 |
| 回改 | 输入错误后被删除的字数 | 每回改 1 个字，计为 **平均码长** 个错键 |

关键理解：跟打器并不追踪你具体按错了哪个字母键（比如把"a"按成了"s"），它只追踪你为了修正错误而付出的按键代价——即退格和回改。

#### 计算公式

```
键准 = (总按键数 − 退格数 − 回改数 × 码长) / 总按键数 × 100%
```

- 当总按键数为 0 时，键准定义为 100%。
- 计算结果小于 0 时截断为 0%。


### 打词率

反映连续中文词组输入比例的指标。衡量用户是以词组还是单字方式输入中文。

#### 定义

在同一个打字会话中，当输入区文本长度一次增加多个字符（grow_length > 1）时，这些字符被视为一次词组输入。

```
打词率 = 词组字符数 / 总 CJK 字符数 × 100%
```

#### 计算方式

| 步骤 | 说明 |
|------|------|
| 数据采集 | 记录每次 onTextChanged 的文本长度增量（grow_length） |
| 词组判定 | grow_length > 1 时，该批次新增的字符标记为词组（已有字符不受影响） |
| 词组字符数 | 所有被标记为词组的 CJK 字符总数 |
| 总 CJK 字符数 | 会话中提交的全部 CJK 字符数 |
| 打词率 | 词组字符数 / 总 CJK 字符数 × 100% |

#### 边界情况

- 会话中无 CJK 字符时，打词率为 0%。
- 非 CJK 字符（英文、数字、标点）不计入统计，不影响打词率计算。
- 光标不在末尾时插入多字符，只有新增字符被标记为词组，已有字符不受影响。

### 峰值

会话中达到的瞬时极值，反映爆发力和节奏变化。

| 指标 | 计算方式 |
|:--- |:--- |
| **峰值速度** | 本次会话中达到的最高瞬时速度（字/分） |
| **峰值击键** | 最高瞬时击键频率（击/秒） |
| **峰值码长** | 最低瞬时码长（击/字），越低越快 |

### 慢字

单字符耗时超过阈值（默认 1 秒/字）的字符列表。会话结束时自动生成，标记为 `字符(耗时s)`。

支持两种计算路径：

| 路径 | 触发时机 | 数据来源 |
|:--- |:--- |:--- |
| `capture_slow_chars()` | 打字完成检查时 | 正字法逐字符计时（`score_data.slow_chars`） |
| `CharStatsService.get_slow_entries()` | 前一路径数据为空时 | 历史 SQLite 数据筛选耗时异常字符 |

### 标顶

输入法（如 RIME 虎码）的一种上屏方式：使用标点符号把候选区的首选字顶上屏。按逗号/句号等标点键时，首选字和标点一同上屏，省去按空格确认的步骤。

> 参考：[虎码打字基础知识 — 标顶](https://www.tiger-code.com/docs/basicStrokes)、[Rime/squirrel#785](https://github.com/rime/squirrel/issues/785)

标顶对打字统计的影响：

- 一次性提交多个字符（中文 + 标点），`grow_length > 1`
- 标点字符不参与打词率计算（通过 `EXCLUDE_PUNCTS` 过滤）
- 独立统计标顶次数（`biao_ding_count`），供分析标顶使用频率

## 对外 API 字段命名（与服务端契约）

### 提交契约（客户端 → 服务端）

客户端只发送原始采集字段，所有派生指标由服务端统一计算。服务端持久化存储这些原始字段。

| API 字段名 | 类型 | 来源 | 说明 |
|-----------|------|------|------|
| textId | Long | SessionStat.text_id | 服务端文本ID（主键） |
| charCount | Integer | SessionStat.char_count | 已正确输入字符数 |
| wrongCharCount | Integer | SessionStat.wrong_char_count | 错误字符数 |
| backspaceCount | Integer | SessionStat.backspace_count | 退格键按下次数 |
| correctionCount | Integer | SessionStat.correction_count | 回改字数 |
| keyStrokeCount | Integer | SessionStat.key_stroke_count | 总按键数（原始值） |
| time | Decimal | SessionStat.time | 用时（秒） |

### 返回契约（服务端 → 客户端）

服务端返回字段包含以下三类：

#### 原始字段（直接从数据库读取）

| API 字段名 | 类型 |
|-----------|------|
| textId | Long |
| charCount | Integer |
| wrongCharCount | Integer |
| backspaceCount | Integer |
| correctionCount | Integer |
| keyStrokeCount | Integer |
| time | Decimal |
| createdAt | LocalDateTime |

#### 派生字段（服务端实时计算返回）

| API 字段名 | 计算公式 |
|-----------|----------|
| speed | `charCount × 60 / time` |
| keyStroke | `keyStrokeCount / time` |
| codeLength | `keyStrokeCount / charCount` |
| keyAccuracy | `(keyStrokeCount - backspaceCount - correctionCount × codeLength) / keyStrokeCount × 100%` |
| accuracyRate | `(charCount - wrongCharCount) / charCount × 100` |
| effectiveSpeed | `speed × accuracyRate / 100` |

#### 兼容字段（已废弃，保留用于过渡期）

| API 字段名 | 替代方案 |
|-----------|----------|
| duration | 已统一为 `time` |
| accuracy | 已统一为 `accuracyRate` |

### 契约版本

- **当前版本**: V2
- **发布日期**: 2026-04-26
- **主要变更**: 发送方式从全部字段改为只发送原始字段（V1 发送 `speed`/`keyStroke`/`codeLength`/`keyAccuracy` 等派生值，V2 改为原始值，派生指标由服务端统一计算）
