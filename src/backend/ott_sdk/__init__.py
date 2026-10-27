"""OTT SDK：可独立引用的客户端核心（纯 Python，无 Qt、无网络）。

内容见 ott_sdk.manifest（manifest 校验/哈希/验签）、
ott_sdk.trust（TOFU 信任状态机纯决策，Phase 3b-part2；
trust 模块仅标准库，不依赖 cryptography）与 ott_sdk.rule
（L1 规则纯核心，Phase 3b-part3：字面量 IP 拦截、permissions
白名单、分页整数、Content-Type 声明、JSON path 提取、变换
管道与 JSON 深度守卫；不含 DNS、正则子进程、bs4 与执行管线）。
"""
