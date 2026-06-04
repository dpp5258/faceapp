"""吃苹果游戏窗口 (PyQt6 QDialog)"""
import traceback
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout, QMessageBox
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap

class GameWindow(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.controller = None
        self._ui_initialized = False
        
        try:
            self.setWindowTitle("🍎 吃苹果游戏")
            self.resize(820, 680)
            self.setModal(True)

            self._build_ui()
            self._start_game()
            self._ui_initialized = True
            print("游戏窗口初始化成功")
        except Exception as e:
            error_msg = f"窗口启动失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            QMessageBox.critical(self, "窗口启动失败", error_msg)
            self.close()

    def _build_ui(self):
        try:
            layout = QVBoxLayout(self)

            # 状态栏
            status_row = QHBoxLayout()
            self.lbl_score = QLabel("🍎 分数: 0")
            self.lbl_score.setStyleSheet("font-size: 18px; font-weight: bold; color: #4CAF50;")
            self.lbl_lives = QLabel("❤️ 命数: 3")
            self.lbl_lives.setStyleSheet("font-size: 18px; font-weight: bold; color: #FF5252;")
            status_row.addWidget(self.lbl_score)
            status_row.addStretch()
            status_row.addWidget(self.lbl_lives)
            layout.addLayout(status_row)

            # 游戏画面
            self.lbl_frame = QLabel()
            self.lbl_frame.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.lbl_frame.setMinimumSize(800, 600)
            self.lbl_frame.setStyleSheet(
                "background-color: #111; border: 2px solid #333; border-radius: 6px;"
            )
            layout.addWidget(self.lbl_frame)

            # 底部按钮
            btn_row = QHBoxLayout()
            btn_row.addStretch()
            self.btn_restart = QPushButton("🔄 重新开始")
            self.btn_restart.clicked.connect(self._on_restart)
            btn_row.addWidget(self.btn_restart)
            self.btn_close = QPushButton("❌ 退出游戏")
            self.btn_close.clicked.connect(self.close)
            btn_row.addWidget(self.btn_close)
            layout.addLayout(btn_row)
            
            print("UI构建成功")
        except Exception as e:
            error_msg = f"UI构建失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            raise Exception(error_msg)

    def _start_game(self):
        try:
            print("正在启动游戏控制器...")
            from Controllers.game_controller import GameController
            self.controller = GameController()
            self.controller.frame_ready.connect(self._on_frame)
            self.controller.game_error.connect(self._on_error)
            self.controller.game_over.connect(self._on_game_over)
            self.controller.start()
            print("游戏控制器启动成功")
        except ImportError as e:
            error_msg = f"控制器导入失败: {str(e)}\n请检查Controllers.game_controller模块是否存在"
            print(error_msg)
            QMessageBox.critical(self, "控制器导入失败", error_msg)
            raise
        except Exception as e:
            error_msg = f"游戏启动失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            QMessageBox.critical(self, "游戏启动失败", error_msg)
            raise

    def _on_frame(self, pixmap: QPixmap, state: dict):
        try:
            if pixmap.isNull():
                print("警告: 接收到空的pixmap")
                return
                
            self.lbl_frame.setPixmap(
                pixmap.scaled(self.lbl_frame.size(), Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
            )
            self.lbl_score.setText(f"🍎 分数: {state['score']}")
            self.lbl_lives.setText(f"❤️ 命数: {state['lives']}")
        except Exception as e:
            print(f"帧渲染异常: {str(e)}\n{traceback.format_exc()}")

    def _on_game_over(self, final_score: int):
        try:
            # 分数可入库（保留扩展点）
            self.btn_restart.setEnabled(True)
            print(f"游戏结束，最终得分: {final_score}")
        except Exception as e:
            print(f"游戏结束处理异常: {str(e)}\n{traceback.format_exc()}")

    def _on_error(self, msg: str):
        try:
            print(f"接收到游戏错误: {msg}")
            QMessageBox.warning(self, "游戏错误", msg)
            self.close()
        except Exception as e:
            print(f"错误处理异常: {str(e)}\n{traceback.format_exc()}")
            self.close()

    def _on_restart(self):
        try:
            print("用户请求重新开始游戏")
            if self.controller:
                self.controller.restart()
                self.btn_restart.setEnabled(False)
        except Exception as e:
            error_msg = f"游戏重启失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            QMessageBox.warning(self, "游戏重启失败", error_msg)

    def keyPressEvent(self, event):
        """键盘控制"""
        try:
            if event.key() == Qt.Key.Key_R:
                self._on_restart()
            elif event.key() == Qt.Key.Key_Escape:
                self.close()
            super().keyPressEvent(event)
        except Exception as e:
            print(f"键盘事件处理异常: {str(e)}\n{traceback.format_exc()}")

    def closeEvent(self, event):
        try:
            print("正在关闭游戏窗口...")
            if hasattr(self, 'controller') and self.controller:
                self.controller.stop()
            print("游戏窗口已关闭")
        except Exception as e:
            print(f"窗口关闭异常: {str(e)}\n{traceback.format_exc()}")
        finally:
            event.accept()
            
    def showEvent(self, event):
        try:
            if not self._ui_initialized:
                print("警告: UI未完全初始化")
            super().showEvent(event)
        except Exception as e:
            print(f"窗口显示异常: {str(e)}\n{traceback.format_exc()}")