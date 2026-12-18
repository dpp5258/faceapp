"""Account ownership and persistence for the skin profile and care diary."""

import json

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from models import db
from scripts import create_tables
from services import auth_service


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    path = str(tmp_path / 'care.db')
    create_tables.create_all(path)
    monkeypatch.setattr(db, 'DB_PATH', path)
    client = TestClient(app)
    users = []
    for username in ('alice', 'bob'):
        auth_service.register(username, 'test-password')
        response = client.post('/api/user/login', json={'username': username, 'password': 'test-password'})
        users.append({'Authorization': 'Bearer ' + response.json()['token']})
    return client, *users


def test_profile_and_diary_are_private_and_persist(accounts):
    client, alice, bob = accounts
    assert client.get('/api/care', headers=alice).json()['profile'] == {'type': '未填写', 'concerns': []}
    profile = {'type': '混合性', 'concerns': ['泛红']}
    assert client.put('/api/care/profile', headers=alice, json=profile).json() == profile
    assert client.get('/api/care/profile').status_code == 401
    assert client.get('/api/care/profile', headers=bob).json() == {'type': '未填写', 'concerns': []}
    diary = {'feelings': ['紧绷'], 'note': '  晚间小记  ', 'request_id': 'test-write-1'}
    first = client.post('/api/care/diary', headers=alice, json=diary).json()
    assert first['note'] == '晚间小记'
    assert client.post('/api/care/diary', headers=alice, json=diary).json()['id'] == first['id']
    other = client.get('/api/care', headers=bob).json()
    assert other['profile']['type'] == '未填写'
    assert other['entries'] == []
    assert other['count'] == 0
    response = TestClient(app).get('/api/care', headers=alice)
    assert response.headers['Cache-Control'] == 'no-store'
    second = response.json()
    assert second['profile'] == profile
    assert second['entries'] == [first]
    assert second['count'] == 1
    response = client.get('/api/care/profile', headers=alice)
    assert response.headers['Cache-Control'] == 'no-store'
    assert response.json() == profile


def test_care_validates_input_and_upgrades_existing_database(accounts):
    client, alice, _ = accounts
    with db.tx() as cursor:
        cursor.execute('DROP TABLE IF EXISTS care_diary_images')
        cursor.execute('DROP TABLE IF EXISTS skin_profiles')
        cursor.execute('DROP TABLE IF EXISTS care_diary')
    assert client.get('/api/care').status_code == 401
    assert client.get('/api/care', headers=alice).json()['entries'] == []
    assert client.put('/api/care/profile', headers=alice, json={'type': 'invalid'}).status_code == 422
    assert client.post('/api/care/diary', headers=alice, json={
        'note': ' ', 'request_id': 'test-empty',
    }).status_code == 422
    for n in range(2):
        assert client.post('/api/care/diary', headers=alice, json={
            'note': str(n), 'request_id': f'test-page-{n}',
        }).status_code == 200
    recent = client.get('/api/care?limit=1', headers=alice).json()
    assert recent['entries'][0]['note'] == '1'
    older = client.get(f"/api/care?limit=1&before={recent['next_before']}", headers=alice).json()
    assert older['entries'][0]['note'] == '0'
    assert older['next_before'] is None


def test_platform_and_cottage_share_existing_and_new_entries(accounts):
    client, alice, bob = accounts
    user_id = db.query_one("SELECT id FROM users WHERE username = 'alice'")['id']
    with db.tx() as cursor:
        cursor.execute(db.CARE_ENTRY_DDL)
        cursor.execute(
            'INSERT INTO care_entries (user_id, created_at, feelings, note) VALUES (?, ?, ?, ?)',
            (user_id, '2026-12-01 19:00:00', '[]', '既有日记'),
        )
    cottage = client.get('/api/care', headers=alice).json()
    platform = client.get('/api/user/care', headers=alice).json()
    assert cottage['entries'] == platform['entries']
    assert cottage['entries'][0]['created_at'] == '2026-12-01 19:00:00'
    assert cottage['entries'][0]['note'] == '既有日记'

    assert client.post('/api/user/care/diary', headers=alice, json={'note': '主站日记'}).status_code == 201
    assert client.post('/api/care/diary', headers=alice, json={
        'note': '小岛日记', 'request_id': 'test-cottage-shared',
    }).status_code == 200

    for url in ('/api/care', '/api/user/care'):
        entries = client.get(url, headers=alice).json()['entries']
        assert [entry['note'] for entry in entries] == ['小岛日记', '主站日记', '既有日记']
        assert client.get(url, headers=bob).json()['entries'] == []
    assert db.query_one('SELECT COUNT(*) AS total FROM care_entries')['total'] == 1


def test_diary_local_photo_is_private_and_normalized(accounts):
    client, alice, bob = accounts
    ok, raw = cv2.imencode('.png', np.zeros((48, 64, 3), dtype=np.uint8))
    assert ok
    data = {'payload': json.dumps({'request_id': 'photo-test'})}
    files = {'image': ('test.png', raw.tobytes(), 'image/png')}
    response = client.post('/api/care/diary/with-image', data=data, files=files, headers=alice)
    assert response.status_code == 200
    entry = response.json()
    assert entry['image'] == {'source': 'upload', 'assessment_id': None}
    assert client.post('/api/care/diary/with-image', data=data, files=files, headers=alice).json()['id'] == entry['id']
    url = f"/api/care/diary/{entry['id']}/image"
    photo = client.get(url, headers=alice)
    assert photo.headers['Content-Type'] == 'image/jpeg'
    assert photo.headers['Cache-Control'] == 'private, no-store'
    assert photo.content.startswith(b'\xff\xd8')
    assert client.get(url, headers=bob).status_code == 404
    assert client.post('/api/care/diary/with-image', data=data, files={
        'image': ('bad.png', b'not a picture', 'image/png'),
    }, headers=alice).status_code == 422


def test_diary_report_link_checks_ownership_and_survives_report_deletion(accounts):
    client, alice, bob = accounts
    user_id = db.query_one("SELECT id FROM users WHERE username = 'alice'")['id']
    assessment_id = db.execute('INSERT INTO assessments (user_id, image_path) VALUES (?, ?)',
                               (user_id, 'uploads/example.jpg'))
    payload = {'assessment_id': assessment_id, 'request_id': 'link-test', 'note': '检测当天'}
    assert client.post('/api/care/diary', json=payload, headers=bob).status_code == 404
    entry = client.post('/api/care/diary', json=payload, headers=alice).json()
    assert entry['image'] == {'source': 'assessment', 'assessment_id': assessment_id}
    db.execute('DELETE FROM assessments WHERE id = ?', (assessment_id,))
    after = client.get('/api/care', headers=alice).json()['entries'][0]
    assert after['note'] == '检测当天'
    assert after['image'] == {'source': 'assessment', 'assessment_id': None}


def test_weekly_plan_saves_tasks_and_restricts_access(accounts):
    client, alice, bob = accounts
    week = '2026-12-14'
    payload = {'week_start': week, 'text': '记录晚间的皮肤感受', 'request_id': 'task-1'}
    assert client.get(f'/api/care/plan?week_start={week}').status_code == 401
    result = client.post('/api/care/plan', headers=alice, json=payload)
    assert result.status_code == 200
    task = result.json()
    assert task['completed'] is False
    assert client.post('/api/care/plan', headers=alice, json=payload).json()['id'] == task['id']
    assert client.post('/api/care/plan', headers=alice, json={**payload, 'text': '不同事项'}).status_code == 409
    url = f"/api/care/plan/{task['id']}"
    update = {'completed': True, 'note': '已记录'}
    assert client.put(url, headers=bob, json=update).status_code == 404
    assert client.put(url, headers=alice, json=update).json()['completed'] is True
    assert client.get(f'/api/care/plan?week_start={week}', headers=bob).json()['items'] == []
    saved = TestClient(app).get(f'/api/care/plan?week_start={week}', headers=alice).json()['items']
    assert len(saved) == 1
    assert saved[0]['completed'] is True and saved[0]['note'] == '已记录'
    assert client.get('/api/care/plan?week_start=2026-12-21', headers=alice).json()['items'] == []
    assert client.get('/api/care/plan?week_start=2026-12-15', headers=alice).status_code == 422
    assert client.post('/api/care/plan', headers=alice, json={**payload, 'text': '  '}).status_code == 422


def test_weekly_plan_can_reference_own_advice(accounts):
    client, alice, bob = accounts
    user_id = db.query_one("SELECT id FROM users WHERE username = 'alice'")['id']
    report_id = db.execute('INSERT INTO assessments (user_id, suggestion) VALUES (?, ?)',
                           (user_id, '- 写下当天的护理感受'))
    payload = {'week_start': '2026-12-14', 'text': '晚间写一条护理日记',
               'request_id': 'from-advice', 'assessment_id': report_id}
    assert client.post('/api/care/plan', headers=bob, json=payload).status_code == 404
    task = client.post('/api/care/plan', headers=alice, json=payload).json()
    assert task['assessment_id'] == report_id
    db.execute('DELETE FROM assessments WHERE id = ?', (report_id,))
    saved = client.get('/api/care/plan?week_start=2026-12-14', headers=alice).json()['items'][0]
    assert saved['id'] == task['id'] and saved['assessment_id'] is None
    assert saved['text'] == payload['text']


def test_history_lists_own_weeks_and_copies_task_once(accounts):
    client, alice, bob = accounts
    old_week, current_week = '2026-12-07', '2026-12-14'
    user_id = db.query_one("SELECT id FROM users WHERE username = 'alice'")['id']
    report_id = db.execute('INSERT INTO assessments (user_id, suggestion) VALUES (?, ?)',
                           (user_id, '记录晚间护理'))
    original = client.post('/api/care/plan', headers=alice, json={
        'week_start': old_week, 'text': '记录晚间护理', 'request_id': 'last-week', 'assessment_id': report_id,
    }).json()
    task_id = original['id']
    client.put(f'/api/care/plan/{task_id}', headers=alice, json={'completed': True, 'note': '按时完成'})

    weeks = '/api/care/plan/weeks?before=' + current_week
    assert client.get(weeks, headers=alice).json()['weeks'] == [old_week]
    assert client.get(weeks, headers=bob).json()['weeks'] == []
    copy = f'/api/care/plan/{task_id}/copy'
    assert client.post(copy, headers=bob, json={'week_start': current_week}).status_code == 404
    assert client.post(copy, headers=alice, json={'week_start': old_week}).status_code == 422
    first = client.post(copy, headers=alice, json={'week_start': current_week}).json()
    assert first['created'] is True
    assert first['task']['text'] == original['text'] and first['task']['assessment_id'] == report_id
    assert first['task']['completed'] is False and first['task']['note'] == ''
    client.put(f"/api/care/plan/{first['task']['id']}", headers=alice,
               json={'completed': True, 'note': '新一周的备注'})
    second = client.post(copy, headers=alice, json={'week_start': current_week}).json()
    assert second['created'] is False and second['task']['id'] == first['task']['id']
    assert second['task']['completed'] is True and second['task']['note'] == '新一周的备注'
    old_tasks = client.get('/api/care/plan?week_start=' + old_week, headers=alice).json()['items']
    assert old_tasks[0]['completed'] is True and old_tasks[0]['note'] == '按时完成'


def test_mixed_diary_formats_use_time_for_paging_stats_and_export(accounts):
    from services import export_service, office_service

    client, alice, bob = accounts
    uid = db.query_one("SELECT id FROM users WHERE username='alice'")['id']
    with db.tx() as cur:
        # 先写小岛记录，再补入主站旧记录，后者编号更大但实际更早。
        for i in range(2):
            cur.execute("""INSERT INTO care_diary(user_id, created_at, feelings, note, request_id)
                VALUES (?, strftime('%Y-%m-%dT%H:%M:%SZ','2026-12-16 20:00:00','utc'), ?, ?, ?)""",
                (uid, '["泛红",null]', str(i), 'test-' + str(i)))
        cur.execute("""INSERT INTO care_entries(user_id,created_at,feelings,note)
            VALUES (?, '2026-12-16 19:00:00','broken','older')""", (uid,))
        cur.execute("INSERT INTO skin_profiles(user_id,skin_type,concerns) VALUES (?, '干性', '{}')", (uid,))
    page = client.get('/api/care?limit=1', headers=alice).json()
    assert page['count'] == 3 and page['profile']['concerns'] == []
    notes = [page['entries'][0]['note']]
    for _ in range(2):
        url = f"/api/care?limit=1&before={page['next_before']}"
        assert client.get(url, headers=bob).json()['entries'] == []
        page = client.get(url, headers=alice).json()
        notes.append(page['entries'][0]['note'])
    assert notes == ['1', '0', 'older'] and page['next_before'] is None
    entries = client.get('/api/user/care', headers=alice).json()['entries']
    assert [item['note'] for item in entries] == notes
    assert [item['feelings'] for item in entries] == [['泛红'], ['泛红'], []]
    assert office_service.summary(uid, alice['Authorization'][7:])['stats']['days'] == 1
    actions = office_service.activities(uid, 'action', 0)['items']
    assert actions[-1]['time'] == db.query_one(
        "SELECT strftime('%Y-%m-%dT%H:%M:%SZ',created_at,'utc') t FROM care_entries")['t']
    assert len(office_service.export(uid, 'diary')['diary']) == 3
    task = {'week_start': '2026-12-14', 'text': '保湿', 'request_id': 'export-plan'}
    saved = client.post('/api/care/plan', headers=alice, json=task).json()
    client.post('/api/care/plan', headers=bob, json=task)
    exported = export_service.export_user(uid)
    assert exported['care_entries'] == entries
    assert exported['care_plan_tasks'] == [saved]


def test_old_report_bad_metadata_and_advice(accounts):
    client, alice, bob = accounts
    uid = db.query_one("SELECT id FROM users WHERE username='alice'")['id']
    rid = db.execute("""INSERT INTO assessments(user_id,skin_score,region_metrics,suggestion,data_status)
        VALUES (?,73.1,'invalid','旧建议','legacy_bad')""", (uid,))
    db.execute("INSERT INTO assessment_visuals(assessment_id,payload) VALUES (?,?)", (rid, '{"native":NaN}'))
    url = f'/api/assessments/{rid}'
    assert client.get(url, headers=bob).status_code == 404
    report = client.get(url, headers=alice).json()
    assert report['skin_score'] == 73.1 and report['region_metrics'] is None and not report.get('visuals')
    task = {'week_start': '2026-12-14', 'text': '测试', 'request_id': 'from-legacy', 'assessment_id': rid}
    assert client.post('/api/care/plan', headers=alice, json=task).status_code == 404
    db.execute("UPDATE assessments SET data_status='ok', suggestion=? WHERE id=?", ('x'*1501, rid))
    assert client.post('/api/care/plan', headers=alice, json=task).status_code == 404
    db.execute("UPDATE assessments SET suggestion='新建议' WHERE id=?", (rid,))
    assert client.post('/api/care/plan', headers=alice, json=task).status_code == 200
