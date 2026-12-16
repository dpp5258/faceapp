"""Acne candidate points and outlines in the coordinates of the analyzed image."""

import cv2
import numpy as np

from .analyzer import white_balance
from .config import MIN_REGION_PIXELS
from .config import REGION_NAMES_BY_MASK_LABEL as REGIONS


def candidate_points(image, mask, face_width):
    """Find compact redder, darker spots relative to nearby skin."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    valid = mask & (gray < 241)
    weights = valid.astype(np.float32)
    weighted_lab = lab[:, :, :2] * weights[:, :, None]

    # Normalize both blurs within the same skin region.
    averages = []
    for sigma in (max(0.8, face_width * 0.004), max(2.5, face_width * 0.027)):
        totals = cv2.GaussianBlur(weighted_lab, (0, 0), sigma)
        support = cv2.GaussianBlur(weights, (0, 0), sigma)
        averages.append(totals / np.maximum(support[:, :, None], 1e-5))
    spot_color, skin_color = averages
    excess_a = spot_color[:, :, 1] - skin_color[:, :, 1]
    drop_l = skin_color[:, :, 0] - spot_color[:, :, 0]

    margin = max(1, round(face_width * 0.014))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * margin + 1, 2 * margin + 1))
    interior = cv2.erode(weights, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0
    if not interior.any():
        return []
    residual = excess_a[interior]
    mad = np.median(np.abs(residual - np.median(residual)))
    candidate = interior & (excess_a > max(1.5, 3 * mad)) & (drop_l > 1.25)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(
        candidate.astype(np.uint8), connectivity=8,
    )
    min_area = max(5, round((face_width * 0.008) ** 2))
    max_side = face_width * 0.075
    points = []
    for index in range(1, count):
        x, y, w, h, area = map(int, stats[index])
        if area < min_area or max(w, h) > max_side or min(w, h) < 2:
            continue
        if min(w, h) / max(w, h) < 0.30 or area / (w * h) < 0.30:
            continue
        ys, xs = np.nonzero(labels[y:y + h, x:x + w] == index)
        xs += x
        ys += y
        cx, cy = centroids[index]
        nearest = np.argmin((xs - cx) ** 2 + (ys - cy) ** 2)
        points.append([int(xs[nearest]), int(ys[nearest])])
    return points


def _face_outline(landmarks, shape):
    from mediapipe.tasks.python.vision.face_landmarker import FaceLandmarksConnections

    points = landmarks.astype(np.int32)
    skin = np.zeros(shape, dtype=np.uint8)
    oval = FaceLandmarksConnections.FACE_LANDMARKS_FACE_OVAL
    cv2.fillPoly(skin, [points[[edge.start for edge in oval]]], 1)
    # The projected nose can extend beyond the oval on a turned face.
    mesh = FaceLandmarksConnections.FACE_LANDMARKS_TESSELATION
    triangles = np.array([edge.start for edge in mesh]).reshape(-1, 3)
    for vertices in points[triangles]:
        cv2.fillConvexPoly(skin, vertices, 1)
    outlines, _ = cv2.findContours(skin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not outlines:
        return []
    longest = max(outlines, key=cv2.contourArea)
    return cv2.approxPolyDP(longest, 0.8, closed=True)[:, 0].tolist()


def build(image, labels, landmarks, *, include_candidates=True):
    """Build a versioned overlay, keeping valid regions with zero candidates."""
    face_width = int(np.ptp(landmarks[:, 0]))
    if face_width < 1:
        return None
    height, width = labels.shape
    face_outline = _face_outline(landmarks, labels.shape)
    if len(face_outline) < 3:
        return None
    x, y, w, h = cv2.boundingRect(np.asarray(face_outline, dtype=np.int32))
    face_pad = round(face_width * 0.10)
    face_left, face_top = max(0, x - face_pad), max(0, y - face_pad)
    face_bounds = [
        face_left, face_top, min(width, x + w + face_pad) - face_left,
        min(height, y + h + face_pad) - face_top,
    ]
    balanced = white_balance(image) if include_candidates else None
    padding = round(face_width * 0.06)
    regions = {}
    for label, key in REGIONS.items():
        mask = labels == label
        if np.count_nonzero(mask) < MIN_REGION_PIXELS:
            continue
        mask_image = mask.astype(np.uint8)
        edges, _ = cv2.findContours(mask_image, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        outlines = [
            cv2.approxPolyDP(edge, 0.9, closed=True)[:, 0].tolist()
            for edge in edges if len(edge) >= 3
        ]
        x, y, w, h = cv2.boundingRect(mask_image)
        window = np.s_[y:y + h, x:x + w]
        points = candidate_points(balanced[window], mask[window], face_width) if include_candidates else []
        left, top = max(0, x - padding), max(0, y - padding)
        regions[key] = {
            'bounds': [left, top, min(width, x + w + padding) - left, min(height, y + h + padding) - top],
            'outlines': outlines,
            'spots': [[px + x, py + y] for px, py in points],
        }
    if not regions:
        return None
    return {
        'version': 1, 'size': [width, height], 'face_bounds': face_bounds,
        'face_outline': face_outline, 'regions': regions,
    }
