"""Authenticated read-time registration and comparison of independently computed evidence."""
from __future__ import annotations

import hashlib

import cv2
import numpy as np

from features.skin_analysis.config import REGION_NAMES_BY_MASK_LABEL as REGIONS
from features.skin_analysis.native_features import RED_THRESHOLD
from features.skin_analysis.native_skin import REGISTRATION_POINTS
from models import db
from services import history_service


def _photo_info(record):
    from services import assessment_service as assessment

    if not record.get('image_path'):
        return None, None
    # For older and burst records, a saved image may be viewable but is not necessarily
    # the data source of every historical metric.
    photo = assessment._saved_photo({**record, 'frame_count': 1})
    if photo is None:
        return None, None
    evidence = (record.get('visuals') or {}).get('native')
    if evidence:
        return np.asarray(evidence['landmarks'], np.float64), evidence['image_sha256']
    try:
        raw = photo.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        image = assessment.decode_image(raw)
    except (OSError, assessment.DecodeError):
        return None, None
    small, _ = assessment.prepare_image(image)
    detector = assessment.get_detector()
    with assessment._infer_lock:
        pts, _, _, count = assessment.detect_faces(small, detector)
    if count != 1:
        return None, digest
    scale = np.asarray(image.shape[1::-1]) / small.shape[1::-1]
    return pts[list(REGISTRATION_POINTS)] * scale, digest


def register(earlier, later):
    if earlier is None or later is None:
        return None, {'ok': False, 'reason': 'landmarks_missing'}
    width = float(np.ptp(earlier[[9, 10], 0]))
    if width < 120:
        return None, {'ok': False, 'reason': 'face_too_small'}
    matrix, inliers = cv2.estimateAffinePartial2D(
        later, earlier, method=cv2.RANSAC, ransacReprojThreshold=width*.025,
    )
    if matrix is None:
        return None, {'ok': False, 'reason': 'alignment_failed'}
    residuals = np.linalg.norm(later @ matrix[:, :2].T + matrix[:, 2] - earlier, axis=1)
    median, p90 = [float(v) / width for v in np.percentile(residuals, [50, 90])]
    fraction = float(np.mean(inliers))
    scale = float(np.linalg.norm(matrix[0, :2]))
    ok = median <= .020 and p90 <= .050 and fraction >= .75 and .48 <= scale <= 2.05
    return matrix if ok else None, {
        'ok': ok, 'method': 'similarity-ransac', 'median_error_face_width': round(median, 4),
        'p90_error_face_width': round(p90, 4), 'inlier_fraction': round(fraction, 4),
        'scale': round(scale, 4), 'reason': None if ok else 'alignment_failed',
    }


def _map_to_native(evidence):
    x, y, w, h = evidence['bounds']
    mw, mh = evidence['map_size']
    return np.array([[w/mw, 0, x], [0, h/mh, y], [0, 0, 1.]])


def _asset(record_id, kind, flags):
    raw = db.load_assessment_visual_asset(record_id, kind)
    return cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), flags) if raw else None


def _candidates(evidence, matrix, common):
    mapped = []
    for candidate in evidence['acne']['candidates']:
        xy = np.asarray(candidate['xy'], dtype=float)
        aligned = matrix[:2, :2] @ xy + matrix[:2, 2]
        x, y = map(int, np.rint(aligned))
        if 0 <= y < common.shape[0] and 0 <= x < common.shape[1] and common[y, x]:
            mapped.append((candidate, aligned, REGIONS[int(common[y, x])]))
    return mapped


def match_candidates(first, second, radius):
    pairs = []
    for i, (_, xy, zone) in enumerate(first):
        for j, (_, other, other_zone) in enumerate(second):
            if zone != other_zone:
                continue
            distance = float(np.linalg.norm(xy - other))
            if distance <= radius:
                pairs.append((distance, i, j))
    seen_first, seen_second, results = set(), set(), []
    for _, i, j in sorted(pairs):
        if i in seen_first or j in seen_second:
            continue
        seen_first.add(i)
        seen_second.add(j)
        results.append({'status': 'persistent', 'region': first[i][2], 'before': first[i][0], 'after': second[j][0]})
    results.extend({'status': 'not_detected', 'region': zone, 'before': point, 'after': None}
                   for i, (point, _, zone) in enumerate(first) if i not in seen_first)
    results.extend({'status': 'new', 'region': zone, 'before': None, 'after': point}
                   for j, (point, _, zone) in enumerate(second) if j not in seen_second)
    return results


def quantify(records, evidence, matrix):
    ids = [r['id'] for r in records]
    masks = [_asset(i, 'native_labels', cv2.IMREAD_GRAYSCALE) for i in ids]
    samples = [_asset(i, 'native_maps', cv2.IMREAD_UNCHANGED) for i in ids]
    if any(v is None for v in (*masks, *samples)):
        return None, 'evidence_missing'
    first_to_map = np.linalg.inv(_map_to_native(evidence[0]))
    later_native = np.vstack((matrix, [0, 0, 1]))
    transform = (first_to_map @ later_native @ _map_to_native(evidence[1]))[:2]
    mapped_labels = cv2.warpAffine(masks[1], transform, masks[0].shape[::-1], flags=cv2.INTER_NEAREST)
    common = np.where((masks[0] == mapped_labels) & (masks[0] > 0), masks[0], 0)
    coverage = np.count_nonzero(common) / max(1, np.count_nonzero((masks[0] > 0) | (mapped_labels > 0)))
    if coverage < .62:
        return None, 'coverage'
    resampled = cv2.warpAffine(samples[1], transform, masks[0].shape[::-1])
    quality = [r['quality'] for r in evidence]
    delta_regions = None
    if all(q['redness']['ok'] for q in quality):
        first_red = samples[0][:, :, 0].astype(np.int16)
        second_red = resampled[:, :, 0].astype(np.int16)
        cutoff = RED_THRESHOLD*4+128
        delta_regions = {}
        native = _map_to_native(evidence[0])
        for key, change in (
            ('higher', (second_red >= cutoff) & (first_red < cutoff) & (second_red-first_red >= 12)),
            ('lower', (first_red >= cutoff) & (second_red < cutoff) & (first_red-second_red >= 12)),
        ):
            contours, _ = cv2.findContours((change & (common > 0)).astype(np.uint8),
                                           cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            selected = sorted((c for c in contours if cv2.contourArea(c) >= 12), key=cv2.contourArea, reverse=True)
            delta_regions[key] = [(cv2.approxPolyDP(c, 1.2, True)[:, 0] @ native[:2, :2].T
                                   + native[:2, 2]).round(2).tolist() for c in selected[:80]]
    methods = [r['acne']['method'] for r in evidence]
    matches = None
    if methods[0] == methods[1] != 'unavailable':
        before = _candidates(evidence[0], first_to_map, common)
        after = _candidates(evidence[1], first_to_map @ later_native, common)
        radius = quality[0]['face_width'] * first_to_map[0, 0] * .018
        matches = match_candidates(before, after, radius)
    regions = {}
    for label, name in ((0, 'all'), *REGIONS.items()):
        zone = common > 0 if label == 0 else common == label
        count = int(np.count_nonzero(zone))
        if count < 100:
            continue
        values = {'common_pixels': count}
        a, b = samples[0][zone], resampled[zone]
        if all(q['redness']['ok'] for q in quality):
            values['high_redness_pct'] = [
                round(100 * float(np.mean(frame[:, 0] >= RED_THRESHOLD*4+128)), 2) for frame in (a, b)]
            values['relative_redness'] = [round(float(frame[:, 0].mean()/4-32), 2) for frame in (a, b)]
        if all(q['texture']['ok'] for q in quality):
            values['texture_strength'] = [round(float(frame[:, 1].mean()/16), 3) for frame in (a, b)]
        if all(q['pigment']['ok'] for q in quality):
            values['local_darkness'] = [round(float(frame[:, 2].mean()/8), 3) for frame in (a, b)]
            if a.shape[1] == b.shape[1] == 4:
                values['local_color_difference'] = [round(float(frame[:, 3].mean()/8), 3) for frame in (a, b)]
                values['pigment_candidate_pct'] = [
                    round(100.*float(np.mean((frame[:, 2]>=32)&(frame[:, 3]>=16))), 2) for frame in (a,b)]
        if matches is not None:
            items = [m for m in matches if name == 'all' or m['region'] == name]
            values['acne_count'] = [sum(m[side] is not None for m in items) for side in ('before', 'after')]
        regions[name] = values
    return {'regions': regions, 'matches': matches, 'common_coverage': round(coverage, 4),
            'redness_changes': delta_regions}, None


def compare(user_id, first, second):
    if first == second:
        return None
    records = [history_service.get_assessment_owned(i, user_id, include_visuals=True) for i in (first, second)]
    if any(r is None for r in records):
        return None
    records.sort(key=lambda r: (r['create_time'] or '', r['id']))
    pictures = [_photo_info(record) for record in records]
    matrix, registration = register(pictures[0][0], pictures[1][0])
    evidence = [(r.get('visuals') or {}).get('native') for r in records]
    reasons = []
    if pictures[0][1] and pictures[0][1] == pictures[1][1]:
        reasons.append('same_photo')
    if records[0]['algorithm_version'] != records[1]['algorithm_version']:
        reasons.append('baseline_version')
    if not all(r.get('frame_count') == 1 and not r.get('is_demo') for r in records):
        reasons.append('capture_protocol')
    if not all(evidence):
        reasons.append('evidence_missing')
    else:
        a, b = evidence
        if a['version'] != b['version'] or a['quality']['mask_source'] != b['quality']['mask_source']:
            reasons.append('evidence_version')
        if not all(e['quality']['comparison']['ok'] for e in evidence):
            reasons.append('capture_quality')
        qa, qb = a['quality'], b['quality']
        if (abs(qa['median_light'] - qb['median_light']) > 24
                or max(qa['face_width'], qb['face_width']) / max(1, min(qa['face_width'], qb['face_width'])) > 1.6
                or abs(qa['roll'] - qb['roll']) > 12
                or abs(qa['yaw_proxy'] - qb['yaw_proxy']) > .10):
            reasons.append('capture_difference')
    if matrix is None:
        reasons.append(registration['reason'])
    measurements = None
    if not reasons:
        measurements, why = quantify(records, evidence, matrix)
        if why:
            reasons.append(why)
    previews = []
    for record, enhanced in zip(records, evidence):
        visuals = record.get('visuals') or {}
        previews.append({
            'id': record['id'], 'date': record['create_time'], 'image': bool(record['image_path']),
            'size': enhanced['image_size'] if enhanced else [record['image_width'], record['image_height']],
            'baseline': record['algorithm_version'], 'geometry': visuals.get('acne'),
            'native': enhanced, 'layers': {k: visuals[k] for k in ('redness', 'texture')
                                          if k in visuals and (not enhanced or enhanced['quality'][k]['ok'])},
        })
    return {'records': previews, 'registration': registration,
            'transform': matrix.round(8).tolist() if matrix is not None else None,
            'reasons': reasons, 'measurements': measurements}
