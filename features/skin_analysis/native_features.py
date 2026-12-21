"""Spatial evidence calibrated in image pixels, separate from the legacy score protocol."""
from __future__ import annotations

import logging
import json
import os
from pathlib import Path

import cv2
import numpy as np

from . import acne_visual, native_skin, report_visuals
from .config import REGION_NAMES_BY_MASK_LABEL as REGIONS

LOG = logging.getLogger(__name__)
RED_THRESHOLD = 4.
RED_BINS = [-128, -8, -4, -2, 0, 2, 4, 6, 10, 16, 128]
MAP_LIMIT = 1100
TILE = 640
HALO = 96
ACNE_CONFIDENCE = .25
ACNE_MAX_EDGE = 1280
ACNE_MODEL_MIN_FOCUS = 12.


def _tiles(shape):
    height, width = shape
    step = TILE - 2 * HALO
    for y in range(0, height, step):
        for x in range(0, width, step):
            left, top = max(0, x-HALO), max(0, y-HALO)
            right, bottom = min(width, x+step+HALO), min(height, y+step+HALO)
            outer = np.s_[top:bottom, left:right]
            core = np.s_[y-top:min(y+step, height)-top, x-left:min(x+step, width)-left]
            yield left, top, outer, core


def _objects_from_model(image, path, confidence=ACNE_CONFIDENCE):
    h, w = image.shape[:2]
    square = np.full((TILE, TILE, 3), 114, np.uint8)
    square[:h, :w] = image
    tensor = cv2.dnn.blobFromImage(square, 1 / 255., swapRB=True)
    prediction = native_skin.infer(path, tensor)
    if prediction.ndim != 3 or prediction.shape[0] != 1 or prediction.shape[1] != 5:
        raise ValueError(f'Expected one-class YOLO [1,5,N], got {prediction.shape}')
    finite = np.isfinite(prediction[0]).all(axis=0)
    if not finite.any():
        raise ValueError('Acne detector returned no finite predictions')
    valid = finite & (prediction[0, 4] >= confidence)
    raw = prediction[0, :, valid]
    for cx, cy, width, height, score in raw:
        if not (0 <= cx < w and 0 <= cy < h and 2 <= min(width, height) <= max(width, height) <= 160
                and confidence <= score <= 1):
            continue
        x, y = max(0, cx-width/2), max(0, cy-height/2)
        yield [float(x), float(y), float(min(w, cx+width/2)-x), float(min(h, cy+height/2)-y)], float(score)


def _object_tiles(shape):
    """Use full windows at photo edges so overlapping windows retain their native scale."""
    def starts(length):
        edge = max(0, length - TILE)
        return (*range(0, edge, TILE - 2*HALO), edge)

    height, width = shape
    for top in starts(height):
        for left in starts(width):
            yield left, top, np.s_[top:top+TILE, left:left+TILE]


def detect_acne_objects(image, labels, path, confidence=ACNE_CONFIDENCE):
    """Limit CPU work to nine overlapping windows and return native crop coordinates."""
    h, w = labels.shape
    if max(h, w) > ACNE_MAX_EDGE:
        factor = ACNE_MAX_EDGE / max(h, w)
        size = max(1, round(w * factor)), max(1, round(h * factor))
        image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
        labels = cv2.resize(labels, size, interpolation=cv2.INTER_NEAREST)
    sx, sy = w / labels.shape[1], h / labels.shape[0]
    boxes, scores = [], []
    for x, y, window in _object_tiles(labels.shape):
        mask = labels[window] > 0
        if not mask.any():
            continue
        for (left, top, width, height), score in _objects_from_model(image[window], path, confidence):
            cx, cy = int(left+width/2), int(top+height/2)
            supported = mask[int(top):int(np.ceil(top+height)), int(left):int(np.ceil(left+width))]
            if mask[cy, cx] and supported.size and supported.mean() >= .7:
                boxes.append([(x+left)*sx, (y+top)*sy, width*sx, height*sy])
                scores.append(score)
    kept = cv2.dnn.NMSBoxes(boxes, scores, confidence, .30) if boxes else []
    return [
        {'xy': [round(boxes[i][0]+boxes[i][2]/2, 1), round(boxes[i][1]+boxes[i][3]/2, 1)],
         'box': [round(p, 1) for p in boxes[i]], 'confidence': round(scores[i], 4)}
        for i in np.asarray(kept, dtype=int).reshape(-1)
    ]


def _configured_acne():
    value = os.environ.get('SKINSCOPE_ACNE_ONNX', '').strip()
    if not value:
        return None
    path = str((native_skin.PROJECT / Path(value).expanduser()).resolve())
    identity = native_skin.model_identity(path)
    manifest = json.loads(Path(path + '.json').read_text(encoding='utf-8'))
    if (not isinstance(manifest, dict) or manifest.get('target') != 'acne'
            or manifest.get('sha256') != identity
            or manifest.get('validation_only')
            or not manifest.get('dataset') or not manifest.get('license')):
        raise ValueError('Acne model is validation-only or its provenance is missing or does not match')
    confidence = float(os.environ.get('SKINSCOPE_ACNE_CONFIDENCE') or ACNE_CONFIDENCE)
    if not 0 < confidence < 1:
        raise ValueError('SKINSCOPE_ACNE_CONFIDENCE must be between 0 and 1')
    # Spatial comparison only matches points from identical detector settings.
    method = f'acne-yolo-v3:{identity}:conf={confidence}:edge={ACNE_MAX_EDGE}'
    return path, confidence, method


def warm_up_acne():
    model = _configured_acne()
    if model is None:
        return 'cv-candidates'
    path, confidence, method = model
    list(_objects_from_model(np.full((TILE, TILE, 3), 114, np.uint8), path, confidence))
    return method


def model_acne_quality(quality):
    """Only the detector may use moderately sharp skin. Keep every other veto."""
    gate = quality['acne']
    if gate.get('reasons') == ['focus'] and quality.get('focus', 0) >= ACNE_MODEL_MIN_FOCUS:
        return {'ok': True, 'reasons': [], 'requires_model': True}
    return gate


def preview_acne_quality(quality):
    gate = model_acne_quality(quality)
    if gate.get('requires_model'):
        try:
            if warm_up_acne() != 'cv-candidates':
                return gate
        except Exception as error:
            LOG.warning('Acne model unavailable at preview: %s', error)
    return quality['acne']


def _acne(image, labels, width, quality):
    gate = model_acne_quality(quality)
    if not gate['ok']:
        return 'unavailable', [], gate['reasons']
    reasons = []
    try:
        model = _configured_acne()
        if model is not None:
            path, confidence, method = model
            points = detect_acne_objects(image, labels, path, confidence)
            quality['acne'] = gate
            return method, points, []
    except Exception as error:
        LOG.warning('Acne model unavailable: %s', error)
        reasons.append('acne_model_error')
    if not quality['acne']['ok']:
        return 'unavailable', [], quality['acne']['reasons'] + reasons
    return 'cv-candidates', acne_candidates(image, labels, width), reasons


def acne_candidates(image, labels, width):
    # Legacy candidate method receives unscaled native tiles. A blob has no model confidence.
    points = []
    for x, y, outer, core in _tiles(labels.shape):
        mask = labels[outer] > 0
        if np.count_nonzero(mask[core]) < 100:
            continue
        tx, ty = core[1].start, core[0].start
        for px, py in acne_visual.candidate_points(image[outer], mask, min(width, 1350)):
            if tx <= px < core[1].stop and ty <= py < core[0].stop:
                points.append({'xy': [x+px, y+py]})
    return points


def _pores(image, labels):
    points = []
    for x, y, outer, core in _tiles(labels.shape):
        skin = labels[outer] > 0
        if np.count_nonzero(skin[core]) < 100:
            continue
        bgr = image[outer]
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
        response = np.zeros(gray.shape, np.float32)
        work = gray.astype(np.float32)
        for sigma in (.8, 1.4, 2.3, 3.6):
            small = cv2.GaussianBlur(work, (0, 0), sigma)
            large = cv2.GaussianBlur(work, (0, 0), sigma * 1.8)
            np.maximum(response, large-small, out=response)
        local_a = cv2.GaussianBlur(lab[:, :, 1].astype(np.float32), (0, 0), 9)
        eligible = (cv2.erode(skin.astype(np.uint8), np.ones((15, 15), np.uint8)) != 0) & (
            lab[:, :, 1].astype(np.float32) - local_a < 3.) & (gray > 42) & (gray < 239)
        if not eligible.any():
            continue
        threshold = max(3.2, float(np.percentile(response[eligible], 98)))
        _, _, stats, centers = cv2.connectedComponentsWithStats((eligible & (response >= threshold)).astype(np.uint8))
        for (px, py), (_, _, w, h, area) in zip(centers[1:], stats[1:]):
            if not (3 <= area <= 160 and min(w, h) / max(w, h) >= .55 and area >= .55*w*h):
                continue
            if core[1].start <= px < core[1].stop and core[0].start <= py < core[0].stop:
                points.append({'xy': [round(x+px, 1), round(y+py, 1)], 'diameter_px': round((area*4/np.pi)**.5, 1)})
    return points


def _background(values, skin, sigma):
    support = cv2.GaussianBlur(skin, (0, 0), sigma)
    return np.divide(cv2.GaussianBlur(values * skin, (0, 0), sigma), np.maximum(support, 1e-4))


def map_measurements(image, labels):
    lab = cv2.cvtColor(image.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    light, a, b = cv2.split(lab)
    skin = (labels > 0).astype(np.float32)
    smooth_skin = cv2.erode(skin, np.ones((7, 7), np.uint8)) > 0
    labels = np.where(smooth_skin & (light > 15) & (light < 96), labels, 0).astype(np.uint8)
    radius = max(8., image.shape[1] * .025)
    # Nearby patch support excludes eyes, mouth, occluders and other non-skin pixels.
    residual = [channel - _background(channel, skin, radius) for channel in (light, a, b)]
    micro = np.abs(cv2.GaussianBlur(light, (0, 0), .9) - cv2.GaussianBlur(light, (0, 0), 2.4))
    dark = np.maximum(0, -residual[0])
    chroma = np.hypot(residual[1], residual[2])
    packed = np.dstack((np.clip(np.rint(residual[1]*4+128), 0, 255), np.clip(np.rint(micro*16), 0, 255),
                        np.clip(np.rint(dark*8), 0, 255), np.clip(np.rint(chroma*8), 0, 255))).astype(np.uint8)
    return labels, packed, chroma


def _encode(image):
    success, buf = cv2.imencode('.png', image, [cv2.IMWRITE_PNG_COMPRESSION, 2])
    if not success:
        raise ValueError('Cannot encode evidence map')
    return buf.tobytes()


def redness_layers(preview, labels):
    """Build visual layers; lesion-area measurements still use local Lab residuals."""
    skin = labels > 0
    if not skin.any():
        return {}
    face = cv2.convexHull(cv2.findNonZero(skin.astype(np.uint8)))
    coverage = np.zeros(skin.shape, np.uint8)
    cv2.fillConvexPoly(coverage, face, 1)
    _, _, width, _ = cv2.boundingRect(face)
    view, overlay, _ = report_visuals.render_redness(preview, coverage > 0, width, skin)
    ok, encoded = cv2.imencode('.webp', view, [cv2.IMWRITE_WEBP_QUALITY, 93])
    return {'redness': encoded.tobytes(), 'redness_overlay': _encode(overlay)} if ok else {}


def measure(native, analysis, labels, points, *, save=True):
    prepared = native_skin.prepare(native, analysis, labels, points)
    if prepared is None:
        return None, {}
    crop, mask, meta = prepared
    quality = meta['quality']
    width = quality['face_width']
    source, acne, reasons = _acne(crop, mask, width, quality)
    pores = _pores(crop, mask) if quality['pore']['ok'] else None
    left, top, w, h = meta['bounds']
    factor = min(1., MAP_LIMIT / max(w, h))
    size = (max(1, round(w*factor)), max(1, round(h*factor)))
    preview = cv2.resize(crop, size, interpolation=cv2.INTER_AREA)
    small_labels = cv2.resize(mask, size, interpolation=cv2.INTER_NEAREST)
    valid, packed, chroma = map_measurements(preview, small_labels)
    projected = cv2.resize(valid, mask.shape[::-1], interpolation=cv2.INTER_NEAREST)
    red, texture, dark = (packed[:, :, 0].astype(float)/4-32, packed[:, :, 1].astype(float)/16,
                          packed[:, :, 2].astype(float)/8)
    high = red >= RED_THRESHOLD
    uneven = (dark >= 4) & (chroma >= 2.)
    results = {}
    for index, key in ((0, 'all'), *REGIONS.items()):
        selected = valid > 0 if index == 0 else valid == index
        area = int(np.count_nonzero(selected))
        if area < 100:
            continue
        each = {'effective_pixels': int(np.count_nonzero(projected > 0 if not index else projected == index))}
        if quality['redness']['ok']:
            each['redness'] = {'area_percent': round(100.*np.mean(high[selected]), 2),
                               'mean_relative_a': round(float(red[selected].mean()), 2),
                               'histogram': np.histogram(red[selected], bins=RED_BINS)[0].tolist()}
        if quality['texture']['ok']:
            each['texture'] = {'relative_strength': round(float(texture[selected].mean()), 3)}
        if quality['pigment']['ok']:
            each['pigment'] = {'area_percent': round(100.*np.mean(uneven[selected]), 2),
                               'local_chroma_delta': round(float(chroma[selected].mean()), 2)}
        results[key] = each
    for candidates in (acne, pores or []):
        accepted = []
        for candidate in candidates:
            x, y = candidate['xy']
            key = REGIONS.get(int(projected[int(y), int(x)]))
            if key is None:
                continue
            candidate['region'] = key
            candidate['xy'] = [x+left, y+top]
            if 'box' in candidate:
                candidate['box'][0] += left
                candidate['box'][1] += top
            accepted.append(candidate)
        candidates[:] = accepted
    for key, item in results.items():
        for metric, candidates in (('acne', acne if source != 'unavailable' else None), ('pore', pores)):
            if candidates is not None:
                chosen = [c for c in candidates if key == 'all' or c['region'] == key]
                item[metric] = {'count': len(chosen), 'per_megapixel': round(len(chosen)*1e6/max(1, item['effective_pixels']), 2)}
                if metric == 'pore':
                    item[metric]['diameter_bins_px'] = [0, 3, 5, 8, 16]
                    item[metric]['diameter_histogram'] = np.histogram([c['diameter_px'] for c in chosen], [0, 3, 5, 8, 16])[0].tolist()
    meta.update({'map_size': list(size), 'regions': results, 'red_bins': RED_BINS,
                 'acne': {'method': source, 'candidates': acne, 'reasons': reasons},
                 'pores': {'method': 'native-dog', 'candidates': pores}})
    for name, area in (('redness', high), ('pigment', uneven)):
        if not quality[name]['ok']:
            continue
        contours, _ = cv2.findContours((area & (valid > 0)).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        regions = sorted((c for c in contours if cv2.contourArea(c) >= 10), key=cv2.contourArea, reverse=True)
        meta[name + '_outlines'] = [
            (cv2.approxPolyDP(c, 1.2, True)[:, 0] * [w/size[0], h/size[1]] + [left, top]).round(1).tolist()
            for c in regions[:100]
        ]
    assets = {'native_labels': _encode(valid), 'native_maps': _encode(packed)} if save else {}
    if save:
        assets.update(redness_layers(preview, valid))
    return meta, assets
