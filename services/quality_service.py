"""拍摄质量检测服务 — services/quality_service.py

定位：**服务端**质量门禁（手机端不跑任何 CV）。分析前先判断这张照片能不能用，
不合格就直接返回可执行的中文提示，避免把废片算出的分数写进档案。

⚠️ 阈值现状：默认阈值是按图像统计常识给的**暂定值**，尚未用真实坏样本标定。
   因此当前策略是"只报警不拦截"（`enforce=False`）——结果里带 `quality_report`，
   但不改变记录的 `quality_flag`。等采到真实坏样本（糊/暗/过曝/侧脸/多人）再标定并开启拦截。
"""

from __future__ import annotations

import cv2
import numpy as np

# ── 暂定阈值（待真实样本标定）──
MIN_SHORT_EDGE = 400          # 短边下限
BLUR_VAR_MIN = 80.0           # 拉普拉斯方差低于此判为模糊
OVEREXPOSED_RATIO = 0.15      # 接近 255 的像素占比上限
UNDEREXPOSED_RATIO = 0.20     # 接近 0 的像素占比上限
MAX_ROLL_DEG = 20.0           # 左右眼连线倾角上限
FACE_QUALITY_WIDTH = 256

MESSAGES = {
    'no_face': ('NO_FACE', '未检测到人脸。请正对镜头、光线均匀、不要遮挡面部。'),
    'multiple_faces': ('MULTIPLE_FACES',
                       '照片里检测到 {count} 张人脸，这一张不能用。'
                       '皮肤检测只分析单人正脸，请确保画面里只有你自己'
                       '（包括避免镜子、海报、屏幕里出现人脸）后重拍。'),
    'too_small': ('IMAGE_TOO_SMALL', '图片分辨率过低（短边需 ≥ {min} 像素）。请靠近或换更高清的照片。'),
    'blurry': ('IMAGE_BLURRY', '照片偏糊（清晰度 {value:.0f} < {min:.0f}）。请拿稳手机、对焦后重拍。'),
    'overexposed': ('OVEREXPOSED', '画面过曝（高光像素占 {value:.0%}）。请避开强光或背对光源。'),
    'underexposed': ('UNDEREXPOSED', '画面过暗（暗部像素占 {value:.0%}）。请到更亮的地方重拍。'),
    'tilted': ('FACE_TILTED', '头部倾斜约 {value:.0f}°（上限 {max:.0f}°）。请把头摆正。'),
}


def _roll_angle(pts) -> float | None:
    """用左右眼外眼角估计头部滚转角（度）。pts 为 478 点数组。"""
    try:
        left = pts[33].astype(float)      # 右眼外眼角（图像左侧）
        right = pts[263].astype(float)    # 左眼外眼角
        dx = right[0] - left[0]
        dy = right[1] - left[1]
        if abs(dx) < 1e-6:
            return None
        return float(abs(np.degrees(np.arctan2(dy, dx))))
    except Exception:                     # noqa: BLE001
        return None


def check(img, landmarks=None, face_count: int | None = None) -> dict:
    """对一张 BGR 图做质量体检。

    Args:
        img: BGR ndarray
        landmarks: 可选的 478 点关键点（用于角度判断）
        face_count: 可选的已知人脸数（调用方已检测过就不再重复检测）

    Returns:
        {'ok': bool, 'checks': {...}, 'violations': [{'code','message','key'}], 'metrics': {...}}
    """
    checks = {}
    violations = []
    h, w = img.shape[:2]
    short_edge = min(h, w)

    # 1. 分辨率
    ok = short_edge >= MIN_SHORT_EDGE
    checks['resolution'] = {'ok': ok, 'short_edge': short_edge, 'min': MIN_SHORT_EDGE}
    if not ok:
        code, msg = MESSAGES['too_small']
        violations.append({'code': code, 'key': 'resolution',
                           'message': msg.format(min=MIN_SHORT_EDGE)})

    # 2. 人脸（只有调用方没给才自己算）
    if face_count is None:
        face_count = 1 if landmarks is not None else None
    if face_count is not None:
        ok = face_count >= 1
        checks['face'] = {'ok': ok, 'count': face_count}
        if not ok:
            code, msg = MESSAGES['no_face']
            violations.append({'code': code, 'key': 'face', 'message': msg})
        elif face_count > 1:
            code, msg = MESSAGES['multiple_faces']
            violations.append({'code': code, 'key': 'multiple_faces',
                               'message': msg.format(count=face_count)})

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 3. 清晰度（拉普拉斯方差）
    blur_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    ok = blur_var >= BLUR_VAR_MIN
    checks['sharpness'] = {'ok': ok, 'value': round(blur_var, 1), 'min': BLUR_VAR_MIN}
    if not ok:
        code, msg = MESSAGES['blurry']
        violations.append({'code': code, 'key': 'sharpness',
                           'message': msg.format(value=blur_var, min=BLUR_VAR_MIN)})

    # 4. 过曝 / 欠曝
    over = float(np.mean(gray >= 250))
    under = float(np.mean(gray <= 20))
    checks['exposure'] = {'ok': over <= OVEREXPOSED_RATIO and under <= UNDEREXPOSED_RATIO,
                          'over_ratio': round(over, 4), 'under_ratio': round(under, 4)}
    if over > OVEREXPOSED_RATIO:
        code, msg = MESSAGES['overexposed']
        violations.append({'code': code, 'key': 'overexposed',
                           'message': msg.format(value=over)})
    if under > UNDEREXPOSED_RATIO:
        code, msg = MESSAGES['underexposed']
        violations.append({'code': code, 'key': 'underexposed',
                           'message': msg.format(value=under)})

    # 5. 头部倾斜（需要关键点）
    if landmarks is not None:
        roll = _roll_angle(landmarks)
        if roll is not None:
            ok = roll <= MAX_ROLL_DEG
            checks['tilt'] = {'ok': ok, 'roll_deg': round(roll, 1), 'max': MAX_ROLL_DEG}
            if not ok:
                code, msg = MESSAGES['tilted']
                violations.append({'code': code, 'key': 'tilt',
                                   'message': msg.format(value=roll, max=MAX_ROLL_DEG)})

    return {
        'ok': len(violations) == 0,
        'checks': checks,
        'violations': violations,
        'thresholds': {
            'min_short_edge': MIN_SHORT_EDGE, 'blur_var_min': BLUR_VAR_MIN,
            'overexposed_ratio': OVEREXPOSED_RATIO, 'underexposed_ratio': UNDEREXPOSED_RATIO,
            'max_roll_deg': MAX_ROLL_DEG,
        },
        'thresholds_calibrated': False,       # 明确标注：阈值尚未用真实坏样本标定
    }


def score_face(img: np.ndarray, region_mask: np.ndarray) -> dict | None:
    """Score capture detail and exposure from the measured skin regions."""
    mask = (region_mask > 0).astype(np.uint8)
    if np.count_nonzero(mask) < 200:
        return None
    x, y, width, height = cv2.boundingRect(mask)
    window = np.s_[y:y + height, x:x + width]
    gray = cv2.cvtColor(img[window], cv2.COLOR_BGR2GRAY)
    roi = mask[window]
    skin = gray[roi > 0]
    over = float(np.mean(skin >= 250))
    under = float(np.mean(skin <= 20))
    median = float(np.median(skin))

    scale = FACE_QUALITY_WIDTH / width
    size = (FACE_QUALITY_WIDTH, max(1, round(height * scale)))
    interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(gray, size, interpolation=interpolation)
    inside = cv2.erode(
        cv2.resize(roi, size, interpolation=cv2.INTER_NEAREST), np.ones((5, 5), np.uint8),
        borderType=cv2.BORDER_CONSTANT, borderValue=0,
    ) > 0
    if np.count_nonzero(inside) < 200:
        return None
    sharpness = float(cv2.Laplacian(resized, cv2.CV_32F)[inside].var())
    # Provisional display anchors on the face-normalized measurements.
    focus = float(np.interp(np.log1p(sharpness), np.log1p([2.0, 45.0]), [0.0, 100.0]))
    bright = min(float(np.interp(over, [0.02, 0.25], [100, 0])),
                 float(np.interp(median, [225, 252], [100, 0])))
    dark = min(float(np.interp(under, [0.03, 0.26], [100, 0])),
               float(np.interp(median, [16, 57], [0, 100])))
    exposure = min(bright, dark)
    issues = [name for name, subscore in (
        ('blurry', focus), ('overexposed', bright), ('underexposed', dark),
    ) if subscore < 75]
    return {
        'version': 1,
        'score': round(min(focus, exposure)),
        'sharpness': {'score': round(focus), 'value': round(sharpness, 2)},
        'exposure': {
            'score': round(exposure), 'over_ratio': round(over, 4), 'under_ratio': round(under, 4),
        },
        'issues': issues,
    }
