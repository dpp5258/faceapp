"""碰撞检测 + PNG叠加 (纯 numpy/OpenCV，无 Qt 依赖)"""
import math
import numpy as np
from typing import Optional

def point_to_segment_dist(px: float, py: float,
                          x1: float, y1: float,
                          x2: float, y2: float) -> float:
    """点到线段的最短距离"""
    dx, dy = x2 - x1, y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len_sq))
    proj_x, proj_y = x1 + t * dx, y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def overlay_png(bg: np.ndarray, fg: np.ndarray, x: int, y: int) -> None:
    """将带透明通道的PNG叠加到BGR背景上（原地修改bg）"""
    fg_h, fg_w = fg.shape[:2]
    bg_h, bg_w = bg.shape[:2]
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(bg_w, x + fg_w), min(bg_h, y + fg_h)
    if x2 <= x1 or y2 <= y1:
        return
    fx1, fy1 = x1 - x, y1 - y
    fx2, fy2 = fx1 + (x2 - x1), fy1 + (y2 - y1)
    roi = bg[y1:y2, x1:x2]
    fg_crop = fg[fy1:fy2, fx1:fx2]
    if fg.shape[2] == 4:
        alpha = fg_crop[:, :, 3:4] / 255.0
        bg[y1:y2, x1:x2] = (fg_crop[:, :, :3] * alpha + roi * (1 - alpha)).astype(np.uint8)
    else:
        bg[y1:y2, x1:x2] = fg_crop[:, :, :3]