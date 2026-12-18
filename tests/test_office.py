"""Windmill office ownership and lifecycle."""
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from models import db, paths
from scripts.create_tables import create_all
from services import auth_service, care_service


@pytest.fixture
def office(tmp_path, monkeypatch):
    path = str(tmp_path / 'island.db')
    monkeypatch.setattr(db, 'DB_PATH', path)
    monkeypatch.setattr(paths, 'BASE_DIR', str(tmp_path))
    monkeypatch.setattr(paths, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    create_all(path)
    client = TestClient(app)
    sessions = []
    for name in ('alice', 'bob', 'alice'):
        if name != 'alice' or not sessions:
            auth_service.register(name, 'test-pass')
        response = client.post('/api/user/login', json={'username': name, 'password': 'test-pass'})
        sessions.append({'Authorization': 'Bearer ' + response.json()['token']})
    return client, *sessions


def test_self_service(office):
    c, a, b, other = office
    assert c.get('/api/office').status_code == 401
    info = c.get('/api/office', headers=a).json()
    assert len(info['devices']) == 2
    assert sum(d['current'] for d in info['devices']) == 1
    assert not any(word in str(info) for word in ('token_hash', 'password', 'face_vector'))
    payload = {'nickname': '小海螺', 'signature': '看海', 'avatar': 'fox'}
    assert c.put('/api/office/card', headers=a, json=payload).is_success
    assert c.get('/api/office', headers=b).json()['user']['nickname'] == ''
    assert c.get('/api/office', headers=other).json()['user']['nickname'] == '小海螺'
    assert c.post('/api/office/logout-others', headers=a).json()['count'] == 1
    assert c.get('/api/office', headers=other).status_code == 401
    assert c.get('/api/office', headers=a).is_success
    assert c.get('/api/office', headers=b).is_success


def test_history_and_download(office):
    c, a, b, _ = office
    care_service.add_diary(1, ['干燥'], 'private', 'one')
    care_service.add_plan_task(1, '2026-12-14', 'private plan', 'one', assessment_id=None)
    for kind in ['guard_away', 'play_apple']:
        assert c.post('/api/office/events', headers=a, json={'kind':kind}).is_success
    assert c.post('/api/office/events', headers=a, json={'kind':'login'}).status_code == 422
    assert c.get('/api/office', headers=a).json()['stats']['games'] == 1
    for group in ('action', 'guard', 'login'):
        r = c.get('/api/office/activities?group='+group, headers=a)
        assert r.json()['items'] and 'private' not in r.text and 'alice' not in r.text
    assert not c.get('/api/office/activities?group=guard', headers=b).json()['items']
    assert 'private' in c.get('/api/office/export/diary', headers=a).text
    assert 'private' not in c.get('/api/office/export/diary', headers=b).text
    island = c.get('/api/office/activities?group=action', headers=a).json()['items']
    platform = c.get('/api/office/activities?group=action&include_care=false', headers=a).json()['items']
    assert {'写下了护理日记', '添加了护理计划', '导出了护理日记'} <= {item['label'] for item in island}
    assert [item['label'] for item in platform] == ['完成了吃苹果']


def test_photos_and_account(office, tmp_path):
    c, a, b, _ = office
    file = tmp_path/'uploads'/'test.png'
    file.parent.mkdir()
    file.write_bytes(b'test')
    db.execute("INSERT INTO assessments (user_id,image_path) VALUES(1,'uploads/test.png')")
    care_service.add_diary(1, [], 'link', 'link', assessment_id=1)
    care_service.add_diary(1, [], 'upload', 'upload', photo=b'test')
    assert len(c.get('/api/office/photos', headers=a).json()['items']) == 2
    for path in ('report/1','diary/2'):
        url = '/api/office/photos/' + path
        assert c.delete(url, headers=a).status_code == 422
        assert c.delete(url+'?confirm=删除照片', headers=b).status_code == 404
        assert c.delete(url+'?confirm=删除照片', headers=a).is_success
    assert not file.exists()
    assert len(care_service.overview(1, 10)['entries']) == 2
    assert not c.get('/api/office/photos', headers=a).json()['items']
    data = {'password':'test-pass'}
    assert c.post('/api/office/close', headers=a, json=data).status_code == 422
    data['confirm'] = '注销我的账号'
    assert c.post('/api/office/close', headers=a, json={**data,'password':'wrong'}).status_code == 400
    assert c.post('/api/office/close', headers=a, json=data).is_success
    assert c.get('/api/office', headers=a).status_code == 401
    assert c.get('/api/office', headers=b).is_success
    assert not db.query('SELECT * FROM care_diary')
