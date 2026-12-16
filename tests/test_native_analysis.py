import hashlib

import cv2
import numpy as np
import pytest

from backend.routers.assessment import probe_dimensions, validate_dimensions
from features.skin_analysis import native_features, native_skin
from services import spatial_comparison


@pytest.mark.parametrize('suffix', ['.jpg', '.png', '.webp', '.bmp'])
def test_upload_headers_before_decode(suffix):
    ok, data = cv2.imencode(suffix, np.full((37, 61, 3), 130, np.uint8))
    assert ok
    assert probe_dimensions(data.tobytes()) == (61, 37)


def test_real_pixel_budget():
    from fastapi import HTTPException

    fake_header = b'\x89PNG\r\n\x1a\n' + b'\0'*8 + (7900).to_bytes(4, 'big') + (7900).to_bytes(4, 'big')
    with pytest.raises(HTTPException) as result:
        validate_dimensions(fake_header)
    assert result.value.status_code == 413


def test_analysis_regions_gate_on_effective_face_size():
    gray = np.tile(np.linspace(100, 160, 340, dtype=np.uint8), (280, 1))
    noise = np.random.default_rng(41).integers(0, 7, gray.shape, dtype=np.uint8)
    image = np.dstack((gray+noise,)*3)
    labels = np.full(gray.shape, 2, np.uint8)
    labels[:,170:] = 3
    points = np.tile([140, 130], (478, 1))
    points[33], points[263] = [90, 100], [240, 100]
    points[1] = [165, 140]
    q = native_skin.check_quality(image, labels, points, 500, labels.size, 'landmark')
    assert 'resolution' not in q['redness']['reasons']
    assert 'resolution' in q['pore']['reasons']
    assert 'resolution' in q['acne']['reasons']


def test_native_map_discards_non_skin():
    img = np.full((120, 132, 3), [120, 141, 159], np.uint8)
    labels = np.ones(img.shape[:2], np.uint8)
    labels[41:78, 48:83] = 0
    img[41:78, 48:83] = [0, 0, 250]
    effective, measurements, _ = native_features.map_measurements(img, labels)
    assert np.count_nonzero(effective[41:78,48:83]) == 0
    assert not (measurements[:, :, 0][effective > 0] >= 144).any()


def test_yolo_one_class_boxes_are_parsed_without_fake_confidence(monkeypatch):
    weights = np.array([[[230, 100], [220, 100], [18, 24], [14, 24], [.85, .13]]], np.float32)
    monkeypatch.setattr(native_skin, 'infer', lambda *args: weights)
    objects = list(native_features._objects_from_model(np.zeros((440, 440, 3), np.uint8), 'test-model'))
    assert len(objects) == 1
    assert objects[0][0] == [221, 213, 18, 14]
    assert objects[0][1] == pytest.approx(.85)


def anchors():
    angle = np.linspace(0, 2*np.pi, 13, endpoint=False)
    points = np.column_stack((300*np.cos(angle), 420*np.sin(angle))) + 500
    points[[9, 10]] = [[140, 500], [880, 500]]
    return points


def test_registration_recovers_transform_and_rejects_bad_points():
    before = anchors()
    affine = cv2.getRotationMatrix2D((500, 500), 12, .85)
    after = before @ affine[:, :2].T + affine[:, 2]
    inverse, q = spatial_comparison.register(before, after)
    np.testing.assert_allclose(inverse, cv2.invertAffineTransform(affine), atol=1e-4)
    assert q['ok']
    q = spatial_comparison.register(before, after[[2, 4, 0, 1, 3, 8, 5, 6, 7, 10, 12, 9, 11]])[1]
    assert not q['ok']


def test_candidate_matching_is_one_to_one_and_categorized():
    def candidate(x, region='nose'):
        return ({'xy':[x, 10]}, np.array([x,10]), region)
    results = spatial_comparison.match_candidates(
        [candidate(10),candidate(13),candidate(90)],
        [candidate(11),candidate(95,'chin')], radius=6)
    assert [r['status'] for r in results] == ['persistent','not_detected','not_detected','new']
    assert results[0]['before']['xy'] == [10,10]


def test_same_original_with_different_score_versions_is_not_quantified(monkeypatch):
    records = [{
        'id': i, 'create_time': '2026-06-01', 'frame_count': 1, 'algorithm_version': version,
        'image_width': 1000, 'image_height': 1400, 'image_path': 'test.jpg',
    } for i, version in ((1,'cv-1.6.0'), (2,'cv-1.7.0'))]
    monkeypatch.setattr(spatial_comparison.history_service, 'get_assessment_owned',
                        lambda i, uid, **kw: records[i-1] if uid == 12 else None)
    digest = hashlib.sha256(b'repeated input').hexdigest()
    monkeypatch.setattr(spatial_comparison, '_photo_info', lambda r: (anchors(), digest))
    data = spatial_comparison.compare(12, 2, 1)
    assert data['registration']['ok']
    assert data['measurements'] is None
    assert data['reasons'] == ['same_photo', 'baseline_version', 'evidence_missing']
    assert spatial_comparison.compare(13, 1, 2) is None


def test_redness_change_uses_only_aligned_shared_skin(monkeypatch):
    labels = np.ones((120, 120), np.uint8)
    second_labels = labels.copy()
    second_labels[:, :22] = 0
    base = np.zeros((120, 120, 4), np.uint8)
    base[:, :, 0] = 135
    second = base.copy()
    second[22:52, 36:66, 0] = 161
    second[:, :20, 0] = 190
    pictures = {1: (labels, base), 2: (second_labels, second)}
    monkeypatch.setattr(spatial_comparison, '_asset',
                        lambda i, kind, flags: pictures[i][kind == 'native_maps'])
    metadata = {'bounds':[0, 0, 120, 120], 'map_size':[120,120],
                'quality':{name:{'ok':True} for name in ('redness','texture','pigment')},
                'acne':{'method':'unavailable'}}
    data, reason = spatial_comparison.quantify([{'id':1},{'id':2}], [metadata, metadata],
                                               np.eye(2, 3))
    assert reason is None
    assert data['regions']['all']['high_redness_pct'] == [0.0, 7.65]
    assert len(data['redness_changes']['higher']) == 1
    assert data['redness_changes']['lower'] == []
