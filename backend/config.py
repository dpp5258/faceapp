"""后端服务配置 — backend/config.py

注意：HOST 必须是 0.0.0.0，否则只有本机能访问，手机会连不上。
"""

import os
import sys

# ── 监听配置 ──
HOST = "0.0.0.0"
PORT = 8000

# ── 算法版本：唯一真源在 features/skin_analysis/config.py ──
_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BASE not in sys.path:
    sys.path.insert(0, _BASE)
from features.skin_analysis.config import ALGORITHM_VERSION   # noqa: E402,F401

# ── 项目路径：唯一真源在 models/paths.py，这里只做再导出 ──
# 保持 `config.BASE_DIR / DB_PATH / UPLOAD_DIR` 这些名字可用（routers 与测试在用），
# 但不再各自计算一遍 —— 原来这里和 models/db.py 各算了一份 DB_PATH。
from models.paths import BASE_DIR, DB_PATH, UPLOAD_DIR     # noqa: E402,F401

# ── 上传限制 ──
MAX_UPLOAD_BYTES = 24 * 1024 * 1024         # 原照上传，单张 24 MB
MAX_BURST_FRAME_BYTES = 8 * 1024 * 1024     # 辅助连拍保留原预算
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

# ══════════════════════════════════════════════════════════
# AI 建议（P5-3）
# ══════════════════════════════════════════════════════════

# ⚠️ 后端进程**原来从不加载 .env**，而 .env 只被 PyQt 入口 `main.py` 读取。
# 所以以 uvicorn 启动时 `os.environ` 里根本没有 LLM 的 Key，
# AI 链路在第一步就断了（表现为"永远走规则兜底"）。
# 现在统一交给 features 层解析，避免"两处各自读一套环境变量"。


def load_env() -> None:
    """把项目根的 .env 并入环境变量（幂等；已存在的环境变量优先）。"""
    from features.skin_analysis.agent import load_env as _load
    _load()


def ai_settings() -> dict:
    """当前生效的 LLM 配置：provider / base_url / model / api_key。

    换模型只需要改 `.env`，不用碰代码：
        AI_PROVIDER=deepseek            # 或 dashscope
        DEEPSEEK_API_KEY=sk-...         # 或 DASHSCOPE_API_KEY
        # 也可以显式覆盖：
        # AI_BASE_URL=https://api.deepseek.com/v1
        # AI_MODEL=deepseek-chat
    """
    from features.skin_analysis.agent import resolve_ai_config
    return resolve_ai_config()


def api_key() -> str:
    """当前 provider 对应的 Key（未配置时返回空串 → 调用方直接用规则模式）。"""
    return ai_settings()['api_key']


def ai_enabled() -> bool:
    return bool(api_key())


# 单条 AI 建议的落库字符上限（与 agent.MAX_OUTPUT_CHARS 同源语义）。
# 历史事故：单条膨胀到 12~26 万字符，把库撑爆、手机拉历史卡死。
AI_MAX_CHARS = 3000

# AI 请求超时（秒）。超时后走规则兜底，**不能让手机一直转圈**。
AI_TIMEOUT_S = 60
