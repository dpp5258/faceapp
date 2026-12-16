"""休息区对话（柯基医生）— backend/routers/chat.py

    POST /api/chat      问柯基医生（SSE 推流）

和 `/api/assessments/{id}/ai` 的三处不同：

1. **不落库**：聊天内容不入库，历史只在前端内存里，请求时带上来；
2. **上下文由服务端装配**：最近 5 条检测记录 + 已有建议摘要，按 `user_id` 取
   从报告进入时只使用经服务端验证归属的这一份记录；
3. **没配 Key 就直说**：返回 `source: 'none'` + 一句「未配置在线模型」，
   不用规则文本冒充对话。

SSE 事件与建议接口同构：`meta` / `chunk` / `done`，10 秒一条 `: ping` 保活。
"""

from __future__ import annotations

import json
import queue
import threading
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend import config
from backend.auth import current_user
from services import chat_service, history_service

router = APIRouter(prefix="/api", tags=["chat"])

PING_INTERVAL = 10          # 秒；SSE 注释行保活


class ChatTurn(BaseModel):
    role: str = Field(default="user", description="user | assistant")
    content: str = Field(default="", description="该轮内容")


class ChatRequest(BaseModel):
    focus_record: Optional[int] = Field(default=None, gt=0, le=2**53-1)
    message: str = Field(default="", description="本次问句")
    history: list[ChatTurn] = Field(default_factory=list,
                                    description="最近几轮对答（做了解析上限与角色白名单）")


def _sse(event: str, payload: dict) -> str:
    return f'event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


def _err(status: int, code: str, message: str):
    return HTTPException(status, detail={'code': code, 'message': message})


@router.post("/chat", summary="休息区对话：问柯基医生（SSE 推流）")
def chat(payload: ChatRequest, user: dict = Depends(current_user)):
    message = ' '.join((payload.message or '').split())
    if not message:
        raise _err(400, 'EMPTY_MESSAGE', '请输入你想问的问题。')

    focused = None
    if payload.focus_record is not None:
        focused = history_service.get_assessment_owned(payload.focus_record, user['id'])
        if not focused or focused.get('is_demo'):
            raise _err(404, 'NOT_FOUND', '检测记录不存在。')

    ai_cfg = config.ai_settings()
    key = config.api_key()
    deadline = time.time() + config.AI_TIMEOUT_S + 10
    history = [turn.model_dump() for turn in (payload.history or [])]

    def stream():
        yield _sse('meta', {
            'focus_record': payload.focus_record,
            'provider': ai_cfg['provider'],
            'model': ai_cfg['model'],
            'ai_enabled': bool(key),
        })

        if not key:
            yield _sse('done', {
                'source': 'none', 'reply': '', 'records': 0,
                'ai_enabled': False,
                'ai_error': '未配置在线模型（.env 里没有 API Key），暂时无法对话。',
            })
            return

        q: queue.Queue = queue.Queue()
        DONE, CHUNK = object(), object()

        def worker():
            try:
                result = chat_service.ask(
                    user['id'], message, history,
                    focused=focused,
                    api_key=key, provider=ai_cfg['provider'],
                    base_url=ai_cfg['base_url'], model=ai_cfg['model'],
                    on_chunk=lambda text: q.put((CHUNK, text)),
                )
                q.put((DONE, result))
            except BaseException as error:            # noqa: BLE001
                q.put((DONE, {'source': 'none', 'reply': '', 'records': 0,
                              'ai_error': str(error)}))

        threading.Thread(target=worker, daemon=True).start()

        while True:
            try:
                kind, value = q.get(timeout=PING_INTERVAL)
            except queue.Empty:
                if time.time() > deadline:
                    yield _sse('done', {
                        'source': 'none', 'reply': '', 'records': 0,
                        'ai_enabled': True, 'ai_error': '柯基医生这次没答上来（超时）',
                    })
                    return
                yield ': ping\n\n'                    # 保活，不算数据
                continue

            if kind is CHUNK:
                yield _sse('chunk', {'text': value})
                continue

            result = value if isinstance(value, dict) else {}
            yield _sse('done', {
                'source': result.get('source') or 'none',
                'reply': result.get('reply') or '',
                'records': result.get('records') or 0,
                'ai_enabled': True,
                'ai_error': result.get('ai_error'),
            })
            return

    return StreamingResponse(
        stream(),
        media_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no',
        },
    )
