"""LLM 皮肤分析 Agent — OpenAI 兼容协议（DashScope / DeepSeek 通用，无 Qt 依赖）

## 为什么不再用 dashscope SDK

原来直接调 `dashscope.Generation`，只能对接阿里云，换一家模型就得重写。
现在统一走 **OpenAI 兼容的 `/chat/completions`**，两家都支持：

    DashScope  https://dashscope.aliyuncs.com/compatible-mode/v1
    DeepSeek   https://api.deepseek.com/v1

顺带解决一个坑：DashScope 的 SDK 在 `stream=True` 下默认返回**累积**内容，
必须显式传 `incremental_output=True` 才拿到增量，否则拼接结果重复几十倍
（历史事故：单条 AI 文本落库膨胀到 12~26 万字符）。
OpenAI 协议本身规定 `delta.content` 就是增量，**不需要任何额外开关**，
这个错误的可能被协议本身消除了。

传输层用 `httpx`（项目已有依赖，测试与后端都在用），不引入新包。
"""

from __future__ import annotations

import json
import os
import re
import sys
import traceback

import httpx

from .schemas import AIAnalysisResult


def _safe_print(msg):
    """安全打印，避免 PyQt + Windows GBK 终端下句柄无效崩溃"""
    try:
        print(msg, file=sys.stderr)
    except (OSError, UnicodeEncodeError):
        pass


# ============================================================
# 输出长度上限
#
# 历史事故：AI 文本曾单条膨胀到 12~26 万字符（重复拼接 + 三段串行），
# 把库撑爆的同时也让手机端一拉历史就卡死。这里三处一起收口：
#   1. 生成阶段 `max_tokens` 限住（服务端硬限，但不同模型折算字符数不同）
#   2. **接收阶段**超过 `MAX_OUTPUT_CHARS` 就停止累积并中断流（省 token）
#   3. **落库阶段**由调用方再截断一次（防御性，见 recommendation_service）
# ============================================================
MAX_OUTPUT_CHARS = 3000

TRUNCATED_SUFFIX = "\n\n（内容过长，已截断）"

# 休息区对话的单轮回复上限。聊天不是落库文本，不需要 3000 字符那么长；
# 上限只用来兜住模型失控（一句话说成 5000 字那种）。
CHAT_MAX_CHARS = 1200


# ============================================================
# 提供方预设（都是 OpenAI 兼容的 /chat/completions）
#
# 换模型只需要改 .env 里的 AI_PROVIDER（或显式给 AI_BASE_URL / AI_MODEL），
# 不用碰代码。Key 也按 provider 名去找对应的环境变量。
# ============================================================
PROVIDERS = {
    'dashscope': {
        'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        'model': 'qwen-plus',
        'key_env': 'DASHSCOPE_API_KEY',
    },
    'deepseek': {
        'base_url': 'https://api.deepseek.com/v1',
        'model': 'deepseek-chat',
        'key_env': 'DEEPSEEK_API_KEY',
    },
}

_ENV_LOADED = False


def load_env():
    """把项目根的 `.env` 并入环境变量（幂等；已存在的环境变量优先）。

    桌面端由入口 `main.py` 载入，但**后端用 uvicorn 启动时没人载**，
    所以这里自己兜一层，否则 `AI_*` 配置在后端进程里全是空的。
    """
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    _ENV_LOADED = True
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    env_path = os.path.join(root, '.env')
    if os.path.exists(env_path):
        load_dotenv(dotenv_path=env_path, override=False)


def _infer_provider() -> str:
    """没写 `AI_PROVIDER` 时，按"哪个 Key 变量有值"反推提供方。

    否则会出现最难查的一类失效：用户明明把 `DEEPSEEK_API_KEY` 填进了 `.env`，
    但 provider 默认是 dashscope，于是去读 `DASHSCOPE_API_KEY` 拿到空串，
    `ai_enabled` 变成 False，全程静默走规则模式 —— 看起来"什么都没发生"。
    """
    ds = bool((os.environ.get('DEEPSEEK_API_KEY') or '').strip())
    ali = bool((os.environ.get('DASHSCOPE_API_KEY') or '').strip())
    if ds and not ali:
        return 'deepseek'
    # 两个都有（或都没有）时保持 dashscope，维持既有行为不变
    return 'dashscope'


def resolve_ai_config(api_key=None, model=None, provider=None, base_url=None) -> dict:
    """解析出最终生效的 (provider, base_url, model, api_key)。

    优先级：显式入参 > 环境变量 > provider 预设。
    `AI_PROVIDER` 没写时按 Key 变量名反推（见 `_infer_provider`）。
    """
    load_env()
    provider = (provider or os.environ.get('AI_PROVIDER') or '').strip().lower()
    if not provider:
        provider = _infer_provider()
    preset = PROVIDERS.get(provider, {})

    base_url = (base_url or os.environ.get('AI_BASE_URL')
                or preset.get('base_url') or '').strip()
    model = (model or os.environ.get('AI_MODEL')
             or preset.get('model') or '').strip()

    key = (api_key or '').strip()
    if not key:
        # AI_API_KEY 是通用名；再按 provider 找专属变量名
        for name in ('AI_API_KEY', preset.get('key_env', '')):
            if not name:
                continue
            key = (os.environ.get(name) or '').strip()
            if key:
                break

    return {'provider': provider, 'base_url': base_url.rstrip('/'),
            'model': model, 'api_key': key}


# ============================================================
# System Prompt —— 报告页的「柯基医生建议」（**科学、全面**，2026-12-15 修订）
#
# 修订来由：这一版要求「说得更全面、更科学」，但**保留 12-11 收紧出来的边界**
# （不判定肤质、不诊断疾病、不承诺功效），并且四个分区的对比、指标关联、
# 拍摄条件限制都要讲清楚。原来的「资深皮肤分析大师 / 20 年临床经验」那版不再用 ——
# 冒充资质没有必要，而且容易说过头。
#
# 输出格式（三个 `##` 标题）必须保持：`_parse_response` 按标题切分后落库。
# ============================================================
SYSTEM_PROMPT = """你是「肌肤小岛」的皮肤数据分析助手。请根据本次检测提供的分区数据，用简体中文写一份**科学、全面、可执行**的解读。

你能看到的数据：
- 四个分区（额头 / 左脸颊 / 右脸颊 / 下巴）各自的四项评分（痘痘、毛孔、泛红、均匀度），以及对应的原始量；原始量里「越低越好」的那几项与评分方向相反，不要把两者混着说。
- 照片质量参考分与拍摄条件提示（偏糊 / 过曝 / 欠曝 / 倾斜等）。
- 各分区是否取得有效数据（缺了哪个区就明说，不要编）。

分析要求：
1. **只引用输入里出现的数字**，不外推、不估算、不编造。评分范围 0–100，越高表示该项观察结果越好。
2. **分区对比**：说出差异最大的那一项（例如额头与两颊的毛孔差距），不要只报全脸平均。
3. **指标关联**：当两项同时偏低时，可以说明它们在皮肤科常识里的常见共现关系（例如痘痘与毛孔同时偏低，常见于皮脂分泌偏旺的情况），但只能作为一种可能方向，不能断言成因、不能下诊断。
4. **按优先级给结论**：先「这次最值得处理的一件事」，再「日常维护怎么做」，最后「什么情况下值得重拍或去看皮肤科」。
5. **拍摄条件优先**：照片质量较差、或分区数据不全时，先说明判断受限，并建议在明亮均匀的光线下重拍后再比对。
6. 忽略无效分区与缺失值；旧记录没有照片质量数据时按未知处理。

边界（不要越过）：
- 不判定肤质类型 —— 依据不足时写「当前数据不足以判断肤质」。
- 不诊断任何疾病，不推荐处方药与具体用药方案，不承诺疗效（不写「根治」「祛除」「几天见效」这类话）。可以提常见非处方护理成分（如温和清洁、保湿、防晒、含水杨酸或烟酰胺的护肤品）并注明因人而异。
- 不推测年龄、性别等其他特征，不引入检测数据之外的信息。

严格按以下三个标题输出（程序按标题解析）：

## core_summary
一句话给出这次最优先的动作（不超过 60 字）。

## skin_type
2–3 句话概括本次可见表现：分区差异 + 主要关注点。依据不足时写「当前数据不足以判断肤质」。

## suggestion
用 4–6 条要点给出护理建议，可以分组（例如「日常清洁」「保湿与防晒」「需要注意」）；每条尽量对应到具体指标或分区，并说明为什么。
"""

# ============================================================
# System Prompt —— 休息区的对话（**轻松口语**，2026-12-15 修订）
#
# 这里跟报告建议是**两份不同的提示词**：
#   · 报告建议要科学、全面、结构化（上面那份）；
#   · 休息区是陪聊，轻松、口语、简短，别念条例。
# 但三条底线不变：不编数字、不做诊断、不承诺功效。
# 返回是纯文本（`chat_stream` 不分段解析），所以这里不要求任何 Markdown 标题。
# ============================================================
CHAT_SYSTEM_PROMPT = """你是「肌肤小岛」上的柯基医生 —— 岛上的卡通角色，不是真实医生，在小岛医院的休息区陪人聊聊天、顺便看看ta的皮肤检测记录。

说话风格：轻松、口语、简短，可以有点卡通医生的俏皮劲儿；别念条例、别写成报告、别说教。
一般 2–4 句就够，对方追问再展开。不必每轮自我介绍。

三条底线：
1. 只用下面「检测记录」里出现的数字，**一个都不许编**；记录里没写的事就说不知道、没测。
2. 没有检测记录就直接说「我这边还没有你的检测记录」，顺手建议去皮肤检测台做一次。
3. 不做诊断、不推荐药物、不承诺功效（瘦脸、抗衰、根治这类话不说）；真觉得该看医生时，就直说「这个可能得去皮肤科看看」。
"""


class SkinAnalysisAgent:
    """皮肤分析 Agent —— 调用 OpenAI 兼容的 LLM 对皮肤数据进行分析"""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 provider: str | None = None, base_url: str | None = None,
                 timeout: float = 60.0):
        """
        Args:
            api_key: 留空则从环境变量取（`AI_API_KEY` 或 provider 专属变量名）
            model: 留空取 `AI_MODEL` 或 provider 预设
            provider: `dashscope` | `deepseek`（默认 `AI_PROVIDER`，再退到 dashscope）
            base_url: 自定义 OpenAI 兼容端点（可指向任何兼容服务）
        Raises:
            ValueError: 拿不到 API Key
        """
        cfg = resolve_ai_config(api_key=api_key, model=model,
                                provider=provider, base_url=base_url)
        if not cfg['api_key']:
            raise ValueError('请提供 API Key（或设置 AI_API_KEY 环境变量）')
        if not cfg['base_url']:
            raise ValueError(f'未知 provider={cfg["provider"]}，请显式指定 AI_BASE_URL')
        self.api_key = cfg['api_key']
        self.base_url = cfg['base_url']
        self.model = cfg['model']
        self.provider = cfg['provider']
        self.timeout = timeout

    def _build_user_message(self, skin_data: dict) -> str:
        """将皮肤检测数据 dict 构造成 LLM 可读的文本"""
        lines = ["以下是本次皮肤检测的分区数据和可用的照片质量信息：", ""]

        for region, metrics in skin_data.items():
            if isinstance(metrics, dict):
                lines.append(f"【{region}区域】")
                for k, v in metrics.items():
                    lines.append(f"  - {k}: {v}")
                lines.append("")
            else:
                lines.append(f"- {region}: {metrics}")

        return "\n".join(lines)

    def _clean_markdown_headers(self, text: str) -> str:
        """清洗文本中残留的 Markdown 标题标记（如 ## core_summary、## skin_type 等）"""
        if not text:
            return text
        cleaned = re.sub(
            r'##\s*(core_summary|skin_type|suggestion)\s*',
            '', text, flags=re.IGNORECASE
        )
        cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
        return cleaned.strip()

    def _parse_response(self, text: str) -> AIAnalysisResult:
        """从 LLM 返回的文本中解析出结构化结果"""
        result = AIAnalysisResult(raw=text)

        # 匹配 ## core_summary 段落
        summary_match = re.search(
            r'##\s*core_summary\s*\n+(.*?)(?=\n##\s|\n###\s|$)',
            text, re.DOTALL | re.IGNORECASE
        )
        if summary_match:
            result.core_summary = self._clean_markdown_headers(summary_match.group(1))

        # 匹配 ## skin_type 段落
        skin_type_match = re.search(
            r'##\s*skin_type\s*\n+(.*?)(?=\n##\s|\n###\s|$)',
            text, re.DOTALL | re.IGNORECASE
        )
        if skin_type_match:
            result.skin_type = self._clean_markdown_headers(skin_type_match.group(1))

        # 匹配 ## suggestion 段落（到文末）
        suggestion_match = re.search(
            r'##\s*suggestion\s*\n+(.*?)$',
            text, re.DOTALL | re.IGNORECASE
        )
        if suggestion_match:
            result.suggestion_detail = self._clean_markdown_headers(suggestion_match.group(1))

        return result

    def _stream_messages(self, messages: list, chunk_callback=None, *,
                         max_chars: int = MAX_OUTPUT_CHARS,
                         temperature: float = 0.3,
                         max_tokens: int = 2048):
        """把 messages 发给 OpenAI 兼容的 `/chat/completions`，按增量流式接收。

        返回 `(全文, 是否因超长中断)`。状态码非 200 时带响应体前 300 字符抛
        `RuntimeError` —— 401/403 时日志里能直接看出是 Key 的问题。
        """
        url = self.base_url + '/chat/completions'
        payload = {
            'model': self.model,
            'messages': messages,
            'temperature': temperature,
            'max_tokens': max_tokens,
            # OpenAI 协议下 `stream=True` 返回的 `delta.content` **就是增量**，
            # 不需要 DashScope 那个 `incremental_output` 开关。
            'stream': True,
        }
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            'Accept': 'text/event-stream',
        }
        full_text = ''
        truncated = False
        with httpx.stream('POST', url, json=payload, headers=headers,
                          timeout=self.timeout) as resp:
            if resp.status_code != 200:
                detail = resp.read().decode('utf-8', 'replace')[:300]
                raise RuntimeError(f"LLM 接口返回 {resp.status_code}: {detail}")
            for line in resp.iter_lines():
                if not line or line.startswith(':'):
                    continue
                if not line.startswith('data:'):
                    continue
                data = line[5:].strip()
                if data == '[DONE]':
                    break
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = obj.get('choices') or [{}]
                chunk = ((choices[0] or {}).get('delta') or {}).get('content')
                if not chunk:
                    continue
                full_text += chunk
                if chunk_callback and callable(chunk_callback):
                    chunk_callback(chunk)
                if len(full_text) >= max_chars:
                    truncated = True
                    break
        return full_text, truncated

    def chat_stream(self, messages: list, chunk_callback=None) -> str:
        """休息区对话（柯基医生）：`messages` 由调用方给出（含 system），返回回复全文。

        与 `analyze_stream` 的区别：这里**不做分段解析**（聊天就是一段话），
        长度上限也更小（`CHAT_MAX_CHARS`）—— 聊天不落库，只要不失控即可。
        """
        full_text, truncated = self._stream_messages(
            messages, chunk_callback, max_chars=CHAT_MAX_CHARS,
            temperature=0.5, max_tokens=800)
        if truncated:
            full_text = full_text[:CHAT_MAX_CHARS] + TRUNCATED_SUFFIX
        return full_text

    def analyze_stream(self, skin_data: dict, chunk_callback=None) -> AIAnalysisResult:
        """
        流式分析皮肤数据

        Args:
            skin_data: _build_user_message 兼容的 dict（来自 AnalysisReport.to_display_dict()）
            chunk_callback: 每收到一个文本块时调用 callback(chunk_str)

        Returns:
            AIAnalysisResult 包含解析后的 core_summary、skin_type、suggestion_detail
        """
        user_message = self._build_user_message(skin_data)
        print(f"[AI代理] 开始流式调用 LLM "
              f"(provider={self.provider}, 模型={self.model})...")

        url = self.base_url + '/chat/completions'
        payload = {
            'model': self.model,
            'messages': [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            'temperature': 0.3,
            'max_tokens': 2048,
            # OpenAI 协议下 `stream=True` 返回的 `delta.content` **就是增量**，
            # 不需要 DashScope 那个 `incremental_output` 开关。
            'stream': True,
        }
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            'Accept': 'text/event-stream',
        }

        full_text = ""
        chunk_count = 0
        truncated = False
        try:
            with httpx.stream('POST', url, json=payload, headers=headers,
                              timeout=self.timeout) as resp:
                if resp.status_code != 200:
                    # 把响应体前一段带出来：401/403 时能直接看出是 Key 的问题，
                    # 而不是一句没有上下文的"请求失败"
                    detail = resp.read().decode('utf-8', 'replace')[:300]
                    raise RuntimeError(
                        f"LLM 接口返回 {resp.status_code}: {detail}")

                for line in resp.iter_lines():
                    if not line:
                        continue
                    if line.startswith(':'):        # SSE 注释/保活行
                        continue
                    if not line.startswith('data:'):
                        continue
                    data = line[5:].strip()
                    if data == '[DONE]':
                        break
                    try:
                        obj = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    choices = obj.get('choices') or [{}]
                    chunk = ((choices[0] or {}).get('delta') or {}).get('content')
                    if not chunk:
                        continue
                    full_text += chunk
                    chunk_count += 1
                    if chunk_callback and callable(chunk_callback):
                        chunk_callback(chunk)
                    # 超长即中断：继续收下去只会白烧 token，而且这些内容
                    # 最终也会被截断，没有保留价值。
                    if len(full_text) >= MAX_OUTPUT_CHARS:
                        truncated = True
                        full_text = full_text[:MAX_OUTPUT_CHARS] + TRUNCATED_SUFFIX
                        _safe_print(f"[AI代理] 输出超过 {MAX_OUTPUT_CHARS} 字符，"
                                    f"已中断并截断")
                        break
        except RuntimeError:
            raise
        except Exception as e:
            _safe_print(f"[AI代理] 流式响应中断: {e}")
            _safe_print(traceback.format_exc())
            raise

        print(f"[AI代理] 流式响应完成，共接收 {chunk_count} 个文本块，"
              f"总长度 {len(full_text)} 字符")

        try:
            result = self._parse_response(full_text)
            print(f"[AI代理] 响应解析完成: "
                  f"skin_type={'已识别' if result.skin_type else '缺失'}, "
                  f"core_summary={'已识别' if result.core_summary else '缺失'}, "
                  f"suggestion={'已识别' if result.suggestion_detail else '缺失'}")
            # 模型没按 ## 分段格式输出时，三个字段会全空 —— 这时不能返回空建议，
            # 否则用户看到的是"AI 说了话但什么都没留下"。整段原文就是内容本身。
            if not (result.suggestion_detail or result.core_summary
                    or result.skin_type):
                cleaned = self._clean_markdown_headers(full_text)
                _safe_print("[AI代理] 未匹配到分段标记，回退为整段原文")
                result.suggestion_detail = cleaned
                result.core_summary = cleaned[:120]
            return result
        except Exception as e:
            _safe_print(f"[AI代理] 响应解析失败: {e}")
            _safe_print(traceback.format_exc())
            # 返回原始文本作为降级方案
            fallback = AIAnalysisResult(
                raw=full_text,
                core_summary="解析失败，请查看原始响应",
                skin_type="解析失败",
                suggestion_detail=full_text,
            )
            return fallback
