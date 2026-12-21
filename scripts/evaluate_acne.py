"""Evaluate SkinScope's tiled ONNX and traditional candidates on held-out ACNE04 originals."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import tarfile
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import config
from features.skin_analysis import native_features, native_skin
from scripts.native_experiment import peak_memory_mb
from scripts.prepare_acne04 import load_annotations
from services import assessment_service


def overlap(predicted, expected):
    px, py, w, h = predicted
    x1, y1, x2, y2 = expected
    area = max(0, min(px+w, x2)-max(px, x1)) * max(0, min(py+h, y2)-max(py, y1))
    return area / (w*h + (x2-x1)*(y2-y1) - area)


def box_matches(predicted, targets):
    available = set(range(len(targets)))
    for item in sorted(predicted, key=lambda entry: -entry['confidence']):
        best = max(available, key=lambda i: overlap(item['box'], targets[i]), default=None)
        if best is not None and overlap(item['box'], targets[best]) >= .5:
            available.remove(best)
    return len(targets) - len(available)


def center_matches(predicted, targets):
    """Match both methods on the same center-in-box criterion."""
    edges = []
    for i, item in enumerate(predicted):
        x, y = item['xy']
        for j, (x1, y1, x2, y2) in enumerate(targets):
            if x1 <= x <= x2 and y1 <= y <= y2:
                distance = ((2*x-x1-x2)/(x2-x1))**2 + ((2*y-y1-y2)/(y2-y1))**2
                edges.append((distance, i, j))
    used_predictions, used_targets = set(), set()
    for _, i, j in sorted(edges):
        if i not in used_predictions and j not in used_targets:
            used_predictions.add(i)
            used_targets.add(j)
    return len(used_targets)


def aggregate(rows, method, metric):
    tp = sum(row[method][metric] for row in rows)
    detections = sum(row[method]['count'] for row in rows)
    labels = sum(row['target_count'] for row in rows)
    delays = [row[method]['seconds'] for row in rows]
    return {'precision': tp / detections if detections else None, 'recall': tp / labels if labels else None,
            'detections': detections, 'matches': tp, 'references': labels,
            'fp_per_photo': (detections - tp)/len(rows) if rows else None,
            'count_mae': sum(abs(row[method]['count'] - row['target_count']) for row in rows)/len(rows) if rows else None,
            'p50_seconds': float(np.median(delays)) if rows else None,
            'p95_seconds': float(np.percentile(delays, 95)) if rows else None}


def timed(read, targets, *, boxes=False):
    start = perf_counter()
    detections = read()
    result = {'count': len(detections), 'seconds': round(perf_counter()-start, 3),
              'center_matches': center_matches(detections, targets)}
    if boxes:
        result['iou50_matches'] = box_matches(detections, targets)
    return result


def evaluate(photo, voc, model, confidence, ablate, include_rejected):
    size, boxes = voc
    if photo.shape[1::-1] != size:
        return {'not_evaluated': ['decoded_size_differs_from_annotations']}
    baseline = assessment_service.score(photo)
    prepared = native_skin.prepare(photo, baseline['image'], baseline['region_mask'], baseline['landmarks'])
    if prepared is None:
        return {'not_evaluated': ['no_valid_face_mask']}
    crop, labels, data = prepared
    quality = data['quality']
    gate = native_features.model_acne_quality(quality)
    row = {'skin_coverage': quality['skin_coverage'], 'mask_source': quality['mask_source'],
           'face_width': quality['face_width'], 'acne_gate': gate}
    if not gate['ok']:
        row['not_evaluated'] = gate['reasons']
        if not include_rejected:
            return row
    left, top, width, height = data['bounds']
    targets = []
    for x1, y1, x2, y2 in boxes:
        x, y = (x1+x2)//2-left, (y1+y2)//2-top
        if not (x2 > x1 and y2 > y1 and 0 <= x < width and 0 <= y < height and labels[y, x] > 0):
            continue
        targets.append((max(0, x1-left), max(0, y1-top), min(width, x2-left), min(height, y2-top)))
    row.update(target_count=len(targets), original_target_count=len(boxes),
               yolo=timed(lambda: native_features.detect_acne_objects(crop, labels, model, confidence),
                          targets, boxes=True),
               traditional=timed(lambda: native_features.acne_candidates(crop, labels, quality['face_width']),
                                 targets))
    if ablate:
        unmasked = np.ones(labels.shape, np.uint8)
        row['yolo_without_skin_mask'] = timed(
            lambda: native_features.detect_acne_objects(crop, unmasked, model, confidence), targets, boxes=True)
    return row


def summarize(rows, ablate):
    metrics = {name: aggregate(rows, name, 'center_matches') for name in ('yolo', 'traditional')}
    metrics['yolo_iou50'] = aggregate(rows, 'yolo', 'iou50_matches')
    if ablate:
        metrics['yolo_without_skin_mask'] = aggregate(rows, 'yolo_without_skin_mask', 'center_matches')
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('photos', 'detections', 'split-manifest', 'model', 'output'):
        parser.add_argument('--' + arg, required=True, type=Path)
    parser.add_argument('--split', choices=('val', 'test'), default='test')
    parser.add_argument('--confidence', type=float, default=native_features.ACNE_CONFIDENCE)
    parser.add_argument('--ablate', action='store_true')
    parser.add_argument('--research-include-rejected', action='store_true',
                        help='For offline analysis only, report rejected cases in a separate group')
    args = parser.parse_args()
    if not 0 < args.confidence < 1:
        parser.error('Confidence must be between 0 and 1')
    config.load_env()
    dataset = json.loads(args.split_manifest.read_text(encoding='utf-8'))
    records = [r for r in dataset['records'] if r['split'] == args.split]
    with tarfile.open(args.detections) as annotations:
        labelled, _ = load_annotations(annotations, dataset['fold'])
    model = str(args.model.resolve())
    digest = native_skin.model_identity(model)
    native_skin.infer(model, np.zeros((1, 3, 640, 640), np.float32))
    rows = []
    with tarfile.open(args.photos) as images:
        photos = {Path(member.name).stem: member for member in images.getmembers()
                  if member.isfile() and Path(member.name).suffix.lower() in ('.jpg', '.jpeg')}
        for record in records:
            name = record['source']
            raw = images.extractfile(photos[name]).read()
            if hashlib.sha256(raw).hexdigest() != record['sha256']:
                raise ValueError(f'Held-out source hash changed: {name}')
            try:
                row = evaluate(assessment_service.decode_image(raw), labelled[name], model,
                               args.confidence, args.ablate, args.research_include_rejected)
            except (assessment_service.NoFaceError, assessment_service.MultipleFacesError,
                    assessment_service.RegionTooSmallError) as error:
                row = {'not_evaluated': [error.code]}
            rows.append({'source': name, **row})
    eligible = [row for row in rows if 'not_evaluated' not in row]
    research = [row for row in rows if 'not_evaluated' in row and 'yolo' in row]
    summary = {'model_sha256': digest, 'fold': dataset['fold'], 'split': args.split,
               'confidence': args.confidence, 'eligible': len(eligible), 'photos': len(rows),
               'labels_in_eligible_skin': sum(row['target_count'] for row in eligible),
               'labels_in_eligible_originals': sum(row['original_target_count'] for row in eligible),
               'rejected': dict(Counter(reason for row in rows for reason in row.get('not_evaluated', []))),
               'mask_sources': dict(Counter(row['mask_source'] for row in rows if 'mask_source' in row)),
               'peak_working_set_mib': peak_memory_mb(), 'metrics': summarize(eligible, args.ablate)}
    if args.research_include_rejected:
        summary['rejected_case_research'] = {'photos': len(research),
                                              'metrics': summarize(research, args.ablate)}
    args.output.write_text(json.dumps({'summary': summary, 'photos': rows}, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
