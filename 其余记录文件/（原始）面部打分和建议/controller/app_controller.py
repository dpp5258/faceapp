"""
控制器层 —— 编排中心
连接 View 信号 ↔ Function 调用 ↔ Worker 线程
拥有 FaceMesh、SkinAnalysisAgent、DataStore 的所有权
"""

import os
import traceback
from datetime import datetime
from typing import Optional

import numpy as np
import cv2
import mediapipe as mp
from PyQt6.QtCore import QObject

from view.main_window import MainWindow
from controller.workers import AIAnalysisWorker
from function.analyzer_core import get_landmarks, create_face_region_masks, build_analysis_report
from function.skin_agent import SkinAnalysisAgent
from function.data_store import DataStore
from function.models import AnalysisReport, AIAnalysisResult


class AppController(QObject):
    """
    中央控制器：
      - 持有 View、FaceMesh、Agent、DataStore 实例
      - 响应 View 信号，编排 CV + AI 分析流程
      - 管理后台线程生命周期
    """

    def __init__(self, api_key: str, data_store_path: str = "skin_records.json"):
        """
        Args:
            api_key: DashScope API Key（由 main.py 从 .env 加载后注入）
            data_store_path: JSON 记录文件路径
        """
        super().__init__()

        # ---- 创建服务实例（Controller 拥有所有权） ----
        try:
            self._face_mesh = mp.solutions.face_mesh.FaceMesh(
                static_image_mode=True,
                max_num_faces=1,
                refine_landmarks=True,
            )
            print("[控制器] ✅ MediaPipe FaceMesh 初始化成功")
        except Exception as e:
            print(f"[控制器] ❌ MediaPipe FaceMesh 初始化失败: {e}")
            traceback.print_exc()
            raise

        try:
            self._agent = SkinAnalysisAgent(api_key=api_key)
            print(f"[控制器] ✅ SkinAnalysisAgent 初始化成功 (模型: {self._agent.model})")
        except Exception as e:
            print(f"[控制器] ❌ SkinAnalysisAgent 初始化失败: {e}")
            traceback.print_exc()
            raise

        try:
            self._data_store = DataStore(data_store_path)
            print(f"[控制器] ✅ DataStore 初始化成功 (路径: {data_store_path})")
        except Exception as e:
            print(f"[控制器] ❌ DataStore 初始化失败: {e}")
            traceback.print_exc()
            raise

        # ---- 创建 View ----
        try:
            self._view = MainWindow()
            print("[控制器] ✅ MainWindow 创建成功")
        except Exception as e:
            print(f"[控制器] ❌ MainWindow 创建失败: {e}")
            traceback.print_exc()
            raise

        # ---- Worker 引用 ----
        self._ai_worker: Optional[AIAnalysisWorker] = None

        # ---- 连接 View 信号 → Controller 槽 ----
        self._view.scoring_requested.connect(self._on_scoring_requested)
        print("[控制器] ✅ 信号-槽连接完成")

    # ======================== 槽：用户点击"开始打分" ========================
    def _on_scoring_requested(self):
        """主流程入口"""
        print("\n" + "=" * 50)
        print("[控制器] 收到打分请求，开始分析流程...")
        try:
            img_path = self._view.get_current_image_path()
            if not img_path or not os.path.exists(img_path):
                print("[控制器] ❌ 图片路径无效或文件不存在")
                self._view.show_error("错误", "请先选择一张有效的照片！")
                return

            gender = self._view.get_gender()
            print(f"[控制器] 图片路径: {img_path}")
            print(f"[控制器] 选择性别: {gender}")
            print(f"[控制器] 文件大小: {os.path.getsize(img_path) / 1024:.1f} KB")
        except Exception as e:
            print(f"[控制器] ❌ 参数获取异常: {e}")
            traceback.print_exc()
            self._view.set_buttons_enabled(True)
            return

        # 1. 归档照片到 uploads/
        try:
            saved = self._save_uploaded_photo(img_path)
            print(f"[控制器] ✅ 照片已归档: {saved}")
        except Exception as e:
            print(f"[控制器] ⚠️ 照片归档失败（不阻断流程）: {e}")

        # 2. 清空显示
        self._view.set_report_text("======= 皮肤检测分析报告 =======\n")
        self._view.clear_ai_suggestion()
        self._view.set_buttons_enabled(False)

        # 3. 读取图片（安全处理中文路径）
        print("[控制器] 正在读取图片...")
        try:
            raw_data = np.fromfile(img_path, dtype=np.uint8)
            img = cv2.imdecode(raw_data, cv2.IMREAD_COLOR)
            if img is None:
                print("[控制器] ❌ cv2.imdecode 返回 None，图片解码失败")
                self._view.set_report_text("[ERROR] 图片读取失败，请检查文件格式。")
                self._view.set_buttons_enabled(True)
                return
            print(f"[控制器] ✅ 图片读取成功，尺寸: {img.shape[1]}x{img.shape[0]}, 通道: {img.shape[2]}")
        except Exception as e:
            print(f"[控制器] ❌ 图片读取异常: {e}")
            traceback.print_exc()
            self._view.set_report_text(f"[ERROR] 图片读取失败: {e}")
            self._view.set_buttons_enabled(True)
            return

        # 4. CV 分析（主线程，<1 秒）
        print("[控制器] 开始 CV 分析...")
        try:
            pts, h, w = get_landmarks(img, self._face_mesh)
        except Exception as e:
            print(f"[控制器] ❌ 人脸关键点检测异常: {e}")
            traceback.print_exc()
            self._view.set_report_text(
                "======= 皮肤检测分析报告 =======\n\n"
                f"[ERROR] 人脸检测异常: {e}\n请确认已安装 mediapipe 并上传清晰正面照。"
            )
            self._view.set_buttons_enabled(True)
            return

        if pts is None:
            print("[控制器] ⚠️ 未检测到人脸")
            self._view.set_report_text(
                "======= 皮肤检测分析报告 =======\n\n"
                "[WARNING] 未检测到人脸，请上传清晰的正面照！"
            )
            self._view.set_buttons_enabled(True)
            return
        print(f"[控制器] ✅ 检测到 {len(pts)} 个人脸关键点")

        try:
            region_mask = create_face_region_masks(pts, h, w)
        except Exception as e:
            print(f"[控制器] ❌ 面部区域分割异常: {e}")
            traceback.print_exc()
            self._view.set_report_text(f"[ERROR] 面部区域分割失败: {e}")
            self._view.set_buttons_enabled(True)
            return

        if region_mask is None:
            print("[控制器] ❌ 区域 mask 为 None")
            self._view.set_report_text("[ERROR] 面部区域分割失败。")
            self._view.set_buttons_enabled(True)
            return
        print(f"[控制器] ✅ 面部区域 mask 创建成功，尺寸: {region_mask.shape}")

        try:
            report = build_analysis_report(img, region_mask, gender=gender)
            print(f"[控制器] ✅ CV 分析完成，面部综合分: {report.face_score}")
        except Exception as e:
            print(f"[控制器] ❌ 皮肤分析报告构建失败: {e}")
            traceback.print_exc()
            self._view.set_report_text(f"[ERROR] 皮肤分析失败: {e}")
            self._view.set_buttons_enabled(True)
            return

        # 5. 展示 CV 报告
        self._view.set_report_text(self._format_report_for_display(report))

        # 6. 启动 AI 后台分析
        print("[控制器] 启动 AI 后台分析线程...")
        try:
            skin_data = report.to_display_dict()
            self._ai_worker = AIAnalysisWorker(skin_data, self._agent)
            self._ai_worker.chunk_ready.connect(self._view.append_ai_chunk)
            self._ai_worker.finished.connect(self._on_ai_finished)
            self._ai_worker.error.connect(self._on_ai_error)
            self._ai_worker.start()
            print("[控制器] ✅ AI 分析线程已启动")
        except Exception as e:
            print(f"[控制器] ❌ AI 分析线程启动失败: {e}")
            traceback.print_exc()
            self._view.append_ai_chunk(f"\n\n[ERROR] AI 分析启动失败: {e}")
            self._view.set_buttons_enabled(True)

    # ======================== 槽：AI 分析完成 ========================
    def _on_ai_finished(self, result: AIAnalysisResult):
        """AI 流式输出结束后触发"""
        print(f"[控制器] ✅ AI 分析完成")
        print(f"[控制器]   皮肤类型: {result.skin_type[:80] if result.skin_type else '(未识别)'}...")
        print(f"[控制器]   核心建议: {result.core_summary[:80] if result.core_summary else '(未识别)'}...")

        # 持久化到 JSON
        try:
            self._data_store.append_record(
                skin_type=result.skin_type,
                core_suggestion=result.core_summary,
            )
            print("[控制器] ✅ 分析结果已保存到 skin_records.json")
        except Exception as e:
            print(f"[控制器] ⚠️ 结果持久化失败: {e}")

        # 通知 View
        self._view.append_ai_completion(
            "\n\n-----------------------------------\n✅ AI 深度分析已完成。"
        )
        self._view.set_buttons_enabled(True)
        print("=" * 50 + "\n")

    # ======================== 错误处理 ========================
    def _on_ai_error(self, error_msg: str):
        """AI 分析异常"""
        print(f"[控制器] ❌ AI 分析异常: {error_msg}")
        self._view.append_ai_chunk(f"\n\n[ERROR] AI 分析异常: {error_msg}")
        self._view.set_buttons_enabled(True)

    # ======================== 内部辅助方法 ========================
    def _save_uploaded_photo(self, img_path: str) -> str:
        """归档照片到 uploads/ 目录，返回保存路径"""
        upload_dir = os.path.join(os.getcwd(), "uploads")

        try:
            os.makedirs(upload_dir, exist_ok=True)
        except OSError as e:
            print(f"[控制器] ⚠️ 无法创建 uploads/ 目录: {e}")
            raise

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.basename(img_path)
        save_path = os.path.join(upload_dir, f"{timestamp}_{filename}")

        try:
            raw_data = np.fromfile(img_path, dtype=np.uint8)
            img = cv2.imdecode(raw_data, cv2.IMREAD_COLOR)
            if img is None:
                print(f"[控制器] ⚠️ 归档时图片解码失败: {img_path}")
                return save_path

            ext = os.path.splitext(save_path)[1]
            if not ext:
                ext = ".jpg"
                save_path += ext

            success, encoded = cv2.imencode(ext, img)
            if not success:
                print(f"[控制器] ⚠️ 图片编码失败，扩展名: {ext}")
                return save_path

            encoded.tofile(save_path)
            return save_path
        except Exception as e:
            print(f"[控制器] ⚠️ 照片归档异常: {e}")
            raise

    def _format_report_for_display(self, report: AnalysisReport) -> str:
        """将 AnalysisReport 格式化为 GUI 展示文本"""
        lines = ["======= 皮肤检测分析报告 ======="]
        region_scores = []

        region_names_cn = {
            'forehead': 'forehead',
            'right_cheek': 'right_cheek',
            'left_cheek': 'left_cheek',
            'chin': 'chin',
        }

        for attr_name in ['forehead', 'right_cheek', 'left_cheek', 'chin']:
            rr = getattr(report, attr_name)
            cn_name = region_names_cn[attr_name]

            if rr is None:
                lines.append(f"\n【{cn_name}】")
                lines.append("  无效: 区域像素不足")
                lines.append("-" * 35)
                continue

            lines.append(f"\n【{cn_name}】")
            lines.append(f"  痘痘(越低越好): {rr.acne_raw}")
            lines.append(f"  毛孔(越低越好): {rr.pore_raw}")
            lines.append(f"  泛红(越低越好): {rr.red_raw}")
            lines.append(f"  均匀(越低越好): {rr.even_raw}")
            lines.append(f"  痘痘评分: {rr.acne_score}")
            lines.append(f"  毛孔评分: {rr.pore_score}")
            lines.append(f"  泛红评分: {rr.red_score}")
            lines.append(f"  均匀评分: {rr.even_score}")
            lines.append(f"  综合皮肤评分: {rr.total_score}")
            lines.append("-" * 35)
            region_scores.append(rr.total_score)

        if len(region_scores) == 4:
            lines.append(f"\n🏆 【整张面部综合评分】: {report.face_score} / 100")

        return "\n".join(lines)

    # ======================== 公开属性 ========================
    @property
    def view(self) -> MainWindow:
        """供 main.py 获取 View 实例以 show()"""
        return self._view
