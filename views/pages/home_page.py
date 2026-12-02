"""
首页组件（普通用户）
功能：面部颜值测评 + 上次测评结果
"""

import os
import cv2
import numpy as np
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QComboBox, QTextEdit, QFileDialog, QMessageBox, QSplitter, QCheckBox
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap

from ..styles.style_manager import apply_global_style


class HomePage(QWidget):
    # 向外部发出测评请求信号（暂未使用，预留）
    scoring_requested = pyqtSignal()

    def __init__(self, user_info=None):
        super().__init__()
        self.user_info = user_info or {}
        self.user_id = self.user_info.get('id', None)
        self.current_image_path = None

        apply_global_style(self)
        self._build_ui()
        self._load_last_assessment()

    # ═══════════════════════════════════════════
    # UI 构建
    # ═══════════════════════════════════════════

    def _build_ui(self):
        main_layout = QVBoxLayout()

        # ──── 上半部分：面部打分交互区 ────
        scoring_group = QFrame()
        scoring_group.setObjectName("card_frame")
        scoring_layout = QHBoxLayout(scoring_group)

        # 左侧：图片 + 控制
        left_panel = QVBoxLayout()
        left_panel.setAlignment(Qt.AlignmentFlag.AlignTop)

        self.image_label = QLabel("请选择图片或拍照")
        self.image_label.setObjectName("card_frame")
        self.image_label.setFixedSize(400, 400)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background-color: #1E1E2E; border: 2px dashed #9368E9; color: #888;")
        left_panel.addWidget(self.image_label)

        # 性别选择
        gender_row = QHBoxLayout()
        gender_row.addWidget(QLabel("性别:"))
        self.gender_combo = QComboBox()
        self.gender_combo.addItems(["female", "male"])
        self.gender_combo.setCurrentText("female")
        gender_row.addWidget(self.gender_combo)
        left_panel.addLayout(gender_row)

        # 特征提取复选框
        self.feature_checkbox = QCheckBox("同时提取人脸特征向量")
        self.feature_checkbox.setChecked(True)
        self.feature_checkbox.setToolTip("使用128维特征向量记录您的面部特征，可用于后续人脸识别")
        left_panel.addWidget(self.feature_checkbox)

        # 按钮行
        btn_row = QHBoxLayout()
        self.btn_select = QPushButton("选择图片")
        self.btn_select.clicked.connect(self._on_select_image)
        self.btn_camera = QPushButton("拍照")
        self.btn_camera.clicked.connect(self._on_capture_camera)
        btn_row.addWidget(self.btn_select)
        btn_row.addWidget(self.btn_camera)
        left_panel.addLayout(btn_row)

        self.btn_score = QPushButton("开始测评")
        self.btn_score.setObjectName("success_btn")
        self.btn_score.clicked.connect(self._on_start_scoring)
        left_panel.addWidget(self.btn_score)

        scoring_layout.addLayout(left_panel)

        # 右侧：结果显示（QSplitter）
        right_splitter = QSplitter(Qt.Orientation.Vertical)

        # CV报告
        self.cv_report = QTextEdit()
        self.cv_report.setReadOnly(True)
        self.cv_report.setPlaceholderText("CV分析报告将显示在这里...")
        right_splitter.addWidget(self.cv_report)

        # AI建议（流式显示）
        self.ai_suggestion = QTextEdit()
        self.ai_suggestion.setReadOnly(True)
        self.ai_suggestion.setPlaceholderText("AI护肤建议将在这里流式显示...")
        right_splitter.addWidget(self.ai_suggestion)

        right_splitter.setStretchFactor(0, 1)
        right_splitter.setStretchFactor(1, 2)

        scoring_layout.addWidget(right_splitter)
        main_layout.addWidget(scoring_group)

        # ──── 下半部分：上次测评结果 ────
        self.last_result_card = QFrame()
        self.last_result_card.setObjectName("card_frame")
        last_layout = QHBoxLayout(self.last_result_card)
        last_layout.addWidget(QLabel("上次测评结果"))
        self.last_score_label = QLabel("颜值分: --")
        self.last_skin_label = QLabel("肤质: --")
        self.last_time_label = QLabel("时间: --")
        last_layout.addWidget(self.last_score_label)
        last_layout.addWidget(self.last_skin_label)
        last_layout.addWidget(self.last_time_label)
        last_layout.addStretch()
        main_layout.addWidget(self.last_result_card)

        self.setLayout(main_layout)

    # ═══════════════════════════════════════════
    # 交互逻辑
    # ═══════════════════════════════════════════

    def _on_select_image(self):
        """本地文件选择"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择人脸图片", "",
            "图片文件 (*.png *.jpg *.jpeg *.bmp);;所有文件 (*)"
        )
        if file_path:
            file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
            print(f"[HomePage] 用户选择图片: {file_path} ({file_size / 1024:.1f} KB)")
            self._display_image(file_path)

    def _on_capture_camera(self):
        """调用摄像头拍摄一帧"""
        print("[HomePage] 尝试打开摄像头...")
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("[HomePage] 摄像头打开失败")
            QMessageBox.warning(self, "错误", "无法打开摄像头")
            return

        print("[HomePage] 摄像头已打开, 等待用户确认拍照...")
        # 提示用户
        QMessageBox.information(self, "拍照", "摄像头已打开，请摆好姿势后点击确定")

        ret, frame = cap.read()
        cap.release()

        if not ret:
            print("[HomePage] 摄像头拍摄失败 (ret=False)")
            QMessageBox.warning(self, "错误", "拍摄失败")
            return

        print(f"[HomePage] 摄像头拍摄成功, 尺寸={frame.shape[1]}x{frame.shape[0]}")
        # 保存到临时文件
        import tempfile
        temp_path = os.path.join(tempfile.gettempdir(), "camera_capture.jpg")
        cv2.imencode('.jpg', frame)[1].tofile(temp_path)
        self._display_image(temp_path)

    def _display_image(self, file_path):
        """在左侧面板显示图片"""
        pixmap = QPixmap(file_path)
        if pixmap.isNull():
            print(f"[HomePage] 图片加载失败: {file_path}")
            QMessageBox.warning(self, "错误", "无法加载图片")
            return
        print(f"[HomePage] 图片加载成功: {file_path}, 原始尺寸={pixmap.width()}x{pixmap.height()}")
        scaled = pixmap.scaled(400, 400, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(scaled)
        self.image_label.setStyleSheet("background-color: transparent; border: none;")
        self.current_image_path = file_path

    def _on_start_scoring(self):
        """触发测评流程"""
        print(f"[HomePage] 用户点击开始测评, image={self.current_image_path}, user_id={self.user_id}")

        if not self.current_image_path:
            print("[HomePage] 未选择图片, 中止")
            QMessageBox.warning(self, "提示", "请先选择图片或拍照")
            return

        if not self.user_id:
            print("[HomePage] user_id缺失, 中止")
            QMessageBox.warning(self, "错误", "用户信息缺失，请重新登录")
            return

        # 获取 API Key
        api_key = os.getenv("DASHSCOPE_API_KEY")
        if not api_key:
            print("[HomePage] DASHSCOPE_API_KEY未配置, 中止")
            QMessageBox.critical(self, "错误", "未配置 AI API Key，请检查 .env 文件")
            return
        print("[HomePage] API Key已加载")

        # 清空旧结果
        print("[HomePage] 清空旧结果, 禁用按钮")
        self.cv_report.clear()
        self.ai_suggestion.clear()
        self.set_buttons_enabled(False)

        # 创建 Controller 并执行
        from Controllers.assessment_controller import AssessmentController
        self.controller = AssessmentController(self.user_id, api_key)

        gender = self.gender_combo.currentText()
        extract_feat = self.feature_checkbox.isChecked()
        print(f"[HomePage] 创建AssessmentController, 开始run_scoring (gender={gender}, extract_feature={extract_feat})")
        self.controller.run_scoring(
            image_path=self.current_image_path,
            gender=gender,
            on_cv_done=self._on_cv_done,
            on_ai_chunk=self._on_ai_chunk,
            on_ai_done=self._on_ai_done,
            on_error=self._on_scoring_error,
            extract_feature=extract_feat
        )

    def _on_cv_done(self, report_text, report):
        """CV分析完成"""
        print(f"[HomePage] CV分析回调, 综合评分={report.face_score:.1f}")
        self.cv_report.setPlainText(report_text)

    def _on_ai_chunk(self, chunk):
        """AI流式文本"""
        cursor = self.ai_suggestion.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(chunk)
        self.ai_suggestion.ensureCursorVisible()

    def _on_ai_done(self, ai_result):
        """AI分析完成"""
        print(f"[HomePage] AI分析回调, skin_type={ai_result.skin_type[:40] if ai_result.skin_type else '无'}...")
        self.set_buttons_enabled(True)
        self._load_last_assessment()  # 刷新上次测评结果

    def _on_scoring_error(self, error_msg):
        """测评出错"""
        print(f"[HomePage] 测评出错: {error_msg}")
        self.set_buttons_enabled(True)
        self.ai_suggestion.append(f"\n错误: {error_msg}")

    # ═══════════════════════════════════════════
    # 数据加载
    # ═══════════════════════════════════════════

    def _load_last_assessment(self):
        """从数据库加载用户最新一条测评记录"""
        if not self.user_id:
            return

        try:
            from models.assessments_model import AssessmentModel
            record = AssessmentModel.get_latest_assessment_by_user(self.user_id)
            if record:
                # 按**字段名**读取（旧代码用 record[2]/[3]/[6] 位置索引，
                # 列顺序一变就串位：新库上曾显示"肤质：40.0"并把时间字段当浮点切片）
                score = record['skin_score'] if record['skin_score'] is not None \
                    else record['beauty_score']
                skin_type = record['skin_type'] or '暂无'
                created = record['create_time']
                self.last_score_label.setText(f"颜值分: {score if score is not None else '暂无'}")
                self.last_skin_label.setText(f"肤质: {skin_type}")
                self.last_time_label.setText(f"时间: {str(created)[:19] if created else '--'}")
            else:
                self.last_score_label.setText("颜值分: 暂无")
                self.last_skin_label.setText("肤质: 暂无")
                self.last_time_label.setText("时间: --")
        except Exception as e:
            print(f"[WARN] 加载上次测评失败: {e}")

    # ═══════════════════════════════════════════
    # UI 状态控制
    # ═══════════════════════════════════════════

    def set_buttons_enabled(self, enabled):
        self.btn_select.setEnabled(enabled)
        self.btn_camera.setEnabled(enabled)
        self.btn_score.setEnabled(enabled)
        self.feature_checkbox.setEnabled(enabled)
