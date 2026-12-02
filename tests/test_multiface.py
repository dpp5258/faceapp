"""多人照片拦截 — tests/test_multiface.py

对应 Gate 4「坏图（糊/暗/多脸/歪脸）全部被拦下并给出可执行提示」中的**多脸**一项。

## 为什么需要这份测试

修复前这条链路是**双重写死**，多脸检测永远不可能生效：

    # assessment_service.get_detector()
    num_faces=1                                    ← 检测器最多只吐 1 张脸
    # assessment_service.score()
    quality_service.check(..., face_count=1)       ← 再把这 1 张写死传给质量检查

所以两个人入镜时，MediaPipe 只返回置信度最高的那张脸，`face_count` 恒为 1，
`multiple_faces` 分支永远走不到，程序会**静默把双人照当单人照打分并入库**。

危害不只是"分数不准"：那条记录会被当成"这个人的一次测量"写进趋势曲线，
把一个不存在的测量点永久留在档案里。

## 现在的规则

`face_count > 1` → **直接拒绝**（`MultipleFacesError`），不挑一张脸继续算。

不采用"取最大脸"之类的猜测：第一张脸可能是路人，也可能是侧脸更小的那个人，
分出来的四区域对不上用户自己的脸。
"""

import glob
import os

import numpy as np
import pytest

from conftest import BASE_DIR, load

pytest.importorskip('httpx')
from fastapi.testclient import TestClient       # noqa: E402

from scripts import create_tables               # noqa: E402
from models import db                           # noqa: E402
from services import assessment_service as svc  # noqa: E402
from services import auth_service               # noqa: E402
from services import quality_service            # noqa: E402
from features.skin_analysis.analyzer import detect_faces   # noqa: E402
from features.skin_analysis import config as cv_config     # noqa: E402


# ══════════════════════════════════════════════════════════
# 夹具：单人图 / 双人图
# ══════════════════════════════════════════════════════════
def _fixtures():
    files = sorted(glob.glob(os.path.join(
        BASE_DIR, 'tests', 'fixtures', 'same_person', '*.png')))
    if len(files) < 2:
        pytest.skip('需要至少 2 张单人样本才能合成双人图（样本不入库，见 .gitignore）')
    return files


def single_face_image():
    return load(_fixtures()[0])


def two_face_image():
    """把两张**不同**的单人照片水平拼接 → 画面里稳定出现 2 张脸。

    用两张不同照片而不是同一张复制两次：同一张并排虽然也能检出 2 张，
    但两只眼睛间距、脸宽完全一致，属于合成数据里的特殊情况。
    """
    files = _fixtures()
    a, b = load(files[0]), load(files[1])
    h = min(a.shape[0], b.shape[0])
    a = __import__('cv2').resize(a, (int(a.shape[1] * h / a.shape[0]), h))
    b = __import__('cv2').resize(b, (int(b.shape[1] * h / b.shape[0]), h))
    return np.hstack([a, b])


def _png_bytes(img):
    ok, buf = __import__('cv2').imencode('.png', img)
    assert ok
    return buf.tobytes()


# ══════════════════════════════════════════════════════════
# 1. 检测器必须真的会数人
# ══════════════════════════════════════════════════════════
def test_detector_is_configured_for_multiple_faces():
    """回归闸门：`num_faces` 一旦被改回 1，多脸检测会静默失效。"""
    assert cv_config.DETECT_NUM_FACES > 1, (
        'DETECT_NUM_FACES 必须 > 1，否则 FaceLandmarker 只会返回一张脸，'
        '多人检测将永远无法触发')
    opt = svc.get_detector()
    # MediaPipe 不暴露 num_faces 属性，这里用行为断言代替读配置
    img = two_face_image()
    analysis, _ = svc.prepare_image(img)
    _pts, _h, _w, count = detect_faces(analysis, svc.get_detector())
    assert count >= 2, f'检测器在多脸图上只返回了 {count} 张脸，num_faces 配置未生效'
    assert opt is svc.get_detector(), '检测器应是单例'


def test_single_face_counts_as_one():
    """单人照必须仍是 1 —— 否则下面所有单脸流程都会被误杀。"""
    analysis, _ = svc.prepare_image(single_face_image())
    pts, _h, _w, count = detect_faces(analysis, svc.get_detector())
    assert pts is not None and count == 1


def test_get_landmarks_keeps_legacy_three_tuple():
    """`get_landmarks` 被测试与旧调用方按三元组解包，签名不能变。"""
    analysis, _ = svc.prepare_image(single_face_image())
    out = svc.get_landmarks(analysis, svc.get_detector())
    assert len(out) == 3


# ══════════════════════════════════════════════════════════
# 2. 服务层：多脸必须抛错，不能出分
# ══════════════════════════════════════════════════════════
def test_score_rejects_multiple_faces():
    img = two_face_image()
    with pytest.raises(svc.MultipleFacesError) as ei:
        svc.score(img, gender='female')

    msg = str(ei.value)
    assert ei.value.code == 'MULTIPLE_FACES'
    # 提示必须可执行：说清「不能用」+ 怎么改
    assert '人脸' in msg and '不能用' in msg
    assert '重拍' in msg
    assert '2' in msg, f'提示里应带出实际识别的脸数，实际: {msg}'


def test_multiple_faces_error_is_assessment_error_subclass():
    """必须继承 AssessmentError，否则 API 层会掉进 generic 500。"""
    assert issubclass(svc.MultipleFacesError, svc.AssessmentError)
    assert svc.MultipleFacesError.code == 'MULTIPLE_FACES'


def test_frame_raws_rejects_multiple_faces():
    """连拍的每一帧也要拦。

    这里必须是**抛错**而不是返回 None：返回 None 会被 `analyze_burst`
    当成"这一帧质量不行"静默跳过，3 帧全是双人照时会退化成
    「所有帧都没能检测出完整人脸」，用户看到的原因完全跑偏。
    """
    with pytest.raises(svc.MultipleFacesError):
        svc.frame_raws(two_face_image(), gender='female')


def test_single_face_still_scores():
    """回归：不能因为加了多脸判断就把正常单人照误杀。"""
    result = svc.score(single_face_image(), gender='female')
    assert result['scores']['skin_score'] is not None
    assert result['quality'] is not None
    assert result['quality']['checks']['face']['count'] == 1


# ══════════════════════════════════════════════════════════
# 3. 质量服务：文案要说清「不能用」
# ══════════════════════════════════════════════════════════
def test_quality_service_reports_multiple_faces():
    analysis, _ = svc.prepare_image(two_face_image())
    q = quality_service.check(analysis, landmarks=None, face_count=2)

    assert q['ok'] is False
    assert q['checks']['face'] == {'ok': True, 'count': 2}      # 有脸，只是不止一张
    hits = [v for v in q['violations'] if v['code'] == 'MULTIPLE_FACES']
    assert len(hits) == 1, q['violations']
    msg = hits[0]['message']
    assert '2 张人脸' in msg
    assert '不能用' in msg and '重拍' in msg


def test_quality_service_single_face_has_no_violation():
    analysis, _ = svc.prepare_image(single_face_image())
    q = quality_service.check(analysis, landmarks=None, face_count=1)
    assert not [v for v in q['violations'] if v['code'] == 'MULTIPLE_FACES']


# ══════════════════════════════════════════════════════════
# 4. API 层：422 + 统一错误码
# ══════════════════════════════════════════════════════════
@pytest.fixture()
def api(tmp_path, monkeypatch):
    db_path = str(tmp_path / 'multiface.db')
    create_tables.create_all(db_path)
    monkeypatch.setattr(db, 'DB_PATH', db_path)
    monkeypatch.setattr(svc, 'DB_PATH', db_path)
    monkeypatch.setattr(svc, 'UPLOAD_DIR', str(tmp_path / 'uploads'))
    auth_service.reset_tokens()
    auth_service.register('carol', 'carol123456')

    from backend.main import app
    return TestClient(app)


def _token(client):
    r = client.post('/api/user/login',
                    json={'username': 'carol', 'password': 'carol123456'})
    assert r.status_code == 200, r.text
    return {'Authorization': f"Bearer {r.json()['token']}"}


def test_api_rejects_multiple_faces(api):
    h = _token(api)
    files = {'image': ('two.png', _png_bytes(two_face_image()), 'image/png')}
    r = api.post('/api/assessments', files=files, data={'gender': 'female'}, headers=h)

    assert r.status_code == 422, f'多脸应返回 422（可重拍纠正），实际 {r.status_code}: {r.text}'
    detail = r.json()['detail']
    assert detail['code'] == 'MULTIPLE_FACES'
    assert '不能用' in detail['message'] and '重拍' in detail['message']


def test_api_burst_rejects_multiple_faces(api):
    h = _token(api)
    two = _png_bytes(two_face_image())
    files = [('images', (f'f{i}.png', two, 'image/png')) for i in range(3)]
    r = api.post('/api/assessments/burst', files=files,
                 data={'gender': 'female'}, headers=h)

    assert r.status_code == 422, r.text
    assert r.json()['detail']['code'] == 'MULTIPLE_FACES'


def test_api_single_face_succeeds(api):
    """回归：单人照必须照常出分，多脸拦截不能误伤。"""
    h = _token(api)
    files = {'image': ('one.png', _png_bytes(single_face_image()), 'image/png')}
    r = api.post('/api/assessments', files=files, data={'gender': 'female'}, headers=h)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body['skin_score'] is not None
    assert body['id']


def test_multiple_faces_records_nothing(api):
    """被拒的照片不能留下任何记录（更不能进趋势）。"""
    h = _token(api)
    before = db.query_one('SELECT COUNT(*) AS c FROM assessments')['c']

    files = {'image': ('two.png', _png_bytes(two_face_image()), 'image/png')}
    api.post('/api/assessments', files=files, data={'gender': 'female'}, headers=h)

    after = db.query_one('SELECT COUNT(*) AS c FROM assessments')['c']
    assert after == before, f'多脸照片仍写入了记录：{before} → {after}'
