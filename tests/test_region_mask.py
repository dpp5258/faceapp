"""区域掩膜几何 — tests/test_region_mask.py

覆盖本轮（cv-1.4.0）的掩膜修复：**嘴唇必须被排除在下巴区域之外**。

## 为什么

下巴的多边形是按关键点围出来的，会把嘴唇包进去。而嘴唇恰好满足
痘痘/泛红的判据（比周围皮肤"又红又暗"），于是被当成一片炎症性丘疹：

    实测（8 张真实手机照片）
      下巴痘痘 raw 长期落在 7.4~11.6，而人群最差锚点才 7.36 → 痘痘分恒为 0
      下巴综合分比两颊平均低 **27.0 分**（同一个人同一时刻，不可能差这么多）
    扣掉嘴唇后
      下巴与两颊的差距降到 **6.5 分**（-76%）

判据用"四区域一致性"而不是"raw 是否落回锚点区间"：
后者天然有一批值在 p10/p90 之外，既不可比也不可优化 ——
实测用它评估时，"扣眉毛+嘴唇"反而从 52 升到 59，会得出错误结论。

## 已验证无效、因此**没有**改动的部分

额头偏暗/贴边：试过亮度门限（相对脸颊 L 的 0.6/0.7 倍）和降低延伸比例
（0.30→0.22），四区域一致性都没有改善（30.8 → 28.7 / 30.5）。
额头真正的成因尚未定位，保持原样，等有可靠办法再动 —— 不猜着改分数。
"""

import glob
import os
import sys

import numpy as np
import pytest

from conftest import BASE_DIR

sys.path.insert(0, BASE_DIR)

cv2 = pytest.importorskip('cv2')

from features.skin_analysis.analyzer import (           # noqa: E402
    LIP_LANDMARKS, REGION_LANDMARKS, create_face_region_masks,
)
from features.skin_analysis.config import MIN_REGION_PIXELS   # noqa: E402
from services import assessment_service as svc                # noqa: E402

REGION_ID = {'forehead': 1, 'right_cheek': 2, 'left_cheek': 3, 'chin': 4}


def _fixture_paths():
    files = sorted(glob.glob(os.path.join(
        BASE_DIR, 'tests', 'fixtures', 'same_person', '*.png')))
    if not files:
        pytest.skip('真人样本不入库（本仓库为 public），缺失时跳过')
    return files[:4]


def _masks_for(path, detector):
    from conftest import load
    img = load(path)
    analysis, _edge = svc.prepare_image(img)
    with svc._infer_lock:
        pts, h, w, nfaces = svc.detect_faces(analysis, detector)
    if pts is None or nfaces != 1:
        pytest.skip(f'{os.path.basename(path)} 人脸数不是 1')
    mask = create_face_region_masks(pts, h, w)
    if mask is None:
        pytest.skip('区域分割失败')
    return pts, mask, h, w


def _lip_area(pts, h, w):
    lip = np.zeros((h, w), np.uint8)
    hull = cv2.convexHull(pts[list(LIP_LANDMARKS)].astype(np.int32))
    cv2.fillPoly(lip, [hull], 1)
    return lip > 0


def test_lip_area_excluded_from_mask(detector):
    """唇部凸包内不能有任何区域标签像素。"""
    for path in _fixture_paths():
        pts, mask, h, w = _masks_for(path, detector)
        lip = _lip_area(pts, h, w)
        assert lip.any(), '唇部凸包为空，说明关键点异常'
        leaked = int(np.count_nonzero((mask > 0) & lip))
        assert leaked == 0, (
            f'{os.path.basename(path)}: 唇部区域仍有 {leaked} 个像素被算进皮肤区域')


def test_chin_still_usable_after_lip_removal(detector):
    """扣掉嘴唇后，下巴仍要有足够像素参与统计（不能把区域掏空）。"""
    for path in _fixture_paths():
        _pts, mask, _h, _w = _masks_for(path, detector)
        chin = int(np.count_nonzero(mask == REGION_ID['chin']))
        assert chin >= MIN_REGION_PIXELS, (
            f'{os.path.basename(path)}: 下巴只剩 {chin} 像素'
            f'（下限 {MIN_REGION_PIXELS}），嘴唇扣得太多')


def test_all_four_regions_present(detector):
    """四个区域都要有像素——嘴唇扣除只该影响下巴，不该波及别处。"""
    for path in _fixture_paths():
        _pts, mask, _h, _w = _masks_for(path, detector)
        for name, rid in REGION_ID.items():
            n = int(np.count_nonzero(mask == rid))
            assert n >= MIN_REGION_PIXELS, f'{os.path.basename(path)}: {name} 只有 {n} 像素'


def test_nose_has_its_own_mask_without_covering_the_eyes(detector):
    pts, mask, _, _ = _masks_for(_fixture_paths()[0], detector)
    nose_x, nose_y = pts[1]  # 鼻尖应落在独立的鼻区
    assert mask[nose_y, nose_x] == 5
    for eye_id in (33, 263):
        x, y = pts[eye_id]
        assert mask[y, x] != 1, '额头掩膜覆盖到了眼角'


def test_crossed_boundary_leaves_only_that_region_missing():
    pts = np.zeros((478, 2), dtype=np.int32)
    # 按模板填写四个不同坐标，其余点与第四点同像素。
    forehead = list(REGION_LANDMARKS[1])
    chin = list(REGION_LANDMARKS[4])
    pts[forehead] = (65, 10)
    pts[forehead[:3]] = [(10, 10), (80, 50), (10, 50)]
    pts[chin] = (10, 95)
    pts[chin[:3]] = [(10, 65), (70, 65), (70, 95)]
    mask = create_face_region_masks(pts, 100, 100)
    assert not np.any(mask == 1)
    assert mask[80, 40] == 4


def test_left_cheek_ignores_folded_vertex_near_nose():
    pts = np.zeros((478, 2), dtype=np.int32)
    pts[list(REGION_LANDMARKS[3])] = (35, 75)
    pts[[452, 451, 450, 355, 350, 277]] = [
        (30, 20), (80, 20), (80, 75), (35, 75), (25, 12), (30, 55),
    ]
    mask = create_face_region_masks(pts, 100, 100)
    assert mask[40, 50] == REGION_ID['left_cheek']


def test_cheeks_unaffected_by_lip_removal(detector):
    """脸颊不该被嘴唇扣除影响到（第一版试验就栽在这：凸包顶点顺序错，
    把脸颊一起扣掉了，反而让脸颊指标变差）。"""
    for path in _fixture_paths():
        pts, mask, h, w = _masks_for(path, detector)
        lip = _lip_area(pts, h, w)
        for rid in (REGION_ID['right_cheek'], REGION_ID['left_cheek']):
            n = int(np.count_nonzero((mask == rid) & lip))
            assert n == 0, f'嘴唇扣到了脸颊（{n} 像素）'
        # 脸颊像素量应远大于下限
        assert int(np.count_nonzero(mask == REGION_ID['right_cheek'])) > MIN_REGION_PIXELS
