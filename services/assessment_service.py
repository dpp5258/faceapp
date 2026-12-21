"""皮肤检测业务服务 — services/assessment_service.py

**本项目唯一的检测入口**：桌面端（PyQt6）与后端（FastAPI）都调用这里，
保证两端跑的是同一份逻辑、同一个模型、同一套评分口径。

结构（P2 拆分后）：
    load_image / decode_image   图像解码（支持中文路径）
    prepare_image               分辨率归一化
    score                       关键点 → 区域 → 评分（**不落盘、不落库**，桌面端要分段用）
    commit_record               落盘 + 落库
    analyze                     score + commit 的组合（API 用）

依赖边界（重要）：
    ✅ 允许 import：features.* / models.* / services.*
    ❌ 禁止 import：PyQt6 / views / Controllers   —— 否则后端无法复用
"""

from __future__ import annotations

import json
import hashlib
import math
import os
import sqlite3
import sys
import threading
import uuid
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from features.skin_analysis.analyzer import (          # noqa: E402
    analyze_skin, build_analysis_report, calculate_score, create_face_region_masks,
    detect_faces, get_landmarks,
)
from features.skin_analysis.config import (            # noqa: E402
    DETECT_NUM_FACES, NORMALIZE_LONG_EDGE, REGION_NAMES_CN, REGION_WEIGHTS, WEIGHTS,
)
from features.skin_analysis.schemas import AnalysisReport, RegionResult   # noqa: E402
from features.skin_analysis import acne_visual, native_features, native_skin, report_visuals  # noqa: E402
from features.skin_analysis import calibration as _calibration   # noqa: E402
from models import db as _db                                     # noqa: E402
# 路径一律取自 models.paths（最底层），**不再 import backend** ——
# 原来这里是 `from backend.config import UPLOAD_DIR`，让 services 反向依赖了宿主层。
from models.paths import project_path, BASE_DIR, UPLOAD_DIR, FACE_LANDMARKER_PATH   # noqa: E402
from services import history_service, quality_service            # noqa: E402

MODEL_PATH = FACE_LANDMARKER_PATH

DB_PATH = _db.DB_PATH          # 兼容旧引用（测试会 monkeypatch 本变量）


# ══════════════════════════════════════════════════════════
# 异常（由 API 层映射成错误码）
# ══════════════════════════════════════════════════════════
class AssessmentError(Exception):
    code = 'ASSESSMENT_ERROR'


class NoFaceError(AssessmentError):
    code = 'NO_FACE'


class MultipleFacesError(AssessmentError):
    """画面里不止一张脸 —— 必须**拒绝**，不能挑一张打分。

    皮肤检测的面部分区是按"第一张脸"的关键点划分的。画面里有别人时，
    第一张脸可能是路人、也可能是侧脸更小的那个人，分出来的区域对不上
    用户自己的脸；更关键的是，库里这条记录会被当成"这个人的一次测量"，
    从而污染他的趋势曲线。所以这里一律拒绝，不做"取最大脸"之类的猜测。
    """

    code = 'MULTIPLE_FACES'


class RegionTooSmallError(AssessmentError):
    code = 'REGION_TOO_SMALL'


class DecodeError(AssessmentError):
    code = 'DECODE_FAILED'


class SavedPhotoUnavailableError(AssessmentError):
    code = 'SAVED_PHOTO_UNAVAILABLE'


def _multiple_faces_msg(face_count: int) -> str:
    """多人照片的统一中文提示（服务层与 API 层共用同一句，避免两处措辞不一致）。"""
    n = f'{face_count} 张' if face_count > 1 else '多张'
    return (f'照片里检测到 {n}人脸，这一张不能用。皮肤检测只分析单人正脸，'
            f'请确保画面里只有你自己（包括避免镜子、海报、屏幕里出现人脸），然后重拍。')


# ══════════════════════════════════════════════════════════
# FaceLandmarker 单例（模型 3.7MB，绝不能每次请求都 init）
# ══════════════════════════════════════════════════════════
_detector = None
_init_lock = threading.Lock()          # 只保护初始化
_infer_lock = threading.Lock()         # 只保护推理（MediaPipe 非线程安全）

_detector_lock = _infer_lock           # 兼容旧引用


def get_detector():
    """懒加载 + 线程安全的 FaceLandmarker 单例（只用 _init_lock）。

    调用方必须在进入 `_infer_lock` **之前**调用本函数，否则冷启动会锁死
    （初始化锁与推理锁已分离，见 `docs/问题/Q2.md` 与 `09-P0实施记录.md`；
    两份都随客户端归档移除了，需要时从 git 历史取。）

    用 model_asset_buffer 传内存字节：MediaPipe C++ 层在 Windows 上
    无法处理含中文的模型路径，必须绕开文件路径解析。
    """
    global _detector
    if _detector is not None:
        return _detector
    with _init_lock:
        if _detector is not None:
            return _detector
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python.vision import (
            FaceLandmarker, FaceLandmarkerOptions, RunningMode,
        )
        with open(MODEL_PATH, 'rb') as f:
            model_bytes = f.read()
        options = FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_buffer=model_bytes),
            running_mode=RunningMode.IMAGE,
            num_faces=DETECT_NUM_FACES,
            min_face_detection_confidence=0.5,
        )
        _detector = FaceLandmarker.create_from_options(options)
        print(f'[service] FaceLandmarker 已加载 ({len(model_bytes)} bytes)')
        return _detector


# ══════════════════════════════════════════════════════════
# 图像载入与归一化
# ══════════════════════════════════════════════════════════
def load_image(path: str) -> np.ndarray:
    """读取图片（用 np.fromfile 绕开中文路径问题）。"""
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError as e:
        raise DecodeError(f'无法读取文件: {e}')
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise DecodeError('无法解码图片，请确认是有效的 jpg/png 文件')
    return img


def decode_image(image_bytes: bytes) -> np.ndarray:
    try:
        img = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error as error:
        raise DecodeError('无法解码图片，请确认是有效的 JPEG、PNG 或 WebP 原照') from error
    if img is None:
        raise DecodeError('无法解码图片，请确认是有效的 jpg/png 文件')
    return img


def prepare_image(img: np.ndarray) -> tuple:
    """分辨率归一化。返回 (处理后的图, 实际分析长边)。

    实测同一张图 3456px 与 1080px 的综合分差 4.9、痘痘指标差 21.1 ——
    不归一化的话，趋势曲线反映的是"换了张多高清的照片"，而不是皮肤变化。
    """
    edge = max(img.shape[:2])
    if NORMALIZE_LONG_EDGE and edge > NORMALIZE_LONG_EDGE:
        scale = NORMALIZE_LONG_EDGE / float(edge)
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        edge = max(img.shape[:2])
        print(f'[service] 分辨率归一化 → {img.shape[1]}x{img.shape[0]} (edge={edge})')
    return img, int(edge)


def original_photo_path(record: dict) -> Path | None:
    image_path = record.get('image_path')
    if not image_path:
        return None
    source = (Path(BASE_DIR) / image_path).resolve()
    return source if source.is_relative_to(Path(UPLOAD_DIR).resolve()) and source.is_file() else None


def full_brightness_for_record(record: dict) -> bytes | None:
    """Rebuild a missing full-face map from this record's original and saved geometry."""
    geometry = (record.get('visuals') or {}).get('acne')
    source = original_photo_path(record)
    if not geometry or not geometry.get('face_bounds') or source is None:
        return None
    try:
        image = load_image(str(source))
    except DecodeError:
        return None
    size = tuple(geometry['size'])
    if image.shape[1::-1] != size:
        image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    return report_visuals.full_brightness_asset(image, geometry)


def redness_layers_for_record(record: dict, labels: bytes) -> dict:
    """Render a previous native report against its original photo and saved skin support."""
    source = original_photo_path(record)
    if source is None:
        return {}
    native = record['visuals']['native']
    try:
        photo = load_image(str(source))
    except DecodeError:
        return {}
    mask = cv2.imdecode(np.frombuffer(labels, np.uint8), cv2.IMREAD_GRAYSCALE)
    if mask is None or photo.shape[1::-1] != tuple(native['image_size']):
        return {}
    x, y, width, height = native['bounds']
    cropped = photo[y:y+height, x:x+width]
    if cropped.shape[:2] != (height, width):
        return {}
    preview = cv2.resize(cropped, mask.shape[::-1], interpolation=cv2.INTER_AREA)
    return native_features.redness_layers(preview, mask)


# ══════════════════════════════════════════════════════════
# 口径换算
# ══════════════════════════════════════════════════════════
def _r1(x):
    """确定性保留 1 位小数（避免 .x5 边界上的浮点抖动）。"""
    if x is None:
        return None
    return float(math.floor(x * 10 + 0.5) / 10)


def _effective_scores(report):
    """把 AnalysisReport 折算成「全脸指标 + 综合分」。

    规则：
      · 只统计**已成功检测**的区域（`rr.is_valid` 基于显式 detected 标记）
      · 某个区域里**失败的指标**不参与该指标的全脸平均（分母同步扣除）
      · 综合分按**有效区域**的权重归一化

    缺区会改变参与加权的区域，因此标记为 `partial` 并排除出同口径趋势。
    """
    region_metrics = {}
    metric_sum = {'acne': 0.0, 'pore': 0.0, 'red': 0.0, 'even': 0.0}
    metric_w = {'acne': 0.0, 'pore': 0.0, 'red': 0.0, 'even': 0.0}
    weight_sum = 0.0
    total_terms, term_weights = [], []
    valid_count = 0
    failed_metrics_all = []

    for name, weight in REGION_WEIGHTS.items():
        rr = getattr(report, name, None)
        if rr is None or not rr.is_valid:
            region_metrics[name] = {'valid': False, 'name_cn': REGION_NAMES_CN[name]}
            continue

        valid_count += 1
        weight_sum += weight
        total_terms.append(rr.total_score)
        term_weights.append(weight)

        failed = tuple(getattr(rr, 'failed_metrics', ()) or ())
        if failed:
            failed_metrics_all.extend(f'{name}:{f}' for f in failed)

        for key, attr in (('acne', 'acne_score'), ('pore', 'pore_score'),
                          ('red', 'red_score'), ('even', 'even_score')):
            if key in failed:
                continue
            metric_sum[key] += getattr(rr, attr) * weight
            metric_w[key] += weight

        region_metrics[name] = {
            'valid': True, 'name_cn': REGION_NAMES_CN[name],
            'acne_raw': rr.acne_raw, 'pore_raw': rr.pore_raw,
            'red_raw': rr.red_raw, 'even_raw': rr.even_raw,
            'acne_score': rr.acne_score, 'pore_score': rr.pore_score,
            'red_score': rr.red_score, 'even_score': rr.even_score,
            'total_score': rr.total_score,
            'failed_metrics': list(failed),
        }

    if weight_sum == 0:
        raise RegionTooSmallError('所有区域均无效，无法评分（人脸过小或被遮挡）')

    skin = _r1(math.fsum(s * w for s, w in zip(total_terms, term_weights)) / weight_sum)

    def face_metric(key):
        return _r1(metric_sum[key] / metric_w[key]) if metric_w[key] > 0 else None

    quality = 'ok' if valid_count == len(REGION_WEIGHTS) else 'partial'
    if failed_metrics_all or getattr(report, 'failed_regions', ()):
        quality = 'low_quality'

    return {
        'skin_score': skin,
        'acne_score': face_metric('acne'),
        'pore_score': face_metric('pore'),
        'redness_score': face_metric('red'),
        'uniform_score': face_metric('even'),
        'region_metrics': region_metrics,
        'valid_regions': valid_count,
        'failed_metrics': failed_metrics_all,
        'quality_flag': quality,
    }


# ══════════════════════════════════════════════════════════
# 核心：评分（不落盘、不落库）
# ══════════════════════════════════════════════════════════
def score(img: np.ndarray, gender: str = 'female', normalize: bool = True,
          with_quality: bool = True) -> dict:
    """对一张 BGR 图执行完整 CV 评分。

    **桌面端与 API 共用这一个函数**；它不写文件、不写数据库，
    所以桌面端可以「先出分数 → 再做 AI」分段调用。

    Returns:
        {'scores', 'image', 'analysis_edge', 'landmarks', 'region_mask', 'quality', 'report'}
    Raises:
        NoFaceError / MultipleFacesError / RegionTooSmallError / AssessmentError
    """
    if gender not in ('male', 'female'):
        gender = 'female'

    analysis_image, edge = prepare_image(img) if normalize else (img, max(img.shape[:2]))

    detector = get_detector()                  # 必须在推理锁之前
    with _infer_lock:
        pts, gh, gw, face_count = detect_faces(analysis_image, detector)
        if pts is None or len(pts) == 0:
            raise NoFaceError('未检测到人脸，请使用正脸、清晰、光线均匀的照片')
        if face_count > 1:
            raise MultipleFacesError(_multiple_faces_msg(face_count))
        region_mask = create_face_region_masks(pts, gh, gw)
        if region_mask is None:
            raise RegionTooSmallError('面部区域分割失败')
        report = build_analysis_report(analysis_image, region_mask, gender)

    if getattr(report, 'error', ''):
        raise AssessmentError(f'皮肤分析整体失败：{report.error}')

    scores = _effective_scores(report)
    quality = quality_service.check(analysis_image, landmarks=pts, face_count=face_count) \
        if with_quality else None

    return {'scores': scores, 'image': analysis_image, 'analysis_edge': edge,
            'landmarks': pts, 'region_mask': region_mask, 'quality': quality, 'report': report}


def preview_quality(raw):
    """Inspect a photo without creating an assessment or storing the image."""
    native = decode_image(raw)
    image, _ = prepare_image(native)
    detector = get_detector()
    with _infer_lock:
        landmarks, _, _, face_count = detect_faces(image, detector)
    report = quality_service.check(image, landmarks=landmarks if face_count == 1 else None,
                                   face_count=face_count)
    if face_count == 1 and landmarks is not None:
        labels = create_face_region_masks(landmarks, *image.shape[:2])
        prepared = native_skin.prepare(native, image, labels, landmarks) if labels is not None else None
        if prepared is not None:
            report['native'] = prepared[2]['quality']
            report['native']['acne'] = native_features.preview_acne_quality(report['native'])
    return report


# ══════════════════════════════════════════════════════════
# 多帧中位数（连拍合成）
#
# 依据当年实测（原 docs/移动端方案/18-视频重复性分析.md，该目录已移除）：
#   同一段视频里单帧痘痘分数的极差高达 98 分，5 帧中位数降到 46.6 分（−53%）；
#   毛孔 −63%、泛红 −59%。噪声主要是随机的，取中位数就能压下去。
# 所以手机连拍 3~5 帧比"拍一张更准"要有效得多。
# ══════════════════════════════════════════════════════════
METRIC_KEYS = ('acne', 'pore', 'red', 'even')
RAW_FIELD = {'acne': '痘痘(越低越好)', 'pore': '毛孔(越低越好)',
             'red': '泛红(越低越好)', 'even': '均匀(越低越好)'}


def _frame_raws_and_edge(img: np.ndarray, gender: str = 'female'):
    """单帧 → `(raws_or_None, 实际分析长边)`。

    把 `prepare_image()` 算出来的 edge 一并透出，是为了让 `analyze_burst`
    能落库**真实的**分析长边。此前它落的是 `max(first_image.shape[:2])`
    （解码后的原图长边），于是 1600px 的连拍会被记成 `analysis_edge=1600`，
    而实际分析跑在归一化后的 1200 —— 手机端 `comparableWith()` 正是按
    `analysis_edge` 分组，结果连拍记录永远无法与单张记录出现在同一条趋势里。

    不复制 `min(edge, NORMALIZE_LONG_EDGE)` 这个公式：一旦 `prepare_image`
    的归一化规则改了，复制出来的版本会悄悄漂移。这里直接取它的返回值。
    """
    analysis_image, edge = prepare_image(img)
    detector = get_detector()
    with _infer_lock:
        pts, gh, gw, face_count = detect_faces(analysis_image, detector)
        if face_count > 1:
            raise MultipleFacesError(_multiple_faces_msg(face_count))
        if pts is None or len(pts) == 0:
            return None, edge
        mask = create_face_region_masks(pts, gh, gw)
        if mask is None:
            return None, edge
        res = analyze_skin(analysis_image, mask, gender)
    if not res:
        return None, edge

    out = {}
    for region in REGION_WEIGHTS:
        cell = res.get(region)
        if not isinstance(cell, dict) or '无效' in cell:
            return None, edge                # 任一区域无效 → 整帧不参与
        out[region] = {k: cell.get(v) for k, v in RAW_FIELD.items()}
    return out, edge


def frame_raws(img: np.ndarray, gender: str = 'female') -> dict | None:
    """单帧 → {区域: {指标: raw}}。

    评分区域不全 / 无人脸 / 整体失败都返回 None（这一帧被跳过，不参与中位数）。

    **多脸是例外：直接抛 `MultipleFacesError`，不返回 None。**
    因为返回 None 会被 `analyze_burst` 当成"这帧质量不行"静默跳过，
    3 帧全是双人照时会退化成"所有帧都没能检测出完整人脸"，
    用户看到的原因完全跑偏。
    """
    raws, _edge = _frame_raws_and_edge(img, gender)
    return raws


def scores_from_region_raws(region_raws: dict, anchors: dict | None = None) -> dict:
    """把「区域×指标 raw」折算成与单帧一致的结构（供 `_effective_scores` 复用）。"""
    anchors = anchors if anchors is not None else _calibration.load()
    report = AnalysisReport()

    for region in REGION_WEIGHTS:
        raws = region_raws.get(region)
        if not raws:
            setattr(report, region, None)
            continue
        scores = {k: calculate_score(raws.get(k), k, anchors=anchors) for k in METRIC_KEYS}
        failed = tuple(k for k in METRIC_KEYS if raws.get(k) is None or scores[k] is None)
        if len(failed) == len(METRIC_KEYS):
            setattr(report, region, None)
            report.failed_regions += (region,)
            continue
        w_sum = sum(WEIGHTS[k] for k in METRIC_KEYS if k not in failed)
        total = sum(scores[k] * WEIGHTS[k] for k in METRIC_KEYS if k not in failed) / w_sum
        setattr(report, region, RegionResult(
            acne_raw=raws.get('acne'), pore_raw=raws.get('pore'),
            red_raw=raws.get('red'), even_raw=raws.get('even'),
            acne_score=scores['acne'], pore_score=scores['pore'],
            red_score=scores['red'], even_score=scores['even'],
            total_score=round(total, 1), detected=True, failed_metrics=failed,
        ))

    return _effective_scores(report)


def median_region_raws(frames: list) -> dict:
    """对「区域×指标」逐项取中位数（只用该指标有效的帧）。"""
    out = {}
    for region in REGION_WEIGHTS:
        out[region] = {}
        for key in METRIC_KEYS:
            vals = [f[region][key] for f in frames
                    if f.get(region) and f[region].get(key) is not None]
            out[region][key] = float(np.median(vals)) if vals else None
    return out


def analyze_burst(images: list, user_id: int, gender: str = 'female',
                  source: str = 'mobile', filenames: list | None = None,
                  idempotency_key: str | None = None) -> dict:
    """连拍多帧 → 逐项取中位数 → 按单帧同一套口径评分与落库。

    Args:
        images: 多张图片的原始字节（建议 3~5 张，同一姿势连拍）
        filenames: 与 images 对应的文件名（用于取扩展名）
    Raises:
        MultipleFacesError: **任意一帧**出现多张人脸（整组拒绝，不做部分采用）
        NoFaceError: 一帧都没检测到人脸
        RegionTooSmallError: 有效帧数不足一半
    """
    if not images:
        raise NoFaceError('没有收到任何图片')
    n_in = len(images)
    raws_list, edges, sizes, rejected = [], [], [], []
    for i, raw_bytes in enumerate(images):
        try:
            img = decode_image(raw_bytes)
        except DecodeError:
            rejected.append(i)
            continue
        r, edge = _frame_raws_and_edge(img, gender)
        if r is None:
            rejected.append(i)
        else:
            raws_list.append(r)
            edges.append(edge)
            sizes.append((img.shape[1], img.shape[0]))

    n_valid = len(raws_list)
    need = max(2, (n_in + 1) // 2)          # 至少一半有效
    if n_valid == 0:
        raise NoFaceError('所有帧都没能检测出完整人脸，请正对镜头重拍')
    if n_valid < need:
        raise RegionTooSmallError(
            f'有效帧不足：{n_in} 帧里只有 {n_valid} 帧评分区域完整（至少需要 {need} 帧）')

    # 分析长边：取有效帧里的众数（同一次连拍本就该同尺寸）。
    # 若各帧不一致，说明中位数混合了不同分辨率的分析结果 —— 这正是
    # P0-5 分辨率归一化想避免的事，必须留下痕迹而不是静默挑一个值。
    analysis_edge = max(set(edges), key=edges.count)
    if len(set(edges)) > 1:
        print(f'[service] 警告：连拍帧的分析长边不一致 {sorted(set(edges))}，'
              f'中位数混合了不同分辨率的结果', flush=True)

    med = median_region_raws(raws_list)
    scores = scores_from_region_raws(med)

    # 代表帧：各项 raw 与中位数偏离最小的那一帧，用于落盘
    def distance(fr):
        d = 0.0
        for region in REGION_WEIGHTS:
            for key in METRIC_KEYS:
                m = med[region][key]
                v = fr[region][key]
                if m is None or v is None:
                    continue
                d += abs(v - m) / (abs(m) + 1e-6)
        return d

    rep_idx = min(range(len(raws_list)), key=lambda i: distance(raws_list[i]))
    # 代表帧在原始 images 里的下标（跳过被拒的）
    valid_src_idx = [i for i in range(n_in) if i not in rejected]
    rep_src = valid_src_idx[rep_idx] if valid_src_idx else 0

    rep_w, rep_h = sizes[rep_idx]
    if (rep_w, rep_h) != sizes[0]:
        print(f'[service] 注意：代表帧尺寸 {rep_w}x{rep_h} 与首帧 {sizes[0][0]}x{sizes[0][1]} '
              f'不同（连拍帧尺寸不一致）', flush=True)

    representative = decode_image(images[rep_src])
    result = score(representative, gender=gender)
    visuals, assets = _report_assets(representative, result)

    committed = commit_record(
        user_id, scores, images[rep_src],
        (filenames or [None] * n_in)[rep_src] if filenames else None,
        # 用**代表帧**的尺寸：落盘保存的就是这一帧，记录的宽高必须描述它。
        # 原来取的是 first_image（第一张**提交**的帧，哪怕被拒了也会被记下来），
        # 首帧被拒时记录的宽高属于一张没参与计算的图。
        rep_w, rep_h, source,
        # 落**归一化后**的分析长边，与单帧 `analyze()` 完全同一口径。
        # 这里原来写的是 max(first_image.shape[:2])，即解码后的原图长边，
        # 于是 1600px 连拍被记成 1600，而实际分析跑在 1200 →
        # 手机端按 analysis_edge 分组时，连拍与单张永远不同口径。
        analysis_edge=analysis_edge,
        idempotency_key=idempotency_key,
        frame_count=n_valid,
        visuals=visuals,
        visual_assets=assets,
    )

    return {
        'id': committed['record_id'],
        'user_id': user_id,
        'idempotent_replay': committed['duplicate'],
        'skin_score': scores['skin_score'],
        'quality_flag': scores['quality_flag'],
        'valid_regions': scores['valid_regions'],
        'failed_metrics': scores['failed_metrics'],
        'algorithm_version': _calibration.effective_algorithm_version(),
        # 单帧 analyze() 的返回体里有这个字段，连拍原来漏了 ——
        # 手机端报告页「检测说明」要显示「分析长边 N」，缺了就显示"未知"。
        'analysis_edge': analysis_edge,
        'frames_submitted': n_in,
        'frames_used': n_valid,
        'frame_count': n_valid,
        'gender': gender,
        'metrics': {
            'acne_score': scores['acne_score'],
            'pore_score': scores['pore_score'],
            'redness_score': scores['redness_score'],
            'uniform_score': scores['uniform_score'],
        },
        'regions': scores['region_metrics'],
        'image_url': (f'/api/assessments/{committed["record_id"]}/image'
                      if committed['image_path'] else None),
        'create_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }


# ══════════════════════════════════════════════════════════
# 落盘 + 落库
# ══════════════════════════════════════════════════════════
def _save_image(raw: bytes, ext: str = '.jpg') -> str:
    """保存到 uploads/assessments/，返回相对项目根的路径。

    ⚠️ 两处硬要求：
    1. **原样写原始字节**，不能解码后重新 imencode —— 重新编码会改变像素值，
       导致「拿存档图复现分数」与「首次计算的分数」不一致；
    2. **文件名必须唯一且独占创建** —— 原来只用微秒时间戳 + 覆盖写，
       并发保存时会互相覆盖（Q3 实测 16 线程 200 次只剩 68 个唯一路径，
       造成"分数和原图错配"这种最难查的数据污染）。现在加 UUID 后缀 + `xb` 独占模式。
    """
    out_dir = os.path.join(UPLOAD_DIR, 'assessments')
    os.makedirs(out_dir, exist_ok=True)

    last_err = None
    for _ in range(5):
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        filename = f'assessments_img_{stamp}_{uuid.uuid4().hex[:8]}{ext}'
        full_path = os.path.join(out_dir, filename)
        try:
            with open(full_path, 'xb') as f:          # 独占创建：已存在就抛错，绝不覆盖
                f.write(raw)
            return project_path(full_path, BASE_DIR)
        except FileExistsError as e:                  # 极小概率，重试即可
            last_err = e
            continue
    raise AssessmentError(f'保存图片失败（多次重名）: {last_err}')


def commit_record(user_id: int, scores: dict, image_bytes: bytes, filename: str | None,
                  width: int, height: int, source: str = 'mobile',
                  analysis_edge: int | None = None,
                  skin_type: str | None = None, suggestion: str | None = None,
                  save_image: bool = True,
                  idempotency_key: str | None = None,
                  frame_count: int = 1,
                  visuals: dict | None = None,
                  visual_assets: dict[str, bytes] | None = None,
                  captured_at: str | None = None) -> dict:
    """落盘 + 落库，返回 {'record_id', 'image_path', 'duplicate'}。

    `idempotency_key` 会一并写入并受**唯一索引**保护：
    并发提交同键时，数据库会拒掉第二条（IntegrityError），此时我们直接回读
    已存在的那条返回——这样即使应用层锁没兜住，也不会出现重复记录。

    `frame_count` 记录这条分数是几帧合成的（1=单帧，≥3=多帧中位数），
    趋势查询必须按它区分，否则会把不同精度的分数画进同一条曲线。
    """
    ext = os.path.splitext(filename or '')[1].lower() or '.jpg'
    if ext not in ('.jpg', '.jpeg', '.png', '.bmp', '.webp'):
        ext = '.jpg'
    image_path = _save_image(image_bytes, ext) if save_image else None

    insert = '''
            INSERT INTO assessments (
                user_id, beauty_score, skin_score,
                acne_score, pore_score, redness_score, uniform_score,
                region_metrics, capture_source, algorithm_version, quality_flag,
                data_status, analysis_edge, is_demo,
                image_width, image_height, image_path, skin_type, suggestion,
                create_time, idempotency_key, frame_count
            ) VALUES (?,?,?, ?,?,?,?, ?,?,?,?, ?,?,?, ?,?,?,?,?, ?, ?, ?)
    '''
    params = (
        user_id,
        scores['skin_score'], scores['skin_score'],
        scores['acne_score'], scores['pore_score'],
        scores['redness_score'], scores['uniform_score'],
        json.dumps(scores['region_metrics'], ensure_ascii=False),
        source, _calibration.effective_algorithm_version(), scores['quality_flag'],
        'ok', analysis_edge, 1 if source == 'demo' else 0,
        width, height, image_path, skin_type, suggestion,
        captured_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        idempotency_key, int(frame_count or 1),
    )
    try:
        with _db.tx(DB_PATH) as cur:
            cur.execute(insert, params)
            record_id = cur.lastrowid
            if visuals:
                _db.save_assessment_visuals(cur, record_id, visuals, visual_assets)
        return {'record_id': record_id, 'image_path': image_path, 'duplicate': False}

    except Exception as error:
        if image_path:
            try:
                os.remove(os.path.join(BASE_DIR, image_path))
            except OSError:
                pass
        if not isinstance(error, sqlite3.IntegrityError) or not idempotency_key:
            raise
        # A retry may have already committed the original image and geometry.
        row = _db.query_one(
            'SELECT id, image_path FROM assessments WHERE user_id = ? AND idempotency_key = ?',
            (user_id, idempotency_key), path=DB_PATH)
        if row is None:
            raise
        return {'record_id': row['id'], 'image_path': row['image_path'], 'duplicate': True}


def update_ai_content(record_id: int, skin_type: str | None = None,
                      suggestion: str | None = None) -> bool:
    """AI 建议后补：桌面端先落 CV 结果（保证不漏存），AI 回来后再补文本。

    这样即使 DashScope 超时/断网，**CV 分数已经安全落库**，
    不会出现"算完了却什么都没留下"（Q3 #6）。
    """
    from models.assessments_model import AssessmentModel
    return AssessmentModel.update_ai_content(record_id, skin_type, suggestion)


def update_data_status(record_id: int, status: str) -> bool:
    """只改数据运维状态（`ok` / `legacy_bad` / `ai_failed`），不碰 CV 指标。"""
    from models.assessments_model import AssessmentModel
    return AssessmentModel.update_data_status(record_id, status)


# 库里的 region_metrics 字段名 → AI 提示词里用的中文键名
# **必须与桌面端 `AnalysisReport.to_display_dict()` 完全一致**，
# 否则同一个模型在"桌面端"和"手机端后补"两条链路上会拿到两种表述，
# 生成出的建议风格和口径会对不上。
AI_INPUT_FIELDS = (
    ('痘痘(越低越好)', 'acne_raw'),
    ('毛孔(越低越好)', 'pore_raw'),
    ('泛红(越低越好)', 'red_raw'),
    ('均匀(越低越好)', 'even_raw'),
    ('痘痘评分', 'acne_score'),
    ('毛孔评分', 'pore_score'),
    ('泛红评分', 'red_score'),
    ('均匀评分', 'even_score'),
    ('综合皮肤评分', 'total_score'),
)


def ai_input_from_record(record: dict) -> dict:
    """把库里一条已落库的记录还原成 AI 需要的分区数据形状。

    只依赖 `region_metrics`（JSON 列），不需要重新跑 CV、也不需要图片，
    所以"给历史记录补生成 AI 建议"是零成本的。
    """
    region_metrics = record.get('region_metrics')
    if isinstance(region_metrics, str):
        try:
            region_metrics = json.loads(region_metrics)
        except (json.JSONDecodeError, TypeError):
            region_metrics = None
    if not isinstance(region_metrics, dict):
        region_metrics = {}

    out = {}
    for name in REGION_WEIGHTS:
        if name == 'nose' and name not in region_metrics:
            continue  # 早期报告没有鼻部评分。
        cell = region_metrics.get(name)
        if not isinstance(cell, dict) or not cell.get('valid'):
            out[name] = {'无效': '区域像素不足'}
            continue
        out[name] = {label: cell.get(key) for label, key in AI_INPUT_FIELDS}
    return out


# ══════════════════════════════════════════════════════════
# 组合入口（API 用）
# ══════════════════════════════════════════════════════════
def _report_assets(img, result, save_image=True, enhanced=False):
    visuals = {}
    assets = {}
    evidence = skin = None
    if enhanced:
        evidence, assets = native_features.measure(
            img, result['image'], result['region_mask'], result['landmarks'], save=save_image)
    acne = acne_visual.build(result['image'], result['region_mask'], result['landmarks'],
                             include_candidates=evidence is None)
    if evidence is not None:
        visuals['native'] = evidence
        if save_image:
            mask = cv2.imdecode(np.frombuffer(assets['native_labels'], dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            x, y, w, h = evidence['bounds']
            scale = np.asarray(result['image'].shape[1::-1]) / img.shape[1::-1]
            transform = np.array([[w*scale[0]/mask.shape[1], 0, x*scale[0]],
                                  [0, h*scale[1]/mask.shape[0], y*scale[1]]])
            skin = cv2.warpAffine(mask, transform, result['image'].shape[1::-1], flags=cv2.INTER_NEAREST)
    if acne is not None:
        if evidence is not None:
            scale = np.asarray(acne['size']) / img.shape[1::-1]
            for candidate in evidence['acne']['candidates']:
                zone = acne['regions'].get(candidate['region'])
                if zone is not None:
                    zone['spots'].append((np.asarray(candidate['xy']) * scale).round(2).tolist())
        visuals['acne'] = acne
        if save_image:
            pictures, display_assets = report_visuals.build(
                img, result['image'], result['region_mask'], acne, result['landmarks'], skin_mask=skin
            )
            visuals.update(pictures)
            if evidence is not None and 'redness' in assets:
                x, y, w, h = evidence['bounds']
                sx, sy = np.asarray(acne['size']) / img.shape[1::-1]
                for kind in ('redness', 'redness_overlay'):
                    visuals[kind] = {'version': 3, 'bounds': [x*sx,y*sy,w*sx,h*sy],
                                     'size': evidence['map_size'], 'excludes_eyes_and_lips': True}
                    display_assets.pop(kind, None)
            assets.update(display_assets)
    face_quality = quality_service.score_face(result['image'], result['region_mask'])
    if face_quality is not None:
        visuals['photo_quality'] = face_quality
    if result['quality'] is not None:
        visuals['capture_quality'] = result['quality']
    return visuals, assets


def analyze(image_bytes: bytes, user_id: int, gender: str = 'female',
            source: str = 'mobile', save_image: bool = True,
            filename: str | None = None,
            idempotency_key: str | None = None,
            captured_at: str | None = None) -> dict:
    """执行一次完整检测：解码 → 归一化 → 评分 → 落盘 → 落库 → 返回结构化结果。"""
    img = decode_image(image_bytes)
    orig_h, orig_w = img.shape[:2]
    result = score(img, gender=gender)
    scores = result['scores']
    visuals, assets = _report_assets(img, result, save_image, enhanced=source != 'demo')
    if 'native' in visuals:
        visuals['native']['image_sha256'] = hashlib.sha256(image_bytes).hexdigest()
    captured_at = captured_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    committed = commit_record(user_id, scores, image_bytes, filename,
                              orig_w, orig_h, source,
                              analysis_edge=result['analysis_edge'],
                              save_image=save_image,
                              idempotency_key=idempotency_key,
                              visuals=visuals,
                              visual_assets=assets,
                              captured_at=captured_at)
    if committed['duplicate']:
        visuals = _db.load_assessment_visuals(committed['record_id'], DB_PATH)

    return {
        'id': committed['record_id'],
        'user_id': user_id,
        'idempotent_replay': committed['duplicate'],
        'skin_score': scores['skin_score'],
        'quality_flag': scores['quality_flag'],
        'valid_regions': scores['valid_regions'],
        'failed_metrics': scores['failed_metrics'],
        'algorithm_version': _calibration.effective_algorithm_version(),
        'analysis_edge': result['analysis_edge'],
        'frame_count': 1,
        'gender': gender,
        'metrics': {
            'acne_score': scores['acne_score'],
            'pore_score': scores['pore_score'],
            'redness_score': scores['redness_score'],
            'uniform_score': scores['uniform_score'],
        },
        'regions': scores['region_metrics'],
        'quality_report': result['quality'],
        'visuals': visuals,
        'image_url': (f'/api/assessments/{committed["record_id"]}/image'
                      if committed['image_path'] else None),
        'create_time': captured_at,
    }


def _saved_photo(record: dict) -> Path | None:
    # 连拍只保存代表帧，单张重算无法复现该记录的多帧评分口径。
    if record.get('frame_count') != 1 or record.get('is_demo') or not record.get('image_path'):
        return None
    path = (Path(BASE_DIR) / record['image_path']).resolve()
    return path if path.is_relative_to(Path(UPLOAD_DIR).resolve()) and path.is_file() else None


def _reanalysis_key(record_id: int) -> str:
    return f'saved-photo:{record_id}:{_calibration.effective_algorithm_version()}:{native_skin.VERSION}'


def saved_photo_reanalysis(record: dict) -> dict | None:
    """Keep legacy measurements and link to a separately saved original-photo run."""
    if (record.get('visuals') or {}).get('native'):
        return None
    existing = _db.query_one(
        'SELECT id FROM assessments WHERE user_id = ? AND idempotency_key = ?',
        (record['user_id'], _reanalysis_key(record['id'])),
    )
    if existing:
        return {'report_id': existing['id']}
    return {'report_id': None} if _saved_photo(record) else None


def reanalyze_saved_photo(record_id: int, user_id: int) -> dict | None:
    """按新版口径重算本人旧报告的单张原图，沿用原拍摄时间。"""
    record = history_service.get_assessment_owned(record_id, user_id, include_visuals=True)
    if record is None:
        return None
    option = saved_photo_reanalysis(record)
    if option and option['report_id'] is not None:
        return {'id': option['report_id']}
    photo = _saved_photo(record) if option else None
    if photo is None:
        raise SavedPhotoUnavailableError('仅支持有原图的旧版单张检测报告。')
    try:
        raw = photo.read_bytes()
    except OSError as error:
        raise SavedPhotoUnavailableError('原图暂时无法读取。') from error
    result = analyze(raw, user_id=user_id, source=record.get('capture_source') or 'legacy',
                     filename=photo.name, idempotency_key=_reanalysis_key(record_id),
                     captured_at=record.get('create_time'))
    return {'id': result['id']}
