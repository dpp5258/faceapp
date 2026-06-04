"""
后台工作线程 —— 仅 LLM 流式调用进 QThread
CV 分析留在主线程（<1 秒，且 MediaPipe 非线程安全）
"""

import sys
import traceback

from PyQt6.QtCore import QThread, pyqtSignal


def _safe_print(msg):
    try:
        print(msg, file=sys.stderr)
    except (OSError, UnicodeEncodeError):
        pass


class AIAnalysisWorker(QThread):
    """
    AI 分析后台线程：调用 SkinAnalysisAgent.analyze_stream()
    每收到一个 LLM chunk 就发射 chunk_ready 信号 → View 打字机效果

    依赖注入：SkinAnalysisAgent 实例由 Controller 创建后传入
    """

    chunk_ready = pyqtSignal(str)
    finished = pyqtSignal(object)   # AIAnalysisResult
    error = pyqtSignal(str)

    def __init__(self, skin_data: dict, agent):
        """
        Args:
            skin_data: AnalysisReport.to_display_dict() 生成的 dict
            agent: 已配置好 API Key 的 SkinAnalysisAgent 实例
        """
        super().__init__()
        self._skin_data = skin_data
        self._agent = agent
        print(f"[工作线程] AIAnalysisWorker 创建完成")

    def run(self):
        """在后台线程中执行 AI 分析"""
        print("[工作线程] 开始执行 AI 流式分析...")
        chunk_count = 0
        try:
            result = self._agent.analyze_stream(
                self._skin_data,
                chunk_callback=lambda chunk: self._on_chunk(chunk),
            )
            print(f"[工作线程] AI 流式分析完成，共收到 {chunk_count} 个文本块")
            self.finished.emit(result)
        except Exception as e:
            print(f"[工作线程] AI 分析异常: {e}")
            _safe_print(traceback.format_exc())
            self.error.emit(str(e))

    def _on_chunk(self, chunk: str):
        """收到 LLM 文本块时的内部处理"""
        self.chunk_ready.emit(chunk)
