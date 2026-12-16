"""Face-aligned raster views for the analysis report."""

from __future__ import annotations

import cv2
import numpy as np

from .acne_visual import REGIONS
from .analyzer import LIP_LANDMARKS, white_balance

REDNESS_REFERENCE = 30.0
REDNESS_DEAD_ZONE = 1.5
REDNESS_MAX = 18.0
REDNESS_BGR = np.array([65, 27, 221], dtype=np.uint8)
BRIGHTNESS_MAX = 30.0
FULL_FACE_REGION = {1: 'full_face'}
BRIGHTNESS_PALETTE = np.array(
    [(201, 239, 240), (100, 200, 216), (47, 142, 192), (52, 91, 172), (61, 37, 128)],
    dtype=np.float32,
)


def render_redness(image, face, face_width, skin=None):
    skin = face if skin is None else skin
    if not skin.any():
        return None, None, None
    lab = cv2.cvtColor(image.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)
    a = lab[..., 1]
    reference = float(np.percentile(a[skin], REDNESS_REFERENCE))
    weights = skin.astype(np.float32)
    sigma = max(0.65, face_width * 0.006)
    support = cv2.GaussianBlur(weights, (0, 0), sigma)
    excess = cv2.GaussianBlur((a - reference) * weights, (0, 0), sigma) / np.maximum(support, 1e-6)
    strength = np.clip((excess - REDNESS_DEAD_ZONE) / (REDNESS_MAX - REDNESS_DEAD_ZONE), 0, 1)
    alpha = 0.83 * strength ** 0.9 * skin
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray = np.clip(224 + (gray - np.median(gray[face])) * 0.55, 105, 250)
    bgr = gray[..., None] * (1 - alpha[..., None]) + REDNESS_BGR * alpha[..., None]
    return _with_outline(bgr, face), _transparent_redness(alpha), reference


def _transparent_redness(alpha):
    """Render the same red signal with a transparent per-pixel background."""
    rgba = np.empty((*alpha.shape, 4), dtype=np.uint8)
    rgba[..., :3] = REDNESS_BGR
    rgba[..., 3] = np.rint(np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    return rgba


def overlay_from_redness(image: bytes) -> bytes | None:
    """Recover the red layer when only the older composited image was stored."""
    composite = cv2.imdecode(np.frombuffer(image, np.uint8), cv2.IMREAD_UNCHANGED)
    if composite is None or composite.ndim != 3 or composite.shape[2] != 4:
        return None
    # A grayscale base cancels in R-G. Ignore small chroma residues from WebP compression.
    difference = composite[..., 2].astype(np.float32) - composite[..., 1]
    alpha = np.where(difference > 4, difference / (int(REDNESS_BGR[2]) - int(REDNESS_BGR[1])), 0.0)
    alpha *= composite[..., 3] / 255.0
    ok, encoded = cv2.imencode('.png', _transparent_redness(alpha))
    return encoded.tobytes() if ok else None


def _local_brightness(gray, labels, face_width, regions=REGIONS):
    step = max(4, round(face_width / 24))
    min_pixels = int(np.ceil((2 * step + 1) ** 2 * 0.62))
    valid = (gray > 20) & (gray < 245)
    field = np.full(gray.shape, np.nan, np.float32)
    samples = {}
    sigma = step * 0.68
    for label, name in regions.items():
        region = valid & (labels == label)
        values = np.zeros_like(field)
        weights = np.zeros_like(field)
        for y in range(step, gray.shape[0] - step, step):
            for x in range(step, gray.shape[1] - step, step):
                if not region[y, x]:
                    continue
                window = np.s_[y - step:y + step + 1, x - step:x + step + 1]
                pixels = gray[window][region[window]]
                if pixels.size >= min_pixels:
                    values[y, x] = np.std(pixels) / max(float(np.mean(pixels)), 1.0) * 100
                    weights[y, x] = 1
        samples[name] = int(np.count_nonzero(weights))
        if samples[name] == 0:
            continue
        support = cv2.GaussianBlur(weights, (0, 0), sigma, borderType=cv2.BORDER_CONSTANT)
        local = cv2.GaussianBlur(values, (0, 0), sigma, borderType=cv2.BORDER_CONSTANT)
        distance = cv2.distanceTransform((weights == 0).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
        covered = region & (distance <= step * 1.6) & (support > 0)
        field[covered] = local[covered] / support[covered]
    return field, samples


def _brightness(image, labels, face, face_width, regions=REGIONS):
    native_gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray = cv2.cvtColor(white_balance(image), cv2.COLOR_BGR2GRAY).astype(np.float32)
    field, samples = _local_brightness(gray, np.where(face, labels, 0), face_width, regions)
    measured = np.isfinite(field)
    if not measured.any():
        return None, samples
    bgr = np.repeat((native_gray * 0.48 + 120)[..., None], 3, axis=2)
    scale = np.clip(field[measured] / BRIGHTNESS_MAX, 0, 1) * (len(BRIGHTNESS_PALETTE) - 1)
    stops = np.arange(len(BRIGHTNESS_PALETTE))
    palette = np.stack([np.interp(scale, stops, BRIGHTNESS_PALETTE[:, ch]) for ch in (2, 1, 0)], axis=-1)
    bgr[measured] = bgr[measured] * 0.16 + palette * 0.84
    return _with_outline(bgr, face), samples


def _with_outline(bgr, face):
    mask = face.astype(np.uint8)
    edges, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    outline = np.zeros_like(mask)
    cv2.drawContours(outline, edges, -1, 255, 1, cv2.LINE_AA)
    alpha = outline[..., None] / 255.0 * 0.35
    bgr = np.rint(bgr * (1 - alpha) + np.array([109, 101, 96]) * alpha).astype(np.uint8)
    return np.dstack((bgr, mask * 255))


def _texture(native, bounds, analysis_size, face):
    x, y, w, h = bounds
    scale_x = native.shape[1] / analysis_size[0]
    scale_y = native.shape[0] / analysis_size[1]
    source = native[
        round(y * scale_y):round((y + h) * scale_y),
        round(x * scale_x):round((x + w) * scale_x),
    ]
    gray = cv2.cvtColor(source, cv2.COLOR_BGR2GRAY)
    nh, nw = gray.shape
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(max(2, nw // 45), max(2, nh // 45)))
    local = clahe.apply(gray).astype(np.float32)
    gray = gray.astype(np.float32)
    detail = gray - cv2.GaussianBlur(gray, (0, 0), 1.5)
    weight = cv2.resize(face.astype(np.float32), (nw, nh), interpolation=cv2.INTER_LINEAR)
    tone = np.clip(local * 0.88 + gray * 0.12 + detail * 0.85, 0, 255)
    tone *= 0.68 + 0.32 * cv2.GaussianBlur(weight, (0, 0), 2.2)
    return np.rint(tone).astype(np.uint8)


def _face_window(geometry):
    x, y, w, h = geometry['face_bounds']
    face = np.zeros((h, w), dtype=np.uint8)
    outline = np.asarray(geometry['face_outline'], dtype=np.int32) - [x, y]
    cv2.fillPoly(face, [outline.astype(np.int32)], 1)
    return np.s_[y:y + h, x:x + w], face > 0, int(np.ptp(outline[:, 0]))


def full_brightness_asset(image, geometry):
    """Render the full-face view for an earlier report with no stored image."""
    window, face, width = _face_window(geometry)
    view, _ = _brightness(image[window], face, face, width, FULL_FACE_REGION)
    if view is None:
        return None
    ok, encoded = cv2.imencode('.webp', view, [cv2.IMWRITE_WEBP_QUALITY, 93])
    return encoded.tobytes() if ok else None


def redness_skin_mask(face, bounds, landmarks, face_width):
    """Exclude eye and lip landmarks in the visualization only."""
    from mediapipe.tasks.python.vision.face_landmarker import FaceLandmarksConnections

    points = np.asarray(landmarks, dtype=np.int32) - bounds[:2]
    exclusion = np.zeros(face.shape, dtype=np.uint8)
    groups = [
        LIP_LANDMARKS,
        [edge.start for edge in FaceLandmarksConnections.FACE_LANDMARKS_LEFT_EYE],
        [edge.start for edge in FaceLandmarksConnections.FACE_LANDMARKS_RIGHT_EYE],
    ]
    for indices in groups:
        contour = cv2.convexHull(points[list(indices)])
        cv2.fillConvexPoly(exclusion, contour, 1)
    radius = max(1, round(face_width * .009))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
    return face & (cv2.dilate(exclusion, kernel) == 0)


def build(native, image, labels, geometry, landmarks=None, *, skin_mask=None):
    """Return preview metadata and encoded images in the same coordinate system."""
    bounds = geometry['face_bounds']
    window, face, face_width = _face_window(geometry)
    crop = image[window]
    if not face.any():
        return {}, {}
    skin = redness_skin_mask(face, bounds, landmarks, face_width) if landmarks is not None else face
    if skin_mask is not None:
        skin &= skin_mask[window] > 0
    redness, overlay, reference = render_redness(crop, face, face_width, skin)
    brightness, samples = _brightness(crop, labels[window], face, face_width)
    full_brightness, full_samples = _brightness(crop, face, face, face_width, FULL_FACE_REGION)
    texture = _texture(native, bounds, geometry['size'], face)
    images = {
        'redness': redness, 'redness_overlay': overlay, 'texture': texture,
        'brightness': brightness, 'brightness_full': full_brightness,
    }
    payload = {
        'redness': {'reference_a': round(reference, 2) if reference is not None else None,
                    'scale_max': REDNESS_MAX, 'excludes_eyes_and_lips': landmarks is not None},
        'redness_overlay': {},
        'texture': {},
        'brightness': {'scale_max': BRIGHTNESS_MAX, 'samples': samples},
        'brightness_full': {'scale_max': BRIGHTNESS_MAX, 'samples': full_samples},
    }
    metadata = {}
    assets = {}
    for kind, view in images.items():
        if view is None:
            continue
        scale = min(1.0, 1800 / max(view.shape[:2]))
        if scale < 1:
            view = cv2.resize(view, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if kind == 'redness_overlay':
            ok, encoded = cv2.imencode('.png', view)
        else:
            ok, encoded = cv2.imencode('.webp', view, [cv2.IMWRITE_WEBP_QUALITY, 93])
        if ok:
            assets[kind] = encoded.tobytes()
            metadata[kind] = {
                'version': 1, 'bounds': bounds, 'size': [view.shape[1], view.shape[0]], **payload[kind],
            }
    return metadata, assets
