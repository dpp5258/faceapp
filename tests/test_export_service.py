"""JSON 导出验收测试 — tests/test_export_service.py

P5-4 的「JSON 导出」。备份/恢复早在 P1 就做完了，这里补的是另一半。

覆盖：
  1. 凭据绝不外泄（password / face_vector / token_version）
  2. 只导出调用者自己的数据（越权防线）
  3. 结构：分值分组、region_metrics 解析、趋势、审计日志
  4. `include_demo` 开关与「不静默丢数据」的计数
  5. 日志上限与 `logs_truncated`
  6. 中文可读（ensure_ascii=False）、文件名安全
  7. HTTP 接口：401 / 200 / 下载头 / 审计留痕
"""

import json
import os
import re
import sys

import pytest

from conftest import BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

from scripts import create_tables           # noqa: E402
from models import db                       # noqa: E402
from services import export_service         # noqa: E402


# ══════════════════════════════════════════════════════════
# 装置
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def env(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'export.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    # alice 有 2 条真实 + 1 条演示；bob 有 1 条（用于越权检查）
    db.execute("INSERT INTO users (id, username, password, phone, role, status) "
               "VALUES (1, 'alice', 'pbkdf2_sha256$1$xx$yy', '13800000001', "
               "'user', 'approved')")
    db.execute("INSERT INTO users (id, username, password, phone, role, status) "
               "VALUES (2, 'bob', 'pbkdf2_sha256$1$zz$ww', NULL, 'user', 'approved')")
    db.execute("UPDATE users SET face_vector = '0.1,0.2,0.3' WHERE id = 1")

    region = json.dumps({'forehead': {'acne_raw': 1.5}, 'left_cheek': {'acne_raw': 2.5}})
    for uid, demo, score, name in (
            (1, 0, 70.5, 'a1'), (1, 0, 72.0, 'a2'), (1, 1, 50.0, 'a_demo'),
            (2, 0, 88.0, 'b1')):
        db.execute(
            'INSERT INTO assessments (user_id, beauty_score, skin_score, skin_type, '
            ' suggestion, image_path, create_time, acne_score, pore_score, '
            ' redness_score, uniform_score, region_metrics, capture_source, '
            ' algorithm_version, quality_flag, data_status, is_demo, frame_count, '
            ' analysis_edge, image_width, image_height) '
            "VALUES (?, ?, ?, '干性', '多喝水', ?, ?, 1.1, 22.0, 3.3, 44.0, ?, "
            "'single', 'cv-1.4.0', 'ok', 'ok', ?, 1, 1200, 900, 1600)",
            (uid, score, score, f'uploads/{name}.jpg',
             f'2026-12-0{1 + demo}T10:00:0{uid}', region, demo))

    db.execute("INSERT INTO security_logs (user_id, log_type, details) "
               "VALUES (1, 'login', '用户登录: alice')")
    db.execute("INSERT INTO security_logs (user_id, log_type, details) "
               "VALUES (2, 'login', '用户登录: bob')")

    return {'db_path': db_path}


# ══════════════════════════════════════════════════════════
# 1  凭据绝不外泄
# ══════════════════════════════════════════════════════════
def test_export_has_no_credentials(env):
    payload = export_service.export_user(1)
    text = export_service.to_json_text(payload)

    for bad in ('password', 'face_vector', 'token_version',
                'pbkdf2_sha256', '0.1,0.2,0.3'):
        assert bad not in text, f'导出内容里出现了 {bad}'

    # 结构性检查（不只看文本，防止某个键名换了写法）
    assert 'password' not in payload['user']
    assert 'face_vector' not in payload['user']


def test_scrub_removes_nested_forbidden_fields():
    """递归剔除：连嵌套在列表里的字典也要删干净。"""
    dirty = {
        'user': {'username': 'x', 'password': 'secret'},
        'list': [{'face_vector': '1,2,3', 'ok': 1}, {'Token_Version': 9, 'ok': 2}],
        'keep': 'yes',
    }
    clean = export_service._scrub(dirty)
    text = json.dumps(clean, ensure_ascii=False)
    assert 'secret' not in text
    assert 'face_vector' not in text
    assert 'Token_Version' not in text
    assert clean['keep'] == 'yes'
    assert clean['list'][0]['ok'] == 1


# ══════════════════════════════════════════════════════════
# 2  只导出自己的数据
# ══════════════════════════════════════════════════════════
def test_export_only_contains_own_records(env):
    alice = export_service.export_user(1)
    bob = export_service.export_user(2)

    alice_images = {a['image']['path'] for a in alice['assessments']}
    bob_images = {b['image']['path'] for b in bob['assessments']}

    assert alice_images == {'uploads/a1.jpg', 'uploads/a2.jpg', 'uploads/a_demo.jpg'}
    assert bob_images == {'uploads/b1.jpg'}
    assert not (alice_images & bob_images)

    assert all(l['details'].endswith('alice') for l in alice['security_logs'])
    assert all(l['details'].endswith('bob') for l in bob['security_logs'])


def test_missing_user_returns_none(env):
    assert export_service.export_user(999) is None


# ══════════════════════════════════════════════════════════
# 3  结构
# ══════════════════════════════════════════════════════════
def test_schema_and_sections(env):
    payload = export_service.export_user(1)

    assert payload['schema'] == 'faceapp.export'
    assert payload['schema_version'] == 1
    assert payload['exported_at']
    assert payload['generated_by']['algorithm_version']

    for section in ('user', 'counts', 'trend', 'assessments', 'security_logs', 'notes'):
        assert section in payload, f'缺少 {section}'

    assert payload['trend']['status'] in {
        'ok', 'empty', 'no_eligible', 'insufficient_data', 'window_too_narrow'}


def test_assessment_is_shaped_with_parsed_region_metrics(env):
    payload = export_service.export_user(1)
    record = payload['assessments'][0]

    assert set(record['scores']) == {'skin', 'acne', 'pore', 'redness', 'uniform'}
    assert record['scores']['skin'] == 70.5
    # region_metrics 从 TEXT 解析成对象
    assert isinstance(record['region_metrics'], dict)
    assert record['region_metrics']['forehead']['acne_raw'] == 1.5
    # 趋势口径字段齐全
    for key in ('algorithm_version', 'capture_source', 'frame_count',
                'analysis_edge', 'quality_flag'):
        assert key in record
    assert record['image']['width'] == 900


def test_records_are_chronological(env):
    payload = export_service.export_user(1)
    times = [a['create_time'] for a in payload['assessments']]
    assert times == sorted(times), '记录应按时间升序，便于人读'


def test_broken_region_metrics_does_not_crash(env):
    db.execute("UPDATE assessments SET region_metrics = 'not-json' WHERE id = 1")
    payload = export_service.export_user(1)
    assert payload is not None
    assert '_unparsed' in payload['assessments'][0]['region_metrics']


# ══════════════════════════════════════════════════════════
# 4  演示数据不静默丢弃
# ══════════════════════════════════════════════════════════
def test_include_demo_defaults_to_true_and_is_counted(env):
    payload = export_service.export_user(1)
    counts = payload['counts']

    assert counts['assessments_in_file'] == 3
    assert counts['demo_records'] == 1
    assert counts['assessments_total_in_db'] == 3


def test_include_demo_false_excludes_but_reports_total(env):
    payload = export_service.export_user(1, include_demo=False)
    counts = payload['counts']

    assert counts['assessments_in_file'] == 2
    assert counts['demo_records'] == 0
    # 关键：被排除的条数仍能从 total 看出来，不是"悄悄少了几条"
    assert counts['assessments_total_in_db'] == 3


# ══════════════════════════════════════════════════════════
# 5  日志上限
# ══════════════════════════════════════════════════════════
def test_log_limit_and_truncation_flag(env):
    for i in range(5):
        db.execute("INSERT INTO security_logs (user_id, log_type, details) "
                   "VALUES (1, 'login', ?)", (f'第{i}次',))

    payload = export_service.export_user(1, log_limit=3)
    counts = payload['counts']
    assert counts['security_logs_in_file'] == 3
    assert counts['security_logs_total_in_db'] == 6
    assert counts['logs_truncated'] is True

    full = export_service.export_user(1, log_limit=100)
    assert full['counts']['logs_truncated'] is False


# ══════════════════════════════════════════════════════════
# 6  序列化与文件名
# ══════════════════════════════════════════════════════════
def test_json_text_is_human_readable_utf8(env):
    payload = export_service.export_user(1)
    text = export_service.to_json_text(payload)

    assert '干性' in text, '中文不应该被转义成 \\uXXXX'
    assert json.loads(text)['schema'] == 'faceapp.export'


def test_filename_is_filesystem_safe(env):
    payload = export_service.export_user(1)
    name = export_service.filename_for(payload)

    # faceapp-<用户名>-<导出时间 14 位>.json
    assert re.fullmatch(r'faceapp-alice-\d{14}\.json', name), name
    assert '/' not in name and '\\' not in name
    # 时间戳取自 exported_at
    stamp = re.sub(r'[^0-9]', '', payload['exported_at'])[:14]
    assert stamp in name


def test_filename_falls_back_when_username_is_not_ascii(env):
    """中文用户名不能直接进文件名（Windows 上还可能撞保留字符）。"""
    db.execute("UPDATE users SET username = '张三/李四' WHERE id = 1")
    payload = export_service.export_user(1)
    name = export_service.filename_for(payload)

    assert name.startswith('faceapp-user1-')
    assert name.endswith('.json')
    assert '/' not in name
    assert all(ord(c) < 128 for c in name), '文件名必须是纯 ASCII'


def test_exported_payload_is_fully_json_serializable(env):
    payload = export_service.export_user(1)
    # default=str 兜底；这里确认没有奇怪对象漏过
    json.dumps(payload)


# ══════════════════════════════════════════════════════════
# 7  HTTP 接口
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def api(env, monkeypatch):
    pytest.importorskip('httpx')
    from fastapi.testclient import TestClient
    from services import auth_service

    auth_service.reset_tokens()
    from backend.main import app
    return TestClient(app)


def _token(api, user_id):
    from services import auth_service
    return auth_service.issue_token(user_id)


def test_export_requires_auth(api):
    r = api.get('/api/export')
    assert r.status_code == 401


def test_export_returns_own_data_only(api):
    tok = _token(api, 1)
    r = api.get('/api/export', headers={'Authorization': f'Bearer {tok}'})
    assert r.status_code == 200, r.text

    body = r.json()
    assert body['user']['username'] == 'alice'
    paths = {a['image']['path'] for a in body['assessments']}
    assert 'uploads/b1.jpg' not in paths, '不能导出别人的记录'


def test_export_download_has_attachment_header(api):
    tok = _token(api, 1)
    r = api.get('/api/export?download=1',
                headers={'Authorization': f'Bearer {tok}'})
    assert r.status_code == 200
    cd = r.headers['content-disposition']
    assert cd.startswith('attachment;')
    assert '.json' in cd
    assert 'no-store' in r.headers.get('cache-control', '')

    # 返回体本身仍是合法 JSON
    assert json.loads(r.content.decode('utf-8'))['schema'] == 'faceapp.export'


def test_export_api_leaks_no_credentials(api):
    tok = _token(api, 1)
    r = api.get('/api/export?download=1',
                headers={'Authorization': f'Bearer {tok}'})
    text = r.content.decode('utf-8')
    for bad in ('password', 'face_vector', 'token_version', 'pbkdf2_sha256'):
        assert bad not in text


def test_export_is_audited(api):
    tok = _token(api, 1)
    api.get('/api/export', headers={'Authorization': f'Bearer {tok}'})

    rows = db.query("SELECT log_type, details FROM security_logs "
                    "WHERE user_id = 1 AND log_type = 'export'")
    assert rows, '导出是敏感动作，必须留审计'
    assert '导出数据' in rows[0]['details']


def test_export_include_demo_query(api):
    tok = _token(api, 1)
    r = api.get('/api/export?include_demo=0',
                headers={'Authorization': f'Bearer {tok}'})
    assert r.status_code == 200
    assert r.json()['counts']['assessments_in_file'] == 2
