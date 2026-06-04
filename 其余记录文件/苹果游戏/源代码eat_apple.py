import cv2
import numpy as np
import math
import random
import os
import sys

# ================= 游戏配置 =================
GAME_WIDTH, GAME_HEIGHT = 800, 600
APPLE_SCALE = 0.3       # 苹果图片缩放比例
APPLE_SPEED = 6
APPLE_SPAWN_RATE = 45
MOUTH_LINE_THICKNESS = 15  # 嘴巴连线的碰撞容差半径
APPLE_IMG_PATH = "assets/images/apple.png"
YUNET_MODEL = "face_detection_yunet_2023mar.onnx"

# ================= 5点关键点提取模块 =================
class FivePointExtractor:
    def __init__(self, yunet_path):
        if not os.path.exists(yunet_path):
            raise FileNotFoundError(f"未找到YuNet模型: {yunet_path}\n请从opencv_zoo下载")
        
        # 初始化 YuNet 检测器 (纯OpenCV DNN)
        self.detector = cv2.FaceDetectorYN.create(
            model=yunet_path,
            config="",
            input_size=(320, 320),
            score_threshold=0.6,
            nms_threshold=0.3,
            top_k=1
        )
        print("✅ YuNet 检测器加载成功 (仅 340KB)")
        
        # TODO: 如果你有标准的5点回归ONNX，在这里用 cv2.dnn.readNet 加载
        # self.landmark_net = cv2.dnn.readNet("facial5points.onnx")

    def get_5_points(self, frame):
        """
        返回 5 个关键点: [左眼, 右眼, 鼻尖, 左嘴角, 右嘴角]
        当前为基于检测框的几何估算兜底方案
        """
        h, w, _ = frame.shape
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(frame)
        
        if faces is None or len(faces) == 0:
            return None
            
        # YuNet 输出格式: [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, ...]
        face = faces[0]
        fx, fy, fw, fh = map(int, face[:4])
        
        # 💡 兜底策略: 根据人脸框比例估算5点位置
        # 如果你接入了真实回归模型，请将下方替换为模型推理结果
        left_eye  = (int(face[4]), int(face[5]))
        right_eye = (int(face[6]), int(face[7]))
        nose_tip  = (int(face[8]), int(face[9]))
        
        # YuNet 原生不输出嘴部，按标准人脸比例估算
        mouth_left  = (fx + int(fw * 0.3), fy + int(fh * 0.75))
        mouth_right = (fx + int(fw * 0.7), fy + int(fh * 0.75))
        
        return [left_eye, right_eye, nose_tip, mouth_left, mouth_right]

# ================= 碰撞检测工具 =================
def point_to_segment_dist(px, py, x1, y1, x2, y2):
    """计算点到线段的最短距离"""
    dx, dy = x2 - x1, y2 - y1
    len_sq = dx*dx + dy*dy
    if len_sq == 0: 
        return math.hypot(px - x1, py - y1)
    t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / len_sq))
    proj_x, proj_y = x1 + t * dx, y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def overlay_png(bg, fg, x, y):
    """
    将带透明通道的PNG图片叠加到背景上
    bg: 背景图像 (BGR)
    fg: 前景PNG图像 (BGRA, 含alpha通道)
    x, y: 前景图像左上角在背景中的位置
    """
    fg_h, fg_w = fg.shape[:2]
    bg_h, bg_w = bg.shape[:2]

    # 计算有效绘制区域（处理边界裁剪）
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(bg_w, x + fg_w), min(bg_h, y + fg_h)

    if x2 <= x1 or y2 <= y1:
        return  # 完全在画面外，无需绘制

    # 对应前景图的裁剪区域
    fx1, fy1 = x1 - x, y1 - y
    fx2, fy2 = fx1 + (x2 - x1), fy1 + (y2 - y1)

    roi = bg[y1:y2, x1:x2]
    fg_crop = fg[fy1:fy2, fx1:fx2]

    if fg.shape[2] == 4:
        # 有 alpha 通道，做透明度混合
        alpha = fg_crop[:, :, 3:4] / 255.0
        blended = (fg_crop[:, :, :3] * alpha + roi * (1 - alpha)).astype(np.uint8)
        bg[y1:y2, x1:x2] = blended
    else:
        # 无 alpha 通道，直接覆盖
        bg[y1:y2, x1:x2] = fg_crop[:, :, :3]


# ================= 主游戏循环 =================
def main():
    try:
        extractor = FivePointExtractor(YUNET_MODEL)
    except FileNotFoundError as e:
        print(f"❌ {e}"); input("按回车退出..."); sys.exit(1)

    # 加载苹果图片
    if not os.path.exists(APPLE_IMG_PATH):
        print(f"❌ 未找到苹果图片: {APPLE_IMG_PATH}"); input("按回车退出..."); sys.exit(1)
    apple_img = cv2.imread(APPLE_IMG_PATH, cv2.IMREAD_UNCHANGED)
    if apple_img is None:
        print(f"❌ 无法读取苹果图片: {APPLE_IMG_PATH}"); input("按回车退出..."); sys.exit(1)
    # 缩放图片
    if APPLE_SCALE != 1.0:
        new_w = int(apple_img.shape[1] * APPLE_SCALE)
        new_h = int(apple_img.shape[0] * APPLE_SCALE)
        apple_img = cv2.resize(apple_img, (new_w, new_h), interpolation=cv2.INTER_AREA)
    apple_img_h, apple_img_w = apple_img.shape[:2]
    # 基于图片尺寸计算碰撞半径（取宽高的一半作为近似圆形碰撞半径）
    apple_radius = max(apple_img_w, apple_img_h) // 2
    print(f"🍎 苹果图片加载成功 ({apple_img_w}x{apple_img_h}), 碰撞半径={apple_radius}")

    cap = cv2.VideoCapture(0)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, GAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, GAME_HEIGHT)

    score, lives, frame_count = 0, 3, 0
    apples = []

    print("🍎 游戏启动！按 'q' 退出")
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret: break
        frame = cv2.flip(frame, 1)
        h, w, _ = frame.shape

        # 1. 获取5点关键点
        kps = extractor.get_5_points(frame)
        mouth_p1, mouth_p2 = None, None
        
        if kps:
            mouth_p1, mouth_p2 = kps[3], kps[4]
            # 绘制嘴巴连线
            cv2.line(frame, mouth_p1, mouth_p2, (0, 255, 0), 3)
            for pt in kps:
                cv2.circle(frame, pt, 3, (0, 0, 255), -1)

        # 2. 苹果生成与移动
        frame_count += 1
        if frame_count % APPLE_SPAWN_RATE == 0:
            apples.append({'x': random.randint(apple_radius, w - apple_radius), 'y': -apple_img_h})

        new_apples = []
        for apple in apples:
            apple['y'] += APPLE_SPEED
            
            # 3. 线段碰撞判定
            eaten = False
            if mouth_p1 and mouth_p2:
                dist = point_to_segment_dist(
                    apple['x'], apple['y'],
                    mouth_p1[0], mouth_p1[1],
                    mouth_p2[0], mouth_p2[1]
                )
                if dist < apple_radius + MOUTH_LINE_THICKNESS:
                    score += 1
                    eaten = True
                    
            if not eaten:
                if apple['y'] > h + apple_radius:
                    lives -= 1
                else:
                    new_apples.append(apple)
                    
            # 绘制苹果
            if not eaten:
                # 图片左上角坐标 = 苹果中心 - 图片宽高的一半
                draw_x = apple['x'] - apple_img_w // 2
                draw_y = apple['y'] - apple_img_h // 2
                overlay_png(frame, apple_img, draw_x, draw_y)
        apples = new_apples

        # 4. UI 渲染
        cv2.putText(frame, f'Score: {score}', (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0,255,0), 2)
        cv2.putText(frame, f'Lives: {lives}', (w-150, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0,0,255), 2)
        
        if lives <= 0:
            cv2.putText(frame, 'GAME OVER', (w//2-150, h//2), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0,0,255), 3)

        cv2.imshow('Apple Catcher - YuNet Lite', frame)
        if cv2.waitKey(1) & 0xFF == ord('q'): break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()