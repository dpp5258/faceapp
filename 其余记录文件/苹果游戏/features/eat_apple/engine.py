"""吃苹果游戏状态机 (纯逻辑，无 Qt 依赖)"""
import random
import math
import traceback
from typing import Optional
from .collision import point_to_segment_dist

class GameConfig:
    GAME_WIDTH  = 800
    GAME_HEIGHT = 600
    APPLE_SPEED = 6
    APPLE_SPAWN_RATE = 45       # 每 N 帧生成一个苹果
    APPLE_RADIUS = 40           # 碰撞半径（苹果图片缩放后的近似值）
    MOUTH_THICKNESS = 15        # 嘴巴线段碰撞容差
    INITIAL_LIVES = 3

class GameEngine:
    """游戏核心状态机"""

    def __init__(self):
        try:
            self.reset()
            print("游戏引擎初始化成功")
        except Exception as e:
            error_msg = f"游戏引擎初始化失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            raise

    def reset(self):
        try:
            self.score = 0
            self.lives = GameConfig.INITIAL_LIVES
            self.apples: list[dict] = []
            self.frame_count = 0
            self.game_over = False
            self.last_eaten = False
            print("游戏状态已重置")
        except Exception as e:
            error_msg = f"游戏状态重置失败: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            raise

    def update(self, mouth_left: Optional[tuple], mouth_right: Optional[tuple],
               frame_w: int, frame_h: int):
        """
        每帧调用一次。
        Args:
            mouth_left:  左嘴角 (x, y) 或 None
            mouth_right: 右嘴角 (x, y) 或 None
            frame_w, frame_h: 当前帧尺寸
        Returns:
            dict: {"apples": [...], "last_eaten": bool, "game_over": bool}
        """
        try:
            # 参数验证
            if frame_w <= 0 or frame_h <= 0:
                print(f"警告: 无效的帧尺寸: {frame_w}x{frame_h}")
                return self._state_dict()
            
            # 检查坐标是否有效
            if mouth_left is not None:
                if not isinstance(mouth_left, tuple) or len(mouth_left) != 2:
                    print(f"警告: 无效的左嘴角坐标: {mouth_left}")
                    mouth_left = None
                elif not all(isinstance(coord, (int, float)) for coord in mouth_left):
                    print(f"警告: 左嘴角坐标包含非数字值: {mouth_left}")
                    mouth_left = None
                    
            if mouth_right is not None:
                if not isinstance(mouth_right, tuple) or len(mouth_right) != 2:
                    print(f"警告: 无效的右嘴角坐标: {mouth_right}")
                    mouth_right = None
                elif not all(isinstance(coord, (int, float)) for coord in mouth_right):
                    print(f"警告: 右嘴角坐标包含非数字值: {mouth_right}")
                    mouth_right = None

            self.frame_count += 1
            self.last_eaten = False

            if self.game_over:
                return self._state_dict()

            # ── 生成苹果 ──
            r = GameConfig.APPLE_RADIUS
            if self.frame_count % GameConfig.APPLE_SPAWN_RATE == 0:
                # 确保随机范围有效
                min_x = max(r, 0)
                max_x = min(frame_w - r, frame_w)
                if min_x < max_x:
                    self.apples.append({
                        'x': random.randint(min_x, max_x),
                        'y': -r * 2
                    })
                else:
                    print(f"警告: 苹果生成位置范围无效: min_x={min_x}, max_x={max_x}")

            # ── 移动 + 碰撞 ──
            survivors = []
            for apple in self.apples:
                apple['y'] += GameConfig.APPLE_SPEED

                # 碰撞检测
                eaten = False
                if mouth_left and mouth_right:
                    try:
                        dist = point_to_segment_dist(
                            apple['x'], apple['y'],
                            mouth_left[0], mouth_left[1],
                            mouth_right[0], mouth_right[1]
                        )
                        if dist < GameConfig.APPLE_RADIUS + GameConfig.MOUTH_THICKNESS:
                            self.score += 1
                            self.last_eaten = True
                            eaten = True
                    except Exception as e:
                        print(f"碰撞检测异常: {str(e)}\n{traceback.format_exc()}")

                if not eaten:
                    if apple['y'] > frame_h + r:
                        self.lives -= 1
                    else:
                        survivors.append(apple)
                else:
                    # 苹果被吃掉，增加得分
                    pass

            self.apples = survivors

            if self.lives <= 0:
                self.game_over = True
                print(f"游戏结束! 最终得分: {self.score}")

            return self._state_dict()
        
        except Exception as e:
            error_msg = f"游戏更新异常: {str(e)}\n{traceback.format_exc()}"
            print(error_msg)
            # 发生严重错误时重置游戏
            self.reset()
            return self._state_dict()

    def _state_dict(self) -> dict:
        return {
            "score": self.score,
            "lives": self.lives,
            "apples": list(self.apples),
            "game_over": self.game_over,
            "last_eaten": self.last_eaten,
        }