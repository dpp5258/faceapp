"""面部打分控制器（桌面端）— Controllers/assessment_controller.py

P2 改造后：**这里不再包含任何业务逻辑**，只做三件事：
  1. 调用 `services.assessment_service`（与手机端 API 完全相同的一份逻辑）
  2. 把结果转成 Qt 信号/回调交给界面
  3. AI 流式建议仍走 QThread（不阻塞界面）

业务口径（归一化、关键点、四区域、评分、落库）全部在 service 里，
所以"电脑端和手机端跑的是同一份逻辑"这件事是可验证的。
"""

from __future__ import annotations

import os
import sys
import traceback

# 项目根目录
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from PyQt6.QtCore import QObject                             # noqa: E402

from features.skin_analysis.config import DEFAULT_LLM_MODEL  # noqa: E402,F401
# DEFAULT_LLM_MODEL 已不再参与构造 agent（模型名由 .env 的 provider 决定），
# 保留导入只为不影响其它可能从本模块间接取到它的调用方。
from services import assessment_service as svc              # noqa: E402
from services import recommendation_service                 # noqa: E402
from Controllers.workers import AIAnalysisWorker             # noqa: E402


def _log(msg):
    """安全打印（PyQt + Windows GBK 终端下句柄可能无效）。"""
    try:
        print(msg, file=sys.stderr)
    except (OSError, UnicodeEncodeError, UnicodeDecodeError):
        pass


class AssessmentController(QObject):
    """桌面端测评控制器 —— 纯调度，无业务逻辑。"""

    def __init__(self, user_id, api_key):
        super().__init__()
        self.user_id = user_id
        self.api_key = api_key
        self.current_report = None
        self.current_scores = None
        self.current_image_bytes = None
        self.current_filename = None
        self.current_analysis_edge = None
        self.current_image = None
        self.current_record_id = None
        self.current_orig_size = (None, None)
        _log(f'[Controller] 初始化, user_id={user_id}, api_key={"已配置" if api_key else "未配置"}')

    # ── 主流程 ──
    def run_scoring(self, image_path, gender, on_cv_done, on_ai_chunk, on_ai_done, on_error,
                    extract_feature=True):
        """执行一次测评；CV 在主线程（<1s），AI 在 Worker 线程（5~30s）。

        ⚠️ 落库顺序（Q3 #6 修复）：**CV 一算完就先落库**，AI 只是"后补文本"。
        原来只有 AI 成功才落库，DashScope 一失败整次测评就白算了。
        """
        _log(f'[Controller] 开始测评 image={image_path} gender={gender}')
        try:
            # 1) 读原始字节（落库存档要"存的就是算的"）
            with open(image_path, 'rb') as f:
                self.current_image_bytes = f.read()
            self.current_filename = os.path.basename(image_path)

            # 2) 评分（与手机端 API 同一个函数）
            img = svc.load_image(image_path)
            # 原图尺寸必须在归一化之前取（Q3 #7：原来把归一化后的尺寸当原图落库）
            self.current_orig_size = (img.shape[1], img.shape[0])
            result = svc.score(img, gender=gender)
            self.current_image = result['image']
            self.current_report = result['report']
            self.current_scores = result['scores']
            self.current_analysis_edge = result['analysis_edge']
            _log(f"[Controller] CV 完成: {result['scores']['skin_score']} 分, "
                 f"质量={result['scores']['quality_flag']}")

            on_cv_done(self._format_report(result['report'], result['quality']), result['report'])

            # 3) 立即落库（先放规则建议兜底，AI 回来后再覆盖）
            rule = self.rule_recommendation()
            fallback_text = (rule or {}).get('core_summary')
            fallback_type = (rule or {}).get('skin_type')
            committed = svc.commit_record(
                user_id=self.user_id,
                scores=self.current_scores,
                image_bytes=self.current_image_bytes,
                filename=self.current_filename,
                width=self.current_orig_size[0],
                height=self.current_orig_size[1],
                source='pc',
                analysis_edge=self.current_analysis_edge,
                skin_type=fallback_type,
                suggestion=fallback_text,
            )
            self.current_record_id = committed['record_id']
            _log(f"[Controller] CV 结果已落库 id={self.current_record_id}"
                 f"（规则建议兜底，等待 AI 覆盖）")

            # 4) 可选：更新 128 维人脸特征
            if extract_feature:
                svc.update_face_vector(self.current_image, self.user_id)

            # 5) AI 建议（异步；失败也不影响已落库的 CV 结果）
            skin_data = result['report'].to_display_dict()
            self.worker = AIAnalysisWorker(skin_data, self._agent())
            self.worker.chunk_ready.connect(on_ai_chunk)
            self.worker.finished.connect(
                lambda ai_result: self._on_ai_finished(ai_result, on_ai_done, on_error))
            self.worker.error.connect(
                lambda msg: self._on_ai_error(msg, on_error))
            self.worker.start()

        except svc.NoFaceError as e:
            on_error(str(e))
        except svc.MultipleFacesError as e:
            # 多人照片是用户可纠正的输入问题，不能落进下面的通用异常
            # 变成「分析过程异常」——那样用户不知道该怎么改。
            on_error(str(e))
        except svc.RegionTooSmallError as e:
            on_error(str(e))
        except svc.DecodeError as e:
            on_error(str(e))
        except Exception as e:                                   # noqa: BLE001
            _log(traceback.format_exc())
            on_error(f'分析过程异常: {e}')

    def _agent(self):
        from features.skin_analysis.agent import SkinAnalysisAgent
        # 不传 model：由 resolve_ai_config() 按 `.env` 里的 provider 取默认模型。
        # 原来写死 `DEFAULT_LLM_MODEL = "qwen-plus"`，一旦 `.env` 切成 DeepSeek，
        # 就会拿 qwen 的模型名去打 api.deepseek.com，直接 404 —— 换模型的
        # 时候必须同时改代码，等于配置项形同虚设。
        return SkinAnalysisAgent(api_key=self.api_key)

    def _on_ai_finished(self, ai_result, on_ai_done, on_error):
        """AI 回来：把文本补到已落库的那条记录上。"""
        try:
            if getattr(self, 'current_record_id', None):
                svc.update_ai_content(
                    self.current_record_id,
                    skin_type=(ai_result.skin_type or None),
                    suggestion=(ai_result.suggestion_detail or None),
                )
                _log(f'[Controller] AI 建议已补入 id={self.current_record_id}')
            on_ai_done(ai_result)
        except Exception as e:                                   # noqa: BLE001
            _log(traceback.format_exc())
            on_error(f'补充 AI 建议失败: {e}')

    def _on_ai_error(self, msg, on_error):
        """AI 失败：CV 结果已在库里，只提示 AI 不可用，不丢数据。"""
        _log(f'[Controller] AI 建议失败（CV 结果已保存 id='
             f'{getattr(self, "current_record_id", None)}）: {msg}')
        on_error(f'AI 建议暂不可用（分数已保存）：{msg}')

    # ── 展示用文本（纯 UI 关注点）──
    @staticmethod
    def _format_report(report, quality=None):
        names = {'forehead': '额头', 'right_cheek': '右脸颊',
                 'left_cheek': '左脸颊', 'chin': '下巴'}
        lines = ['面部CV分析报告', f'综合评分: {report.face_score:.1f} / 100', '─' * 30]
        for eng, cn in names.items():
            rr = getattr(report, eng)
            if rr and rr.is_valid:
                mark = '（部分指标计算失败）' if rr.failed_metrics else ''
                lines.append(f'【{cn}】得分: {rr.total_score:.1f}{mark}')
                lines.append(f'  痘痘: {_fmt(rr.acne_score)}  毛孔: {_fmt(rr.pore_score)}  '
                             f'泛红: {_fmt(rr.red_score)}  均匀: {_fmt(rr.even_score)}')
            else:
                lines.append(f'【{cn}】未检测到有效区域')
        if quality and not quality.get('ok', True):
            lines.append('─' * 30)
            lines.append('拍摄质量提示：')
            for v in quality.get('violations', []):
                lines.append(f'  · {v["message"]}')
        return '\n'.join(lines)

    # ── 可选：无 AI 时的规则建议（断网/无 Key）──
    def rule_recommendation(self):
        if not self.current_scores:
            return None
        return recommendation_service.rule_based(
            {k: self.current_scores.get(k) for k in
             ('acne_score', 'pore_score', 'redness_score', 'uniform_score')},
            self.current_scores.get('region_metrics'))


def _fmt(v):
    return '失败' if v is None else f'{v:.0f}'
