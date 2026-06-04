"""吃苹果游戏控制器 (Controller层)"""
import os
import sys
import cv2
import traceback
import numpy as np
from typing import Optional

from PyQt6.QtCore import QThread, pyqtSignal, QObject
from PyQt6.QtGui import QImage, QPixmap

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 苹果游戏/
sys.path.insert(0, BASE_DIR)

from features.eat_apple import FivePointExtractor, GameEngine, GameRenderer

# ── 资源配置 ──
_MODEL_PATH = os.path.join(BASE_DIR, "face_detection_yunet_2023mar.onnx")
_APPLE_PATH = os.path.join(BASE_DIR, "assets", "images", "apple.png")


def _imread_unicode(filepath: str, flags: int = cv2.IMREAD_UNCHANGED) -> np.ndarray:
    """cv2.imread 不支持中文路径，用 np.fromfile + cv2.imdecode 替代"""
    try:
        with open(filepath, "rb") as f:
            data = np.frombuffer(f.read(), dtype=np.uint8)
        img = cv2.imdecode(data, flags)
        if img is None:
            raise ValueError(f"无法解码图片: {filepath}")
        return img
    except FileNotFoundError:
        raise FileNotFoundError(f"图片文件不存在: {filepath}")
    except Exception as e:
        raise IOError(f"读取图片失败: {filepath}\n{str(e)}")


class GameWorker(QThread):
    """摄像头采集 + 人脸检测 + 游戏逻辑 + 渲染"""

    frame_ready = pyqtSignal(QPixmap, dict)   # (画面, 状态)
    worker_error = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.running = False

    def run(self):
        # ── 初始化 ──
        try:
            print(f"正在加载模型: {_MODEL_PATH}")
            detector = FivePointExtractor(_MODEL_PATH)
            print("模型加载成功")
        except FileNotFoundError as e:
            error_msg = f"模型启动失败: {str(e)}"
            print(error_msg)
            self.worker_error.emit(error_msg)
            return
        except Exception as e:
            error_msg = f"模型加载异常: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            self.worker_error.emit(error_msg)
            return

        try:
            print(f"正在加载苹果图片: {_APPLE_PATH}")
            apple_img = _imread_unicode(_APPLE_PATH, cv2.IMREAD_UNCHANGED)
            if apple_img is None:
                error_msg = f"图片加载失败: 无法读取苹果图片 - {_APPLE_PATH}"
                print(error_msg)
                self.worker_error.emit(error_msg)
                return
            print("苹果图片加载成功")
        except Exception as e:
            error_msg = f"图片加载异常: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            self.worker_error.emit(error_msg)
            return

        try:
            engine = GameEngine()
            renderer = GameRenderer(apple_img)
            print("游戏引擎和渲染器初始化成功")
        except Exception as e:
            error_msg = f"游戏引擎初始化异常: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            self.worker_error.emit(error_msg)
            return

        try:
            print("正在打开摄像头...")
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                error_msg = "摄像头启动失败: 无法打开摄像头设备"
                print(error_msg)
                self.worker_error.emit(error_msg)
                return
            
            # 设置摄像头参数
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 800)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 600)
            print("摄像头启动成功")
        except Exception as e:
            error_msg = f"摄像头初始化异常: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            self.worker_error.emit(error_msg)
            return

        self.running = True
        frame_count = 0

        # ── 主循环 ──
        try:
            while self.running:
                ret, frame = cap.read()
                if not ret:
                    frame_count += 1
                    if frame_count % 30 == 0:  # 每30帧报告一次
                        print("警告: 无法读取摄像头帧")
                    continue
                
                frame_count = 0  # 重置计数器
                frame = cv2.flip(frame, 1)
                h, w = frame.shape[:2]

                try:
                    landmarks = detector.get_5_points(frame)
                    mouth = (landmarks[3], landmarks[4]) if landmarks else (None, None)
                    state = engine.update(mouth[0], mouth[1], w, h)

                    if landmarks and not state["game_over"]:
                        renderer.render(frame, state, landmarks)
                    elif state["game_over"]:
                        renderer.render(frame, state, landmarks)  # 仍绘制 GAME OVER
                    else:
                        # 无人脸时：苹果照常下落，但不绘制关键点
                        renderer.render(frame, state)

                    # BGR → RGB → QPixmap
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    h, w, ch = rgb.shape
                    qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
                    pixmap = QPixmap.fromImage(qimg)

                    self.frame_ready.emit(pixmap, state)
                except Exception as e:
                    print(f"渲染循环异常: {str(e)}\n{traceback.format_exc()}")
                    continue  # 继续运行，而不是终止

        except Exception as e:
            error_msg = f"主循环异常: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            self.worker_error.emit(error_msg)
        finally:
            cap.release()
            print("摄像头已释放")

    def stop(self):
        print("正在停止GameWorker...")
        self.running = False
        self.wait(3000)
        print("GameWorker已停止")


class GameController(QObject):
    """游戏生命周期管理 + 信号桥接"""

    frame_ready = pyqtSignal(QPixmap, dict)
    game_error = pyqtSignal(str)
    game_over = pyqtSignal(int)        # 最终分数

    def __init__(self):
        super().__init__()
        self.worker: Optional[GameWorker] = None
        print("GameController已初始化")

    @property
    def is_running(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def start(self):
        if self.is_running:
            print("游戏已在运行中，跳过启动")
            return
        
        print("正在启动游戏...")
        self.worker = GameWorker()
        self.worker.frame_ready.connect(self._on_frame_ready)
        self.worker.worker_error.connect(self._on_error)
        self.worker.start()

    def stop(self):
        print("正在停止游戏...")
        if self.worker and self.worker.isRunning():
            try:
                self.worker.frame_ready.disconnect(self._on_frame_ready)
                self.worker.worker_error.disconnect(self._on_error)
            except TypeError:
                pass
            self.worker.stop()
            self.worker = None
        print("游戏已停止")

    def restart(self):
        """重新开始游戏"""
        # 通过 stop + start 重新创建 worker（engine 会重置）
        print("正在重新开始游戏...")
        self.stop()
        self.start()

    def _on_frame_ready(self, pixmap: QPixmap, state: dict):
        self.frame_ready.emit(pixmap, state)
        if state.get("game_over"):
            self.game_over.emit(state["score"])

    def _on_error(self, msg: str):
        print(f"游戏发生错误: {msg}")
        self.game_error.emit(msg)
        self.stop()