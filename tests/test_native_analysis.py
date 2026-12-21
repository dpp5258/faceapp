import hashlib
import json

import cv2
import numpy as np
import pytest

from backend.routers.assessment import probe_dimensions, validate_dimensions
from features.skin_analysis import native_features, native_skin
from services import assessment_service, history_service, spatial_comparison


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


def test_redness_overlay_preserves_broad_signal_without_coloring_excluded_skin(monkeypatch):
    image = np.full((240, 240, 3), [120, 141, 159], np.uint8)
    labels = np.ones(image.shape[:2], np.uint8)
    image[60:180, 60:180, 2] += 34
    labels[108:124, 108:124] = 0
    points = np.tile([120, 120], (478, 1))
    gate = {kind: {'ok': False, 'reasons': ['focus']}
            for kind in ('acne', 'pore', 'redness', 'pigment', 'texture')}
    gate['face_width'] = 240
    meta = {'quality': gate, 'bounds': [0, 0, 240, 240]}
    monkeypatch.setattr(native_skin, 'prepare', lambda *args: (image, labels, meta))

    evidence, assets = native_features.measure(image, image, labels, points)
    overlay = cv2.imdecode(np.frombuffer(assets['redness_overlay'], np.uint8), cv2.IMREAD_UNCHANGED)[..., 3]
    assert overlay[90, 90] >= 48
    assert overlay[114, 114] == overlay[20, 20] == 0
    assert not evidence['quality']['redness']['ok']
    assert 'redness' not in evidence['regions']['all']


def test_existing_native_redness_display_is_recovered_from_saved_mask(tmp_path, monkeypatch):
    image = np.full((82, 100, 3), [120, 141, 159], np.uint8)
    image[40:66, 36:65, 2] += 34
    original = tmp_path / 'photo.png'
    original.write_bytes(native_features._encode(image))
    evidence = {'image_size': [100, 82], 'bounds': [10, 10, 80, 62], 'map_size': [40, 31]}
    palette = {'version': 2, 'bounds': [10, 10, 80, 62], 'size': [40, 31], 'relative_local': True}
    visuals = {'native': evidence, 'redness': palette.copy(), 'redness_overlay': palette.copy()}
    labels = native_features._encode(np.ones((31, 40), np.uint8))
    database = history_service.db
    monkeypatch.setattr(history_service, 'get_assessment', lambda _: {'user_id': 7, 'image_path': str(original)})
    monkeypatch.setattr(database, 'load_assessment_visuals', lambda _: visuals)
    monkeypatch.setattr(database, 'load_assessment_visual_asset',
                        lambda _, kind: labels if kind == 'native_labels' else b'old-map')
    monkeypatch.setattr(assessment_service, 'UPLOAD_DIR', str(tmp_path))

    asset = history_service.visual_asset_owned(1, 7, 'redness_overlay')
    overlay = cv2.imdecode(np.frombuffer(asset, np.uint8), cv2.IMREAD_UNCHANGED)
    assert overlay.shape == (31, 40, 4)
    assert overlay[20, 20, 3] >= 48
    assert history_service.visual_asset_owned(1, 99, 'redness_overlay') is None
    record = history_service.get_assessment_owned(1, 7, include_visuals=True)
    assert record['visuals']['redness']['version'] == 3
    assert record['visuals']['redness']['bounds'] == palette['bounds']


def test_semantic_parser_checks_digest_and_keeps_only_skin_and_nose(tmp_path, monkeypatch):
    model = tmp_path / 'face.onnx'
    model.write_bytes(b'verified model')
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    monkeypatch.setenv('SKINSCOPE_FACE_PARSER_ONNX', str(model))
    monkeypatch.setenv('SKINSCOPE_FACE_PARSER_SHA256', digest)
    assert native_skin.configured_face_parser() == (str(model), digest)

    scores = np.zeros((1, 19, 1, 4), np.float32)
    scores[0, [1, 10, 6, 12], 0, np.arange(4)] = 1
    monkeypatch.setattr(native_skin, 'infer', lambda *args: scores)
    mask = native_skin.semantic_skin(np.zeros((1, 4, 3), np.uint8), str(model))
    assert mask.tolist() == [[True, True, False, False]]
    scores[0, 1, 0, 0] = np.nan
    with pytest.raises(ValueError):
        native_skin.semantic_skin(np.zeros((1, 4, 3), np.uint8), str(model))

    monkeypatch.setenv('SKINSCOPE_FACE_PARSER_SHA256', '0' * 64)
    with pytest.raises(ValueError, match='SHA-256'):
        native_skin.configured_face_parser()


def test_yolo_one_class_boxes_are_parsed_without_fake_confidence(monkeypatch):
    weights = np.array(
        [[[230, 100, 170], [220, 100, 140], [18, 24, 22], [14, 24, np.nan], [.85, .13, .98]]],
        np.float32)
    monkeypatch.setattr(native_skin, 'infer', lambda *args: weights)
    objects = list(native_features._objects_from_model(np.zeros((440, 440, 3), np.uint8), 'test-model'))
    assert len(objects) == 1
    assert objects[0][0] == [221, 213, 18, 14]
    assert objects[0][1] == pytest.approx(.85)


def test_yolo_uses_native_edge_windows_and_filters_before_global_nms(monkeypatch):
    labels = np.ones((640, 820), np.uint8)
    labels[180:230, 520:590] = 0
    image = np.zeros((640, 820, 3), np.uint8)
    image[:, 180:, 0] = 1
    calls = []

    def detections(tile, path, threshold):
        assert tile.shape == (640, 640, 3)
        offset = 180 * int(tile[0, 0, 0])
        calls.append(offset)
        return [([280-offset, 200, 40, 24], .85), ([530-offset, 194, 35, 27], .93)]

    monkeypatch.setattr(native_features, '_objects_from_model', detections)
    result = native_features.detect_acne_objects(image, labels, 'mock-model')
    assert calls == [0, 180]
    assert result == [{'xy': [300., 212.], 'box': [280., 200., 40., 24.], 'confidence': .85}]


def test_large_acne_crop_limits_work_and_restores_original_coordinates(monkeypatch):
    # The three 640px windows start at 0, 448, 640 in a 1280x640 detector view.
    image = np.zeros((1280, 2560, 3), np.uint8)
    mask = np.ones(image.shape[:2], np.uint8)
    output = np.array([[[100], [200], [40], [20], [.9]]], np.float32)
    monkeypatch.setattr(native_skin, 'infer', lambda *args: output)
    found = native_features.detect_acne_objects(image, mask, 'detector')
    assert sorted(point['xy'] for point in found) == [[200, 400], [1096, 400], [1480, 400]]
    assert min(item['box'] for item in found) == [160, 380, 80, 40]


@pytest.fixture
def acne_detector(tmp_path, monkeypatch):
    model = tmp_path / 'test.onnx'
    model.write_bytes(b'test model')
    manifest = {'target': 'acne', 'dataset': 'fixture', 'license': 'test',
                'sha256': hashlib.sha256(model.read_bytes()).hexdigest()}
    model.with_suffix('.onnx.json').write_text(json.dumps(manifest), encoding='utf-8')
    monkeypatch.setenv('SKINSCOPE_ACNE_ONNX', str(model))
    monkeypatch.delenv('SKINSCOPE_ACNE_CONFIDENCE', raising=False)
    output = np.array([[[100, 300], [100, 200], [20, 12], [18, 12], [.29, .23]]], np.float32)
    monkeypatch.setattr(native_skin, 'infer', lambda *args: output)
    return model


def test_acne_threshold_changes_results_and_comparison_identity(acne_detector, monkeypatch):
    image = np.zeros((400, 400, 3), np.uint8)
    args = image, np.ones(image.shape[:2], np.uint8), 600, {'acne': {'ok': True}}
    method, points, reasons = native_features._acne(*args)
    assert [point['xy'] for point in points] == [[100, 100]]
    assert not reasons
    assert method.startswith('acne-yolo-v3:')
    assert hashlib.sha256(acne_detector.read_bytes()).hexdigest() in method
    monkeypatch.setenv('SKINSCOPE_ACNE_CONFIDENCE', '0.20')
    changed, more, reasons = native_features._acne(*args)
    assert changed != method
    assert [point['confidence'] for point in more] == [.29, .23]
    assert not reasons


def test_changed_acne_weights_are_rejected_after_first_load(acne_detector):
    image = np.zeros((400, 400, 3), np.uint8)
    args = image, np.ones(image.shape[:2], np.uint8), 600, {'acne': {'ok': True}}
    assert native_features._acne(*args)[0].startswith('acne-yolo')
    acne_detector.write_bytes(b'not the verified model')
    assert native_features._acne(*args) == ('cv-candidates', [], ['acne_model_error'])


def test_warmup_verifies_the_same_detector_as_the_report(acne_detector, monkeypatch):
    image = np.zeros((400, 400, 3), np.uint8)
    args = image, np.ones(image.shape[:2], np.uint8), 600, {'acne': {'ok': True}}
    assert native_features.warm_up_acne() == native_features._acne(*args)[0]
    invalid = np.full((1, 5, 2), np.nan, np.float32)
    monkeypatch.setattr(native_skin, 'infer', lambda *args: invalid)
    with pytest.raises(ValueError):
        native_features.warm_up_acne()
    assert native_features._acne(*args) == ('cv-candidates', [], ['acne_model_error'])
    monkeypatch.delenv('SKINSCOPE_ACNE_ONNX')
    assert native_features.warm_up_acne() == 'cv-candidates'


def test_model_only_focus_gate_agrees_with_preview_and_never_relaxes_cv(acne_detector, monkeypatch):
    image = np.zeros((400, 400, 3), np.uint8)
    mask = np.ones(image.shape[:2], np.uint8)
    raw = {'focus': 16., 'acne': {'ok': False, 'reasons': ['focus']}}
    quality = raw.copy()
    source, points, reasons = native_features._acne(image, mask, 600, quality)
    assert source.startswith('acne-yolo') and len(points) == 1 and not reasons
    assert quality['acne'] == native_features.preview_acne_quality(raw)
    assert quality['acne']['ok']

    for gate in (dict(raw, focus=5.), dict(raw, acne={'ok': False, 'reasons': ['focus', 'pose']})):
        assert not native_features.preview_acne_quality(gate)['ok']
        assert native_features._acne(image, mask, 600, gate) == ('unavailable', [], gate['acne']['reasons'])

    monkeypatch.setattr(native_skin, 'infer', lambda *args: np.zeros((1, 6, 3), np.float32))
    assert not native_features.preview_acne_quality(raw)['ok']
    assert native_features._acne(image, mask, 600, raw) == (
        'unavailable', [], ['focus', 'acne_model_error'])
    assert not raw['acne']['ok']
    monkeypatch.delenv('SKINSCOPE_ACNE_ONNX')
    assert not native_features.preview_acne_quality(raw)['ok']
    assert native_features._acne(image, mask, 600, raw) == ('unavailable', [], ['focus'])


def test_malformed_manifest_cannot_break_quality_preview(acne_detector):
    acne_detector.with_suffix('.onnx.json').write_text('[]', encoding='utf-8')
    quality = {'focus': 20., 'acne': {'ok': False, 'reasons': ['focus']}}
    assert not native_features.preview_acne_quality(quality)['ok']


def test_offline_evaluation_uses_model_focus_gate_and_native_boxes(acne_detector, monkeypatch):
    from scripts import evaluate_acne

    photo = np.full((400, 400, 3), 140, np.uint8)
    mask = np.ones((400, 400), np.uint8)
    quality = {'focus': 18., 'acne': {'ok': False, 'reasons': ['focus']},
               'skin_coverage': 1., 'mask_source': 'test', 'face_width': 600}
    monkeypatch.setattr(assessment_service, 'score', lambda img: {
        'image': img, 'region_mask': mask, 'landmarks': np.zeros((478, 2))})
    monkeypatch.setattr(native_skin, 'prepare', lambda *args: (
        photo, mask, {'quality': quality, 'bounds': [0, 0, 400, 400]}))
    row = evaluate_acne.evaluate(photo, ((400, 400), [(90, 91, 110, 109)]),
                                 str(acne_detector), .25, False, False)
    assert row['acne_gate']['ok']
    assert row['yolo']['center_matches'] == 1


@pytest.mark.parametrize('threshold', ['0', '1.5', 'nan', 'bad'])
def test_invalid_acne_config_falls_back_instead_of_silently_counting_zero(
        acne_detector, monkeypatch, threshold):
    monkeypatch.setenv('SKINSCOPE_ACNE_CONFIDENCE', threshold)
    image = np.zeros((200, 200, 3), np.uint8)
    mask = np.ones(image.shape[:2], np.uint8)
    assert native_features._acne(image, mask, 600, {'acne': {'ok': True}}) == (
        'cv-candidates', [], ['acne_model_error'])
    assert native_features._acne(image, mask, 600, {'acne': {'ok': False, 'reasons': ['focus']}}) == (
        'unavailable', [], ['focus'])


def test_acne_validation_model_keeps_traditional_candidates(tmp_path, monkeypatch):
    model = tmp_path / 'pilot.onnx'
    model.write_bytes(b'pilot')
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    model.with_suffix('.onnx.json').write_text(
        '{"target":"acne","dataset":"pilot","license":"research","validation_only":true,'
        f'"sha256":"{digest}"}}', encoding='utf-8')
    monkeypatch.setenv('SKINSCOPE_ACNE_ONNX', str(model))
    monkeypatch.setattr(native_features.acne_visual, 'candidate_points', lambda *args: [(20, 30)])
    image = np.zeros((80, 80, 3), np.uint8)
    labels = np.ones(image.shape[:2], np.uint8)
    source, points, reasons = native_features._acne(image, labels, 600, {'acne': {'ok': True}})
    assert (source, points, reasons) == ('cv-candidates', [{'xy': [20, 30]}], ['acne_model_error'])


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
