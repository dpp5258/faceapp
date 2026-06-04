# gui.py
import sys
import os
import cv2
import logging
from datetime import datetime
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QPushButton, QLabel, QComboBox, QTextEdit)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap

from logic import Config, FaceMatcher, CameraWorker, QTextLoggerHandler

class ScreenGuardGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI 屏幕防窥卫士")
        self.resize(800, 600)
        
        # 初始化核心组件
        self.matcher = FaceMatcher(threshold=Config.THRESHOLD)
        self.worker = CameraWorker(self.matcher) 
        
        # 绑定信号
        self.worker.result_signal.connect(self.handle_security_state)
        self.worker.frame_signal.connect(self.update_camera_view) 
        
        # 状态机变量
        self.fail_count = 0
        
        # --- 【新增】配置全局 Logging 并绑定到 GUI ---
        self.logger = logging.getLogger()
        self.logger.setLevel(logging.INFO)
        self.gui_handler = QTextLoggerHandler()
        self.gui_handler.setFormatter(logging.Formatter('%(message)s'))
        self.logger.addHandler(self.gui_handler)
        
        # --- UI 布局 ---
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        control_layout = QHBoxLayout()
        self.user_selector = QComboBox()
        self.user_selector.setMinimumWidth(250)
        self.user_selector.addItems(self.matcher.all_names)
        self.user_selector.currentTextChanged.connect(self.on_user_changed)
        control_layout.addWidget(QLabel("选择监控对象:"))
        control_layout.addWidget(self.user_selector)
        self.btn_toggle = QPushButton("🛡️ 开启防窥监控")
        self.btn_toggle.clicked.connect(self.toggle_monitoring)
        control_layout.addWidget(self.btn_toggle)
        main_layout.addLayout(control_layout)
        
        self.camera_label = QLabel("摄像头预览区", alignment=Qt.AlignmentFlag.AlignCenter)
        self.camera_label.setMaximumSize(640, 480)
        self.camera_label.setStyleSheet("border: 2px solid gray; background-color: #222; color: white;")
        main_layout.addWidget(self.camera_label)
        
        # 【新增】日志显示框
        self.log_text_edit = QTextEdit()
        self.log_text_edit.setReadOnly(True)
        self.log_text_edit.setMaximumHeight(150)
        self.log_text_edit.setStyleSheet("background-color: #1e1e1e; color: #dcdcdc; font-family: Consolas; border: 1px solid gray;")
        main_layout.addWidget(self.log_text_edit)
        
        # 连接自定义信号到界面的追加方法
        self.gui_handler.log_signal.connect(self.log_text_edit.append)
        
        # 全屏高斯模糊遮罩层
        self.blur_mask = QLabel(self)
        self.blur_mask.setGeometry(0, 0, self.width(), self.height())
        self.blur_mask.setStyleSheet("background-color: rgba(255, 255, 255, 200);")
        self.blur_mask.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.blur_mask.setText("⚠️ 检测到多人围观或非本人操作，已隐藏敏感信息")
        self.blur_mask.hide()
        
        if self.matcher.all_names:
            self.matcher.set_active_user(self.matcher.all_names[0])
        QApplication.instance().applicationStateChanged.connect(self.on_app_state_changed)

    # ... update_camera_view, on_user_changed, toggle_monitoring 保持不变 ...
    def update_camera_view(self, frame):
        if frame is None: return
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_frame.shape
        bytes_per_line = ch * w
        q_image = QImage(rgb_frame.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(q_image)
        scaled_pixmap = pixmap.scaled(self.camera_label.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.camera_label.setPixmap(scaled_pixmap)

    def on_user_changed(self, selected_name):
        self.matcher.set_active_user(selected_name)
        self.fail_count = 0
        self.blur_mask.hide()

    def toggle_monitoring(self):
        if self.worker.isRunning():
            self.worker.stop()
            self.btn_toggle.setText("🛡️ 开启防窥监控")
            self.blur_mask.hide()
        else:
            self.worker.start()
            self.btn_toggle.setText("🛑 关闭防窥监控")

    # --- 【重构】使用 logging 替代 print ---
    def handle_security_state(self, result):
        face_count = result["face_count"]
        is_auth = result["is_authorized"]
        similarity = result.get("similarity", 0.0)
        
        if face_count == 0:
            logging.info("👀 人脸检测正常 | 检测中")
        elif face_count >= Config.CROWD_THRESHOLD:
            logging.info(f"👀 人脸检测正常 | 🚨 检测到 {face_count} 人围观")
            self.blur_mask.show()
            self.fail_count = 0
        elif face_count == 1 and is_auth:
            logging.info(f"✅ 属于本人 (相似度: {similarity:.2f}%)")
            self.blur_mask.hide()
            self.fail_count = 0
        elif face_count == 1 and not is_auth:
            self.blur_mask.hide() 
            self.fail_count += 1
            logging.warning(f"❌ 非本人操作 (相似度: {similarity:.2f}%) | 累计失败: {self.fail_count}/{Config.MAX_FAIL_COUNT}")
            if self.fail_count >= Config.MAX_FAIL_COUNT:
                self.trigger_lock_screen()

    def trigger_lock_screen(self):
        logging.critical("🔒 连续识别失败，正在强制锁屏...")
        os.system("rundll32.exe user32.dll,LockWorkStation")
        self.fail_count = 0
        self.worker.stop()
        self.btn_toggle.setText("🛡️ 开启防窥监控")

    def on_app_state_changed(self, state):
        if not self.worker.isRunning() and self.btn_toggle.text() == "🛡️ 开启防窥监控":
            if state == Qt.ApplicationState.ApplicationActive:
                logging.info("💻 检测到系统解锁，正在自动恢复防窥监控...")
                self.toggle_monitoring()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.blur_mask.setGeometry(0, 0, self.width(), self.height())

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = ScreenGuardGUI()
    window.show()
    sys.exit(app.exec())