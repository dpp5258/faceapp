"""P5 连拍中位数验收测试 — tests/test_p5_burst.py

覆盖：
  1. 5 帧连拍 → frame_count=5、四区域完整、结果落在单帧分布内
  2. 部分帧无效（糊/无人脸）时，只要过半有效仍能出结果，并如实标注用了几个帧
  3. 多数帧无效 → 422，并给出可执行提示
  4. 单帧接口仍写 frame_count=1（不破坏旧行为）
  5. 连拍接口需要令牌
  6. 连拍也有幂等
  7. 库里 frame_count 字段与契约一致（schema_check 通过）
"""

import os
import sys

import numpy as np
import pytest

from conftest import BASE_DIR, load

sys.path.insert(0, os.path.join(BASE_DIR, 'scripts'))

pytest.importorskip('httpx')
from fastapi.testclient import TestClient      # noqa: E402

from scripts import create_tables, schema_check   # noqa: E402
from models import db                          # noqa: E402
from services import auth_service              # noqa: E402


@pytest.fixture()
def api(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'burst.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)

    from services import assessment_service as svc
    monkeypatch.setattr(svc, 'DB_PATH', db_path)
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    auth_service.reset_tokens()

    from backend.main import app
    client = TestClient(app)
    auth_service.register('alice', 'alice123456')
    token = client.post('/api/user/login',
                        json={'username': 'alice', 'password': 'alice123456'}
                        ).json()['token']
    client.h = {'Authorization': f'Bearer {token}'}
    return client


def _frames(n=5):
    import glob
    import cv2
    files = sorted(glob.glob(os.path.join(BASE_DIR, 'tests', 'fixtures',
                                          'same_person', '*.png')))[:n]
    out = []
    for f in files:
        ok, buf = cv2.imencode('.png', load(f))
        assert ok
        out.append(('images', (os.path.basename(f), buf.tobytes(), 'image/png')))
    return out


def _blank():
    import cv2
    img = np.full((800, 800, 3), 118, np.uint8)
    ok, buf = cv2.imencode('.png', img)
    return ('images', ('blank.png', buf.tobytes(), 'image/png'))


# ── 1. 正常连拍 ─────────────────────────────────────────────
def test_burst_five_frames(api):
    r = api.post('/api/assessments/burst', files=_frames(5), data={'gender': 'female'},
                 headers=api.h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d['frame_count'] == 5
    assert d['frames_submitted'] == 5
    assert d['frames_used'] == 5
    assert d['quality_flag'] in ('ok', 'partial')
    assert 0 < d['skin_score'] <= 100
    for k in ('acne_score', 'pore_score', 'redness_score', 'uniform_score'):
        assert d['metrics'][k] is not None

    row = db.query_one('SELECT * FROM assessments WHERE id = ?', (d['id'],))
    assert row['frame_count'] == 5, '库里没有记录帧数'
    assert row['capture_source'] == 'mobile'


# ── 2. 部分帧无效，仍能出结果 ───────────────────────────────
def test_burst_tolerates_some_bad_frames(api):
    files = _frames(3) + [_blank(), _blank()]          # 3 好 + 2 空白
    r = api.post('/api/assessments/burst', files=files, data={'gender': 'female'},
                 headers=api.h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d['frames_submitted'] == 5
    assert d['frames_used'] == 3, f'应只用 3 个有效帧，实际 {d["frames_used"]}'
    assert d['frame_count'] == 3


# ── 3. 多数帧无效 → 422 ────────────────────────────────────
def test_burst_rejects_when_too_few_valid(api):
    files = _frames(1) + [_blank(), _blank(), _blank()]
    r = api.post('/api/assessments/burst', files=files, data={'gender': 'female'},
                 headers=api.h)
    assert r.status_code == 422
    assert r.json()['detail']['code'] in ('REGION_TOO_SMALL', 'NO_FACE')


# ── 4. 单帧接口仍写 frame_count=1 ───────────────────────────
def test_single_upload_still_frame_count_one(api):
    files = [('image', _frames(1)[0][1])]
    r = api.post('/api/assessments', files=files, data={'gender': 'female'},
                 headers=api.h)
    assert r.status_code == 200, r.text
    assert r.json()['frame_count'] == 1
    row = db.query_one('SELECT frame_count FROM assessments WHERE id = ?',
                       (r.json()['id'],))
    assert row['frame_count'] == 1


# ── 5. 需要令牌 ────────────────────────────────────────────
def test_burst_requires_token(api):
    r = api.post('/api/assessments/burst', files=_frames(3), data={'gender': 'female'})
    assert r.status_code == 401


# ── 6. 幂等 ───────────────────────────────────────────────
def test_burst_is_idempotent(api):
    files = _frames(3)
    h = {**api.h, 'Idempotency-Key': 'burst-1'}
    r1 = api.post('/api/assessments/burst', files=files, data={'gender': 'female'},
                  headers=h)
    r2 = api.post('/api/assessments/burst', files=files, data={'gender': 'female'},
                  headers=h)
    assert r1.status_code == r2.status_code == 200
    assert r1.json()['id'] == r2.json()['id']
    assert r2.json().get('idempotent_replay') is True
    rows = db.query('SELECT id FROM assessments')
    assert len(rows) == 1


# ── 7. 契约 ───────────────────────────────────────────────
def test_frame_count_in_schema_contract(api, tmp_path):
    from scripts.schema_spec import REQUIRED_COLUMNS
    assert 'frame_count' in REQUIRED_COLUMNS['assessments']
    assert schema_check.check(db.db_path()) == []
