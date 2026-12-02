"""评分锚点（数据标定） — features/skin_analysis/calibration.py

背景：原来的评分把「理想基准值」写死在 config.py 里（男女各四项），
但那些数值是按**旧口径**（含黑边的矩形统计、绝对 HSV 阈值）标定的。
P0 改了统计口径后，基准全部失配 —— 实测 12 张同人图的均匀度全部顶格 100 分，
完全没有区分度。

现在改为**锚点映射**：每个指标的原始值用两个锚点插值成 0~100 分
    good（p10，好的一端）  →  100 分
    bad （p90，差的一端）  →    0 分
中点 → 50 分，两端之外截断。

锚点由 `scripts/calibrate.py` 从基准样本集自动标定，写入 `calibration.json`，
不再手工拍数字。**任何指标口径变更都必须重新标定并升 ALGORITHM_VERSION。**
"""

from __future__ import annotations      # Python 3.9 也支持 `str | None` 注解

import hashlib
import json
import os

from .config import ALGORITHM_VERSION

_HERE = os.path.dirname(os.path.abspath(__file__))
CALIBRATION_PATH = os.path.join(_HERE, 'calibration.json')

# 兜底锚点：文件缺失/损坏时使用（数值来源见 calibration.json 的 source 字段）
_FALLBACK = {
    'acne': {'good': 0.0, 'bad': 6.0},
    'pore': {'good': 1.0, 'bad': 4.0},
    'red': {'good': 0.0, 'bad': 6.0},
    'even': {'good': 8.0, 'bad': 20.0},
}

_cache = None
# 标定身份：{'version': 文件里的版本, 'matched': 是否与当前算法版本一致,
#           'sha256': 文件哈希, 'source': 来源}
_identity = {'version': None, 'matched': False, 'sha256': None, 'source': 'unknown'}


def load(path: str | None = None) -> dict:
    """读取标定文件并**校验其算法版本与当前算法一致**。

    ⚠️ 为什么要校验：标定文件决定了分数口径。文件缺失/损坏/过期时如果静默使用兜底锚点，
    就会在**同一个 algorithm_version 下**输出两套分数（实测总分 49.0 vs 43.8），
    历史数据立刻失去可比性。所以：
      · 版本一致 → 正常使用
      · 版本不一致 / 文件不可用 → 仍返回可用锚点，但 `effective_algorithm_version()`
        会带上 `-fallback` 后缀，落库时能区分
    """
    global _cache, _identity
    if path is None and _cache is not None:
        return _cache

    target = path or CALIBRATION_PATH
    data = None
    sha = None
    try:
        with open(target, 'rb') as f:
            blob = f.read()
        sha = hashlib.sha256(blob).hexdigest()[:16]
        data = json.loads(blob.decode('utf-8'))

        for key in ('acne', 'pore', 'red', 'even'):
            a = data['metrics'][key]
            if not (isinstance(a.get('good'), (int, float))
                    and isinstance(a.get('bad'), (int, float))
                    and a['bad'] > a['good']):
                raise ValueError(f'锚点非法: {key} = {a}')

        file_version = data.get('algorithm_version')
        matched = (file_version == ALGORITHM_VERSION)
        if not matched:
            raise ValueError(f'标定文件版本 {file_version} 与当前算法 {ALGORITHM_VERSION} 不一致')

        anchors = {k: {'good': float(v['good']), 'bad': float(v['bad'])}
                   for k, v in data['metrics'].items()}
        _identity = {'version': file_version, 'matched': True, 'sha256': sha,
                     'source': data.get('source', target)}
    except Exception as e:                       # noqa: BLE001
        try:
            print(f'[calibration] ⚠️ {target} 不可用（{e}），改用兜底锚点；'
                  f'算法版本将标记为 {ALGORITHM_VERSION}-fallback', flush=True)
        except Exception:                        # noqa: BLE001
            pass
        anchors = {k: dict(v) for k, v in _FALLBACK.items()}
        _identity = {'version': None, 'matched': False, 'sha256': sha,
                     'source': f'fallback（{e}）'}

    if path is None:
        _cache = anchors
    return anchors


def effective_algorithm_version() -> str:
    """落库用的算法版本号。

    标定与算法版本一致时是 `cv-x.y.z`；否则是 `cv-x.y.z-fallback` ——
    保证"同一版本号 ⇒ 同一套评分口径"这条可比性前提不被破坏。
    """
    load()                                        # 确保 _identity 已填充
    return ALGORITHM_VERSION if _identity['matched'] else f'{ALGORITHM_VERSION}-fallback'


def identity() -> dict:
    load()
    return dict(_identity)


def reset_cache():
    """测试用：清掉缓存，强制重新读文件。"""
    global _cache, _identity
    _cache = None
    _identity = {'version': None, 'matched': False, 'sha256': None, 'source': 'unknown'}


def describe() -> dict:
    """返回标定元信息（给 /api/info 用）。"""
    try:
        load()
        with open(CALIBRATION_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        info = {k: data.get(k) for k in
                ('algorithm_version', 'source', 'confidence', 'created_at',
                 'mode', 'sample_count')}
        info.update({
            'matched': _identity['matched'],
            'sha256': _identity['sha256'],
            'effective_algorithm_version': effective_algorithm_version(),
        })
        return info
    except Exception:                            # noqa: BLE001
        return {'source': 'fallback（未找到 calibration.json）',
                'effective_algorithm_version': f'{ALGORITHM_VERSION}-fallback'}
