"""趋势报告 — backend/routers/trend.py

    GET /api/trend?days=30      趋势点 + 口径 + 无法出图的具体原因

## 为什么把趋势判定收到服务端

原来服务端有 `trend_series()`（从没被调用过），手机端又自己写了一套
`comparableSeries()` + `trendDiagnosis()`。两套判定必然漂移 —— 实际已经漂了：

    服务端  quality_flag IN ('ok','partial')
    手机端  quality_flag == 'ok'

而且客户端**只能靠猜**来解释"为什么没有曲线"，于是出现了这种文案：

    同口径有 4 条 → "当前口径下只有 4 条记录，至少需要 2 条才能画线"

（4 ≥ 2，前后矛盾。真实原因是时间范围把它滤空了，文案里却没提时间。）

现在服务端把 `status` + `reason` 一起给出，客户端只负责显示，
不再自己判定，也就不会再漂。
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.auth import current_user
from services import history_service

router = APIRouter(prefix="/api", tags=["trend"])


@router.get("/trend", summary="趋势报告（口径 + 点 + 无法出图的原因）")
def trend(
    days: Optional[int] = Query(
        None, ge=1, le=3650,
        description="只看最近 N 天；不传表示全部时间"),
    algorithm_version: Optional[str] = Query(None, min_length=1, max_length=128),
    user: dict = Depends(current_user),
):
    """趋势的唯一真源。

    `status` 取值：

    | status | 含义 |
    |---|---|
    | `ok` | 可以画线，`points` 已按时间升序 |
    | `empty` | 一条记录都没有 |
    | `no_eligible` | 有记录但都不满足趋势条件（缺指标/质量不达标/演示数据） |
    | `insufficient_data` | 同口径记录不足 `min_points` 条 |
    | `window_too_narrow` | 同口径总条数够了，但当前时间范围内不够 |

    `reason` 是**直接可展示的中文**，客户端不要自己再拼文案。
    """
    return history_service.trend_report(user['id'], days=days, algorithm_version=algorithm_version)
