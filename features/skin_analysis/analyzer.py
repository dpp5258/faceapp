"""CV 皮肤分析引擎 — MediaPipe 人脸分区 + OpenCV 多维度量化 (纯函数，无 Qt 依赖)

═══ P0 测量正确性修订（cv-1.0.0 → cv-1.1.0，2026-12-01）═══
修正五处会污染评分口径的缺陷（详见 `docs/问题/Q1-复核结论.md`；该目录已于 2026-12-05
移除，需要时从 git 历史取：`git show f57b1cf^:docs/问题/Q1-复核结论.md`）：

  A1 白平衡：原来对 uint8 的 LAB 做浮点原地减法，抛 UFuncTypeError 后被裸
     `except` 吞掉 → **从未生效过**。现改为 float32 计算后裁回 uint8，失败时记日志。
  A2 区域统计：原来用 boundingRect 裁矩形，矩形内的纯黑背景一起参与计算
     （实测下巴矩形黑边占 29.2%，均匀度 78.77 vs 仅掩膜 23.00）。
     现改为**只在区域掩膜内统计**，纹理类指标再腐蚀一圈避开边界渗色。
  A3 异常处理：四个检测函数原来异常返回 0.0，而 calculate_score(0, ideal) = 100，
     **一次异常直接变成满分**。现改为返回 None，并把该指标标记为 failed，
     区域总分按剩余有效指标的权重归一化，绝不把失败当高分。
  A4 额头区域：原来固定向上取 120px，不随脸大小缩放。现改为按人脸包围盒宽度比例。
  A5 有效率语义：is_valid 从「得分>0」改为显式的 detected 标记（见 schemas.py）。
"""

import math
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
    WEIGHTS, REGION_WEIGHTS,
    MIN_REGION_PIXELS, TEXTURE_ERODE_KERNEL,
)
from .schemas import AnalysisReport, RegionResult
from . import calibration as _calibration


def _anchors():
    """评分锚点（数据标定），见 features/skin_analysis/calibration.json。"""
    return _calibration.load()


# ====================== 1. 面部关键点提取 ======================
def detect_faces(img, detector):
    """MediaPipe Tasks API: 提取面部关键点 **并返回真实人脸数**。

    返回 `(pts, h, w, face_count)`：
      · `pts` 为**第一张**人脸的 478 个点（多脸时调用方必须先拒绝，不能直接用）
      · `face_count` 是检测器在画面里找到的人脸总数

    之所以单独开这个函数而不是改 `get_landmarks` 的返回值：后者被测试与
    其他调用方按三元组解包，改签名会连带打断它们。`get_landmarks` 现在只是
    本函数的薄包装。

    ⚠️ `face_count` 受检测器 `num_faces` 上限约束：若检测器配成 `num_faces=1`，
    这里永远只会返回 1，多脸就永远发现不了（这正是本次修复前的状态）。
    """
    try:
        if img is None or img.size == 0:
            return None, 0, 0, 0
        h, w = img.shape[:2]
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        import mediapipe as mp
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=img_rgb)
        result = detector.detect(mp_image)

        faces = getattr(result, 'face_landmarks', None) or []
        if not faces:
            return None, h, w, 0
        landmarks = faces[0]
        pts = np.array([[int(lm.x * w), int(lm.y * h)] for lm in landmarks], dtype=np.int32)
        return pts, h, w, len(faces)
    except Exception as e:
        _safe_print(f"[CV引擎] 人脸关键点检测失败: {e}")
        _safe_print(traceback.format_exc())
        return None, 0, 0, 0


def get_landmarks(img, detector):
    """兼容旧签名的包装：只取关键点，丢弃人脸数。

    需要判断"画面里有几个人"时必须用 `detect_faces`，不要用这个。
    """
    pts, h, w, _face_count = detect_faces(img, detector)
    return pts, h, w


# ====================== 2. 精准面部区域分割 ======================

# MediaPipe FaceMesh 唇部关键点（外环 + 内环合并）。
#
# 为什么必须扣掉：下巴的多边形是按关键点围出来的，**会把嘴唇包进去**。
# 而嘴唇恰好满足痘痘/泛红的判据（比周围皮肤"又红又暗"），于是被当成
# 一片炎症性丘疹 —— 实测下巴痘痘 raw 长期落在 7.4~11.6，
# 而人群最差锚点才 7.36，导致下巴痘痘分**恒为 0**。
#
# 用 `cv2.convexHull` 而不是按环顺序 fillPoly：凸包与顶点排列无关，
# 绝不会画出自交的越界形状（第一版试验就是因为环顺序错，扣嘴唇时
# 把脸颊一起扣掉了，反而让脸颊指标也变差）。
LIP_LANDMARKS = (
    # 外环
    61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291,
    409, 270, 269, 267, 0, 37, 39, 40, 185,
    # 内环
    78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308,
    95, 88, 178, 87, 14, 317, 402, 318, 324,
)


# 样本 1 的第一版人工边界，额头保留扩展前的 14 点。左右按被摄者本人。
# 点号按标注顺序排列，见 docs/face-region-landmark-template.md。
# 左颊用 355→277 与鼻部共边，避免经 350 折回形成交叉。
REGION_LANDMARKS = {
    1: (103, 104, 69, 108, 151, 337, 299, 333, 332, 297, 338, 10, 109, 67),
    2: (233, 121, 47, 126, 209, 49, 129, 165, 92, 216, 214, 138, 215,
        177, 137, 227, 111, 117, 118, 230, 231, 232),
    3: (452, 451, 450, 449, 448, 340, 345, 352, 376, 433, 416, 434, 432,
        410, 322, 391, 327, 278, 279, 429, 355, 277),
    4: (43, 106, 182, 83, 18, 313, 406, 335, 273, 422, 430, 394, 379,
        378, 400, 377, 152, 148, 176, 149, 150, 169, 210, 202),
    5: (189, 244, 233, 121, 47, 126, 209, 49, 129, 64, 98, 167, 164,
        393, 327, 294, 278, 279, 429, 355, 277, 343, 357, 464, 413, 8),
}


def _has_crossing_edges(polygon):
    """判断边的内部是否相交，允许像素取整后两个相邻点重合。"""
    start = polygon.astype(np.int64)
    end = np.roll(start, -1, axis=0)
    edges = end - start
    # sides[i, j] 是第 j 个点相对第 i 条有向边的叉积符号。
    offset = start[None, :, :] - start[:, None, :]
    sides = np.sign(edges[:, None, 0] * offset[:, :, 1]
                    - edges[:, None, 1] * offset[:, :, 0])
    opposite = sides * np.roll(sides, -1, axis=1) < 0
    return bool(np.any(opposite & opposite.T))


def create_face_region_masks(pts, h, w):
    """生成五区标签掩膜。1–4 为评分区域，5 为独立鼻区。"""
    try:
        mask = np.zeros((h, w), dtype=np.uint8)
        for label, ids in REGION_LANDMARKS.items():
            polygon = pts[list(ids)].astype(np.int32)
            if cv2.contourArea(polygon) == 0 or _has_crossing_edges(polygon):
                continue  # 视角导致边界折叠时，交给下游按缺区处理
            cv2.fillPoly(mask, [polygon], label)  # 鼻区最后绘制，优先占用共享边界

        # 嘴唇不参与皮肤分析，在所有区域填充后扣除。
        lip = cv2.convexHull(pts[list(LIP_LANDMARKS)].astype(np.int32))
        cv2.fillPoly(mask, [lip], 0)
        return mask
    except Exception as e:
        _safe_print(f"[CV引擎] 区域分割失败: {e}")
        _safe_print(traceback.format_exc())
        return None


# ====================== 3. 皮肤预处理 ======================
def white_balance(img):
    """简单白平衡（LAB 灰世界偏移校正）。

    ⚠️ 修复记录：原实现直接在 uint8 的 LAB 数组上做浮点原地减法，
    numpy 抛 `UFuncTypeError: Cannot cast ufunc 'subtract' output from
    float64 to uint8`，被 `except` 吞掉后返回原图 —— 白平衡实际从未生效。
    现在先在 float32 上算，裁剪后回写 uint8。
    """
    try:
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
        avg_a = float(np.average(lab[:, :, 1]))
        avg_b = float(np.average(lab[:, :, 2]))
        lab[:, :, 1] -= ((avg_a - 128.0) * (lab[:, :, 0] / 255.0) * 1.1)
        lab[:, :, 2] -= ((avg_b - 128.0) * (lab[:, :, 0] / 255.0) * 1.1)
        lab = np.clip(lab, 0, 255).astype(np.uint8)
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
    except Exception as e:
        _safe_print(f"[CV引擎] 白平衡失败，返回原图: {e}")
        return img


HIGHLIGHT_GRAY_LIMIT = 240


def _unsaturated_skin(img, mask):
    selected = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) <= HIGHLIGHT_GRAY_LIMIT
    if mask is not None:
        selected &= mask > 0
    return selected


def _relative_deviation(values):
    difference = values - np.median(values)
    scale = float(np.median(np.abs(difference))) + 1.0
    return difference / scale


def analyze_acne_standard(img_roi, mask=None):
    """更红且更暗的候选像素占比，阈值附近采用连续权重。"""
    try:
        selected = _unsaturated_skin(img_roi, mask)
        if not selected.any():
            return None
        lab = cv2.cvtColor(img_roi.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
        redness = _relative_deviation(lab[:, :, 1][selected])
        darkness = -_relative_deviation(lab[:, :, 0][selected])
        # 过渡带的中点沿用 2 倍红度 MAD 和 1 倍暗度 MAD。
        red_weight = np.clip(redness - 1.5, 0, 1)
        dark_weight = np.clip(darkness - 0.5, 0, 1)
        return float(np.mean(red_weight * dark_weight)) * 100
    except Exception as e:
        _safe_print(f"[CV引擎] 痘痘检测失败: {e}")
        return None


def analyze_redness_standard(img_roi, mask=None):
    """局部泛红的加权面积占比。用连续权重减少阈值附近的跳变。"""
    try:
        selected = _unsaturated_skin(img_roi, mask)
        if not selected.any():
            return None
        lab = cv2.cvtColor(img_roi.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
        redness = _relative_deviation(lab[:, :, 1][selected])
        # 在 0.7–1.7 倍 MAD 间渐变，保留原 1.2 倍 MAD 阈值作为过渡中点。
        return float(np.mean(np.clip(redness - 0.7, 0, 1))) * 100
    except Exception as e:
        _safe_print(f"[CV引擎] 泛红检测失败: {e}")
        return None


def analyze_pore_standard(img_roi, mask=None):
    """用较粗纹理归一化精细纹理响应，降低局部对比度的影响。"""
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        unsaturated = (gray <= HIGHLIGHT_GRAY_LIMIT).astype(np.uint8)
        selected = cv2.erode(unsaturated, np.ones((11, 11), np.uint8)) > 0
        if mask is not None:
            selected &= mask > 0
        if not selected.any():
            return None
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        detail = cv2.GaussianBlur(gray, (3, 3), 0).astype(np.float32)
        fine = (cv2.GaussianBlur(gray, (9, 9), 0) - detail)[selected]
        coarse = (cv2.GaussianBlur(gray, (19, 19), 0) - detail)[selected]
        return float(np.std(np.abs(fine))) / max(float(np.std(coarse)), 1.0) * 100
    except Exception as e:
        _safe_print(f"[CV引擎] 毛孔检测失败: {e}")
        return None


def analyze_evenness_standard(img_roi, mask=None):
    """肤色均匀度 = 灰度变异系数 CV%（std/mean）。线性亮度变化下不变。

    返回 CV 百分比（越小越均匀）；失败返回 None。
    """
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        if mask is None:
            sel = gray.reshape(-1)
        else:
            sel = gray[mask > 0]
        if sel.size == 0:
            return None
        mean_v = float(np.mean(sel))
        return float(np.std(sel)) / max(mean_v, 1.0) * 100.0
    except Exception as e:
        _safe_print(f"[CV引擎] 均匀度检测失败: {e}")
        return None


# ====================== 5. 评分函数（锚点映射） ======================
def calculate_score(detected_value, anchor_or_key, metric_type=None, anchors=None):
    """把原始指标映射成 0~100 分。

    两种用法（兼容旧调用）：
      1. **锚点模式（现用）**：`calculate_score(raw, 'acne')`
         —— 用 calibration.json 里该指标的 good(p10) / bad(p90) 锚点线性插值。
      2. **旧模式（保留兼容）**：`calculate_score(raw, ideal_value, 'lower_is_better')`
         —— 仍在测试脚本里被调用，行为不变。

    Args:
        detected_value: 原始指标值（None 表示计算失败 → 返回 None）
        anchor_or_key: 'acne'|'pore'|'red'|'even' 或旧的 ideal_value（数值）
        metric_type: 旧模式的 'lower_is_better' | 'optimal'
        anchors: 可注入锚点字典（标定脚本用）

    Returns:
        0~100 评分；输入 None 或异常时返回 None（绝不返回 50 分蒙混过关）
    """
    if detected_value is None:
        return None

    # 非法数值（NaN / Inf）必须走失败流程。
    # 实测未校验时：min(1.0, nan) 返回 1.0 → 直接判 100 分满分。
    try:
        if not math.isfinite(float(detected_value)):
            _safe_print(f"[CV引擎] 指标非法（非有限值）: {detected_value!r}")
            return None
    except (TypeError, ValueError):
        _safe_print(f"[CV引擎] 指标非法（无法转数值）: {detected_value!r}")
        return None

    # ── 旧模式：兼容 tests/ 里按理想值调用的地方 ──
    if not isinstance(anchor_or_key, str):
        try:
            ideal_value = float(anchor_or_key)
            diff = detected_value - ideal_value
            if (metric_type or 'lower_is_better') == 'lower_is_better':
                if diff <= 0:
                    return 100.0
                ratio = diff / (ideal_value + 1e-5)
                return round(max(100 * (1 - min(ratio / 3.0, 1)), 0), 1)
            ratio = abs(diff) / (ideal_value + 1e-5)
            if ratio <= 0.15:
                return 100.0
            return round(max(100 * (1 - min(ratio / 5.0, 1)), 0), 1)
        except Exception as e:                    # noqa: BLE001
            _safe_print(f"[CV引擎] 旧模式评分异常: {e}")
            return None

    # ── 锚点模式 ──
    try:
        table = anchors if anchors is not None else _anchors()
        a = table.get(anchor_or_key)
        if not a:
            _safe_print(f"[CV引擎] 缺少指标锚点: {anchor_or_key}")
            return None
        good, bad = float(a['good']), float(a['bad'])
        if not (math.isfinite(good) and math.isfinite(bad)):
            _safe_print(f"[CV引擎] 锚点非法（非有限值）: {anchor_or_key} = {a}")
            return None
        span = bad - good
        if span <= 1e-9:
            return None
        x = (bad - detected_value) / span            # 1=好端, 0=差端
        return round(max(0.0, min(1.0, x)) * 100.0, 1)
    except Exception as e:
        _safe_print(f"[CV引擎] 评分计算异常: {e}")
        return None


# ====================== 6. 主分析函数 ======================
METRIC_KEYS = ('acne', 'pore', 'red', 'even')
METRIC_CN = {
    'acne': ('痘痘(越低越好)', '痘痘评分'),
    'pore': ('毛孔(越低越好)', '毛孔评分'),
    'red': ('泛红(越低越好)', '泛红评分'),
    'even': ('均匀(越低越好)', '均匀评分'),
}


def analyze_skin(img, region_mask, gender='female', anchors=None):
    """逐区域执行皮肤分析，返回原始 dict（键名保持向后兼容）

    性别仍会记录（`gender` 参数与输出字段），但**本期评分不再按性别差异化**：
    原来的男女理想基准是按旧口径标定的，口径改造后已失配；等采集到
    分性别的人群样本后，由 `scripts/calibrate.py` 分别标定锚点再接回来。
    """
    try:
        regions = {
            "forehead": (region_mask == 1),
            "right_cheek": (region_mask == 2),
            "left_cheek": (region_mask == 3),
            "chin": (region_mask == 4),
        }
        result = {}
        img = white_balance(img)
        ANCHORS = anchors if anchors is not None else _anchors()

        for name, mask_bool in regions.items():
            mask = mask_bool.astype(np.uint8)
            pixel_count = int(np.sum(mask))
            if pixel_count < MIN_REGION_PIXELS:
                _safe_print(f"[CV引擎] {name} 区域像素不足 ({pixel_count} < {MIN_REGION_PIXELS})，跳过")
                result[name] = {"无效": "区域像素不足", "pixel_count": pixel_count}
                continue

            coords = cv2.findNonZero(mask)
            if coords is None:
                _safe_print(f"[CV引擎] {name} 未找到有效区域")
                result[name] = {"无效": "未找到有效区域", "pixel_count": pixel_count}
                continue

            x, y, _, _ = cv2.boundingRect(coords)
            _, _, cw, ch = cv2.boundingRect(coords)

            # 只在掩膜内取像素：先把矩形内、掩膜外的像素替换为掩膜内中值色，
            # 避免纯黑背景拉低亮度/抬高方差（这是 A2 的核心修复）。
            src = img[y:y + ch, x:x + cw]
            m_crop = mask[y:y + ch, x:x + cw]
            inner = src[m_crop > 0]
            if inner.size == 0:
                result[name] = {"无效": "掩膜内无像素", "pixel_count": pixel_count}
                continue
            crop = np.full_like(src, 0)
            crop[m_crop > 0] = inner
            if inner.shape[0] < src.shape[0] * src.shape[1]:
                crop[m_crop == 0] = np.median(inner, axis=0)

            # 纹理类指标（痘痘/毛孔）需要腐蚀一圈，避开边界渗色；色度类不需要
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE,
                                          (TEXTURE_ERODE_KERNEL, TEXTURE_ERODE_KERNEL))
            tex_mask = cv2.erode(m_crop, k)
            if int(np.count_nonzero(tex_mask)) < MIN_REGION_PIXELS:
                tex_mask = m_crop          # 区域太窄就退回不腐蚀

            raw = {
                'acne': analyze_acne_standard(crop, tex_mask),
                'pore': analyze_pore_standard(crop, tex_mask),
                'red': analyze_redness_standard(crop, m_crop),
                'even': analyze_evenness_standard(crop, m_crop),
            }
            scores = {k: calculate_score(raw[k], k, anchors=ANCHORS) for k in METRIC_KEYS}

            failed = tuple(k for k in METRIC_KEYS if raw[k] is None or scores[k] is None)
            if len(failed) == 4:
                _safe_print(f"[CV引擎] {name} 四项指标全部计算失败")
                result[name] = {"无效": "指标计算全部失败", "failed": failed,
                                "pixel_count": pixel_count}
                continue

            # 总分按**成功指标**的权重归一化 —— 失败项绝不按 0 原始值折算成满分
            w_sum = sum(WEIGHTS[k] for k in METRIC_KEYS if k not in failed)
            total = sum(scores[k] * WEIGHTS[k] for k in METRIC_KEYS if k not in failed) / w_sum

            print(f"[CV引擎]   {name}: 痘痘={scores['acne']} 毛孔={scores['pore']} "
                  f"泛红={scores['red']} 均匀={scores['even']} → 综合={total:.1f}"
                  + (f"  [失败:{','.join(failed)}]" if failed else ""))

            entry = {
                "痘痘(越低越好)": None if raw['acne'] is None else round(raw['acne'], 2),
                "毛孔(越低越好)": None if raw['pore'] is None else round(raw['pore'], 2),
                "泛红(越低越好)": None if raw['red'] is None else round(raw['red'], 2),
                "均匀(越低越好)": None if raw['even'] is None else round(raw['even'], 2),
                "痘痘评分": scores['acne'],
                "毛孔评分": scores['pore'],
                "泛红评分": scores['red'],
                "均匀评分": scores['even'],
                "综合皮肤评分": round(total, 1),
                "failed": failed,
                "pixel_count": pixel_count,
            }
            result[name] = entry
        return result
    except Exception as e:
        _safe_print(f"[CV引擎] 皮肤分析失败: {e}")
        _safe_print(traceback.format_exc())
        return {}


# ====================== 7. 构建类型化分析报告 ======================
def build_analysis_report(img, region_mask, gender='female', region_weights=None):
    """
    完整分析管道：调用 analyze_skin() → 组装 AnalysisReport → 计算面部总分

    Args:
        img: BGR 图片 (numpy array)
        region_mask: create_face_region_masks() 的输出
        gender: 'male' 或 'female'
        region_weights: 面部区域权重 dict，默认使用 config.REGION_WEIGHTS

    Returns:
        AnalysisReport（face_score 按**有效区域**权重归一化，部分区域缺失不再直接置 0）
    """
    if region_weights is None:
        region_weights = REGION_WEIGHTS

    raw = analyze_skin(img, region_mask, gender=gender)
    report = AnalysisReport(gender=gender)

    # 整体失败（analyze_skin 返回空）绝不能包装成"零分但有效"的报告——
    # 否则服务层会把它当成一次成功的 0 分检测入库，污染全部趋势数据。
    if not raw:
        report.error = 'analysis_failed: analyze_skin 返回空结果'
        _safe_print(f"[CV引擎] {report.error}")
        return report

    weighted_sum = 0.0
    weight_used = 0.0
    detected_regions = 0

    for name in ('forehead', 'right_cheek', 'left_cheek', 'chin'):
        data = raw.get(name)
        if not data or '无效' in data:
            setattr(report, name, None)
            if data and data.get('failed'):
                report.failed_regions += (name,)     # 整区指标全失败，区别于"区域太小"
            continue

        failed = tuple(data.get('failed', ()))

        def _pick(key):
            """保留 None：失败指标必须是 None，不能变成 0（否则 AI 与展示层会收到假零值）。"""
            return data.get(key)

        rr = RegionResult(
            acne_raw=_pick("痘痘(越低越好)"),
            pore_raw=_pick("毛孔(越低越好)"),
            red_raw=_pick("泛红(越低越好)"),
            even_raw=_pick("均匀(越低越好)"),
            acne_score=_pick("痘痘评分"),
            pore_score=_pick("毛孔评分"),
            red_score=_pick("泛红评分"),
            even_score=_pick("均匀评分"),
            total_score=data.get("综合皮肤评分") or 0.0,
            detected=True,
            failed_metrics=failed,
            pixel_count=int(data.get("pixel_count", 0)),
        )
        setattr(report, name, rr)
        detected_regions += 1

        w = region_weights.get(name, 0.0)
        weighted_sum += rr.total_score * w
        weight_used += w

    if detected_regions == 0:
        report.error = 'analysis_failed: 四个区域均未得到有效结果'
        _safe_print(f"[CV引擎] {report.error}")
        return report

    if weight_used > 0:
        report.face_score = round(weighted_sum / weight_used, 1)

    return report
