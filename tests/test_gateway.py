# -*- coding: utf-8 -*-
"""phone-access-gateway 测试（离线，不启动真实服务）"""
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import gateway


def test_detect_lan_ip():
    ip = gateway.detect_lan_ip()
    parts = ip.split(".")
    assert len(parts) == 4
    for p in parts:
        assert 0 <= int(p) <= 255
    print(f"✅ test_detect_lan_ip ({ip})")


def test_make_qr_data_uri():
    if not gateway._HAS_QR:
        print("⚠️ qrcode 未安装，跳过 QR 测试")
        return
    uri = gateway.make_qr_data_uri("http://192.168.1.1:3081")
    assert uri.startswith("data:image/png;base64,")
    print("✅ test_make_qr_data_uri")


def test_html_template():
    html = gateway.HTML_TEMPLATE.format(
        service_name="Test",
        qr_html="<img>",
        access_url="http://192.168.1.1:3081",
        password_note="",
        VERSION=gateway.VERSION,
    )
    assert "Test" in html
    assert "phone-access-gateway" in html
    print("✅ test_html_template")


def test_gateway_http():
    """启动真实扫码页（随机端口），请求 / 和 /health"""
    import http.client

    app = gateway.GatewayApp(
        service_name="test-service",
        target_url="http://192.168.1.1:9999",
        gateway_port=0,  # 随机
        lan_ip="192.168.1.1",
    )
    server = threading.Thread(target=app.run, daemon=True)
    # run() 会打印 banner + serve_forever；用真实端口替代
    import socket

    srv = gateway.ThreadingHTTPServer(("127.0.0.1", 0), gateway.GatewayHandler)
    gateway.GatewayHandler.gateway = app
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()

    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/health")
    resp = conn.getresponse()
    assert resp.status == 200
    body = resp.read().decode()
    assert "phone-access-gateway" in body
    print(f"✅ test_gateway_http (port {port})")

    conn.request("GET", "/")
    resp = conn.getresponse()
    assert resp.status == 200
    body = resp.read().decode()
    assert "test-service" in body
    print("✅ test_gateway_index_page")

    srv.shutdown()


if __name__ == "__main__":
    test_detect_lan_ip()
    test_make_qr_data_uri()
    test_html_template()
    test_gateway_http()
    print("\n🎉 phone-access-gateway 4/4 测试通过")
