"""游戏画面渲染器 (纯 OpenCV 绘图，无 Qt 依赖)"""
import cv2
import numpy as np
from .collision import overlay_png
from .engine import GameConfig

class GameRenderer:
    APPLE_SCALE = 0.4  # 苹果图片缩放比例

    def __init__(self, apple_img: np.ndarray):
        """
        Args:
            apple_img: BGRA 格式苹果精灵 (含 alpha 通道)
        """
        # 按比例缩放苹果图片
        new_w = int(apple_img.shape[1] * self.APPLE_SCALE)
        new_h = int(apple_img.shape[0] * self.APPLE_SCALE)
        self.apple_img = cv2.resize(apple_img, (new_w, new_h), interpolation=cv2.INTER_AREA)
        self.apple_w = self.apple_img.shape[1]
        self.apple_h = self.apple_img.shape[0]

    def render(self, frame: np.ndarray, state: dict,
               landmarks: list = None) -> np.ndarray:
        """
        在 frame 上绘制所有游戏元素（原地修改 + 返回）。
        Args:
            frame:     BGR 摄像头帧
            state:     engine.update() 返回的状态字典
            landmarks: 5点列表 或 None
        Returns:
            绘制后的 frame
        """
        h, w = frame.shape[:2]

        # ── 人脸关键点（已隐藏，仅用于碰撞判定）──
        # if landmarks:
        #     mouth_p1, mouth_p2 = landmarks[3], landmarks[4]
        #     cv2.line(frame, mouth_p1, mouth_p2, (0, 255, 0), 3)
        #     for pt in landmarks:
        #         cv2.circle(frame, pt, 3, (0, 0, 255), -1)

        # ── 苹果 ──
        for apple in state["apples"]:
            draw_x = apple['x'] - self.apple_w // 2
            draw_y = apple['y'] - self.apple_h // 2
            overlay_png(frame, self.apple_img, draw_x, draw_y)

        # ── UI 文字 ──
        cv2.putText(frame, f'Score: {state["score"]}', (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv2.putText(frame, f'Lives: {state["lives"]}', (w - 180, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

        if state["game_over"]:
            cv2.putText(frame, 'GAME OVER', (w // 2 - 150, h // 2),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 255), 3)
            cv2.putText(frame, 'Press R to restart / Esc to quit',
                        (w // 2 - 200, h // 2 + 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

        return frame