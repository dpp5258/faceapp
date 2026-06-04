# logic.py
import os
import cv2
import json
import logging
import numpy as np
from datetime import datetime
from PyQt6.QtCore import QThread, pyqtSignal, QObject
import face_recognition
import warnings

warnings.filterwarnings("ignore", message=".*pkg_resources is deprecated.*")

# --- 【新增】跨线程安全的 GUI 日志处理器 ---
class QTextLoggerHandler(logging.Handler, QObject):
    """自定义日志处理器，通过 Qt 信号将日志发送到 GUI"""
    log_signal = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        QObject.__init__(self)
        
    def emit(self, record):
        msg = self.format(record)
        self.log_signal.emit(msg)  # 发射信号而不是直接操作 UI

# --- 原有的 Config 和 FaceMatcher 保持不变 ---
class Config:
    THRESHOLD = 0.5
    CROWD_THRESHOLD = 2
    MAX_FAIL_COUNT = 2
    JSON_PATH = "face_features.json"

class FaceMatcher:
    # ... (FaceMatcher 内部代码完全不变) ...
    def __init__(self, json_path=Config.JSON_PATH, threshold=Config.THRESHOLD):
        self.threshold = threshold
        self.json_path = json_path
        self.all_names = []
        self.encodings_dict = {}
        self.active_encoding = None
        
        if os.path.exists(self.json_path):
            with open(self.json_path, 'r', encoding='utf-8') as f:
                data_list = json.load(f)
                for item in data_list:
                    name = item.get("图片名称", "").split('.')[0]
                    vector = item.get("向量转化后的文本")
                    if vector and name not in self.all_names:
                        self.all_names.append(name)
                        self.encodings_dict[name] = np.array(vector)
                        
    def set_active_user(self, name):
        self.active_encoding = self.encodings_dict.get(name)
        
    def match_frame(self, frame):
        result = {"face_count": 0, "is_authorized": False, "similarity": 0.0}
        if self.active_encoding is None: return result
            
        rgb_frame = frame[:, :, ::-1].copy()
        face_locations = face_recognition.face_locations(rgb_frame)
        result["face_count"] = len(face_locations)
        if len(face_locations) == 0: return result
            
        try:
            face_encodings = face_recognition.face_encodings(rgb_frame, face_locations)
            current_encoding = face_encodings[0]
            matches = face_recognition.compare_faces([self.active_encoding], current_encoding, tolerance=self.threshold)
            face_distances = face_recognition.face_distance([self.active_encoding], current_encoding)
            
            if matches[0]:
                result["is_authorized"] = True
                result["similarity"] = round((1 - face_distances[0]) * 100, 2)
        except Exception as e:
            logging.error(f"❌ 特征提取异常: {e}")
        return result

class CameraWorker(QThread):
    # ... (CameraWorker 保持不变) ...
    frame_signal = pyqtSignal(object) 
    result_signal = pyqtSignal(dict)
    def __init__(self, matcher):
        super().__init__()
        self.matcher = matcher
        self.running = False
    def run(self):
        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FPS, 15)  # 设置帧率为 5 秒 15 帧
        self.running = True
        while self.running:
            ret, frame = cap.read()
            if not ret: break
            self.frame_signal.emit(frame) 
            processed_frame = frame.copy()
            result = self.matcher.match_frame(processed_frame)
            self.result_signal.emit(result)
        cap.release()
    def stop(self):
        self.running = False
        self.wait()