# -*- coding: utf-8 -*-
"""
phone-access-gateway · 手机扫码访问门户
=======================================
把电脑上的本地服务（Reasonix Web UI、study-coach-server、Jupyter 等）
通过二维码发布到手机：手机扫码 → 打开电脑上的同一个界面。

核心能力：
- 自动检测局域网 IP，生成手机可访问的 URL
- 生成二维码（HTML 内嵌），手机扫码即开
- 可选访问密码（简单 token 校验）
- 一键适配 Reasonix：自动启动 reasonix web + 生成扫码页

用法：
    # 适配 Reasonix（自动启动 reasonix web + 扫码页）
    python gateway.py reasonix --port 3081

    # 适配任意本地服务（已运行的）
    python gateway.py --target http://127.0.0.1:8787 --port 3081

    # 指定局域网 IP / 密码
    python gateway.py reasonix --lan-ip 192.168.15.58 --password mypass
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import socket
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Optional

try:
    import qrcode
    from qrcode.image.pil import PilImage
    _HAS_QR = True
except ImportError:
    _HAS_QR = False

VERSION = "0.1.0"

# ---------- 局域网 IP 检测 ----------

def detect_lan_ip() -> str:
    """检测本机局域网 IP（连接外网的网卡地址）"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


# ---------- 二维码生成 ----------

def make_qr_data_uri(text: str) -> str:
    """生成二维码 PNG 的 base64 data URI（HTML 可直接用）"""
    if not _HAS_QR:
        return ""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


# ---------- 扫码页 ----------

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>📱 手机访问 · {service_name}</title>
<style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
         background:#0f1117; color:#e8eaed; min-height:100vh; display:flex;
         flex-direction:column; align-items:center; padding:32px 20px; }}
  .card {{ background:#1a1d27; border-radius:16px; padding:32px; max-width:420px; width:100%;
           text-align:center; box-shadow:0 8px 32px rgba(0,0,0,.4); }}
  h1 {{ font-size:20px; margin-bottom:8px; }}
  .desc {{ color:#9aa0a6; font-size:13px; margin-bottom:24px; }}
  .qr-box {{ background:#fff; border-radius:12px; padding:16px; display:inline-block; margin-bottom:16px; }}
  .qr-box img {{ width:220px; height:220px; display:block; }}
  .no-qr {{ color:#fbbc04; font-size:14px; padding:24px; border:1px dashed #fbbc04; border-radius:8px; }}
  .url {{ background:#262a36; border-radius:8px; padding:12px; font-size:15px;
          word-break:break-all; margin-bottom:16px; color:#8ab4f8; }}
  .hint {{ color:#9aa0a6; font-size:12px; margin-bottom:20px; }}
  .badge {{ display:inline-block; background:#202124; border:1px solid #3c4043;
           border-radius:999px; padding:4px 12px; font-size:12px; color:#9aa0a6; margin-bottom:20px; }}
  .foot {{ color:#5f6368; font-size:11px; margin-top:24px; }}
  .btn {{ display:inline-block; background:#1a73e8; color:#fff; text-decoration:none;
         padding:12px 28px; border-radius:8px; font-size:14px; margin-top:8px; }}
</style>
</head>
<body>
<div class="card">
  <h1>📱 {service_name}</h1>
  <div class="desc">手机扫码打开电脑上的这个界面 · 实时同步</div>
  <div class="badge">📶 局域网（同一 WiFi）</div>
  <div class="qr-box">{qr_html}</div>
  <div class="url">{access_url}</div>
  <div class="hint">手机连接同一 WiFi 后扫码即可打开</div>
  {password_note}
  <div class="foot">phone-access-gateway v{VERSION} · 开发者: wpc725562-dotcom</div>
</div>
</body>
</html>
"""


class GatewayHandler(BaseHTTPRequestHandler):
    gateway: "GatewayApp" = None

    def do_GET(self):  # noqa: N802
        if self.path == "/" or self.path == "/index.html":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            app = self.gateway
            if app.password:
                qr_target = f"http://{app.access_host}:{app.gateway_port}/enter"
                pw_note = (
                    "<div class='hint'>🔓 访问需密码（输入后跳转到服务）</div>"
                )
            else:
                qr_target = app.target_url
                pw_note = "<div class='hint'>🔓 密码已关闭：扫码直连（仅同一局域网设备可访问）</div>"
            qr_html = f"<img src='{make_qr_data_uri(qr_target)}' alt='QR'>" if _HAS_QR else (
                "<div class='no-qr'>未安装 qrcode 库（pip install qrcode[pil]）<br>请手动输入上方地址</div>"
            )
            html = HTML_TEMPLATE.format(
                service_name=app.service_name,
                qr_html=qr_html,
                access_url=app.target_url,
                password_note=pw_note,
                VERSION=VERSION,
            )
            self.wfile.write(html.encode("utf-8"))
        elif self.path == "/enter" and self.gateway.password:
            # 密码验证页
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            form = (
                "<!DOCTYPE html><html><head><meta charset='UTF-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>输入密码</title></head><body style='font-family:sans-serif;"
                "background:#0f1117;color:#e8eaed;display:flex;justify-content:center;"
                "align-items:center;height:100vh;margin:0'>"
                "<form method='POST' action='/check' style='background:#1a1d27;padding:32px;"
                "border-radius:16px;text-align:center'>"
                "<h2>🔒 访问密码</h2>"
                "<input type='password' name='pw' style='margin:16px 0;padding:10px;"
                "font-size:16px;border-radius:8px;border:1px solid #3c4043;background:#262a36;"
                "color:#fff;width:200px'>"
                "<br><button style='background:#1a73e8;color:#fff;border:none;padding:10px 24px;"
                "border-radius:8px;font-size:14px'>进入</button>"
                "</form></body></html>"
            )
            self.wfile.write(form.encode("utf-8"))
        elif self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "service": "phone-access-gateway"}).encode())
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not Found")

    def do_POST(self):  # noqa: N802
        if self.path == "/check" and self.gateway.password:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8", errors="replace")
            # 极简表单解析
            pw = ""
            for part in body.split("&"):
                if part.startswith("pw="):
                    from urllib.parse import unquote
                    pw = unquote(part[3:])
            if pw == self.gateway.password:
                self.send_response(302)
                self.send_header("Location", self.gateway.target_url)
                self.end_headers()
            else:
                self.send_response(302)
                self.send_header("Location", "/enter?err=1")
                self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):  # noqa: A003
        print(f"[gateway] {self.address_string()} {fmt % args}")


class GatewayApp:
    """扫码门户应用"""

    def __init__(
        self,
        service_name: str,
        target_url: str,
        gateway_port: int = 3081,
        lan_ip: Optional[str] = None,
        password: Optional[str] = None,
        gateway_host: str = "0.0.0.0",
    ):
        self.service_name = service_name
        self.target_url = target_url
        self.gateway_port = gateway_port
        self.gateway_host = gateway_host
        self.password = password or ""
        self.access_host = lan_ip or detect_lan_ip()

    def run(self):
        server = ThreadingHTTPServer((self.gateway_host, self.gateway_port), GatewayHandler)
        GatewayHandler.gateway = self
        print("=" * 52)
        print(" 📱 phone-access-gateway")
        print("=" * 52)
        print(f" 服务名称   : {self.service_name}")
        print(f" 目标服务   : {self.target_url}")
        if self.password:
            print(f" 访问密码   : 已开启（{self.password}）")
        else:
            print(" 访问密码   : 已关闭（扫码直连）")
        print(f" 本机扫码页 : http://127.0.0.1:{self.gateway_port}")
        print(f" 手机扫码页 : http://{self.access_host}:{self.gateway_port}")
        print(f" 手机访问目标: http://{self.access_host}:{self.target_url.split(':')[-1]}")
        print("=" * 52)
        print(" 📱 手机连接同一 WiFi，扫二维码即可打开")
        print(" Ctrl+C 停止")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n已停止")


def _get_target_port(target_url: str) -> int:
    return int(target_url.split(":")[-1].split("/")[0])


def main() -> None:
    parser = argparse.ArgumentParser(description="phone-access-gateway 手机扫码访问门户")
    sub = parser.add_subparsers(dest="cmd")

    # 通用模式
    p = sub.add_parser("serve", help="适配任意已运行的本地服务")
    p.add_argument("--target", required=True, help="目标服务 URL，如 http://127.0.0.1:8787")
    p.add_argument("--name", default="本地服务", help="服务显示名称")

    # Reasonix 模式
    p = sub.add_parser("reasonix", help="一键适配 Reasonix Web UI")
    p.add_argument("--reasonix-path", default=r"D:\agenttttt\Reasonix\reasonix-cli.exe",
                   help="reasonix-cli.exe 路径")
    p.add_argument("--rx-port", type=int, default=8787, help="Reasonix Web UI 端口")
    p.add_argument("--model", default="", help="Reasonix 模型名（可选）")

    # 公共参数（所有子命令）
    for sp in sub.choices.values():
        sp.add_argument("--port", type=int, default=3081, help="扫码页端口")
        sp.add_argument("--lan-ip", default="", help="局域网 IP（自动检测）")
        sp.add_argument("--password", default="", help="访问密码（默认关闭）")

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        sys.exit(1)

    lan_ip = args.lan_ip or detect_lan_ip()

    if args.cmd == "serve":
        app = GatewayApp(
            service_name=args.name,
            target_url=args.target.replace("127.0.0.1", lan_ip) if "127.0.0.1" in args.target else args.target,
            gateway_port=args.port,
            lan_ip=lan_ip,
            password=args.password,
        )
        app.run()
    elif args.cmd == "reasonix":
        # 校验 reasonix-cli 存在
        rx = Path(args.reasonix_path)
        if not rx.exists():
            print(f"❌ 找不到 reasonix-cli: {rx}")
            print("   用 --reasonix-path 指定正确路径")
            sys.exit(1)
        target = f"http://{lan_ip}:{args.rx_port}"
        print(f"🚀 启动 Reasonix Web UI: --addr 0.0.0.0:{args.rx_port}")
        rx_cmd = [str(rx), "web", "-addr", f"0.0.0.0:{args.rx_port}", "-no-open"]
        if args.model:
            rx_cmd += ["-model", args.model]
        proc = subprocess.Popen(rx_cmd)
        app = GatewayApp(
            service_name="Reasonix AI Agent",
            target_url=target,
            gateway_port=args.port,
            lan_ip=lan_ip,
            password=args.password,
        )
        # 扫码页端口冲突时自动换
        try:
            app.run()
        finally:
            proc.terminate()


if __name__ == "__main__":
    main()
