# AGENTS.md — phone-access-gateway 项目规范

> 所有 AI agent 操作此仓库时的行为准则。

## 项目概述

- **项目名**：phone-access-gateway — 手机扫码访问门户
- **技术栈**：Python 3.11+（标准库 http.server + qrcode）
- **用途**：把本地服务（Reasonix Web UI 等）通过二维码发布到手机
- **依赖**：`qrcode[pil]`（可选，无则降级为纯文本地址）

## 验证

```bash
pip install -r requirements.txt
python tests/test_gateway.py

# 启动（适配 Reasonix）
python gateway.py reasonix --port 3081
# 或适配任意服务
python gateway.py serve --target http://127.0.0.1:8000 --name "test"
```

提交前必须：`python tests/test_gateway.py` 通过。

## 文件规范

| 路径 | 规则 |
|:---|:---|
| `gateway.py` | 主入口（扫码页 + LAN IP 检测 + Reasonix 适配） |
| `tests/test_gateway.py` | 离线测试 |
| `requirements.txt` | qrcode[pil] |

## 硬约束

1. **禁止提交 API key / Token / 密码**
2. **测试必须离线可跑**（不启动真实 reasonix）
3. 扫码页默认 `0.0.0.0` 监听（局域网可达），公网部署需自行加反向代理
4. 密码是局域网信任环境用的简易校验，不做加密传输

## 触发条件

- 用户说"手机访问"/"扫码"/"手机打开" → `python gateway.py reasonix`
- 用户说"把某服务发到手机" → `python gateway.py serve --target <url>`
- 用户说"加密码" → `--password <pw>`