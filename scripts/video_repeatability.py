"""视频重复性分析 — scripts/video_repeatability.py

用途：把一段"同一个人、同一光线、同一设备"的短视频抽帧，测量**单帧噪声**，
并验证「多帧中位数」能把噪声压低多少。

这是回答两个问题的最快办法：
  1. 我们的测量在**最理想条件**下有多稳？（下限）
  2. 连拍 N 帧取中位数，噪声能降到多少？（决定手机端要不要做连拍）

用法：
    python scripts/video_repeatability.py --video "temp/人脸视频.mp4" --frames 40
    python scripts/video_repeatability.py --video ... --save-dir temp/frames   # 顺便存帧
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from features.skin_analysis import analyzer as A           # noqa: E402
from features.skin_analysis import calibration            # noqa: E402
from features.skin_analysis.config import REGION_WEIGHTS  # noqa: E402
from services import assessment_service as svc            # noqa: E402

RAW_KEY = {
    'acne': '痘痘(越低越好)',
    'pore': '毛孔(越低越好)',
    'red': '泛红(越低越好)',
    'even': '均匀(越低越好)',
}


def score_from_raw(key: str, raw: float, anchors: dict) -> float:
    a = anchors[key]
    x = (a['bad'] - raw) / max(a['bad'] - a['good'], 1e-9)
    return round(max(0.0, min(1.0, x)) * 100, 1)


def frame_raws(img, detector) -> dict | None:
    """单帧 → 四项全脸加权 raw，缺区时返回有效区域数。"""
    img, _edge = svc.prepare_image(img)
    pts, h, w = A.get_landmarks(img, detector)
    if pts is None:
        return None
    mask = A.create_face_region_masks(pts, h, w)
    if mask is None:
        return None
    res = A.analyze_skin(img, mask, 'female')
    valid = sum(1 for r in REGION_WEIGHTS
                if isinstance(res.get(r), dict) and '无效' not in res.get(r, {}))
    if valid < len(REGION_WEIGHTS):
        return {'__invalid__': valid}
    out = {}
    for key, raw_name in RAW_KEY.items():
        num = den = 0.0
        for region, weight in REGION_WEIGHTS.items():
            cell = res[region]
            v = cell.get(raw_name)
            if v is None:
                continue
            num += float(v) * weight
            den += weight
        out[key] = (num / den) if den > 0 else None
    return out


def summarize(values: list, label: str) -> dict:
    v = np.array([x for x in values if x is not None], dtype=float)
    if v.size == 0:
        return {}
    return {'label': label, 'n': int(v.size), 'mean': float(v.mean()),
            'std': float(v.std(ddof=1)) if v.size > 1 else 0.0,
            'min': float(v.min()), 'max': float(v.max()),
            'range': float(v.max() - v.min())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--frames', type=int, default=40, help='抽多少帧')
    ap.add_argument('--save-dir', default=None, help='把抽到的帧存到该目录（可选）')
    ap.add_argument('--json', default=None)
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f'❌ 打不开视频: {args.video}')
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    print(f'视频: {os.path.basename(args.video)}'
          f'  {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}'
          f'  {fps:.0f}fps  {total} 帧  {total/fps:.1f}s')

    idxs = np.linspace(0, max(total - 1, 0), min(args.frames, max(total, 1))).astype(int)
    detector = svc.get_detector()
    anchors = calibration.load()

    if args.save_dir:
        os.makedirs(args.save_dir, exist_ok=True)

    per_frame = []          # 每帧 raws
    invalid = 0
    no_face = 0
    for i, idx in enumerate(idxs, 1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok:
            continue
        if args.save_dir:
            cv2.imwrite(os.path.join(args.save_dir, f'frame_{idx:04d}.png'), frame)
        r = frame_raws(frame, detector)
        if r is None:
            no_face += 1
            continue
        if '__invalid__' in r:
            invalid += 1
            continue
        per_frame.append(r)
        if i % 10 == 0:
            print(f'  已处理 {i}/{len(idxs)}…', flush=True)
    cap.release()

    n = len(per_frame)
    print(f'\n抽样 {len(idxs)} 帧 → 评分区域完整 {n} 帧'
          f'（无人脸 {no_face}，区域不全 {invalid}）')
    if n < 3:
        raise SystemExit('❌ 有效帧太少，无法统计')

    # ── 1. 单帧噪声 ──
    print('\n──── 1. 单帧重复性（同人同光线同设备，理论下限）────')
    print(f'  {"指标":<6}{"均值":>10}{"标准差":>10}{"变异系数":>10}{"极差":>10}')
    singles = {}
    for key in RAW_KEY:
        s = summarize([f[key] for f in per_frame], key)
        singles[key] = s
        cv_pct = 100 * s['std'] / abs(s['mean']) if s['mean'] else 0
        print(f'  {key:<6}{s["mean"]:>10.3f}{s["std"]:>10.3f}{cv_pct:>9.1f}%{s["range"]:>10.3f}')

    # ── 2. 折成分数看抖动 ──
    print(f'\n──── 2. 折算成分数（{calibration.effective_algorithm_version()}）────')
    score_series = {k: [score_from_raw(k, f[k], anchors) for f in per_frame if f.get(k) is not None]
                    for k in RAW_KEY}
    for key, vals in score_series.items():
        s = summarize(vals, key)
        print(f'  {key:<6} 分数 {s["min"]:>5.1f} ~ {s["max"]:>5.1f}  极差 {s["range"]:>5.1f}')

    # ── 3. 多帧中位数 ──
    print('\n──── 3. 多帧中位数能把噪声降到多少 ──')
    print(f'  {"窗口":<8}' + ''.join(f'{k:>12}' for k in RAW_KEY))
    for win in (3, 5):
        med_scores = {k: [] for k in RAW_KEY}
        for start in range(0, n - win + 1):
            block = per_frame[start:start + win]
            for key in RAW_KEY:
                vals = [b[key] for b in block if b.get(key) is not None]
                if not vals:
                    continue
                med_scores[key].append(score_from_raw(key, float(np.median(vals)), anchors))
        row = f'  {win} 帧中位{"":<2}'
        for key in RAW_KEY:
            s = summarize(med_scores[key], key)
            row += f'{s.get("range", 0):>11.1f} '
        print(row)
    row = f'  {"单帧":<8}'
    for key in RAW_KEY:
        row += f'{summarize(score_series[key], key).get("range", 0):>11.1f} '
    print(row)
    print('  （表内数字 = 该指标分数的**极差**，越小越稳）')

    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({'video': args.video, 'frames_valid': n,
                       'singles': singles, 'per_frame': per_frame},
                      f, ensure_ascii=False, indent=2)
        print(f'\n明细已写入 {args.json}')


if __name__ == '__main__':
    main()
