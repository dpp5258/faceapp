"""休息区对话（柯基医生）— services/chat_service.py

服务端负责「柯基医生能看到什么」：

* 只读当前用户自己的记录。默认取最近 5 条，指定报告时只使用核对归属后的单条记录；
* 上下文总长有上限（`CONTEXT_CHAR_BUDGET`），超了就从最旧的开始丢；
* `legacy_bad` / 超长建议**一律不进上下文** —— 库里那批建议文本最长 26 万字符，
  塞一条就把 prompt 撑爆（历史事故，见 `agent.MAX_OUTPUT_CHARS` 的注释）。

对话历史**不落库**：前端每次把最近几轮带上来，这里只做角色白名单、去空白与限长。
没有 Key 时**直说没配**，不假装能聊、也不编一句回复。
"""

from __future__ import annotations

from typing import Callable, Optional

from features.skin_analysis.agent import CHAT_SYSTEM_PROMPT, SkinAnalysisAgent
from services import history_service

CHAT_MAX_RECORDS = 5          # 上下文里带几条检测记录（从新到旧）
CONTEXT_CHAR_BUDGET = 2500    # 上下文总字符上限
MAX_HISTORY_TURNS = 3         # 前端可带上来几轮对答（1 轮 = user + assistant）
MAX_MESSAGE_CHARS = 500       # 单条问句 / 单条历史的上限
SUGGESTION_SNIPPET = 200      # 每条记录只带已有建议的前 N 个字符
LEGACY_LEN_LIMIT = SUGGESTION_SNIPPET * 4   # 超过这个长度就当作异常旧文本


class ChatError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _fmt(value) -> str:
    try:
        return f'{float(value):.1f}'
    except (TypeError, ValueError):
        return '—'


def _suggestion_snippet(record: dict) -> str:
    """一条记录的建议文本 → 可进上下文的摘要。异常旧文本一个字都不带。"""
    status = record.get('data_status') or ''
    text = (record.get('suggestion') or '').strip()
    if status == 'legacy_bad' or len(text) > LEGACY_LEN_LIMIT:
        return '（这条记录的建议是历史版本异常输出，已忽略）'
    if not text:
        return '（还没有生成建议）'
    text = ' '.join(text.split())
    return text[:SUGGESTION_SNIPPET] + ('…' if len(text) > SUGGESTION_SNIPPET else '')


def _record_line(item: dict, detail: dict) -> str:
    parts = [
        f"- {item.get('create_time') or '时间未知'}",
        f"综合 {_fmt(item.get('skin_score'))}"
        f"（痘痘 {_fmt(item.get('acne_score'))}、毛孔 {_fmt(item.get('pore_score'))}、"
        f"泛红 {_fmt(item.get('redness_score'))}、均匀 {_fmt(item.get('uniform_score'))}）",
        f"算法 {item.get('algorithm_version') or '未知'}",
        f"质量 {item.get('quality_flag') or '未知'}",
        f"已有建议：{_suggestion_snippet(detail)}",
    ]
    return '｜'.join(parts)


def build_context(user_id: int) -> tuple:
    """装配给模型的「检测记录」文本，返回 (文本, 条数)。

    记录来自 `history_service.list_assessments(user_id, ...)` —— 按 `user_id`
    过滤，调用方无法指定别人的记录。
    """
    page = history_service.list_assessments(user_id, page=1, size=CHAT_MAX_RECORDS)
    items = page.get('items') or []
    lines, used = [], 0
    for item in items:
        detail = history_service.get_assessment(item.get('id')) or {}
        line = _record_line(item, detail)
        if lines and used + len(line) > CONTEXT_CHAR_BUDGET:
            break                      # 超出预算就从最旧的那条开始不再加
        lines.append(line)
        used += len(line)
    if not lines:
        return '这个用户还没有任何检测记录。', 0
    header = '以下是这个用户的检测记录（从新到旧，最多 5 条）。只能引用这里出现的数字：'
    return header + '\n' + '\n'.join(lines), len(lines)


def _clean_history(history) -> list:
    """只保留 user / assistant 两种角色，去空白、截断、最多最近 3 轮。"""
    out = []
    for turn in list(history or [])[-(MAX_HISTORY_TURNS * 2):]:
        if not isinstance(turn, dict):
            continue
        role = turn.get('role')
        if role not in ('user', 'assistant'):
            continue
        content = ' '.join(str(turn.get('content') or '').split())
        if not content:
            continue
        out.append({'role': role, 'content': content[:MAX_MESSAGE_CHARS]})
    return out


def build_messages(user_id: int, message: str, history=None, *, focused=None) -> tuple:
    """拼出最终的 messages 列表，返回 (messages, 记录条数)。"""
    if focused is not None:
        if focused.get('user_id') != user_id or focused.get('is_demo'):
            raise ChatError('NOT_FOUND', '检测记录不存在。')
        context = '用户正在询问下面这份指定的报告。仅解读这一份，不能推断变化趋势。\n' + _record_line(focused, focused)
        count = 1
    else:
        context, count = build_context(user_id)
    messages = [
        {'role': 'system', 'content': CHAT_SYSTEM_PROMPT},
        {'role': 'system', 'content': context},
    ]
    messages.extend(_clean_history(history))
    messages.append({'role': 'user', 'content': message})
    return messages, count


def ask(user_id: int, message: str, history=None, *,
        focused=None,
        api_key: Optional[str] = None, provider: Optional[str] = None,
        base_url: Optional[str] = None, model: Optional[str] = None,
        on_chunk: Optional[Callable[[str], None]] = None) -> dict:
    """问柯基医生一句，返回 `{'source', 'reply', 'records', 'ai_error'?}`。

    `source` 只有两种取值：`'ai'`（模型真的答了）或 `'none'`（没配 Key / 调用失败，
    此时 `reply` 为空 —— **绝不用规则文本冒充对话**）。
    """
    text = ' '.join(str(message or '').split())
    if not text:
        raise ChatError('EMPTY_MESSAGE', '请输入你想问的问题。')
    text = text[:MAX_MESSAGE_CHARS]

    messages, count = build_messages(user_id, text, history, focused=focused)

    if not api_key:
        return {'source': 'none', 'reply': '', 'records': count,
                'ai_error': '未配置在线模型（.env 里没有 API Key），暂时无法对话。'}

    try:
        agent = SkinAnalysisAgent(api_key=api_key, provider=provider,
                                  base_url=base_url, model=model)
        reply = agent.chat_stream(messages, chunk_callback=on_chunk)
    except Exception as error:                      # noqa: BLE001
        return {'source': 'none', 'reply': '', 'records': count,
                'ai_error': str(error) or '在线模型调用失败'}

    reply = (reply or '').strip()
    if not reply:
        return {'source': 'none', 'reply': '', 'records': count,
                'ai_error': '在线模型没有返回内容'}
    return {'source': 'ai', 'reply': reply, 'records': count}
