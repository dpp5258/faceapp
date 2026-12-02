"""护肤建议服务 — services/recommendation_service.py

双模式设计（`04-功能实现方法设计.md` §5.4）：
  · **规则模式（默认，离线可用）**：按四指标分档 + 区域差异生成结构化建议，`source='rule'`
  · **在线 AI 增强**：可选，调用 `SkinAnalysisAgent`；失败时自动回退规则模式

规则模式的意义：手机/电脑断网、或没有 DashScope Key 时，产品依然给得出可执行建议，
而且**完全可解释**（每条建议都带触发它的指标与档位）。
"""

from __future__ import annotations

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
        'good': '泛红不明显，屏障状态较好。',
        'fair': '有轻度泛红：减少热水洗脸与刺激性护肤品，加强保湿与屏障修护。',
        'poor': '泛红显著：优先修护屏障（神经酰胺、泛醇），暂停酸类/高浓度活性成分，必要时就医。',
    },
    'uniform_score': {
        'good': '肤色均匀度良好。',
        'fair': '肤色有些不均：坚持防晒是改善均匀度最有效的一步。',
        'poor': '肤色不均较明显：严格防晒 + 逐步引入提亮成分（VC/烟酰胺），避免同时叠加多种活性。',
    },
}

# 区域差异提示
REGION_CN = {'forehead': '额头', 'right_cheek': '右脸颊',
             'left_cheek': '左脸颊', 'chin': '下巴'}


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
                    f'{REGION_CN.get(name, name)}区域综合偏低（{total}），该区域可单独加强护理。')

    # 皮肤类型粗判（基于区域差异，不是医学结论）
    skin_type = '状态均匀'
    if regions:
        valid = {k: v.get('total_score') for k, v in regions.items()
                 if isinstance(v, dict) and v.get('valid') and v.get('total_score') is not None}
        if len(valid) >= 2:
            hi = max(valid, key=valid.get)
            lo = min(valid, key=valid.get)
            if valid[hi] - valid[lo] >= 10:
                skin_type = f'分区差异较明显（{REGION_CN.get(hi, hi)}优于{REGION_CN.get(lo, lo)}）'

    return {
        'source': 'rule',
        'core_summary': core,
        'skin_type': skin_type,
        'suggestions': suggestions,
        'region_notes': region_notes,
        'disclaimer': '以上为基于图像统计的护肤参考建议，不构成医学诊断。',
    }


def ai_suggest(skin_data: dict, api_key: str | None = None,
               metrics: dict | None = None, regions: dict | None = None,
               model: str = 'qwen-plus') -> dict:
    """在线 AI 建议；任何失败都自动回退规则模式（绝不返回空建议）。"""
    if api_key:
        try:
            from features.skin_analysis.agent import SkinAnalysisAgent
            agent = SkinAnalysisAgent(api_key=api_key, model=model)
            result = agent.analyze_stream(skin_data)
            return {
                'source': 'ai',
                'core_summary': result.core_summary or '',
                'skin_type': result.skin_type or '',
                'detail': result.suggestion_detail or '',
                'raw_len': len(result.raw or ''),
            }
        except Exception as e:                        # noqa: BLE001
            print(f'[recommendation] AI 建议失败，回退规则模式: {e}', flush=True)
            fallback = rule_based(metrics or {}, regions)
            fallback['ai_error'] = str(e)
            return fallback
    return rule_based(metrics or {}, regions)
