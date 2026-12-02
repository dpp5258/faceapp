"""扫码直连（深链自动填入）验收测试 — tests/test_connect_link.py

需求：**扫二维码后不用手输地址，App 自动填好。**

实现拆成两半，各自可测：
  · 电脑端 `backend/qr.py`：`is_private_ipv4()` / `deep_link()` / `payload()`
  · 手机端 `mobile/lib/core/connect_link.dart`：同样的白名单 + 解析规则

覆盖：
  1. 内外网判定与 Dart 侧**用同一份用例表**（跨语言防漂移）
  2. 深链格式正确，且不含任何凭据
  3. `payload()` 在公网地址下**不**给出深链（给了也打不开）
  4. 落地页 `/` 里确实带上了「在 App 中打开」按钮
  5. `/` 是 HTML 落地页，不是被重复定义覆盖掉的 JSON（历史上踩过）
  6. 落地的 hint 不再承诺做不到的事
"""

import json
import os
import sys

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

CASES_PATH = os.path.join(BASE_DIR, 'tests', 'fixtures', 'private_ip_cases.json')
DART_PATH = os.path.join(BASE_DIR, 'mobile', 'lib', 'core', 'connect_link.dart')


@pytest.fixture(scope='module')
def cases():
    with open(CASES_PATH, encoding='utf-8') as f:
        return json.load(f)


# ══════════════════════════════════════════════════════════
# 1  内外网判定（与 Dart 共用用例表）
# ══════════════════════════════════════════════════════════
def test_private_ipv4_accepts_lan_ranges(cases):
    from backend import qr
    for host in cases['accept']:
        assert qr.is_private_ipv4(host) is True, f'应当接受内网地址: {host!r}'


def test_private_ipv4_rejects_public_and_garbage(cases):
    from backend import qr
    for host in cases['reject']:
        assert qr.is_private_ipv4(host) is False, f'应当拒绝: {host!r}'


def test_dart_side_shares_the_same_case_table():
    """确认 Dart 侧真的在读同一份用例表，而不是自己抄了一组数字。

    如果哪天有人把 Dart 测试改成内联列表，这个断言会红 —— 那正是漂移的开始。
    """
    assert os.path.exists(DART_PATH), 'Dart 侧 connect_link.dart 不见了'
    dart_test = os.path.join(BASE_DIR, 'mobile', 'test', 'connect_link_test.dart')
    assert os.path.exists(dart_test), 'Dart 侧测试文件不见了'

    with open(dart_test, encoding='utf-8') as f:
        source = f.read()
    assert 'private_ip_cases.json' in source, (
        'Dart 测试必须读取 tests/fixtures/private_ip_cases.json，'
        '否则两边白名单会各自漂移')


# ══════════════════════════════════════════════════════════
# 2  深链格式
# ══════════════════════════════════════════════════════════
def test_deep_link_format():
    from backend import qr
    link = qr.deep_link('192.168.1.5', 8000)
    assert link == 'faceapp://connect?host=192.168.1.5&port=8000'


def test_deep_link_carries_no_credentials():
    """深链会被浏览器、剪贴板、日志看到 —— 绝不允许带任何凭据。"""
    from backend import qr
    link = qr.deep_link('192.168.1.5', 8000).lower()
    for bad in ('token', 'password', 'passwd', 'api_key', 'apikey',
                'secret', 'sk-', 'pwd', 'auth'):
        assert bad not in link, f'深链里出现了敏感字段: {bad}'
    # 只允许 scheme + host + 两个 query 参数
    assert link.count('?') == 1 and link.count('&') == 1


def test_deep_link_rejects_nothing_itself_but_flags_public_hosts():
    """`deep_link()` 不做校验（纯拼接），校验发生在 `payload()`。

    这样职责清楚：拼格式的一处、判可用的另一处。
    """
    from backend import qr
    assert qr.deep_link('8.8.8.8', 8000) == 'faceapp://connect?host=8.8.8.8&port=8000'


# ══════════════════════════════════════════════════════════
# 3  payload 的可连性判断
# ══════════════════════════════════════════════════════════
def test_payload_exposes_deep_link_for_lan_host(monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    info = qr.payload()
    assert info['deep_linkable'] is True
    assert info['deep_link'] == 'faceapp://connect?host=192.168.1.5&port=8000'
    assert '自动填' in info['hint']


def test_payload_omits_deep_link_for_public_host(monkeypatch):
    """公网地址下有按钮也打不开（Dart 侧会拒），所以干脆不给。"""
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '8.8.8.8')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['8.8.8.8'])

    info = qr.payload()
    assert info['deep_linkable'] is False
    assert info['deep_link'] is None
    assert '手动' in info['hint']


def test_hint_does_not_overpromise(monkeypatch):
    """曾经的文案写「扫描二维码可自动填入地址」—— 当时 App 根本没有扫码能力。

    现在要么真的能自动填入，要么就明说需要手动。
    """
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    hint = qr.payload()['hint']
    assert '扫描二维码可自动填入地址' not in hint, '旧文案承诺了不存在的能力'
    # 现在承诺的是"扫码后点按钮"，这件事真的做到了
    assert '在 App 中打开' in hint


# ══════════════════════════════════════════════════════════
# 4~5  落地页
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def client():
    pytest.importorskip('httpx')
    from fastapi.testclient import TestClient
    from backend.main import app
    return TestClient(app)


def test_landing_page_has_open_in_app_button(client, monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '192.168.1.5')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['192.168.1.5'])

    r = client.get('/')
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('text/html')
    body = r.text
    assert 'faceapp://connect?host=192.168.1.5&amp;port=8000' in body or \
           'faceapp://connect?host=192.168.1.5&port=8000' in body
    assert '在 App 中打开' in body
    # 地址仍然显示，没装 App 也能手填
    assert '192.168.1.5:8000' in body


def test_landing_page_without_deep_link_says_manual(client, monkeypatch):
    from backend import qr
    monkeypatch.setattr(qr, 'current_host', lambda: '8.8.8.8')
    monkeypatch.setattr(qr, '_all_ipv4', lambda: ['8.8.8.8'])

    body = client.get('/').text
    assert 'faceapp://' not in body
    assert '手动填写' in body


def test_root_is_html_not_json(client):
    """`backend/main.py` 里曾同时定义了两个 `@app.get("/")`，
    后注册的那个（返回 JSON）按 FastAPI 的匹配顺序永远不可达。
    这里守住「/ 是给人看的落地页」这件事，防止有人再把 JSON 版加回来。
    """
    r = client.get('/')
    assert r.headers['content-type'].startswith('text/html')
    assert body_has_html(r.text)
    # 机器可读的连接信息应该去 /api/connection
    r2 = client.get('/api/connection')
    assert r2.status_code == 200
    assert 'deep_link' in r2.json()


def body_has_html(text):
    return '<!doctype html' in text.lower()


def test_connection_endpoint_agrees_with_payload(client):
    """两个接口不能各说各话：二维码/深链里的地址必须和心跳报的一致。

    这里**不** monkeypatch —— `/api/connection` 走 `qr.current_host()`，
    `/api/ping` 走 `system._primary_lan_ip()`，两者最终都落到真实的网卡地址上，
    这里要验证的正是"真实环境下也一致"。
    """
    payload = client.get('/api/connection').json()
    ping = client.get('/api/ping').json()
    assert payload['server_ip'] == ping['server_ip']
    assert payload['url'] == f"http://{payload['server_ip']}:{payload['port']}"

    from backend import qr
    if qr.is_private_ipv4(payload['server_ip']):
        assert payload['deep_linkable'] is True
        assert payload['deep_link'] == (
            f"faceapp://connect?host={payload['server_ip']}&port={payload['port']}")
    else:
        # 公网地址下不给按钮（Dart 侧会拒），但地址本身照常显示
        assert payload['deep_linkable'] is False
        assert payload['deep_link'] is None
