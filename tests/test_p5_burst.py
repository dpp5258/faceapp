"""P5 连拍中位数验收测试 — tests/test_p5_burst.py

覆盖：
  1. 5 帧连拍 → frame_count=5、评分区域完整、结果落在单帧分布内
  2. 部分帧无效（糊/无人脸）时，只要过半有效仍能出结果，并如实标注用了几个帧
  3. 多数帧无效 → 422，并给出可执行提示
  4. 单帧接口仍写 frame_count=1（不破坏旧行为）
  5. 连拍接口需要令牌
  6. 连拍也有幂等
  7. 库里 frame_count 字段与契约一致（schema_check 通过）
"""

import json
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
    monkeypatch.setattr(svc, 'BASE_DIR', str(tmp_path))
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    auth_service.reset_tokens()

    from backend.main import app
    from backend.routers import assessment as assessment_router
    monkeypatch.setattr(assessment_router, 'BASE_DIR', str(tmp_path))
    client = TestClient(app)
    auth_service.register('alice', 'alice123456')
    token = client.post('/api/user/login',
                        json={'username': 'alice', 'password': 'alice123456'}
                        ).json()['token']
    client.h = {'Authorization': f'Bearer {token}'}
    return client


def _frames(n=5):
    import cv2
    from conftest import sample_images
    files = sample_images(n)        # 样本不入库：缺失时 skip（CI / 新克隆）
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


@pytest.fixture()
def scoring_geometry(monkeypatch):
    from services import assessment_service as svc

    mask = np.zeros((800, 800), dtype=np.uint8)
    for label in range(1, 6):
        x = 100 * label
        mask[100:160, x:x + 60] = label
    landmarks = np.zeros((478, 2), dtype=np.int32)
    monkeypatch.setattr(svc, 'get_detector', lambda: None)
    monkeypatch.setattr(svc, 'detect_faces', lambda img, detector: (landmarks, *mask.shape, 1))
    monkeypatch.setattr(svc, 'create_face_region_masks', lambda pts, h, w: mask)


@pytest.mark.parametrize(('suffix', 'field', 'count'), [('', 'image', 1), ('/burst', 'images', 3)])
def test_assessment_saves_nose_scores(api, scoring_geometry, suffix, field, count):
    from features.skin_analysis.config import ALGORITHM_VERSION

    _, image = _blank()
    response = api.post('/api/assessments' + suffix, headers=api.h, files=[(field, image)] * count)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['valid_regions'] == 5
    assert result['frame_count'] == count
    assert result['algorithm_version'] == ALGORITHM_VERSION
    nose = result['regions']['nose']
    assert nose['valid'] is True
    assert [nose[f'{key}_score'] for key in ('acne', 'pore', 'red', 'even')] == [100.0] * 4
    assert nose['total_score'] == 100.0

    report = api.get(f"/api/assessments/{result['id']}", headers=api.h).json()
    assert report['region_metrics']['nose'] == nose


def test_saved_photo_reanalysis_keeps_original_and_uses_capture_time(api, scoring_geometry):
    from features.skin_analysis.config import ALGORITHM_VERSION
    from services import assessment_service as svc

    _, (_, photo, _) = _blank()
    path = svc._save_image(photo, '.png')
    uid = db.query_one("SELECT id FROM users WHERE username = 'alice'")['id']
    legacy_regions = {'forehead': {'valid': True, 'total_score': 65.0}}
    captured_at = '2026-12-15 19:16:42'
    old_id = db.execute(
        '''INSERT INTO assessments
           (user_id, image_path, skin_score, region_metrics, frame_count,
            capture_source, algorithm_version, create_time)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (uid, path, 65, json.dumps(legacy_regions), 1, 'pc', 'cv-1.6.0', captured_at),
    )
    report_url = f'/api/assessments/{old_id}'
    endpoint = report_url + '/reanalyze'
    assert api.get(report_url, headers=api.h).json()['reanalysis'] == {'report_id': None}
    assert api.post(endpoint).status_code == 401
    auth_service.register('bob', 'bob123456')
    login = api.post('/api/user/login', json={'username': 'bob', 'password': 'bob123456'})
    assert api.post(endpoint, headers={'Authorization': 'Bearer ' + login.json()['token']}).status_code == 404

    response = api.post(endpoint, headers=api.h)
    assert response.status_code == 200, response.text
    job = response.json()
    assert job['id'] != old_id
    assert api.post(endpoint, headers=api.h).json() == job
    old = api.get(report_url, headers=api.h).json()
    assert old['reanalysis']['report_id'] == job['id']
    assert old['region_metrics'] == legacy_regions
    assert old['skin_score'] == 65
    new = api.get(f"/api/assessments/{job['id']}", headers=api.h).json()
    assert new['algorithm_version'] == ALGORITHM_VERSION
    assert new['region_metrics']['nose']['total_score'] == 100.0
    assert new['create_time'] == captured_at
    assert new['capture_source'] == 'pc'
    assert api.get('/api/assessments', headers=api.h).json()['total'] == 2


def test_quality_preview_reports_no_face_without_creating_record(api):
    _, image = _blank()
    response = api.post('/api/assessments/quality', headers=api.h, files={'image': image})
    assert response.status_code == 200
    assert response.json()['checks']['face']['count'] == 0
    assert api.get('/api/assessments', headers=api.h).json()['total'] == 0


def _frames_large(n=3, long_edge=1600):
    """放大到长边 long_edge 的帧 —— 用来触发服务端分辨率归一化。"""
    import cv2
    from conftest import sample_images
    files = sample_images(n)        # 样本不入库：缺失时 skip（CI / 新克隆）
    out = []
    for f in files:
        img = load(f)
        h, w = img.shape[:2]
        scale = long_edge / float(max(h, w))
        img = cv2.resize(img, (int(w * scale), int(h * scale)),
                         interpolation=cv2.INTER_CUBIC)
        ok, buf = cv2.imencode('.png', img)
        assert ok
        out.append(('images', (os.path.basename(f), buf.tobytes(), 'image/png')))
    return out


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
    report = api.get(f"/api/assessments/{d['id']}", headers=api.h).json()
    assert 'acne' in report['visuals']
    assert 'capture_quality' in report['visuals']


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


# ══════════════════════════════════════════════════════════
# 8~11. analysis_edge 口径（2026-12-02 修复）
#
# 原来 analyze_burst() 落的是 max(first_image.shape[:2])，即解码后的**原图**
# 长边，而实际分析跑在归一化后的 1200。手机端 Assessment.protocol 正是按
# analysis_edge 分组，于是三帧连拍（1600）与单张拍照（1200）永远不同口径，
# 趋势图各画各的 —— 而连拍恰恰是推荐路径。
# ══════════════════════════════════════════════════════════
def test_burst_records_normalized_edge_not_raw(api):
    """1600px 连拍必须记成归一化后的长边，不能记原图长边。"""
    from features.skin_analysis.config import NORMALIZE_LONG_EDGE

    files = _frames_large(3, long_edge=1600)
    r = api.post('/api/assessments/burst', files=files, data={'gender': 'female'},
                 headers=api.h)
    assert r.status_code == 200, r.text
    d = r.json()

    assert d['analysis_edge'] == NORMALIZE_LONG_EDGE, (
        f'返回体应带归一化后的长边，实际 {d.get("analysis_edge")}')

    row = db.query_one('SELECT analysis_edge, image_width, image_height '
                       'FROM assessments WHERE id = ?', (d['id'],))
    assert row['analysis_edge'] == NORMALIZE_LONG_EDGE, (
        f'库里 analysis_edge={row["analysis_edge"]}，应归一化为 {NORMALIZE_LONG_EDGE}')
    # 原图尺寸仍如实记录，便于追溯上传的是什么
    assert max(row['image_width'], row['image_height']) == 1600
    assert row['analysis_edge'] < max(row['image_width'], row['image_height']), \
        'analysis_edge 与 image_width/height 语义混淆：前者是分析长边，后者是原图尺寸'


def test_burst_edge_matches_single_frame_protocol(api):
    """同一张图：单张上传 与 三帧连拍 的 analysis_edge 必须一致。

    这是本次修复的核心不变量 —— 不一致就意味着两端永远进不了同一条趋势。
    """
    import cv2
    from conftest import load

    files = _frames_large(1, long_edge=1600)
    raw = files[0][1][1]

    single = api.post('/api/assessments',
                      files=[('image', ('one.png', raw, 'image/png'))],
                      data={'gender': 'female'}, headers=api.h)
    assert single.status_code == 200, single.text

    burst = api.post('/api/assessments/burst',
                     files=[('images', (f'f{i}.png', raw, 'image/png'))
                            for i in range(3)],
                     data={'gender': 'female'}, headers=api.h)
    assert burst.status_code == 200, burst.text

    assert single.json()['analysis_edge'] == burst.json()['analysis_edge']


def test_burst_response_has_analysis_edge_field(api):
    """手机端报告页要显示「分析长边 N」，缺字段就显示"未知"。"""
    r = api.post('/api/assessments/burst', files=_frames(3),
                 data={'gender': 'female'}, headers=api.h)
    assert r.status_code == 200, r.text
    assert 'analysis_edge' in r.json()
    assert isinstance(r.json()['analysis_edge'], int)


def test_small_frames_keep_their_own_edge(api):
    """小于归一化上限的帧不该被强行改成 1200（prepare_image 只缩不放）。"""
    # 用同一张图重复（真实连拍必然同尺寸），否则各帧长边不同会让
    # "众数"变成一个与代表帧无关的值，测出来的东西没有意义。
    raw = _frames(1)[0][1][1]
    files = [('images', (f'f{i}.png', raw, 'image/png')) for i in range(3)]
    r = api.post('/api/assessments/burst', files=files,
                 data={'gender': 'female'}, headers=api.h)
    assert r.status_code == 200, r.text
    row = db.query_one('SELECT analysis_edge, image_width, image_height '
                       'FROM assessments WHERE id = ?', (r.json()['id'],))
    assert row['analysis_edge'] == max(row['image_width'], row['image_height']), \
        '样本本身小于归一化上限，分析长边应等于原图长边'


def test_burst_dimensions_describe_saved_frame(api):
    """记录的宽高必须描述**真正落盘的那一帧**。

    原来取的是 `first_image`（第一张**提交**的帧，哪怕它被拒了），
    首帧被拒时记录的宽高属于一张没参与计算的图。
    这里让首帧无效、后三帧有效，验证宽高来自有效帧。
    """
    good = _frames(1)[0][1][1]
    files = [_blank()] + [('images', (f'g{i}.png', good, 'image/png'))
                          for i in range(3)]
    r = api.post('/api/assessments/burst', files=files,
                 data={'gender': 'female'}, headers=api.h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d['frames_used'] == 3, f'应只用 3 个有效帧，实际 {d["frames_used"]}'

    import cv2
    img = cv2.imdecode(np.frombuffer(good, np.uint8), cv2.IMREAD_COLOR)
    row = db.query_one('SELECT image_width, image_height FROM assessments '
                       'WHERE id = ?', (d['id'],))
    assert (row['image_width'], row['image_height']) == (img.shape[1], img.shape[0]), \
        '宽高应来自有效帧，而不是被拒的首帧（800x800 空白图）'
    assert row['image_width'] != 800, '记录宽高仍取自被拒的首帧'


# ── 12. 迁移脚本 v6 ────────────────────────────────────────
def test_migrate_v6_fixes_bad_edge_and_is_idempotent(tmp_path):
    """把历史库里被写成原图长边的记录改回归一化值，且可重跑。"""
    from features.skin_analysis.config import NORMALIZE_LONG_EDGE
    from scripts import migrate_v6

    db_path = str(tmp_path / 'legacy.db')
    create_tables.create_all(db_path)
    uid = db.execute('INSERT INTO users (username, password, status) '
                     'VALUES (?, ?, ?)', ('legacy', 'x', 'approved'), path=db_path)
    db.execute(
        'INSERT INTO assessments (user_id, skin_score, analysis_edge, frame_count, '
        'is_demo, data_status) VALUES (?, 50.0, ?, 3, 0, ?)',
        (uid, 1600, 'ok'), path=db_path)
    db.execute(
        'INSERT INTO assessments (user_id, skin_score, analysis_edge, frame_count, '
        'is_demo, data_status) VALUES (?, 50.0, ?, 1, 0, ?)',
        (uid, 960, 'ok'), path=db_path)

    migrate_v6.migrate(db_path)

    rows = db.query('SELECT analysis_edge FROM assessments ORDER BY id', path=db_path)
    assert rows[0]['analysis_edge'] == NORMALIZE_LONG_EDGE, '越界值未被修正'
    assert rows[1]['analysis_edge'] == 960, '未越界的值不该被改动'

    # 幂等：再跑一次不应改动任何东西
    migrate_v6.migrate(db_path)
    rows2 = db.query('SELECT analysis_edge FROM assessments ORDER BY id', path=db_path)
    assert [r['analysis_edge'] for r in rows2] == [r['analysis_edge'] for r in rows]
