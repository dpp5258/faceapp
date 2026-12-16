"""护肤建议服务 — services/recommendation_service.py

双模式设计（`04-功能实现方法设计.md` §5.4）：
  · **规则模式（默认，离线可用）**：按四指标分档 + 区域差异生成结构化建议，`source='rule'`
  · **在线 AI 增强**：可选，调用 `SkinAnalysisAgent`；失败时自动回退规则模式

规则模式的意义：手机/电脑断网、或没有 DashScope Key 时，产品依然给得出可执行建议，
而且**完全可解释**（每条建议都带触发它的指标与档位）。
"""

from __future__ import annotations

from features.skin_analysis.config import REGION_NAMES_CN

# 分档：按 0~100 分数切三档（与锚点映射后的分布匹配）
LEVELS = (
    (70, 'good', '状态良好'),
    (50, 'fair', '略有瑕疵'),
    (0, 'poor', '需要关注'),
)

# 指标 → 中文名
METRIC_CN = {
    'acne_score': '痘痘',
    'pore_score': '毛孔',
    'redness_score': '泛红',
    'uniform_score': '均匀度',
}

# 各指标在不同档位下的建议（可解释：来源明确）
ADVICE = {
    'acne_score': {
        'good': '痘痘控制得不错，继续保持温和清洁与规律作息。',
        'fair': '偶发痘痘区域建议局部使用含烟酰胺/水杨酸的产品，避免手挤。',
        'poor': '痘痘较明显：优先减少高糖高油饮食，使用含水杨酸或过氧化苯甲酰的点涂产品，必要时就医。',
    },
    'pore_score': {
        'good': '毛孔纹理细腻，注意日常防晒即可。',
        'fair': '毛孔偏明显：可加入含 BHA 的周期性护理，避免过度去角质。',
        'poor': '毛孔粗大明显：注意控油与屏障修护并重，避免频繁使用磨砂类产品。',
    },
    'redness_score': {
        'good': '照片的相对红度统计未提示明显差异，可结合日常感受观察。',
        'fair': '照片有相对红度差异，可记录可见泛红并避免明显不适的清洁方式。',
        'poor': '照片的相对红度差异较明显。建议用均匀光照复查，持续不适时可咨询专业人员。',
    },
    'uniform_score': {
        'good': '肤色均匀度良好。',
        'fair': '肤色有些不均：坚持防晒是改善均匀度最有效的一步。',
        'poor': '肤色不均较明显：严格防晒 + 逐步引入提亮成分（VC/烟酰胺），避免同时叠加多种活性。',
    },
}

def _level(score) -> str:
    if score is None:
        return 'unknown'
    for threshold, name, _ in LEVELS:
        if score >= threshold:
            return name
    return 'poor'


def rule_based(metrics: dict, regions: dict | None = None) -> dict:
    """根据四指标（全脸加权）生成规则建议。

    Args:
        metrics: {'acne_score','pore_score','redness_score','uniform_score'}
        regions: 可选，region_metrics 结构，用于补充"哪个区域更差"

    Returns:
        {'source':'rule', 'core_summary':str, 'skin_type':str,
         'suggestions':[{'metric','level','advice'}], 'region_notes':[...]}
    """
    suggestions = []
    for key, cn in METRIC_CN.items():
        score = metrics.get(key)
        lvl = _level(score)
        if lvl == 'unknown':
            continue
        suggestions.append({
            'metric': key, 'name': cn, 'score': score, 'level': lvl,
            'advice': ADVICE[key][lvl],
        })

    # 最需要关注的两项进核心摘要
    worst = sorted([s for s in suggestions if s['level'] != 'good'],
                   key=lambda s: s['score'] if s['score'] is not None else 999)
    if worst:
        names = '、'.join(s['name'] for s in worst[:2])
        core = f'当前最需要改善：{names}。建议先做基础清洁保湿与严格防晒，再针对性加活性成分。'
    else:
        core = '四项指标均在良好区间。保持当前护理节奏，重点是坚持防晒与规律作息。'

    # 区域差异
    region_notes = []
    if regions:
        for name, data in regions.items():
            if not isinstance(data, dict) or not data.get('valid'):
                continue
            total = data.get('total_score')
            if total is None:
                continue
            if total < 50:
                region_notes.append(
                    f'{REGION_NAMES_CN.get(name, name)}区域综合偏低（{total}），该区域可单独加强护理。')

    # 皮肤类型粗判（基于区域差异，不是医学结论）
    skin_type = '状态均匀'
    if regions:
        valid = {k: v.get('total_score') for k, v in regions.items()
                 if isinstance(v, dict) and v.get('valid') and v.get('total_score') is not None}
        if len(valid) >= 2:
            hi = max(valid, key=valid.get)
            lo = min(valid, key=valid.get)
            if valid[hi] - valid[lo] >= 10:
                high = REGION_NAMES_CN.get(hi, hi)
                low = REGION_NAMES_CN.get(lo, lo)
                skin_type = f'分区差异较明显（{high}优于{low}）'

    return {
        'source': 'rule',
        'core_summary': core,
        'skin_type': skin_type,
        'suggestions': suggestions,
        'region_notes': region_notes,
        # ★ 与 AI 模式统一的 `detail` 字段：一段可直接落库/展示的完整建议文本。
        # 之前规则模式只有 `suggestions`（结构化列表），调用方要自己拼；
        # 结果"A 路径有 detail、B 路径没有"，落库与 SSE 输出两处都得写分支，
        # 一不留神就把规则兜底存成了空字符串。
        'detail': _render_detail(suggestions, region_notes),
        'disclaimer': '以上为基于图像统计的护肤参考建议，不构成医学诊断。',
    }


def _render_detail(suggestions: list, region_notes: list) -> str:
    """把结构化建议渲染成一段纯文本（与 LLM 输出的 `## suggestion` 段落同用途）。"""
    lines = []
    if suggestions:
        lines.append('### 指标建议')
        for s in suggestions:
            lines.append(f'- {s["name"]}（{s["score"]} 分）：{s["advice"]}')
    if region_notes:
        lines.append('')
        lines.append('### 区域提示')
        lines.extend(f'- {n}' for n in region_notes)
    lines.append('')
    lines.append('以上为基于图像统计的护肤参考建议，不构成医学诊断。')
    return '\n'.join(lines)


def evidence_rule(context):
    """Recommendations tied to measurements and user reports, with no inferred physiology."""
    photo = context['photo']
    profile = context['profile']
    lines = ['### 观察依据']
    if 'acne' in photo:
        lines.append(f"- 照片检出 {photo['acne']['count']} 处疑似候选，建议避免抠挤并用同条件照片复查。")
    if 'redness' in photo:
        lines.append(f"- 相对高红度占有效皮肤的 {photo['redness']['area_percent']}%。可记录何时出现可见泛红和肌肤感受。")
    if not any(key in photo for key in ('acne', 'redness')):
        lines.append('- 这张照片的候选点或红度依据不足。建议摘下眼镜并在均匀光照下重拍。')
    if profile.get('skin_type'):
        lines.append(f"- 你自述为{profile['skin_type']}肤质。护理选择可结合实际使用感。")
    if profile.get('concerns'):
        lines.append('- 你关注：' + '、'.join(profile['concerns']) + '。建议逐项记录产品与感受。')
    feelings = context.get('feelings') or []
    if feelings:
        lines.append('- 最近护理日记记录：' + '、'.join(feelings) + '。')
    history = context.get('history') or {}
    if history.get('high_redness_pct'):
        before, after = history['high_redness_pct']
        lines.append(f'- 与前次配准后的共同有效区域相对高红度面积为 {before}% → {after}%。可在一致拍摄条件下复查。')
    lines.extend(['### 日常护理', '- 以温和清洁、保湿和日间防晒为基础。一次只调整一项护理习惯，便于观察。',
                  '- 若持续出现不适或可见表现加重，建议咨询皮肤科专业人员。'])
    return {'source': 'rule', 'core_summary': '结合高清影像和自述信息的护理参考',
            'skin_type': '', 'detail': '\n'.join(lines), 'truncated': False}


def ai_suggest(skin_data: dict, api_key: str | None = None,
               metrics: dict | None = None, regions: dict | None = None,
               model: str | None = None, provider: str | None = None,
               base_url: str | None = None, on_chunk=None, evidence=None) -> dict:
    """在线 AI 建议；任何失败都自动回退规则模式（绝不返回空建议）。

    Args:
        model / provider / base_url: 留空则由 agent 从 `.env` 解析
        on_chunk: 可选 `callable(str)`，每收到一个增量文本块就回调一次
                  （SSE 推流用）。回调里抛异常会中断整个生成过程 —— 调用方
                  据此感知"手机已经断开了，别再烧 token"。

    Returns:
        dict，`source` 为 `'ai'` 或 `'rule'`；失败时额外带 `ai_error`。
        `truncated=True` 表示内容触发了长度上限。
    """
    if api_key:
        try:
            from features.skin_analysis.agent import (
                MAX_OUTPUT_CHARS, SkinAnalysisAgent, TRUNCATED_SUFFIX,
            )
            agent = SkinAnalysisAgent(api_key=api_key, model=model,
                                      provider=provider, base_url=base_url)
            result = agent.analyze_stream(skin_data, chunk_callback=on_chunk)

            detail = (result.suggestion_detail or '').strip()
            summary = (result.core_summary or '').strip()
            skin_type = (result.skin_type or '').strip()

            # 落库前再截一次：agent 已在接收阶段限过，但这里是最后一道闸，
            # 不能依赖上游。历史上 AI 文本单条膨胀到 12~26 万字符正是
            # 在"没有任何一处截断"的情况下发生的。
            truncated = False
            if len(detail) > MAX_OUTPUT_CHARS:
                detail = detail[:MAX_OUTPUT_CHARS] + TRUNCATED_SUFFIX
                truncated = True
            if len(summary) > 200:
                summary = summary[:200] + '…'
                truncated = True
            if len(skin_type) > 300:
                skin_type = skin_type[:300] + '…'
                truncated = True

            # 三项全空 = AI 什么也没给出来，等同于失败，走规则兜底，
            # 否则用户会看到一条"有 AI 标记但内容为空"的记录。
            if not (detail or summary or skin_type):
                raise RuntimeError('AI 返回内容为空')

            return {
                'source': 'ai',
                'core_summary': summary,
                'skin_type': skin_type,
                'detail': detail,
                'raw_len': len(result.raw or ''),
                'truncated': truncated,
            }
        except Exception as e:                        # noqa: BLE001
            print(f'[recommendation] AI 建议失败，回退规则模式: {e}', flush=True)
            fallback = evidence_rule(evidence) if evidence is not None else rule_based(metrics or {}, regions)
            fallback['ai_error'] = str(e)
            fallback['truncated'] = False
            return fallback
    fallback = evidence_rule(evidence) if evidence is not None else rule_based(metrics or {}, regions)
    fallback['truncated'] = False
    return fallback
