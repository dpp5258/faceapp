"""Map conservative skin labels to the original pixels without upscaling the photo."""
from __future__ import annotations

import hashlib
import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock

import cv2
import numpy as np

from .analyzer import LIP_LANDMARKS

VERSION = 'native-1.0.0'
VISION_LOCK = Lock()
LOGGER = logging.getLogger(__name__)
REGISTRATION_POINTS = (33, 133, 362, 263, 168, 6, 1, 98, 327, 234, 454, 10, 152)
PROJECT = Path(__file__).resolve().parents[2]


def model_identity(path):
    # A model can be replaced in place while the service is running.
    stat = Path(path).stat()
    return _file_digest(path, stat.st_size, stat.st_mtime_ns, stat.st_ino)


@lru_cache(maxsize=2)
def _file_digest(path, size, mtime_ns, inode):
    with Path(path).open('rb') as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def configured_face_parser():
    value = os.environ.get('SKINSCOPE_FACE_PARSER_ONNX')
    if not value:
        return None
    path = str((PROJECT / Path(value).expanduser()).resolve())
    digest = model_identity(path)
    expected = os.environ.get('SKINSCOPE_FACE_PARSER_SHA256', '').strip().lower()
    if expected and digest != expected:
        raise ValueError('Face parser SHA-256 differs from its configured release digest')
    return path, digest


def onnx_model(path):
    return _load_onnx(path, model_identity(path))


@lru_cache(maxsize=2)
def _load_onnx(path, digest):
    """Prefer the optional CPU runtime. Simple compatible graphs also run through OpenCV."""
    try:
        import onnxruntime as ort
    except ImportError:
        return cv2.dnn.readNetFromONNX(path)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    return ort.InferenceSession(path, sess_options=options, providers=['CPUExecutionProvider'])


def infer(model_path, tensor):
    with VISION_LOCK:
        model = onnx_model(model_path)
        if hasattr(model, 'get_inputs'):
            return model.run(None, {model.get_inputs()[0].name: tensor})[0]
        model.setInput(tensor)
        result = model.forward()
        return result


def semantic_skin(image, path):
    # yakhyo/face-parsing release contract: RGB 512px, ImageNet normalization, 19 classes.
    rgb = cv2.cvtColor(cv2.resize(image, (512, 512)), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    rgb -= np.float32([.485, .456, .406])
    rgb /= np.float32([.229, .224, .225])
    logits = infer(path, np.ascontiguousarray(rgb.transpose(2, 0, 1)[None]))
    if logits.ndim != 4 or logits.shape[:2] != (1, 19) or not np.isfinite(logits).all():
        raise ValueError(f'Expected face parsing logits [1,19,H,W], got {logits.shape}')
    labels = logits[0].argmax(axis=0).astype(np.uint8)
    labels = cv2.resize(labels, image.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    return np.isin(labels, (1, 10))


def warm_up_face_parser():
    model = configured_face_parser()
    if model is None:
        return 'landmark-conservative'
    path, digest = model
    semantic_skin(np.zeros((32, 32, 3), np.uint8), path)
    return 'face-parsing:' + digest


def _exclude_features(shape, points, face_width, conservative):
    from mediapipe.tasks.python.vision.face_landmarker import FaceLandmarksConnections as Mesh

    exclusion = np.zeros(shape, np.uint8)
    groups = [LIP_LANDMARKS]
    for eye, brow in ((Mesh.FACE_LANDMARKS_LEFT_EYE, Mesh.FACE_LANDMARKS_LEFT_EYEBROW),
                      (Mesh.FACE_LANDMARKS_RIGHT_EYE, Mesh.FACE_LANDMARKS_RIGHT_EYEBROW)):
        indexes = tuple(edge.start for edge in eye + brow)
        if conservative:
            # Exclude an entire periorbital band when there is no pixel classifier for glasses.
            hull = cv2.convexHull(points[list(indexes)].astype(np.int32))
            surround = np.zeros(shape, np.uint8)
            cv2.fillConvexPoly(surround, hull, 1)
            w, h = max(1, round(face_width * .06)), max(1, round(face_width * .095))
            exclusion |= cv2.dilate(surround, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*w+1, 2*h+1)))
        else:
            groups.append(indexes)
    for indexes in groups:
        cv2.fillConvexPoly(exclusion, cv2.convexHull(points[list(indexes)].astype(np.int32)), 1)
    radius = max(1, round(face_width * .01))
    return cv2.dilate(exclusion, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1, 2*radius+1)))


def _near_eye_occluders(image, labels, points, width):
    """Exclude connected dark frame-like structures near the eyes in fallback mode."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    skin = gray[labels > 0]
    if not skin.size:
        return np.zeros(labels.shape, np.uint8)
    background = cv2.GaussianBlur(gray, (0, 0), max(2.5, width*.023))
    below = background.astype(np.int16) - gray
    eye_height = (int(points[33, 1])+int(points[263, 1]))/2
    band = np.arange(gray.shape[0])
    near_eyes = (band >= eye_height-.16*width) & (band <= eye_height+.43*width)
    dark = ((below > 15) & (gray < np.median(skin)-23) & near_eyes[:, None]).astype(np.uint8)
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    _, mapping, stats, _ = cv2.connectedComponentsWithStats(dark)
    chosen = np.zeros(len(stats), np.uint8)
    for i, (_, _, w, h, area) in enumerate(stats[1:], 1):
        if max(w, h) >= width*.042 and area >= width*.09:
            chosen[i] = 1
    frame = chosen[mapping]
    radius = max(2, round(width*.021))
    return cv2.dilate(frame, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1, 2*radius+1)))


def prepare(native, analysis, labels, points):
    """Return a native crop, projected labels, versioned capture checks and stable landmarks."""
    x, y, w, h = cv2.boundingRect(labels)
    if not w or not h:
        return None
    sx, sy = np.asarray(native.shape[1::-1]) / analysis.shape[1::-1]
    left, top = int(np.floor(x * sx)), int(np.floor(y * sy))
    right, bottom = min(native.shape[1], int(np.ceil((x+w)*sx))), min(native.shape[0], int(np.ceil((y+h)*sy)))
    roi = native[top:bottom, left:right]
    aw = max(1, int(np.ptp(points[:, 0])))
    padding = max(1, round(aw * .20))
    ax, ay = max(0, x-padding), max(0, y-padding)
    ar, ab = min(analysis.shape[1], x+w+padding), min(analysis.shape[0], y+h+padding)
    region_labels = labels[ay:ab, ax:ar].copy()
    source = 'landmark-conservative'
    semantic = None
    try:
        model = configured_face_parser()
        if model is not None:
            path, digest = model
            semantic = semantic_skin(analysis[ay:ab, ax:ar], path)
            source = 'face-parsing:' + digest
    except Exception as error:
        LOGGER.warning('Face parser unavailable: %s', error)
    local_points = points - [ax, ay]
    exclusion = _exclude_features(region_labels.shape, local_points, aw, semantic is None)
    exclusion |= _near_eye_occluders(analysis[ay:ab, ax:ar], region_labels, local_points, aw)
    possible = np.count_nonzero(region_labels)
    region_labels[exclusion != 0] = 0
    if semantic is not None:
        region_labels[~semantic] = 0
    cut = region_labels[y-ay:y-ay+h, x-ax:x-ax+w]
    projected = cv2.resize(cut, roi.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    face_width = int(round(aw * sx))
    quality = check_quality(analysis[ay:ab, ax:ar], region_labels, points, face_width, possible, source)
    anchors = points[list(REGISTRATION_POINTS)].astype(np.float64) * [sx, sy]
    return roi, projected, {
        'version': VERSION, 'image_size': list(native.shape[1::-1]),
        'detection_size': list(analysis.shape[1::-1]), 'bounds': [left, top, right-left, bottom-top],
        'landmarks': anchors.round(2).tolist(), 'quality': quality,
    }


def check_quality(image, labels, points, width, possible, parser):
    valid = labels > 0
    count = np.count_nonzero(valid)
    coverage = count / max(1, possible)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    lighting = gray[valid]
    # Use the same face scale for focus across distances, with no fabricated detail.
    span = max(1, int(np.ptp(points[:, 0])))
    scale = min(1., 280 / span)
    size = tuple(np.maximum(1, np.rint(np.asarray(gray.shape[::-1]) * scale)).astype(int))
    scaled = cv2.resize(gray, size, interpolation=cv2.INTER_AREA)
    inside = cv2.erode(cv2.resize(valid.astype(np.uint8), size, interpolation=cv2.INTER_NEAREST),
                       np.ones((5, 5), np.uint8)) > 0
    focus = float(cv2.Laplacian(scaled, cv2.CV_32F)[inside].var()) if inside.any() else 0.
    median = float(np.median(lighting)) if count else 0.
    clipped = float(np.mean((lighting < 24) | (lighting > 247))) if count else 1.
    glare = float(np.mean(lighting > 240)) if count else 1.
    means = [float(np.median(gray[labels == i])) for i in (2, 3) if np.count_nonzero(labels == i) > 30]
    imbalance = abs(means[0] - means[1]) if len(means) == 2 else None
    eye_axis = points[263].astype(float) - points[33]
    roll = abs(float(np.degrees(np.arctan2(eye_axis[1], eye_axis[0]))))
    eye_width = max(1, abs(eye_axis[0]))
    yaw_proxy = abs(float(points[1, 0] - (points[33, 0]+points[263, 0])/2)) / eye_width
    checks = {'face_width': width, 'focus': round(focus, 2), 'median_light': round(median, 1),
              'clipped_fraction': round(clipped, 4), 'glare_fraction': round(glare, 4),
              'cheek_light_delta': None if imbalance is None else round(imbalance, 1),
              'roll': round(roll, 2), 'yaw_proxy': round(yaw_proxy, 3),
              'skin_coverage': round(coverage, 4), 'mask_source': parser}
    for metric, minimum_width, minimum_focus, max_light_delta in (
        ('redness', 360, 12, 38), ('pigment', 560, 32, 27), ('texture', 560, 38, 35),
        ('pore', 800, 55, 26), ('acne', 550, 40, 35), ('comparison', 550, 38, 24),
    ):
        reasons = []
        if width < minimum_width:
            reasons.append('resolution')
        if focus < minimum_focus:
            reasons.append('focus')
        if not 48 <= median <= 225 or clipped > .12 or glare > .07:
            reasons.append('exposure_or_glare')
        if imbalance is None or imbalance > max_light_delta:
            reasons.append('uneven_light')
        if roll > 16 or yaw_proxy > .21:
            reasons.append('pose')
        if coverage < .45:
            reasons.append('occlusion_or_coverage')
        checks[metric] = {'ok': not reasons, 'reasons': reasons}
    return checks
