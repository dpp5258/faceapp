"""pytest 公共装置 — tests/conftest.py"""

import os
import sys

import cv2
import numpy as np
import pytest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

FIXTURE_DIR = os.path.join(BASE_DIR, 'tests', 'fixtures', 'same_person')

# ── 手工脚本不进自动测试收集 ──
# test_face_scoring.py / test_privacy.py 是早期的手工验证脚本：
# 它们在**导入时**就会去找 test.jpg 并 sys.exit(1)，会直接把 pytest 的
# 收集阶段打断，让"全项目回归"根本无法运行。现在把它们排除，
# 自动测试只跑 test_p0_measurement.py 这类真正的 pytest 用例。
collect_ignore = ['test_face_scoring.py', 'test_privacy.py']
collect_ignore_glob = ['legacy_*', '*_manual.py']


@pytest.fixture(scope='session')
def detector():
    """FaceLandmarker 单例（3.7MB，session 级只加载一次）。"""
    from services import assessment_service as svc
    return svc.get_detector()


@pytest.fixture(scope='session')
def fixture_files():
    """同人样本图列表。

    ⚠️ `tests/fixtures/same_person/` **不入库**（`.gitignore:72`，里面是真人照片）。
    因此**新克隆和 CI 上这个目录根本不存在** —— 这里必须跳过而不是报错，
    否则 `os.listdir` 会抛 FileNotFoundError，把 setup 阶段变成 ERROR。
    """
    return sample_images()


def sample_images(n=None):
    """取张真人样本；缺失时 skip 当前测试。

    给那些自己 `glob` 样本路径的测试文件用（它们不走 `fixture_files` 夹具）。
    同理：样本不入库，CI 上必然缺失，跳过是正确行为而不是失败。
    """
    files = []
    if os.path.isdir(FIXTURE_DIR):
        files = sorted(
            [os.path.join(FIXTURE_DIR, f) for f in os.listdir(FIXTURE_DIR)
             if f.lower().endswith(('.png', '.jpg'))])
    if not files:
        pytest.skip(f'真人样本不入库（.gitignore:72），缺失时跳过：{FIXTURE_DIR}')
    return files if n is None else files[:n]


def load(path):
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert img is not None, f'无法解码 {path}'
    return img


def score_image(img, detector, gender='female', normalize=True):
    """与 services.assessment_service 完全一致的评分口径（含分辨率归一化）。"""
    from services import assessment_service as svc
    from features.skin_analysis.config import NORMALIZE_LONG_EDGE

    edge = max(img.shape[:2])
    if normalize and NORMALIZE_LONG_EDGE and edge > NORMALIZE_LONG_EDGE:
        scale = NORMALIZE_LONG_EDGE / edge
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    pts, h, w = svc.get_landmarks(img, detector)
    assert pts is not None, '未检测到人脸'
    mask = svc.create_face_region_masks(pts, h, w)
    report = svc.build_analysis_report(img, mask, gender)
    return svc._effective_scores(report)
