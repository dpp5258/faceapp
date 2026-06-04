"""
CV 皮肤分析引擎 —— MediaPipe 人脸分区 + OpenCV 多维度量化
纯函数模块，无 Qt 依赖
"""

import sys
import cv2
import numpy as np
import traceback
from datetime import datetime

def _safe_print(msg):
    """安全打印，避免 PyQt + Windows GBK 终端下句柄无效崩溃"""
    try:
        print(msg, file=sys.stderr)
    except (OSError, UnicodeEncodeError):
        pass

from .config import (
    MALE_IDEAL_ACNE, MALE_IDEAL_PORE, MALE_IDEAL_RED, MALE_IDEAL_EVEN,
    FEMALE_IDEAL_ACNE, FEMALE_IDEAL_PORE, FEMALE_IDEAL_RED, FEMALE_IDEAL_EVEN,
    WEIGHTS, REGION_WEIGHTS,
)
from .models import AnalysisReport, RegionResult


# ====================== 1. 面部关键点提取 ======================
def get_landmarks(img, detector):
    """MediaPipe Tasks API: 使用 FaceLandmarker 提取 478 个面部关键点"""
    try:
        if img is None or img.size == 0:
            return None, 0, 0
        h, w = img.shape[:2]
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        import mediapipe as mp
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
        result = detector.detect(mp_image)

        if not result.face_landmarks:
            return None, h, w
        landmarks = result.face_landmarks[0]
        pts = np.array([[int(lm.x * w), int(lm.y * h)] for lm in landmarks], dtype=np.int32)
        return pts, h, w
    except Exception as e:
        _safe_print(f"[CV引擎] 人脸关键点检测失败: {e}")
        _safe_print(traceback.format_exc())
        return None, 0, 0


# ====================== 2. 精准面部区域分割 ======================
def create_face_region_masks(pts, h, w):
    try:
        mask = np.zeros((h, w), dtype=np.uint8)
        forehead = np.array([pts[33], pts[263], [pts[263][0], max(0, pts[263][1] - 120)], [pts[33][0], max(0, pts[33][1] - 120)]], np.int32)
        cv2.fillPoly(mask, [forehead], 1)
        right_cheek = pts[[127, 137, 177, 215, 194, 168, 33]]
        cv2.fillPoly(mask, [right_cheek], 2)
        left_cheek = pts[[356, 366, 401, 435, 416, 393, 263]]
        cv2.fillPoly(mask, [left_cheek], 3)
        chin = pts[[148, 152, 377, 394, 365, 321, 294, 276, 132, 122]]
        cv2.fillPoly(mask, [chin], 4)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        return mask
    except Exception as e:
        _safe_print(f"[CV引擎] 区域分割失败: {e}")
        _safe_print(traceback.format_exc())
        return None


# ====================== 3. 皮肤预处理 ======================
def white_balance(img):
    try:
        result = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        avg_a = np.average(result[:, :, 1])
        avg_b = np.average(result[:, :, 2])
        result[:, :, 1] -= ((avg_a - 128) * (result[:, :, 0] / 255.0) * 1.1)
        result[:, :, 2] -= ((avg_b - 128) * (result[:, :, 0] / 255.0) * 1.1)
        return cv2.cvtColor(result, cv2.COLOR_LAB2BGR)
    except:
        return img


def remove_highlight(img_roi):
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        mask = (gray > 240).astype(np.uint8) * 255
        img_roi[mask == 255] = np.median(img_roi, axis=(0, 1))
        return img_roi
    except:
        return img_roi


# ====================== 4. 皮肤检测算法（已校准） ======================
def analyze_acne_standard(img_roi):
    try:
        img_roi = remove_highlight(img_roi)
        hsv = cv2.cvtColor(img_roi, cv2.COLOR_BGR2HSV)
        mask1 = cv2.inRange(hsv, (0, 50, 50), (15, 255, 255))
        mask2 = cv2.inRange(hsv, (165, 50, 50), (180, 255, 255))
        acne_mask = cv2.bitwise_or(mask1, mask2)
        acne_mask = cv2.medianBlur(acne_mask, 3)
        return cv2.countNonZero(acne_mask) / acne_mask.size * 100
    except:
        return 0.0


def analyze_pore_standard(img_roi):
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        g1 = cv2.GaussianBlur(gray, (9, 9), 0)
        g2 = cv2.GaussianBlur(gray, (3, 3), 0)
        pore = cv2.absdiff(g1, g2)
        return np.var(pore)
    except:
        return 0.0


def analyze_redness_standard(img_roi):
    try:
        lab = cv2.cvtColor(img_roi, cv2.COLOR_BGR2LAB)
        a_channel = lab[:, :, 1]
        return np.mean(a_channel) - 128  # 校准：128→0
    except:
        return 0.0


def analyze_evenness_standard(img_roi):
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        return np.std(gray)
    except:
        return 0.0


# ====================== 5. 带方向性的标准化评分函数 ======================
def calculate_score(detected_value, ideal_value, metric_type='lower_is_better'):
    """
    Args:
        detected_value: 检测到的原始值
        ideal_value: 该性别的理想基准值
        metric_type:
          'lower_is_better' -> 痘痘、泛红、均匀度 (低于基准不扣分，高于基准才扣分)
          'optimal'         -> 毛孔 (偏离基准都扣分)
    Returns:
        0-100 的评分
    """
    try:
        diff = detected_value - ideal_value

        if metric_type == 'lower_is_better':
            if diff <= 0:
                return 100.0
            diff_ratio = diff / (ideal_value + 1e-5)
            max_penalty = 3.0
            score = 100 * (1 - min(diff_ratio / max_penalty, 1))
            return round(max(score, 0), 1)

        else:  # 'optimal'
            diff_ratio = abs(diff) / (ideal_value + 1e-5)
            tolerance = 0.15
            if diff_ratio <= tolerance:
                return 100.0
            max_penalty = 5.0
            score = 100 * (1 - min(diff_ratio / max_penalty, 1))
            return round(max(score, 0), 1)

    except Exception as e:
        _safe_print(f"[CV引擎] 评分计算异常: {e}")
        return 50.0


# ====================== 6. 主分析函数（返回值保持向后兼容） ======================
def analyze_skin(img, region_mask, gender='female'):
    """逐区域执行皮肤分析，返回原始 dict（保持向后兼容）"""
    try:
        regions = {
            "forehead": (region_mask == 1),
            "right_cheek": (region_mask == 2),
            "left_cheek": (region_mask == 3),
            "chin": (region_mask == 4),
        }
        result = {}
        img = white_balance(img)

        if gender.lower() == 'male':
            IDEAL_ACNE, IDEAL_PORE = MALE_IDEAL_ACNE, MALE_IDEAL_PORE
            IDEAL_RED, IDEAL_EVEN = MALE_IDEAL_RED, MALE_IDEAL_EVEN
        else:
            IDEAL_ACNE, IDEAL_PORE = FEMALE_IDEAL_ACNE, FEMALE_IDEAL_PORE
            IDEAL_RED, IDEAL_EVEN = FEMALE_IDEAL_RED, FEMALE_IDEAL_EVEN

        print(f"[CV引擎] 开始逐区域分析 (性别: {gender})...")

        for name, mask_bool in regions.items():
            mask = mask_bool.astype(np.uint8)
            pixel_count = int(np.sum(mask))
            if pixel_count < 200:
                _safe_print(f"[CV引擎] {name} 区域像素不足 ({pixel_count} < 200)，跳过")
                result[name] = {"无效": "区域像素不足"}
                continue
            roi = cv2.bitwise_and(img, img, mask=mask)
            coords = cv2.findNonZero(mask)
            if coords is None:
                _safe_print(f"[CV引擎] {name} 未找到有效区域")
                result[name] = {"无效": "未找到有效区域"}
                continue
            x, y, w, h = cv2.boundingRect(coords)
            crop = roi[y:y+h, x:x+w]

            acne = analyze_acne_standard(crop)
            pore = analyze_pore_standard(crop)
            red = analyze_redness_standard(crop)
            even = analyze_evenness_standard(crop)

            score_acne = calculate_score(acne, IDEAL_ACNE, metric_type='lower_is_better')
            score_pore = calculate_score(pore, IDEAL_PORE, metric_type='optimal')
            score_red = calculate_score(red, IDEAL_RED, metric_type='lower_is_better')
            score_even = calculate_score(even, IDEAL_EVEN, metric_type='lower_is_better')

            total_score = (
                score_acne * WEIGHTS['acne'] +
                score_pore * WEIGHTS['pore'] +
                score_red * WEIGHTS['red'] +
                score_even * WEIGHTS['even']
            )

            print(f"[CV引擎]   {name}: 痘痘={score_acne:.0f} 毛孔={score_pore:.0f} "
                  f"泛红={score_red:.0f} 均匀={score_even:.0f} → 综合={total_score:.0f}")

            result[name] = {
                "痘痘(越低越好)": round(acne, 2),
                "毛孔(越低越好)": round(pore, 2),
                "泛红(越低越好)": round(red, 2),
                "均匀(越低越好)": round(even, 2),
                "痘痘评分": score_acne,
                "毛孔评分": score_pore,
                "泛红评分": score_red,
                "均匀评分": score_even,
                "综合皮肤评分": round(total_score, 1),
            }
        return result
    except Exception as e:
        _safe_print(f"[CV引擎] 皮肤分析失败: {e}")
        _safe_print(traceback.format_exc())
        return {}


# ====================== 7. 【新增】构建类型化分析报告 ======================
def build_analysis_report(img, region_mask, gender='female', region_weights=None):
    """
    完整分析管道：调用 analyze_skin() → 组装 AnalysisReport → 计算面部总分

    Args:
        img: BGR 图片 (numpy array)
        region_mask: create_face_region_masks() 的输出
        gender: 'male' 或 'female'
        region_weights: 面部区域权重 dict，默认使用 config.REGION_WEIGHTS

    Returns:
        AnalysisReport 类型化对象
    """
    if region_weights is None:
        region_weights = REGION_WEIGHTS

    raw = analyze_skin(img, region_mask, gender=gender)

    report = AnalysisReport(gender=gender)

    region_map = {
        'forehead': ('forehead', region_weights['forehead']),
        'right_cheek': ('right_cheek', region_weights['right_cheek']),
        'left_cheek': ('left_cheek', region_weights['left_cheek']),
        'chin': ('chin', region_weights['chin']),
    }

    region_scores = []

    for dict_key, (attr_name, weight) in region_map.items():
        data = raw.get(dict_key, {})
        if '无效' in data:
            setattr(report, attr_name, None)
            continue

        rr = RegionResult(
            acne_raw=data.get("痘痘(越低越好)", 0.0),
            pore_raw=data.get("毛孔(越低越好)", 0.0),
            red_raw=data.get("泛红(越低越好)", 0.0),
            even_raw=data.get("均匀(越低越好)", 0.0),
            acne_score=data.get("痘痘评分", 0.0),
            pore_score=data.get("毛孔评分", 0.0),
            red_score=data.get("泛红评分", 0.0),
            even_score=data.get("均匀评分", 0.0),
            total_score=data.get("综合皮肤评分", 0.0),
        )
        setattr(report, attr_name, rr)
        region_scores.append((rr.total_score, weight))

    if len(region_scores) == 4:
        report.face_score = round(sum(s * w for s, w in region_scores), 1)

    return report
