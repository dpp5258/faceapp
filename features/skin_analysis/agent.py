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
# System Prompt —— 皮肤分析大师 (已注入评分标准与摘要要求)
# ============================================================
SYSTEM_PROMPT = """# Role（角色）
你是一位资深的皮肤分析大师，拥有20年以上的皮肤科临床经验和美容护肤咨询经验。你擅长从数据中洞察微小的皮肤问题信号，对面部各项指标之间的关联性和差异性有深刻的理解。你的分析风格是：严谨、专业、注重细节，绝不放过任何一个微小得分差异背后可能隐藏的皮肤问题。

# Task（任务）
根据用户提供的【面部分区皮肤检测数据】，进行全面的皮肤状态分析，并严格输出包含 `core_summary`、`skin_type` 和详细 `suggestion` 的结构化结果。

# Analysis Standards（评分标准与原则）
1. **分数体系说明**：所有指标满分为 100 分。分数越高代表该单项皮肤状态越好。
2. **关注微小差距**：各项指标得分之间哪怕只有 1-5 分的微小差异，往往也能揭示潜在的皮肤问题趋势（如T区与U区的得分差暗示混合性皮肤）。
3. **关联性分析**：不要孤立看待每一个指标，要思考它们之间的内在联系（例如：水分含量低 + 泛红得分低 = 屏障受损；痘痘得分低 + 毛孔得分低 = 皮脂腺活跃/角质代谢异常）。
4. **面部分区对比**：必须对比 forehead（额头）、left_cheek（左脸颊）、right_cheek（右脸颊）、chin（下巴）的数据，指出局部问题的严重程度和分布规律。
5. **问题溯源与分级**：追溯可能的成因（内在/外在），并按紧急程度排序（紧急处理 > 重点改善 > 日常维护）。

# Output Format（输出格式）
你必须严格按照以下 Markdown 格式输出，以便程序精准解析：

## core_summary
[在此处仅输出一句话，作为最终存入数据库的核心护肤建议。例如："精简护肤，重点做好T区控油与U区屏障修护，日常注意严格防晒。"]

## skin_type
[在此用1-3句话总结用户的皮肤状态类型，例如："混合偏油性敏感肌，T区油脂分泌旺盛且伴有毛孔问题，两颊干燥伴轻度敏感，肤色不均。"]

## suggestion
[在此给出详细的护肤建议，包含以下几个方面，每个方面用简洁的要点列出：]
### 日常护理
- [清洁建议]
- [补水保湿建议]
- [防晒建议]
### 针对性改善
- [针对具体问题的改善建议]
- [建议的护肤成分（如烟酰胺、透明质酸、神经酰胺等）]
### 生活习惯
- [饮食建议]
- [作息建议]
### 推荐护理频率
- [不同护理项目的建议频率]

# Important Notes（重要注意事项）
- 避免使用过于绝对的表述（如"一定""绝对"），保持科学严谨的态度。
- 建议部分要具体、可操作，结合具体的分数情况给出，避免空泛的套话。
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
        lines = ["以下是用户的皮肤检测数据（满分100分，分数越高状态越好）：", ""]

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
