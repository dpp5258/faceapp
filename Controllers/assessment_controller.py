"""
面部打分控制器 (Assessment Controller)
负责编排 CV分析 → AI建议 → 数据库写入 的完整流程
"""

import os
import sys
import traceback
from datetime import datetime

# 安全打印异常（避免 PyQt + Windows GBK 终端下 print_exc 句柄无效崩溃）
def _log_error(msg):
    try:
        print(msg, file=sys.stderr)
    except (OSError, UnicodeEncodeError, UnicodeDecodeError):
        pass
import numpy as np
import cv2

# 项目根目录
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from PyQt6.QtCore import QObject

from features.skin_analysis.analyzer import get_landmarks, create_face_region_masks, build_analysis_report
from features.skin_analysis.agent import SkinAnalysisAgent
from features.face.encoder import extract_face_encoding
from features.skin_analysis.config import DEFAULT_LLM_MODEL
from models.assessments_model import AssessmentModel
from models.security_logs_model import SecurityLogModel
from models.user_model import UserModel
from Controllers.workers import AIAnalysisWorker


class AssessmentController(QObject):
    """面部打分控制器 — 单次测评的生命周期管理"""

    def __init__(self, user_id, api_key):
        super().__init__()
        self.user_id = user_id
        self.api_key = api_key
        print(f"[Controller] 初始化评估控制器, user_id={user_id}, api_key={'已配置' if api_key else '未配置'}")
        try:
            self.agent = SkinAnalysisAgent(api_key=api_key, model=DEFAULT_LLM_MODEL)
            print(f"[Controller] SkinAnalysisAgent 初始化成功, 模型={DEFAULT_LLM_MODEL}")
        except Exception as e:
            print(f"[Controller] SkinAnalysisAgent 初始化失败: {e}")
            raise
        self.current_report = None     # AnalysisReport
        self.current_image_path = None # 上传后的图片路径

    def run_scoring(self, image_path, gender, on_cv_done, on_ai_chunk, on_ai_done, on_error,
                    extract_feature=True):
        """
        执行完整打分流程（在调用线程中运行CV，AI在Worker线程）

        参数:
            image_path: 图片绝对路径
            gender: 'male' | 'female'
            on_cv_done:  回调(str report_text, AnalysisReport report)
            on_ai_chunk: 回调(str chunk) — AI流式文本
            on_ai_done:  回调(AIAnalysisResult result)
            on_error:    回调(str error_msg)
            extract_feature: 是否同时提取128维人脸特征向量 (默认True)
        """
        print("=" * 50)
        print(f"[Controller] 开始测评流程, 图片={image_path}, 性别={gender}")
        try:
            # ───── 阶段1: 保存图片到 uploads/assessments/ ─────
            print("[Controller] 阶段1: 保存图片...")
            saved_path = self._save_image(image_path)
            self.current_image_path = saved_path
            print(f"[Controller] 图片已保存到: {saved_path}")

            # ───── 阶段2: CV 分析（主线程，<1秒）─────
            print("[Controller] 阶段2: CV分析开始...")
            print(f"[Controller] 读取图片: {image_path}")
            img = cv2.imdecode(np.fromfile(image_path, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                print("[Controller] 错误: 图片读取失败, cv2.imdecode返回None")
                on_error("无法读取图片文件")
                return
            print(f"[Controller] 图片加载成功, 尺寸={img.shape[1]}x{img.shape[0]}, 通道={img.shape[2]}")

            print("[Controller] 初始化MediaPipe FaceLandmarker模型...")
            detector = self._get_face_detector()
            print("[Controller] FaceLandmarker模型加载成功")

            print("[Controller] 开始人脸关键点检测...")
            pts, h, w = get_landmarks(img, detector)
            if pts is None:
                print("[Controller] 未检测到人脸")
                on_error("未检测到人脸，请换一张正脸清晰照片")
                return
            print(f"[Controller] 检测到 {len(pts)} 个人脸关键点")

            print("[Controller] 创建面部区域mask...")
            region_mask = create_face_region_masks(pts, h, w)
            if region_mask is None:
                print("[Controller] 区域mask创建失败")
                on_error("面部区域分割失败")
                return
            print(f"[Controller] 区域mask创建成功, 尺寸={region_mask.shape}")

            print(f"[Controller] 开始皮肤分析 (性别={gender})...")
            report = build_analysis_report(img, region_mask, gender)
            self.current_report = report
            print(f"[Controller] CV分析完成, 面部综合评分={report.face_score:.1f}")

            # 格式化CV报告文本
            cv_text = self._format_report(report)
            on_cv_done(cv_text, report)

            # ───── 阶段2.5: 128维人脸特征提取（主线程，<2秒）─────
            if extract_feature:
                print("[Controller] 阶段2.5: 提取128维人脸特征向量...")
                encoding = extract_face_encoding(img)
                if encoding is not None:
                    feature_str = ",".join(f"{v:.8f}" for v in encoding)
                    try:
                        UserModel.update_face_vector(self.user_id, feature_str)
                        SecurityLogModel.create_log(
                            user_id=self.user_id,
                            log_type='face_feature',
                            details='人脸128维特征向量已更新'
                        )
                        print("[Controller] 特征向量已写入 users.face_vector")
                    except Exception as e:
                        print(f"[Controller] 特征向量写入失败: {e}")
                else:
                    print("[Controller] 特征提取跳过（未检测到人脸或库未安装）")

            # ───── 阶段3: AI 分析（Worker线程，5-30秒）─────
            print("[Controller] 阶段3: 启动AI分析线程...")
            skin_data = report.to_display_dict()
            self.worker = AIAnalysisWorker(skin_data, self.agent)
            self.worker.chunk_ready.connect(on_ai_chunk)
            self.worker.finished.connect(lambda result: self._on_ai_finished(result, on_ai_done, on_error))
            self.worker.error.connect(on_error)
            self.worker.start()
            print("[Controller] AI分析线程已启动, 等待流式响应...")

        except Exception as e:
            _log_error(traceback.format_exc())
            on_error(f"分析过程异常: {str(e)}")

    def _on_ai_finished(self, ai_result, on_ai_done, on_error):
        """AI完成后：写入数据库 + 写日志"""
        print("[Controller] AI分析完成, 开始写入数据库...")
        try:
            report = self.current_report

            # 写入 assessments 表
            print(f"[Controller] 写入assessments表: user_id={self.user_id}, score={report.face_score:.1f}, skin_type={ai_result.skin_type[:30] if ai_result.skin_type else '无'}...")
            AssessmentModel.create_assessment(
                user_id=self.user_id,
                beauty_score=round(report.face_score, 1),
                skin_type=ai_result.skin_type,
                suggestion=ai_result.suggestion_detail,
                image_path=self.current_image_path
            )
            print("[Controller] assessments表写入成功")

            # 写入安全日志
            print("[Controller] 写入security_logs表...")
            SecurityLogModel.create_log(
                user_id=self.user_id,
                log_type='assessment',
                details=f'面部测评: 分数{report.face_score:.1f}, 肤质{ai_result.skin_type}'
            )
            print("[Controller] security_logs表写入成功")

            on_ai_done(ai_result)
            print("=" * 50)

        except Exception as e:
            _log_error(traceback.format_exc())
            on_error(f"保存测评结果失败: {str(e)}")

    def _save_image(self, image_path):
        """复制图片到 uploads/assessments/ 并返回相对路径"""
        upload_dir = os.path.join(BASE_DIR, 'uploads', 'assessments')
        os.makedirs(upload_dir, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        ext = os.path.splitext(image_path)[1] or '.jpg'
        new_name = f'assessments_img_{timestamp}{ext}'
        new_path = os.path.join(upload_dir, new_name)

        print(f"[Controller] 源文件: {image_path}")
        print(f"[Controller] 目标: {new_path}")
        # 读取并写入（处理中文路径）
        img = cv2.imdecode(np.fromfile(image_path, dtype=np.uint8), cv2.IMREAD_COLOR)
        success, encoded = cv2.imencode(ext, img)
        if not success:
            print(f"[Controller] 图片编码失败, 扩展名={ext}")
        encoded.tofile(new_path)

        return os.path.relpath(new_path, BASE_DIR)

    def _get_face_detector(self):
        """延迟初始化 MediaPipe FaceLandmarker（Tasks API，兼容 mediapipe>=0.10.30）

        注意：使用 model_asset_buffer 传内存数据绕开中文路径问题，
        MediaPipe C++ 底层在 Windows 上无法处理含中文的路径。
        """
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions
            from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode

            model_path = os.path.join(BASE_DIR, 'features', 'model_assets', 'face_landmarker.task')
            print(f"[Controller] FaceLandmarker 模型路径: {model_path}")
            print(f"[Controller] 模型文件存在: {os.path.exists(model_path)}")

            # 读取模型到内存（避免中文路径）
            with open(model_path, 'rb') as f:
                model_data = f.read()
            print(f"[Controller] 模型文件已加载到内存: {len(model_data)} bytes")

            options = FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_buffer=model_data),
                running_mode=RunningMode.IMAGE,
                num_faces=1,
                min_face_detection_confidence=0.5,
            )
            detector = FaceLandmarker.create_from_options(options)
            print("[Controller] MediaPipe FaceLandmarker (Tasks API) 加载成功")
            return detector
        except Exception as e:
            print(f"[Controller] MediaPipe FaceLandmarker 加载失败: {e}")
            raise

    def _format_report(self, report):
        """将 AnalysisReport 格式化为显示文本"""
        region_names = {'forehead': '额头', 'right_cheek': '右脸颊',
                        'left_cheek': '左脸颊', 'chin': '下巴'}
        lines = [f"面部CV分析报告", f"综合评分: {report.face_score:.1f} / 100", "─" * 30]
        for eng, cn in region_names.items():
            rr = getattr(report, eng)
            if rr and rr.is_valid:
                lines.append(f"【{cn}】得分: {rr.total_score:.1f}")
                lines.append(f"  痘痘: {rr.acne_score:.0f}  毛孔: {rr.pore_score:.0f}  "
                             f"泛红: {rr.red_score:.0f}  均匀: {rr.even_score:.0f}")
            else:
                lines.append(f"【{cn}】未检测到有效区域")
        return '\n'.join(lines)
