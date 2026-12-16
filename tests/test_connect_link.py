"""扫码连接与落地页 — tests/test_connect_link.py

需求：**手机扫二维码就能直接打开网页版，不用手输地址。**

实现：`backend/qr.py` 的 `web_url()` / `payload()` / `is_private_ipv4()`。

## 2026-12 变更

删掉了手机端遗留的深链（`faceapp://connect?...`）与「在 App 中打开」按钮：
手机 App 已归档（tag `mobile-v0.5.0`），没有任何东西响应那个 scheme，
扫码的人点上去只会困惑。现在二维码与落地页都直接指向 `/`。

覆盖：
  1. 内网判定读 `fixtures/private_ip_cases.json`（白名单的唯一真源）
  2. `web_url()` 指向 `/`，且不含任何凭据
  3. `payload()` 暴露 `web_url`，**不再**出现 `deep_link`
  4. 根地址直接进入 `/`，`/connect` 保留连接信息和网页版入口
  5. `/api/connection` 与 `/api/ping` 报的地址一致
"""

import json
import os
import sys

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

CASES_PATH = os.path.join(BASE_DIR, 'tests', 'fixtures', 'private_ip_cases.json')


@pytest.fixture(scope='module')
def cases():
    with open(CASES_PATH, encoding='utf-8') as f:
        return json.load(f)


# ══════════════════════════════════════════════════════════
# 1  内外网判定（用例表驱动）
# ══════════════════════════════════════════════════════════
def test_private_ipv4_accepts_lan_ranges(cases):
    from backend import qr
    for host in cases['accept']:
        assert qr.is_private_ipv4(host) is True, f'应当接受内网地址: {host!r}'


def test_private_ipv4_rejects_public_and_garbage(cases):
    from backend import qr
    for host in cases['reject']:
        assert qr.is_private_ipv4(host) is False, f'应当拒绝: {host!r}'


# ══════════════════════════════════════════════════════════
# 2  网页版地址
# ══════════════════════════════════════════════════════════
def test_web_url_shape():
    from backend import qr
    assert qr.web_url('192.168.1.5', 8000) == 'http://192.168.1.5:8000/'


def test_web_url_has_no_trailing_double_slash():
    from backend import qr
    url = qr.web_url('192.168.1.5', 8000)
    assert '//' not in url.replace('http://', '')
    assert url.endswith('/')


def test_web_url_carries_no_credentials():
    """二维码会被相机、剪贴板、日志看到 —— 绝不允许带任何凭据。"""
    from backend import qr
    url = qr.web_url('192.168.1.5', 8000).lower()
    for bad in ('token', 'password', 'passwd', 'api_key', 'apikey',
                'secret', 'sk-', 'pwd', 'auth'):
        assert bad not in url, f'地址里出现了敏感字段: {bad}'
    assert url.count('?') == 0, '网页版地址不该带 query'


# ══════════════════════════════════════════════════════════
# 3  payload
# ══════════════════════════════════════════════════════════
def test_payload_exposes_web_url_for_lan_host(monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    info = qr.payload()
    assert info['web_url'] == 'http://192.168.1.5:8000/'
    assert info['url'] == 'http://192.168.1.5:8000'
    assert info['reachable'] is True
    assert '网页版' in info['hint']


def test_payload_warns_when_host_not_private(monkeypatch):
    """只有公网地址时手机连不上，要如实提示，而不是给一个点了没反应的按钮。"""
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '8.8.8.8')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['8.8.8.8'])

    info = qr.payload()
    assert info['reachable'] is False
    assert '可能连不上' in info['hint']


def test_payload_has_no_deep_link_fields(monkeypatch):
    """深链整块已删：留着字段会让人以为手机端还在。"""
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    info = qr.payload()
    assert 'deep_link' not in info
    assert 'deep_linkable' not in info


# ══════════════════════════════════════════════════════════
# 4  首页入口和连接信息页
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def client():
    pytest.importorskip('httpx')
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app)


@pytest.mark.parametrize('query', ['', '?clinic=records&record=89', '?care=plan'])
def test_root_serves_island_without_redirect(client, query):
    page = client.get('/' + query, follow_redirects=False)
    assert page.status_code == 200
    assert 'location' not in page.headers
    assert 'id="storybook-island"' in page.text
    assert '<base href="/web/">' in page.text
    assert client.get('/web/').content == page.content.replace(b'<base href="/web/">', b'', 1)
    assert client.head('/' + query).status_code == 200


def test_connect_page_links_to_web(client, monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    r = client.get('/connect')
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('text/html')
    body = r.text
    assert 'href="/"' in body
    assert 'href="/api/qr.png"' in body
    assert '返回肌肤小岛' in body
    assert '复制地址' in body
    assert 'src="/api/qr.png"' in body
    # 地址仍然显示，手输也能用
    assert '192.168.1.5:8000' in body
    assert 'http://192.168.1.5:8000/' in body


def test_connect_page_has_no_dead_deep_link(client, monkeypatch):
    """手机 App 已归档：页面上不能再出现 faceapp:// 与「在 App 中打开」。"""
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    body = client.get('/connect').text
    assert 'faceapp://' not in body
    assert '在 App 中打开' not in body


def test_local_only_host_explains_why_scanning_is_unavailable(monkeypatch):
    from backend import qr
    from backend.main import app
    from fastapi.testclient import TestClient
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, 'lan_listening', lambda host, port: False)
    page = TestClient(app, base_url='http://127.0.0.1:8000').get('/connect')
    assert '局域网地址未接通' in page.text
    assert 'src="/api/qr.png"' not in page.text
    assert 'http://192.168.1.5:8000/' in page.text


def test_connect_page_warns_for_public_host(client, monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '8.8.8.8')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['8.8.8.8'])

    body = client.get('/connect').text
    assert '可能连不上' in body
    # 连不上也不能把按钮藏掉：手动地址照样给
    assert '8.8.8.8:8000' in body


# ══════════════════════════════════════════════════════════
# 5  两个接口不能各说各话
# ══════════════════════════════════════════════════════════
def test_connection_endpoint_agrees_with_ping(client):
    """`/api/connection` 走 `qr.current_host()`，`/api/ping` 走
    `system._primary_lan_ip()`，两者最终都落到真实网卡地址上 ——
    这里**不** monkeypatch，验证的正是"真实环境下也一致"。
    """
    payload = client.get('/api/connection').json()
    ping = client.get('/api/ping').json()
    assert payload['server_ip'] == ping['server_ip']
    assert payload['url'] == f"http://{payload['server_ip']}:{payload['port']}"
    assert payload['web_url'] == payload['url'] + '/'
