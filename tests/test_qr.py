"""连接二维码验收测试 — tests/test_qr.py

2026-12 起二维码编码的是**网页版地址**（`http://<ip>:<port>/web/`），不再只是根地址：
扫码应当一步进应用，而不是停在落地页再点一次。

覆盖：
  1. 生成的 PNG 能被解码器**回读**成同一个地址（不是"看起来像二维码"）
  2. SVG 是合法 SVG
  3. 二维码内容**不含任何敏感信息**（无令牌、无密码）
  4. /api/connection 返回当前局域网地址，且与 /api/ping 的 server_ip 一致
  5. /api/qr.png、/api/qr.svg 两个端点可访问、内容类型正确
  6. IP 变化时二维码自动跟着变（不写死）
"""

import os
import sys

import numpy as np
import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

pytest.importorskip('httpx')
from fastapi.testclient import TestClient      # noqa: E402

from backend import qr as qr_mod               # noqa: E402


def _decode_png(png: bytes) -> str:
    """用 OpenCV 的解码器把二维码读出来（相当于"扫一下"）。"""
    import cv2
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    assert img is not None, 'PNG 解不开'
    img = cv2.resize(img, None, fx=3, fy=3, interpolation=cv2.INTER_NEAREST)
    data, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    return data


def test_png_roundtrip_decodes_to_web_url():
    url = qr_mod.web_url()
    assert url.endswith('/web/')
    assert _decode_png(qr_mod.png_bytes()) == url, '二维码内容与网页版地址不一致'


def test_png_dimensions_and_size_sane():
    png = qr_mod.png_bytes()
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    w = int.from_bytes(png[16:20], 'big')
    h = int.from_bytes(png[20:24], 'big')
    assert w == h and w >= 128, f'尺寸异常: {w}x{h}'


def test_svg_is_valid():
    svg = qr_mod.svg_text()
    assert svg.lstrip().startswith('<?xml') or '<svg' in svg
    assert svg.rstrip().endswith('</svg>')
    assert len(svg) > 200


def test_qr_payload_has_no_secrets():
    """二维码会被拍照/截图/转发，绝不能包含令牌或密码。"""
    url = qr_mod.web_url()
    lowered = url.lower()
    for bad in ('token', 'password', 'apikey', 'api_key', 'sk-', 'secret'):
        assert bad not in lowered, f'二维码内容含有敏感字: {bad}'
    assert url.startswith('http://')
    assert url.count('?') == 0, '网页版地址不该带 query'
    assert url.count(':') == 2          # http:// + host:port


def test_custom_host_changes_payload():
    """IP 变了二维码要跟着变 —— 这正是做它的原因。"""
    assert _decode_png(qr_mod.png_bytes('http://10.0.0.5:8000')) == 'http://10.0.0.5:8000'


def test_connection_endpoint_matches_ping():
    from backend.main import app
    client = TestClient(app)
    conn = client.get('/api/connection').json()
    ping = client.get('/api/ping').json()
    assert conn['server_ip'] == ping['server_ip']
    assert conn['url'] == f"http://{ping['server_ip']}:{conn['port']}"
    assert isinstance(conn['all_ips'], list) and conn['all_ips']
    assert conn['web_url'] == conn['url'] + '/web/'


def test_qr_endpoints():
    from backend.main import app
    client = TestClient(app)

    r = client.get('/api/qr.png')
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('image/png')
    assert _decode_png(r.content) == qr_mod.web_url()

    r = client.get('/api/qr.svg')
    assert r.status_code == 200, r.text
    assert 'svg' in r.headers['content-type']
    assert '</svg>' in r.text
