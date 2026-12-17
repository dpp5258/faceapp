"""扫码连接与落地页 — tests/test_connect_link.py

需求：**手机扫二维码就能直接打开网页版，不用手输地址。**

实现：`backend/qr.py` 的 `web_url()` / `payload()` / `is_private_ipv4()`。

## 2026-12 变更

删掉了手机端遗留的深链（`faceapp://connect?...`）与「在 App 中打开」按钮：
手机 App 已归档（tag `mobile-v0.5.0`），没有任何东西响应那个 scheme，
扫码的人点上去只会困惑。现在二维码与落地页都直接指向 `/web/`。

覆盖：
  1. 内网判定读 `fixtures/private_ip_cases.json`（白名单的唯一真源）
  2. `web_url()` 指向 `/web/`，且不含任何凭据
  3. `payload()` 暴露 `web_url`，**不再**出现 `deep_link`
  4. 落地页 `/` 是 HTML，主按钮指向 `/web/`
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
    assert qr.web_url('192.168.1.5', 8000) == 'http://192.168.1.5:8000/web/'


def test_web_url_has_no_trailing_double_slash():
    from backend import qr
    url = qr.web_url('192.168.1.5', 8000)
    assert '//web' not in url.replace('http://', '')
    assert url.endswith('/web/')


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
    assert info['web_url'] == 'http://192.168.1.5:8000/web/'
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
# 4  落地页
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def client():
    pytest.importorskip('httpx')
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app)


@pytest.mark.parametrize('path', ['/web/report/?id=5', '/web/platform/platform.css?v=20261215-1', '/web/island.html'])
def test_platform_files_revalidate_before_reuse(client, path):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-cache'

    cached = client.get(path, headers={'If-None-Match': response.headers['etag']})
    assert cached.status_code == 304
    assert cached.headers['cache-control'] == 'no-cache'


def test_legacy_island_opens_current_scene(client):
    entry = client.get('/web/scene.html?game=apple', follow_redirects=False)
    assert entry.status_code == 307
    assert entry.headers['location'] == '/web/island.html?game=apple'
    assert entry.headers['cache-control'] == 'no-cache'
    island = client.get(entry.headers['location'])
    assert "addMarker('arcade','岛民游戏中心'" in island.text
    assert "addMarker('care',CARE_COTTAGE_NAME" in island.text


def test_landing_page_links_to_web(client, monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    r = client.get('/connect/')
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('text/html')
    body = r.text
    assert 'href="/web/island.html"' in body
    assert '复制地址' in body
    assert 'src="/api/qr.png"' in body
    # 地址仍然显示，手输也能用
    assert '192.168.1.5:8000' in body
    assert 'http://192.168.1.5:8000/web/' in body


def test_landing_page_has_no_dead_deep_link(client, monkeypatch):
    """手机 App 已归档：页面上不能再出现 faceapp:// 与「在 App 中打开」。"""
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    body = client.get('/connect/').text
    assert 'faceapp://' not in body
    assert '在 App 中打开' not in body


def test_landing_page_warns_for_public_host(client, monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '8.8.8.8')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['8.8.8.8'])

    body = client.get('/connect/').text
    assert '可能连不上' in body
    # 连不上也不能把按钮藏掉：手动地址照样给
    assert '8.8.8.8:8000' in body


@pytest.mark.parametrize('mode', [None, 'island', 'professional', 'invalid'])
def test_root_offers_both_versions_even_with_legacy_preference(client, mode):
    if mode:
        client.cookies.set('skinscope_mode', mode)
    entry = client.get('/', follow_redirects=False)
    assert entry.status_code == 200
    assert entry.headers['content-type'].startswith('text/html')
    assert 'no-store' in entry.headers['cache-control']
    assert 'href="/web/"' in entry.text and '专业版' in entry.text
    assert 'href="/web/island.html?arrival=boat"' in entry.text and '小岛版' in entry.text
    assert client.head('/', follow_redirects=False).status_code == 200


def test_fixed_addresses_open_the_requested_version(client):
    assert 'data-page="home"' in client.get('/web/').text
    assert 'data-page="detect"' in client.get('/web/detect/').text
    assert 'data-switch-mode="professional"' in client.get('/web/island.html').text


@pytest.mark.parametrize('query', ['office=1', 'clinic=records&record=89', 'care=plan'])
def test_island_deep_links_keep_their_parameters(client, query):
    response = client.head('/?' + query, follow_redirects=False)
    assert response.status_code == 307
    assert response.headers['location'] == '/web/island.html?' + query


def test_connect_explains_loopback_only_listener(monkeypatch):
    from backend import qr
    from backend.main import app
    from fastapi.testclient import TestClient

    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, 'lan_listening', lambda host, port: False)
    response = TestClient(app, base_url='http://127.0.0.1:8000').get('/connect')
    assert '局域网地址未接通' in response.text
    assert 'src="/api/qr.png"' not in response.text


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
    assert payload['web_url'] == payload['url'] + '/web/'
