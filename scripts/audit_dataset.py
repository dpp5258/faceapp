"""数据集兼容性审计 — scripts/audit_dataset.py

用途：拿到一个外部人脸/护肤数据集后，**先判断能不能喂进我们这条管线**，
再决定要不要用它做标定。不要一上来就训练/标定 —— 大部分护肤数据集是
"局部特写"，过不了我们的面部分区。

审计输出四件事：
  1. 检出率      —— 有多少张能检出 478 关键点（正脸要求）
  2. 分区完整率 —— 有多少张照片的评分区域均有效
  3. raw 分布    —— 四项指标的 p10/p50/p90（决定能不能用来标定锚点）
  4. 失败原因分布 —— NO_FACE / REGION_TOO_SMALL 等

用法：
    python scripts/audit_dataset.py --dir D:\\datasets\\GlowMix --limit 300
    python scripts/audit_dataset.py --dir ... --json out.json

⚠️ 审计**不写数据库、不落盘图片**，纯内存跑。
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from collections import Counter

import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from features.skin_analysis import analyzer as A          # noqa: E402
from features.skin_analysis.config import REGION_WEIGHTS  # noqa: E402
from services import assessment_service as svc            # noqa: E402

RAW_KEYS = {
    'acne': '痘痘(越低越好)',
    'pore': '毛孔(越低越好)',
    'red': '泛红(越低越好)',
    'even': '均匀(越低越好)',
}
EXTS = ('*.jpg', '*.jpeg', '*.png', '*.bmp', '*.webp')


def collect(dir_path: str, limit: int | None = None) -> list:
    files = []
    for e in EXTS:
        files.extend(glob.glob(os.path.join(dir_path, '**', e), recursive=True))
        files.extend(glob.glob(os.path.join(dir_path, '**', e.upper()), recursive=True))
    files = sorted(set(files))
    return files[:limit] if limit else files


def audit_one(path: str, detector) -> dict:
    """单张图 → {status, raws, n_valid_regions}。status ∈ ok/partial/no_face/decode_fail。"""
    try:
        img = svc.load_image(path)
    except Exception:                                     # noqa: BLE001
        return {'status': 'decode_fail'}

    img, _edge = svc.prepare_image(img)                   # 与生产一致的归一化
    pts, h, w = A.get_landmarks(img, detector)
    if pts is None or len(pts) == 0:
        return {'status': 'no_face'}

    mask = A.create_face_region_masks(pts, h, w)
    if mask is None:
        return {'status': 'mask_fail'}

    res = A.analyze_skin(img, mask, 'female')             # 只要 raw，评分这里不重要
    raws, n_valid = {}, 0
    for key, raw_name in RAW_KEYS.items():
        num = den = 0.0
        for region, weight in REGION_WEIGHTS.items():
            cell = res.get(region, {})
            if not isinstance(cell, dict) or '无效' in cell:
                continue
            v = cell.get(raw_name)
            if v is None:
                continue
            num += float(v) * weight
            den += weight
        raws[key] = (num / den) if den > 0 else None

    n_valid = sum(1 for r in REGION_WEIGHTS
                  if isinstance(res.get(r), dict) and '无效' not in res.get(r, {}))
    status = 'ok' if n_valid == len(REGION_WEIGHTS) else ('partial' if n_valid else 'no_region')
    return {'status': status, 'raws': raws, 'valid_regions': n_valid}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True, help='数据集目录')
    ap.add_argument('--limit', type=int, default=300, help='最多审计多少张（默认 300）')
    ap.add_argument('--json', default=None, help='把完整结果写到该 JSON')
    args = ap.parse_args()

    if not os.path.isdir(args.dir):
        raise SystemExit(f'❌ 目录不存在: {args.dir}')

    files = collect(args.dir, args.limit)
    if not files:
        raise SystemExit(f'❌ {args.dir} 下没有图片')

    print(f'审计目录: {args.dir}')
    print(f'图片数量: {len(files)}（限 {args.limit}）\n')
    detector = svc.get_detector()

    status_counter = Counter()
    raw_series = {k: [] for k in RAW_KEYS}
    t0 = time.time()
    rows = []
    for i, f in enumerate(files, 1):
        r = audit_one(f, detector)
        status_counter[r['status']] += 1
        if r['status'] == 'ok':
            for k in RAW_KEYS:
                if r['raws'].get(k) is not None:
                    raw_series[k].append(r['raws'][k])
        rows.append({'file': os.path.relpath(f, args.dir), **r})
        if i % 25 == 0 or i == len(files):
            print(f'  已处理 {i}/{len(files)}  ({time.time()-t0:.1f}s)', flush=True)

    total = len(files)
    print('\n──── 1. 管线兼容性 ────')
    for status in ('ok', 'partial', 'no_region', 'no_face', 'decode_fail', 'mask_fail'):
        n = status_counter.get(status, 0)
        if n:
            print(f'  {status:<12} {n:>5} 张  ({n/total*100:5.1f}%)')

    ok_rate = status_counter.get('ok', 0) / total * 100
    print(f'\n  分区完整率: {ok_rate:.1f}%   ← 标定锚点的最低要求是 ≥60%')

    print('\n──── 2. raw 指标分布（评分区域完整的样本）────')
    calib_ready = True
    for k in RAW_KEYS:
        v = np.array(raw_series[k], dtype=float)
        if v.size < 30:
            print(f'  {k:<5} 有效样本 {v.size} 个 —— 太少（<30），不足以标定')
            calib_ready = False
            continue
        p10, p50, p90 = np.percentile(v, [10, 50, 90])
        print(f'  {k:<5} n={v.size:<5} p10={p10:8.3f}  p50={p50:8.3f}  p90={p90:8.3f}  '
              f'极差={v.max()-v.min():8.3f}')

    print('\n──── 3. 结论 ────')
    if ok_rate < 30:
        print('  ❌ 不适合：分区完整率过低，说明多为局部特写/非正脸，无法喂入本管线')
    elif not calib_ready:
        print('  ⚠️ 勉强可用：能检出，但有效样本不足以做人群锚点标定')
    else:
        print('  ✅ 可用于**人群锚点标定**：')
        print('     python scripts/calibrate.py --dir <该目录>  （需先把该目录软链/复制到 tests/fixtures 下）')
        print('  ⚠️ 但不能用于「同人跨时间趋势」验证 —— 除非该数据集含同一批人多个时间段')

    print('\n  ⚠️ 合规提醒：人脸数据多为研究用途许可，'
          '**只把统计量（calibration.json）纳入仓库，不要把图片提交进 git**。')

    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({'dir': args.dir, 'total': total,
                       'status': dict(status_counter),
                       'ok_rate': round(ok_rate, 2), 'rows': rows},
                      f, ensure_ascii=False, indent=2)
        print(f'\n明细已写入 {args.json}')


if __name__ == '__main__':
    main()
