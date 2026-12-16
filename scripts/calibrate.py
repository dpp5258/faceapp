"""评分锚点标定 — scripts/calibrate.py

用基准样本集重新标定四项指标的评分锚点，写入
`features/skin_analysis/calibration.json`。

锚点定义：
    good = 样本 p10（好的一端）→ 映射为 100 分
    bad  = 样本 p90（差的一端）→ 映射为   0 分
中间线性插值，两端截断。这样分数在样本分布的主要区间里有区分度，
不会像旧方案那样"一超过理想值就全是 100 分"。

⚠️ 样本要求：**当前只有 1 个人 12 张**，label 会写成 `provisional-single-subject`。
   这只够用于"同人相对比较"，不能代表人群分布。采集到 ≥5 人样本后必须重跑本脚本。

用法：
    python scripts/calibrate.py
    python scripts/calibrate.py --dir same_person --p-good 10 --p-bad 90
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import datetime

import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from features.skin_analysis import analyzer as A          # noqa: E402
from features.skin_analysis.config import (               # noqa: E402
    ALGORITHM_VERSION, REGION_WEIGHTS,
)
from services import assessment_service as svc            # noqa: E402

RAW_KEY = {                                                # analyze_skin 返回的原始值键名
    'acne': '痘痘(越低越好)',
    'pore': '毛孔(越低越好)',
    'red': '泛红(越低越好)',
    'even': '均匀(越低越好)',
}
OUT_PATH = os.path.join(BASE_DIR, 'features', 'skin_analysis', 'calibration.json')


def face_level_raws(img, detector) -> dict:
    """按实际分析流程取原始值，只使用单人且评分区域完整的照片。"""
    img, _ = svc.prepare_image(img)
    pts, h, w, face_count = A.detect_faces(img, detector)
    if pts is None or face_count != 1:
        return {}
    mask = A.create_face_region_masks(pts, h, w)
    if mask is None:
        return {}
    res = A.analyze_skin(img, mask, 'female')              # 原始值才重要，评分这里不看

    out = {}
    for key, raw_name in RAW_KEY.items():
        num, den = 0.0, 0.0
        for region, weight in REGION_WEIGHTS.items():
            cell = res.get(region, {})
            v = cell.get(raw_name)
            if '无效' in cell or v is None:
                return {}
            num += float(v) * weight
            den += weight
        if den > 0:
            out[key] = num / den
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='same_person',
                    help='样本目录：可以是 tests/fixtures 下的名字，也可以是绝对路径（外部数据集）')
    ap.add_argument('--source', help='写入标定文件的数据集名称或公开地址')
    ap.add_argument('--p-good', type=float, default=10.0, help='好端百分位')
    ap.add_argument('--p-bad', type=float, default=90.0, help='差端百分位')
    ap.add_argument('--noise-multiple', type=float, default=0.0,
                    help='0 = 人群模式（锚点=p10/p90）；>0 = 单人体模式（中位数±K×噪声）')
    ap.add_argument('--limit', type=int, default=0, help='最多取多少张（0=全部）')
    ap.add_argument('--seed', type=int, default=42, help='抽样随机种子')
    args = ap.parse_args()

    # 支持外部数据集：绝对路径直接用，否则按 tests/fixtures/<dir> 解析
    if os.path.isabs(args.dir) or os.path.exists(args.dir):
        target = args.dir
    else:
        target = os.path.join(BASE_DIR, 'tests', 'fixtures', args.dir)

    files = []
    for ext in ('*.png', '*.jpg', '*.jpeg', '*.bmp', '*.webp'):
        files += glob.glob(os.path.join(target, '**', ext), recursive=True)
        files += glob.glob(os.path.join(target, '**', ext.upper()), recursive=True)
    files = sorted(set(files))
    if not files:
        raise SystemExit(f'❌ 没有样本: {target}')
    if args.limit and len(files) > args.limit:
        import random
        random.seed(args.seed)
        files = sorted(random.sample(files, args.limit))
        print(f'抽样 {args.limit} 张（共 {len(files)}，seed={args.seed}）')

    import cv2
    detector = svc.get_detector()
    rows = []
    failed = 0
    for f in files:
        img = cv2.imdecode(np.fromfile(f, dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            failed += 1
            continue
        raws = face_level_raws(img, detector)
        if raws:
            rows.append(raws)
        else:
            failed += 1
        if len(rows) and len(rows) % 100 == 0:
            print(f'  已处理 {len(rows)} 张有效（失败 {failed}）…', flush=True)
    print(f'  完成：有效 {len(rows)} 张，失败 {failed} 张', flush=True)

    if len(rows) < 3:
        raise SystemExit(f'❌ 有效样本只有 {len(rows)} 张，至少需要 3 张')

    metrics = {}
    for key in RAW_KEY:
        vals = [r[key] for r in rows if key in r]
        if len(vals) < 3:
            raise SystemExit(f'❌ {key} 有效值不足')
        p_good = float(np.percentile(vals, args.p_good))
        med = float(np.percentile(vals, 50))
        p_bad = float(np.percentile(vals, args.p_bad))
        half = (p_bad - p_good) / 2.0
        if half <= 1e-9:                      # 分布过窄时给一个下限，避免除零
            half = max(abs(med) * 0.10, 0.5)

        # 两种锚点模式：
        #  · **人群模式**（--noise-multiple 0）：good/bad = 样本 p10/p90。
        #    样本是"多个人各自一张"时，p10~p90 反映的是**人群分布**，
        #    分数就是人群百分位（50≈人群中间），同人噪声自然只占几分。
        #  · **单人体模式**（K>0）：good/bad = 中位数 ± K × 半个噪声区间。
        #    只有一个人的样本时，p10~p90 其实是"这个人的测量噪声"，
        #    直接拿来当锚点会把噪声铺满 0~100（实测极差 31.7 分）。
        if args.noise_multiple and args.noise_multiple > 0:
            span = args.noise_multiple * half
            good, bad = med - span, med + span
            mode = f'median±{args.noise_multiple:g}×noise'
            expected_noise = round(100.0 / args.noise_multiple, 1)
        else:
            good, bad = p_good, p_bad
            mode = 'population-p10/p90'
            expected_noise = round(100.0 * (half / max((p_bad - p_good), 1e-9)) * 1.0, 1)

        metrics[key] = {
            'good': round(good, 4),
            'median': round(med, 4),
            'bad': round(bad, 4),
            'direction': 'lower_is_better',
            'noise_p10': round(p_good, 4),
            'noise_p90': round(p_bad, 4),
            'mode': mode,
            'expected_noise_points': expected_noise,
            'n': len(vals),
        }

    label = ('provisional-single-subject' if len(rows) < 100 else 'multi-subject-population')
    data = {
        'algorithm_version': ALGORITHM_VERSION,
        'source': (f'{args.source or args.dir} '
                   f'({len(rows)} 张 {len(REGION_WEIGHTS)} 区域完整样本)'),
        'confidence': label,
        'mode': mode,
        'note': ('good/bad 取参考照片原始值的 p10/p90，分别映射到 100/0 分，中间线性插值。'
                 '这是样本相对评分。趋势稳定性需要同人多时段样本另行验证。'
                 if mode == 'population-p10/p90' else
                 '单人体模式：锚点来自同一人的测量噪声，只能做"同人相对比较"。'),
        'percentiles': {'good': args.p_good, 'bad': args.p_bad},
        'sample_count': len(rows),
        'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'metrics': metrics,
    }
    with open(OUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    print('\n──── 标定结果 ────')
    print(f'  模式: {mode}')
    for k, v in metrics.items():
        print(f'  {k:<5} good={v["good"]:<9} median={v["median"]:<9} '
              f'bad={v["bad"]:<9} n={v["n"]}')
    print(f'\n✅ 写入 {os.path.relpath(OUT_PATH, BASE_DIR)}  '
          f'（confidence={label}, 样本 {len(rows)} 张）')


if __name__ == '__main__':
    main()
