"""AI 建议生成 — backend/routers/ai.py

    POST /api/assessments/{record_id}/ai     生成柯基医生建议（SSE 推流）

网页端把这个功能叫「柯基医生建议」（岛上的卡通角色），后端链路与字段名没变
（`suggestion` / `skin_type` / `data_status`），只是提示词里补了人设 —— 见
`features/skin_analysis/agent.py` 的 `SYSTEM_PROMPT`。

与 `/api/chat`（休息区对话）的区别：这条**会把结果落库**，按记录幂等缓存；
对话那条不落库、每次现场答。

## 为什么是"后补"而不是上传时一起算

CV 评分只要 0.2 秒，AI 要十几秒。如果绑在一次请求里，用户每次检测都得干等，
而且 AI 一超时就连分数都拿不到。所以顺序固定为：

    CV 出分并落库（已完成） → 用户点「生成建议」 → AI 后补文本

AI 任何失败都**不影响已有分数与趋势**：`update_data_status()` 只改运维状态，
一个 CV 指标字段都不碰。

## SSE 为什么需要队列 + 工作线程

`recommendation_service.ai_suggest()` 是**同步阻塞**的，它的 `on_chunk` 回调
也在同一个线程里被调用 —— 而回调里没法 `yield`。所以：

    工作线程：跑 AI，把每个增量块塞进 Queue
    生成器  ：从 Queue 取，转成 SSE 事件 yield 出去

不这样的话就只能等 AI 全部跑完再一次性返回，手机端要空白转十几秒。

## 幂等

已有建议且未失败 → 直接回放（`cached: true`），不重复烧 token。
`?force=1` 才强制重新生成。

## force 重生成的兜底

`force=1` 是**破坏性**的：新文本会覆盖旧文本。所以本次若降级成规则模式
（AI 401 / 超时 / 断网），而库里那条旧建议本身是正常的（`data_status='ok'`
且长度在落库上限内），就**一个字段都不写**，把旧文本原样回传并置
`kept_previous: true` —— 前端据此提示"重新生成失败，已保留原有建议"。
`legacy_bad`（历史 26 万字符那批）与 `ai_failed`（旧文本本来就是规则兜底）
不在此列，照常覆盖，否则那两条异常记录永远修不好。
"""

from __future__ import annotations

import json
import queue
import threading
import time
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from backend import config
from backend.auth import current_user
from features.skin_analysis.agent import TRUNCATED_SUFFIX
from services import assessment_service as svc
from services import care_service, history_service, spatial_comparison
from services import recommendation_service

router = APIRouter(prefix="/api/assessments", tags=["ai"])

PING_INTERVAL = 10          # 秒；SSE 注释行保活，避免中间设备掐断空闲连接


def _sse(event: str, payload: dict) -> str:
    return f'event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


def _err(status: int, code: str, message: str):
    from fastapi import HTTPException
    return HTTPException(status, detail={'code': code, 'message': message})


def _previous_advice_is_good(previous: dict) -> bool:
    """旧建议是否「值得保住」。

    `force=1` 会覆盖已保存的建议 —— 如果这次生成最后降级成了规则模式
    （AI 超时 / 401 / 网络断），把用户手上那条正常的 AI 建议换成规则兜底文本
    就是净损失，而且用户无法撤销（旧文本一个字都没留）。

    反过来，下面两种旧文本**不值得**保，该覆盖就覆盖：

    * `legacy_bad`：历史版本失控输出（实测最长 260,033 字符的那批垃圾）；
    * `ai_failed`：旧文本本身就是上一次的规则兜底，换一条新的不比它差。
    """
    detail = ((previous or {}).get('suggestion') or '').strip()
    if (previous or {}).get('data_status') != 'ok':
        return False
    # 长度上限与落库上限同源（`AI_MAX_CHARS` + 截断后缀）：超过它说明这条旧文本
    # 本身就不正常，留着不如换成规则兜底
    limit = config.AI_MAX_CHARS + len(TRUNCATED_SUFFIX)
    return 0 < len(detail) <= limit


def _persist(record_id: int, result: dict, previous: Optional[dict] = None) -> dict:
    """把生成结果写回记录，并返回落库后的状态摘要。

    ⚠️ 只写 `skin_type` / `suggestion` / `data_status` 三处，
    **绝不碰任何 CV 指标**（acne_score 等）。

    本次是降级/失败（`source != 'ai'`）而旧建议本身是好的时候，**不动库里那三处**，
    原样返回旧文本并置 `kept_previous: True` —— 见 `_previous_advice_is_good`。
    """
    detail = (result.get('detail') or '').strip()
    skin_type = (result.get('skin_type') or '').strip()
    source = result.get('source')

    # 规则兜底也给内容：用户要的是能照着做的建议，不是"AI 挂了"的通知。
    # 兜底顺序：detail → core_summary，两者都空才算真的没内容。
    if not detail:
        detail = (result.get('core_summary') or '').strip()

    if source != 'ai' and _previous_advice_is_good(previous or {}):
        kept = (previous or {}).get('suggestion') or ''
        return {
            'persisted': True,
            'kept_previous': True,
            'data_status': 'ok',
            'suggestion_len': len(kept.strip()),
            # 回传**库里真正的那段文本**：这次没生成出来，界面要显示旧的那条
            'detail': kept,
            'skin_type': (previous or {}).get('skin_type') or '',
        }

    svc.update_ai_content(record_id, skin_type=skin_type or None,
                          suggestion=detail or None)

    failed = source != 'ai'
    svc.update_data_status(record_id, 'ai_failed' if failed else 'ok')
    return {
        'persisted': True,
        'data_status': 'ai_failed' if failed else 'ok',
        'suggestion_len': len(detail),
        # 回传**真正落库的那段文本**：调用方要以它为准，
        # 不能用 result['detail']（规则模式历史上没有这个字段，会输出空串）
        'detail': detail,
        'skin_type': skin_type,
    }


@router.post("/{record_id}/ai", summary="为一条已有检测记录生成柯基医生建议（在线护肤建议，SSE 推流）")
def generate_ai(
    record_id: int,
    force: bool = Query(False, description="已存在建议时强制重新生成"),
    user: dict = Depends(current_user),
):
    """对**已落库**的检测记录生成 AI 建议。

    记录必须属于当前用户；不存在与不属于当前用户统一返回 404（不泄露存在性）。
    """
    rec = history_service.get_assessment_owned(record_id, user['id'], include_visuals=True)
    if rec is None:
        raise _err(404, 'NOT_FOUND', '记录不存在')

    existing = (rec.get('suggestion') or '').strip()
    already_failed = rec.get('data_status') == 'ai_failed'
    cached = bool(existing) and not already_failed and not force

    skin_data = svc.ai_input_from_record(rec)
    visuals = rec.get('visuals') or {}
    photo_quality = visuals.get('photo_quality') or {}
    capture_quality = visuals.get('capture_quality') or {}
    skin_data['检测分区完整性'] = {
        'ok': '完整', 'partial': '部分分区缺失',
    }.get(rec.get('quality_flag'), '未知')
    skin_data['照片质量参考分'] = photo_quality.get('score', '未知')
    if photo_quality:
        skin_data['面部照片质量提示'] = photo_quality.get('issues', [])
    if capture_quality:
        skin_data['全图质量检查提示'] = [
            item['code'] for item in capture_quality.get('violations', []) if 'code' in item
        ]
    metrics = {
        'acne_score': rec.get('acne_score'),
        'pore_score': rec.get('pore_score'),
        'redness_score': rec.get('redness_score'),
        'uniform_score': rec.get('uniform_score'),
        'skin_score': rec.get('skin_score'),
    }
    regions = rec.get('region_metrics') or {}
    if not isinstance(regions, dict):
        regions = {}
    evidence = None
    native = visuals.get('native')
    if native and not cached:
        care = care_service.read(user['id'], size=3)
        feelings = list(dict.fromkeys(feeling for entry in care['entries'] for feeling in entry['feelings']))
        prior_records = history_service.list_assessments(user['id'], size=8)['items']
        prior = next((r for r in prior_records if (r['create_time'] or '', r['id']) < (rec['create_time'] or '', record_id)), None)
        history = None
        if prior and native['quality']['comparison']['ok']:
            comparison = spatial_comparison.compare(user['id'], prior['id'], record_id)
            history = ((comparison or {}).get('measurements') or {}).get('regions', {}).get('all')
        photo = native['regions'].get('all', {})
        evidence = {'photo': photo, 'profile': care['profile'], 'feelings': feelings, 'history': history}
        skin_data = {
            '报告证据': {name: {k: v for k, v in value.items() if k not in ('histogram', 'diameter_histogram')}
                         for name, value in photo.items() if isinstance(value, dict)},
            '检测依据': native['acne']['method'].split(':', 1)[0],
            '用户自述': care['profile'], '近期日记中的自述感受': feelings,
            '同条件配准历史': history,
            '解释限制': '相对影像特征，不能推断炎症、含水量、油脂分泌量或屏障功能。建议逐项对应实际证据或自述。',
        }

    key = config.api_key()
    ai_cfg = config.ai_settings()
    model = ai_cfg['model']
    deadline = time.time() + config.AI_TIMEOUT_S + 10

    def stream():
        yield _sse('meta', {
            'record_id': record_id,
            'provider': ai_cfg['provider'],
            'model': model,
            'ai_enabled': bool(key),
            'cached': cached,
        })

        # ── 幂等命中：直接回放，不调模型 ──
        if cached:
            yield _sse('done', {
                'source': 'cached',
                'skin_type': rec.get('skin_type') or '',
                'core_summary': '',
                'detail': existing,
                'cached': True,
                'persisted': True,
                'data_status': rec.get('data_status') or 'ok',
                'truncated': False,
                'suggestion_len': len(existing),
            })
            return

        q: queue.Queue = queue.Queue()
        DONE, CHUNK = object(), object()

        def worker():
            try:
                evidence_arg = {'evidence': evidence} if evidence is not None else {}
                res = recommendation_service.ai_suggest(
                    skin_data, api_key=key or None,
                    metrics=metrics, regions=regions, model=model,
                    provider=ai_cfg['provider'], base_url=ai_cfg['base_url'],
                    on_chunk=lambda c: q.put((CHUNK, c)),
                    **evidence_arg,
                )
                q.put((DONE, res))
            except BaseException as e:            # noqa: BLE001
                q.put((DONE, {'source': 'rule', 'ai_error': str(e),
                              'detail': '', 'skin_type': '', 'core_summary': '',
                              'truncated': False}))

        threading.Thread(target=worker, daemon=True).start()

        while True:
            try:
                kind, value = q.get(timeout=PING_INTERVAL)
            except queue.Empty:
                if time.time() > deadline:
                    yield _sse('done', {
                        'source': 'rule', 'ai_error': 'AI 生成超时',
                        'detail': '', 'skin_type': '', 'core_summary': '',
                        'truncated': False, 'persisted': False,
                        'data_status': 'ai_failed',
                    })
                    return
                yield ': ping\n\n'                 # SSE 注释行，保活不算数据
                continue

            if kind is CHUNK:
                yield _sse('chunk', {'text': value})
                continue

            result = value if isinstance(value, dict) else {}
            # 工作线程整体崩掉且没拿到任何内容时，退回规则模式
            if not (result.get('detail') or result.get('core_summary')
                    or result.get('skin_type')):
                fallback = recommendation_service.evidence_rule(evidence) if evidence is not None \
                    else recommendation_service.rule_based(metrics, regions)
                fallback['ai_error'] = result.get('ai_error') or 'AI 未返回内容'
                fallback['truncated'] = False
                result = fallback

            try:
                persisted = _persist(record_id, result, {
                    'suggestion': rec.get('suggestion'),
                    'data_status': rec.get('data_status'),
                    'skin_type': rec.get('skin_type'),
                })
            except Exception as e:                  # noqa: BLE001
                persisted = {'persisted': False, 'data_status': 'ok',
                             'detail': '', 'skin_type': '', 'error': str(e)}

            yield _sse('done', {
                'source': result.get('source'),
                # 以落库结果为准（_persist 会把规则模式的 detail 归一化出来）
                'skin_type': persisted.get('skin_type') or result.get('skin_type') or '',
                'core_summary': result.get('core_summary') or '',
                'detail': persisted.get('detail') or '',
                'cached': False,
                'truncated': bool(result.get('truncated')),
                'ai_error': result.get('ai_error'),
                **{k: v for k, v in persisted.items() if k not in ('detail', 'skin_type')},
            })
            return

    return StreamingResponse(
        stream(),
        media_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            # 关掉 nginx 之类的缓冲（当前是 uvicorn 直连，留着以防将来加反代）
            'X-Accel-Buffering': 'no',
        },
    )
