"""YuNet 5点人脸关键点检测器 (纯逻辑，无 Qt 依赖)"""
import os
import cv2
import numpy as np
import shutil
import atexit
import traceback

# 找到一个纯 ASCII 的临时目录（避免 OpenCV ONNX 读取器的中文路径 bug）
def _ascii_temp_dir():
    """返回一个确保纯ASCII的临时目录路径"""
    # 优先使用 C:\Windows\Temp（系统目录，保证ASCII）
    windir = os.environ.get('SystemRoot', r'C:\Windows')
    candidate = os.path.join(windir, 'Temp')
    if os.path.isdir(candidate):
        try:
            candidate.encode('ascii')
            return candidate
        except UnicodeEncodeError:
            pass
    # 回退：尝试常见的纯ASCII路径
    for d in [r'C:\Temp', r'C:\tmp']:
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except OSError:
            pass
    raise RuntimeError("无法找到纯ASCII临时目录")


class FivePointExtractor:
    def __init__(self, model_path: str):
        print(f"正在加载YuNet模型: {model_path}")
        if not os.path.exists(model_path):
            error_msg = f"模型文件不存在: {model_path}"
            print(error_msg)
            raise FileNotFoundError(error_msg)

        # OpenCV ONNX 读取器不支持含中文/非ASCII的路径，
        # 检测到后将模型复制到纯ASCII临时目录再加载
        self._tmp_model_path = None
        load_path = model_path
        try:
            model_path.encode('ascii')
        except UnicodeEncodeError:
            tmp_dir = _ascii_temp_dir()
            self._tmp_model_path = os.path.join(
                tmp_dir, f"yunet_{os.getpid()}.onnx"
            )
            print(f"检测到中文路径，复制模型到: {self._tmp_model_path}")
            shutil.copy2(model_path, self._tmp_model_path)
            load_path = self._tmp_model_path
            atexit.register(self._cleanup_temp)

        try:
            self.detector = cv2.FaceDetectorYN.create(
                model=load_path,
                config="",
                input_size=(320, 320),
                score_threshold=0.6,
                nms_threshold=0.3,
                top_k=1
            )
            print("YuNet模型加载成功")
        except Exception as e:
            self._cleanup_temp()
            error_msg = f"模型启动失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            raise Exception(error_msg)

    def _cleanup_temp(self):
        """清理临时模型文件"""
        if self._tmp_model_path and os.path.exists(self._tmp_model_path):
            try:
                os.remove(self._tmp_model_path)
            except OSError:
                pass

    def get_5_points(self, frame: np.ndarray):
        """返回 [左眼, 右眼, 鼻尖, 左嘴角, 右嘴角] 或 None"""
        try:
            if frame is None:
                print("警告: 输入帧为空")
                return None
            
            h, w, _ = frame.shape
            if h <= 0 or w <= 0:
                print(f"警告: 无效的帧尺寸: {w}x{h}")
                return None
                
            self.detector.setInputSize((w, h))
            _, faces = self.detector.detect(frame)
            
            if faces is None or len(faces) == 0:
                # 没有检测到人脸，这不是错误，只是没有返回值
                return None
                
            face = faces[0]
            fx, fy, fw, fh = map(int, face[:4])
            left_eye  = (int(face[4]), int(face[5]))
            right_eye = (int(face[6]), int(face[7]))
            nose_tip  = (int(face[8]), int(face[9]))
            mouth_left  = (fx + int(fw * 0.3), fy + int(fh * 0.75))
            mouth_right = (fx + int(fw * 0.7), fy + int(fh * 0.75))
            return [left_eye, right_eye, nose_tip, mouth_left, mouth_right]
            
        except cv2.error as e:
            print(f"OpenCV错误: {str(e)}")
            return None
        except Exception as e:
            print(f"人脸检测异常: {str(e)}\n{traceback.format_exc()}")
            return None