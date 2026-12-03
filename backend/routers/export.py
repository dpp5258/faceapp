"""数据导出接口 — backend/routers/export.py

    GET /api/export                    → 当前用户全部数据的 JSON
    GET /api/export?include_demo=0     → 只要真实数据（排除演示记录）
    GET /api/export?download=1         → 带 Content-Disposition，浏览器直接下载成文件

## 为什么接口不接受 user_id 参数

身份只来自令牌。如果允许 `?user_id=3`，那就成了「输入任意 id 拉别人的皮肤档案」，
是这个系统里最容易被忽略也最没必要的越权口子。

## 为什么导出要写一条审计

导出会把一个人的全部记录（含 AI 建议原文）一次性带走。这是**敏感动作**，
和改密、换手机号一样值得留痕。日志写 `security_logs`，
`log_type='export'`，用户在管理端「安全日志」页签里能看到。
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import JSONResponse

from backend.auth import current_user
from models import db
from services import export_service

router = APIRouter(prefix="/api", tags=["export"])


def _audit(user_id: int, counts: dict) -> None:
    """记一条导出审计。失败不影响导出本身，但要留下痕迹。"""
    try:
        from datetime import datetime
        db.execute(
            'INSERT INTO security_logs (user_id, log_type, details, create_time) '
            'VALUES (?, ?, ?, ?)',
            (user_id, 'export',
             f'导出数据：{counts.get("assessments_in_file", 0)} 条记录 / '
             f'{counts.get("security_logs_in_file", 0)} 条日志',
             datetime.now()))
    except Exception as e:                                    # noqa: BLE001
        print(f'[WARN] 导出审计写入失败: {e}')


@router.get('/export', summary='导出当前用户的全部数据（JSON）')
def export(
    include_demo: bool = Query(
        True, description='是否包含 is_demo=1 的演示记录（默认包含，避免静默丢数据）'),
    download: bool = Query(
        False, description='true 时带 Content-Disposition，浏览器会存成文件'),
    user: dict = Depends(current_user),
):
    """导出一个用户的完整数据视图（档案 + 趋势 + 审计日志）。

    返回结构见 `services/export_service.py` 的模块说明。关键点：

    · **不含任何凭据**（password / face_vector / token_version 已剔除）
    · 只含令牌对应那个人的记录
    · 每条记录带齐趋势口径字段，便于跨版本核对
    """
    payload = export_service.export_user(user['id'], include_demo=include_demo)
    if payload is None:
        # current_user 已经确认账号存在；走到这里说明查询期间被删了
        return JSONResponse(
            status_code=404,
            content={'detail': {'code': 'USER_NOT_FOUND', 'message': '账号不存在'}})

    _audit(user['id'], payload['counts'])

    if not download:
        return payload

    body = export_service.to_json_text(payload)
    filename = export_service.filename_for(payload)
    return Response(
        content=body.encode('utf-8'),
        media_type='application/json; charset=utf-8',
        headers={
            'Content-Disposition': f'attachment; filename="{filename}"',
            'Cache-Control': 'no-store',
        },
    )
