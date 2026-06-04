"""
皮肤分析 Agent —— 基于阿里云 DashScope (通义千问) 的 LLM 皮肤分析服务
纯服务模块：无文件 I/O、无环境变量加载、无 Qt 依赖
"""

import re
import sys
import traceback
from http import HTTPStatus

import dashscope
from dashscope import Generation

from .models import AIAnalysisResult


def _safe_print(msg):
    """安全打印，避免 PyQt + Windows GBK 终端下句柄无效崩溃"""
    try:
        print(msg, file=sys.stderr)
    except (OSError, UnicodeEncodeError):
        pass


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
    """皮肤分析 Agent —— 调用通义千问 LLM 对皮肤数据进行分析"""

    MODELS = {
        "qwen-turbo": Generation.Models.qwen_turbo,
        "qwen-plus": Generation.Models.qwen_plus,
        "qwen-max": Generation.Models.qwen_max,
    }

    def __init__(self, api_key: str, model: str = "qwen-plus"):
        """
        Args:
            api_key: DashScope API Key（由调用方注入，不从环境变量读取）
            model: 模型名称 ("qwen-turbo" | "qwen-plus" | "qwen-max")
        Raises:
            ValueError: api_key 为空
        """
        if not api_key:
            raise ValueError("请提供 API Key")
        dashscope.api_key = api_key
        self.model = self.MODELS.get(model, model)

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
        print(f"[AI代理] 开始流式调用 LLM (模型: {self.model})...")

        try:
            responses = Generation.call(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_message},
                ],
                temperature=0.3,
                max_tokens=2048,
                result_format="message",
                stream=True,
            )
        except Exception as e:
            _safe_print(f"[AI代理] API 调用失败（网络或认证错误）: {e}")
            _safe_print(traceback.format_exc())
            raise

        full_text = ""
        chunk_count = 0
        try:
            for response in responses:
                if response.status_code == HTTPStatus.OK:
                    chunk = response.output.choices[0].message.content
                    full_text += chunk
                    chunk_count += 1
                    if chunk_callback and callable(chunk_callback):
                        chunk_callback(chunk)
                else:
                    error_msg = (f"状态码={response.status_code}, "
                                 f"message={getattr(response, 'message', '未知错误')}")
                    print(f"[AI代理] 流式响应异常: {error_msg}")
                    raise RuntimeError(f"LLM API 返回异常状态: {error_msg}")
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
