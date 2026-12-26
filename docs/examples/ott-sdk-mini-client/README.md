# OTT SDK mini-client

约 50 行的第三方客户端示例：只依赖 `src/backend/ott_sdk/`（标准库 +
cryptography），不依赖 Qt、httpx 与 typetype 应用层。

## 做什么

1. 订阅一份 OTT Repo Manifest（`subscribe()`）：校验、Ed25519 验签
   （以原始 manifest 为口径）、TOFU 信任判定、枚举源。
2. 对一个 OTT Core v1 静态实例拉取条目列表与第 1 分段。

注意边界：hub 清单里的 rule / bridge / script 是动态源，本客户端只
枚举它们、不执行；动态执行仍由应用层联邦（解释器 / 桥接 / 脚本沙箱）
承担。信任判定不阻塞订阅：首次有效签名为 `pending_new_key` 属正常
TOFU 流程，应用内需用户确认后才成为 `verified`。

## 运行

仓库根目录执行：

```bash
python docs/examples/ott-sdk-mini-client/main.py
```

默认订阅 `tests/fixtures/hub/ott-repo.json`、拉取
`tests/fixtures/ott-static` 静态实例。也可显式传两个 URL：

```bash
python docs/examples/ott-sdk-mini-client/main.py \
  file:///path/to/ott-repo.json file:///path/to/static-instance
```

## 预期输出

```text
仓库：OTT Source Hub（io.github.whynusn.ott-source-hub）
信任判定：pending_new_key（签名有效=True）
源：ott-rule 一言（中文句子）
源：ott-rule 极速杯（赛文 API）
源：ott-bridge 今日诗词（古诗）
源：ott-script 英文名言（zenquotes）
条目：经典中文短句练习（static-classic-sentences，2 条）
分段 1：春风又绿江南岸，明月何时照我还。但愿人长久，千里共婵娟。山重水复疑无路，柳暗花明
```

## 相关文档

- 架构背景：`docs/ARCHITECTURE.md`
- 决策：`docs/decisions/071-ott-sdk-hub-client-acceptance.md`（Phase 3b 收尾）
- SDK 组装层：`src/backend/ott_sdk/hub_client.py`
