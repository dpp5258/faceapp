"""
屏幕防窥控制器 (Privacy Controller)

CameraWorker:  后台线程 — 摄像头采帧 + 调用 PrivacyMatcher 比对
PrivacyController: 生命周期管理 + 状态机 + 信号桥接
                   上连 MainWindow（模糊遮罩/锁屏）
                   下连 FunPage（状态仪表盘更新）
"""

import os
import sys
import time
from datetime import datetime
from typing import Optional

import cv2
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QObject
from PyQt6.QtWidgets import QApplication

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from features.face.privacy_guard import PrivacyMatcher


# ═══════════════════════════════════════════
# 配置常量
# ═══════════════════════════════════════════

class PrivacyConfig:
    THRESHOLD = 0.5            # face_recognition 默认容差
    CROWD_THRESHOLD = 2        # ≥2 人视为围观
    MAX_FAIL_COUNT = 3         # 连续失败次数上限
    CAMERA_FPS = 15            # 摄像头采样帧率
    MAX_EVENT_LOG = 5          # 事件日志最大条数


# ═══════════════════════════════════════════
# 摄像头后台线程
# ═══════════════════════════════════════════

class CameraWorker(QThread):
    """摄像头采集线程 — 循环采帧 + 调用 PrivacyMatcher 比对"""

    frame_result = pyqtSignal(dict)     # 每帧比对结果
    camera_error = pyqtSignal(str)      # 摄像头异常

    def __init__(self, matcher: PrivacyMatcher):
        super().__init__()
        self.matcher = matcher
        self.running = False

    def run(self):
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            self.camera_error.emit("无法打开摄像头，请检查设备是否被占用")
            return

        cap.set(cv2.CAP_PROP_FPS, PrivacyConfig.CAMERA_FPS)
        self.running = True

        while self.running:
            ret, frame = cap.read()
            if not ret:
                continue

            result = self.matcher.match_frame(frame)
            self.frame_result.emit(result)

        cap.release()

    def stop(self):
        """安全停止线程"""
        self.running = False
        self.wait(3000)  # 最多等 3 秒


# ═══════════════════════════════════════════
# 防窥控制器（状态机 + 信号中枢）
# ═══════════════════════════════════════════

class PrivacyController(QObject):
    """
    防窥控制器 — 生命周期管理 + 状态机 + 信号桥接。
    """

    # ── 发给 MainWindow 的指令 ──
    blur_show_requested = pyqtSignal(str)    # 显示遮罩（原因文字）
    blur_hide_requested = pyqtSignal()       # 隐藏遮罩
    lock_screen_requested = pyqtSignal()     # 强制锁屏

    # ── 发给 FunPage 的状态快照 ──
    status_updated = pyqtSignal(dict)
    # {
    #     "running": bool,
    #     "ready": bool,
    #     "face_count": int,
    #     "is_authorized": bool,
    #     "similarity": float,
    #     "state_text": str,
    #     "events": [str, ...]
    # }

    def __init__(self, user_id: int):
        super().__init__()
        self.user_id = user_id
        self.matcher = PrivacyMatcher(user_id)
        self.worker: Optional[CameraWorker] = None
        self.fail_count = 0
        self.event_log: list[str] = []
        self._last_state = "stopped"
        self._should_resume = False  # 锁屏自动恢复标记

        # 监听系统解锁事件，自动恢复监控
        app = QApplication.instance()
        if app:
            app.applicationStateChanged.connect(self._on_app_state_changed)

    # ── 生命周期 ──

    @property
    def is_ready(self) -> bool:
        """授权用户向量是否可用"""
        return self.matcher.is_ready

    @property
    def is_running(self) -> bool:
        return self.worker is not None and self.worker.isRunning()

    def start(self):
        """启动防窥监控"""
        if not self.matcher.is_ready:
            print("[PrivacyController] 授权向量不可用，无法启动")
            return

        if self.is_running:
            return

        self.worker = CameraWorker(self.matcher)
        self.worker.frame_result.connect(self._on_frame_result)
        self.worker.camera_error.connect(self._on_camera_error)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.start()

        self.fail_count = 0
        self._add_event("🟢 监控已启动")
        self._emit_status()

    def stop(self, auto_resume: bool = False):
        """停止防窥监控

        Args:
            auto_resume: True=锁屏触发，解锁后自动恢复；False=用户手动关闭
        """
        self._should_resume = auto_resume

        if self.worker and self.worker.isRunning():
            self.worker.frame_result.disconnect(self._on_frame_result)
            try:
                self.worker.camera_error.disconnect(self._on_camera_error)
            except TypeError:
                pass
            self.worker.stop()
            self.worker = None

        self.fail_count = 0
        self.blur_hide_requested.emit()

        if not auto_resume:
            self._add_event("⚪ 监控已停止")

        self._emit_status()

    # ── 状态机核心 ──

    def _on_frame_result(self, result: dict):
        """
        根据比对结果驱动状态机:
          face_count >= 2  → 🚨 围观 → 模糊遮罩
          face_count == 1 + 本人    → ✅ 正常
          face_count == 1 + 陌生人  → ❌ 累计失败
          face_count == 0           → 忽略（可能只是暂时离开）
        """
        face_count = result["face_count"]
        is_auth = result["is_authorized"]
        similarity = result.get("similarity", 0.0)

        if face_count >= PrivacyConfig.CROWD_THRESHOLD:
            # 多人围观 → 立即模糊
            self.blur_show_requested.emit(f"⚠️ 检测到 {face_count} 人围观，屏幕已隐藏")
            self.fail_count = 0
            self._add_event(f"🚨 检测到 {face_count} 人围观")

        elif face_count == 1 and is_auth:
            # 本人 → 正常，清除遮罩和计数
            self.blur_hide_requested.emit()
            self.fail_count = 0
            # 每 30 帧左右记录一次（避免日志刷屏）
            if not self._last_state.startswith("auth"):
                self._add_event(f"✅ 本人 (相似度 {similarity:.0f}%)")
            self._last_state = f"auth_{int(time.time() / 30)}"

        elif face_count == 1 and not is_auth:
            # 陌生人 → 累计失败
            self.fail_count += 1
            self._add_event(f"❌ 陌生人 (相似度 {similarity:.0f}%) [{self.fail_count}/{PrivacyConfig.MAX_FAIL_COUNT}]")

            if self.fail_count >= PrivacyConfig.MAX_FAIL_COUNT:
                self._add_event("🔒 连续识别失败，触发锁屏")
                self.lock_screen_requested.emit()
                self._do_lock_screen()

        elif face_count == 0:
            # 无人脸 → 可能是暂时离开，不清除遮罩也不累计
            pass

        self._emit_status()

    def _on_camera_error(self, error_msg: str):
        """摄像头异常处理"""
        self._add_event(f"⚠️ {error_msg}")
        self._emit_status()
        self.stop()

    def _on_worker_finished(self):
        """Worker 线程结束后的清理"""
        self._emit_status()

    def _on_app_state_changed(self, state: Qt.ApplicationState):
        """监听系统锁屏/解锁事件，自动恢复监控"""
        if state == Qt.ApplicationState.ApplicationActive and self._should_resume:
            self._should_resume = False
            self._add_event("💻 系统已解锁，自动恢复监控")
            self.start()

    def _do_lock_screen(self):
        """执行系统锁屏 + 记录安全日志"""
        try:
            from models.security_logs_model import SecurityLogModel
            SecurityLogModel.create_log(
                user_id=self.user_id,
                log_type='privacy_lock',
                details=f'防窥系统触发自动锁屏（连续识别失败 {PrivacyConfig.MAX_FAIL_COUNT} 次）'
            )
        except Exception as e:
            print(f"[PrivacyController] 安全日志写入失败: {e}")

        try:
            import ctypes
            ctypes.windll.user32.LockWorkStation()
        except Exception:
            pass
        self.fail_count = 0
        self._add_event("🔒 锁屏（解锁后自动恢复）")
        self.stop(auto_resume=True)

    # ── 事件日志 ──

    def _add_event(self, msg: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.event_log.insert(0, f"{timestamp}  {msg}")
        if len(self.event_log) > PrivacyConfig.MAX_EVENT_LOG:
            self.event_log.pop()

    # ── 状态广播 ──

    def _emit_status(self):
        if self._should_resume:
            state_text = "🔒 锁屏中（解锁后自动恢复）"
        elif self.is_running:
            if not self.event_log:
                state_text = "🟢 监控中"
            elif "🚨" in self.event_log[0]:
                state_text = "🚨 警告"
            elif "❌" in self.event_log[0]:
                state_text = "⚠️ 可疑"
            else:
                state_text = "🟢 监控中"
        else:
            state_text = "⚪ 已停止"

        self.status_updated.emit({
            "running": self.is_running,
            "ready": self.is_ready,
            "state_text": state_text,
            "events": list(self.event_log),
        })
