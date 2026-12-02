"""生成算法基线快照 — tests/gen_baseline.py

用途：对 tests/fixtures/ 下的样本批量跑 CV 管线，输出结构化的基线 JSON，
用于「算法修正前后对比」与「回归测试断言」。

特点：
  - **不写数据库、不落盘图片**，纯内存计算，可反复运行
  - 每张图同时记录：尺寸、SHA-256、综合分、四指标、四区域明细
  - 输出 stability 段：同批样本的极差/标准差，直接反映"同人重复测量噪声"

用法：
    python tests/gen_baseline.py                      # 输出到 baselines/baseline_<版本>.json
    python tests/gen_baseline.py --tag v1_post_p0     # 指定标签
    python tests/gen_baseline.py --gender male        # 用男性基准跑
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import sys
from datetime import datetime

import cv2
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from services import assessment_service as svc          # noqa: E402

FIXTURE_DIR = os.path.join(BASE_DIR, 'tests', 'fixtures')
OUT_DIR = os.path.join(FIXTURE_DIR, 'baselines')


def _sha256(path: str) -> str:
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def analyze_file(path: str, detector, gender: str) -> dict:
    """单张图跑完整管线（内存内，不写库）。"""
    img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return {'file': os.path.basename(path), 'error': 'decode_failed'}
    h, w = img.shape[:2]

    pts, gh, gw = svc.get_landmarks(img, detector)
    if pts is None or len(pts) == 0:
        return {'file': os.path.basename(path), 'w': w, 'h': h, 'error': 'no_face'}

    mask = svc.create_face_region_masks(pts, gh, gw)
    if mask is None:
        return {'file': os.path.basename(path), 'w': w, 'h': h, 'error': 'mask_failed'}

    report = svc.build_analysis_report(img, mask, gender)
    scores = svc._effective_scores(report)

    return {
        'file': os.path.basename(path),
        'sha256': _sha256(path),
        'w': w, 'h': h,
        'skin_score': scores['skin_score'],
        'quality_flag': scores['quality_flag'],
        'valid_regions': scores['valid_regions'],
        'metrics': {k: scores[k] for k in
                    ('acne_score', 'pore_score', 'redness_score', 'uniform_score')},
        'regions': {name: {k: v for k, v in r.items()
                           if k in ('valid', 'total_score', 'acne_score',
                                    'pore_score', 'red_score', 'even_score')}
                    for name, r in scores['region_metrics'].items()},
    }


def stability(items: list) -> dict:
    """同批样本的分数波动——这就是"同人重复测量噪声"。"""
    def stat(values):
        if not values:
            return None
        return {'min': min(values), 'max': max(values),
                'mean': round(float(np.mean(values)), 2),
                'range': round(max(values) - min(values), 2),
                'std': round(float(np.std(values)), 2)}

    ok = [i for i in items if 'skin_score' in i]
    out = {'sample_count': len(ok), 'skin_score': stat([i['skin_score'] for i in ok])}
    for key in ('acne_score', 'pore_score', 'redness_score', 'uniform_score'):
        out[key] = stat([i['metrics'][key] for i in ok])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tag', default=None, help='输出文件名标签，默认用时间戳')
    ap.add_argument('--gender', default='female', choices=['male', 'female'])
    ap.add_argument('--dir', default='same_person', help='fixtures 下的子目录名')
    args = ap.parse_args()

    target = os.path.join(FIXTURE_DIR, args.dir)
    files = sorted(glob.glob(os.path.join(target, '*.png')) +
                   glob.glob(os.path.join(target, '*.jpg')))
    if not files:
        raise SystemExit(f'❌ {target} 下没有样本图')

    print(f'样本目录: {os.path.relpath(target, BASE_DIR)}   共 {len(files)} 张')
    detector = svc.get_detector()

    items = []
    for f in files:
        rec = analyze_file(f, detector, args.gender)
        items.append(rec)
        if 'error' in rec:
            print(f'  ⚠️ {rec["file"]}: {rec["error"]}')
        else:
            print(f'  {rec["file"]:<28} {rec["w"]}x{rec["h"]:<6} 综合={rec["skin_score"]:<6} '
                  f'痘={rec["metrics"]["acne_score"]:<6} 孔={rec["metrics"]["pore_score"]:<6} '
                  f'匀={rec["metrics"]["uniform_score"]}')

    stab = stability(items)
    from features.skin_analysis import calibration as _cal
    result = {
        'tag': args.tag or datetime.now().strftime('v%Y%m%d_%H%M%S'),
        'algorithm_version': _cal.effective_algorithm_version(),
        'gender': args.gender,
        'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'fixture_subdir': args.dir,
        'stability': stab,
        'items': items,
    }

    os.makedirs(OUT_DIR, exist_ok=True)
    out_path = os.path.join(OUT_DIR, f'baseline_{result["tag"]}.json')
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print('\n──── 稳定性（同批样本波动）────')
    for key in ('skin_score', 'acne_score', 'pore_score', 'redness_score', 'uniform_score'):
        s = stab.get(key)
        if s:
            print(f'  {key:<15} min={s["min"]:<7} max={s["max"]:<7} '
                  f'极差={s["range"]:<7} 标准差={s["std"]}')
    print(f'\n✅ 基线已写入 {os.path.relpath(out_path, BASE_DIR)}')


if __name__ == '__main__':
    main()
