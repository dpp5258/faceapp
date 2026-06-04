"""面部打分 CV 独立测试（不含 LLM 建议）— tests/test_face_scoring.py

用法:
  python test_face_scoring.py                       # 默认 test.jpg
  python test_face_scoring.py "D:\图片.jpg"          # 指定图片
"""

import os
import sys
import traceback
import time

# ── 安全打印 ──
def safe_print(msg):
    try:
        print(msg)
    except (OSError, UnicodeEncodeError):
        pass

# ── 项目根目录（tests/ 的父目录）──
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

# ── 参数解析 ──
TEST_IMAGE = os.path.join(BASE_DIR, "test.jpg")
TEST_GENDER = "male"
for arg in sys.argv[1:]:
    if arg.endswith(('.jpg', '.png', '.jpeg', '.bmp')):
        TEST_IMAGE = arg
    elif arg.lower() in ('male', 'female'):
        TEST_GENDER = arg.lower()

print("=" * 50)
print("  面部打分 CV 独立测试")
print("=" * 50)

# ═══════════════════════════════════════════════════
# 阶段 A: 环境检查
# ═══════════════════════════════════════════════════
print("\n[A] 环境检查")
print("-" * 30)

# protobuf
try:
    import google.protobuf
    pb = google.protobuf.__version__
    major = int(pb.split('.')[0])
    tag = "OK" if major < 4 else "WARN (>=4 不兼容 mediapipe)"
    print(f"  protobuf: {pb} [{tag}]")
except Exception as e:
    print(f"  protobuf: 导入失败 - {e}")

# mediapipe
try:
    import mediapipe as mp
    print(f"  mediapipe: {mp.__version__} [OK]")
    # 检查是否有 FaceLandmarker（新 Tasks API）
    try:
        from mediapipe.tasks.python.vision import FaceLandmarker
        print(f"  FaceLandmarker (Tasks API): 可用")
    except ImportError:
        print(f"  FaceLandmarker (Tasks API): 不可用!")
        print(f"  ==> 需要 mediapipe>=0.10.30，当前版本可能过旧")
except Exception as e:
    print(f"  mediapipe: 导入失败 - {e}")

# numpy / cv2
try:
    import numpy as np
    import cv2
    print(f"  numpy: {np.__version__} [OK]")
    print(f"  opencv: {cv2.__version__} [OK]")
except Exception as e:
    print(f"  numpy/cv2 导入失败 - {e}")

# ═══════════════════════════════════════════════════
# 阶段 B: 模型文件检查
# ═══════════════════════════════════════════════════
print("\n[B] 模型文件检查")
print("-" * 30)

MODEL_PATH = os.path.join(BASE_DIR, "features", "model_assets", "face_landmarker.task")
if os.path.exists(MODEL_PATH):
    size_kb = os.path.getsize(MODEL_PATH) / 1024
    print(f"  模型文件: {MODEL_PATH}")
    print(f"  文件大小: {size_kb:.0f} KB [OK]")
else:
    print(f"  模型文件不存在: {MODEL_PATH}")
    print(f"  [FAIL] 请先运行下载脚本或手动放置模型文件")
    sys.exit(1)

# ═══════════════════════════════════════════════════
# 阶段 C: 图片加载
# ═══════════════════════════════════════════════════
print(f"\n[C] 图片加载")
print("-" * 30)

print(f"  图片路径: {TEST_IMAGE}")
if not os.path.exists(TEST_IMAGE):
    print(f"  [FAIL] 文件不存在!")
    sys.exit(1)

file_size = os.path.getsize(TEST_IMAGE) / 1024
print(f"  文件大小: {file_size:.1f} KB")

raw = np.fromfile(TEST_IMAGE, dtype=np.uint8)
img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
if img is None:
    print(f"  [FAIL] 图片解码失败!")
    sys.exit(1)

print(f"  解码成功: {img.shape[1]}x{img.shape[0]}, {img.shape[2]} 通道 [OK]")
print(f"  测试性别: {TEST_GENDER}")

# ═══════════════════════════════════════════════════
# 阶段 D: 人脸关键点检测
# ═══════════════════════════════════════════════════
print(f"\n[D] 人脸关键点检测 (Tasks API)")
print("-" * 30)

from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python.vision import FaceLandmarker, FaceLandmarkerOptions, RunningMode
from features.skin_analysis.analyzer import get_landmarks, create_face_region_masks, build_analysis_report

t0 = time.time()

# 创建 FaceLandmarker（用 buffer 绕开中文路径问题）
print("  加载模型到内存...")
with open(MODEL_PATH, 'rb') as f:
    model_data = f.read()
print(f"  模型大小: {len(model_data)} bytes")

print("  创建 FaceLandmarker...")
options = FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_buffer=model_data),
    running_mode=RunningMode.IMAGE,
    num_faces=1,
    min_face_detection_confidence=0.5,
)
detector = FaceLandmarker.create_from_options(options)
t1 = time.time()
print(f"  FaceLandmarker 创建完成 (耗时 {t1 - t0:.2f}s)")

# 检测关键点
print("  检测人脸关键点...")
pts, h, w = get_landmarks(img, detector)
t2 = time.time()

if pts is None:
    print(f"  [FAIL] 未检测到人脸! 请使用正脸清晰照片")
    detector.close()
    sys.exit(1)

print(f"  [OK] 检测到 {len(pts)} 个关键点 (耗时 {t2 - t1:.2f}s)")
print(f"  图片尺寸: {w}x{h}")

# ═══════════════════════════════════════════════════
# 阶段 E: 区域分割
# ═══════════════════════════════════════════════════
print(f"\n[E] 面部区域分割")
print("-" * 30)

region_mask = create_face_region_masks(pts, h, w)
t3 = time.time()

if region_mask is None:
    print(f"  [FAIL] 区域分割失败!")
    detector.close()
    sys.exit(1)

print(f"  [OK] 区域 mask 创建成功 (耗时 {t3 - t2:.2f}s)")
print(f"  mask 尺寸: {region_mask.shape}")

# 统计各区域像素
region_names = {1: "额头", 2: "右脸颊", 3: "左脸颊", 4: "下巴"}
for val, name in region_names.items():
    pixel_count = int(np.sum(region_mask == val))
    print(f"    {name}: {pixel_count} 像素")

# ═══════════════════════════════════════════════════
# 阶段 F: 皮肤分析
# ═══════════════════════════════════════════════════
print(f"\n[F] 皮肤分析 (性别={TEST_GENDER})")
print("-" * 30)

report = build_analysis_report(img, region_mask, TEST_GENDER)
t4 = time.time()

print(f"  分析完成 (耗时 {t4 - t3:.2f}s)")
print()

# ═══════════════════════════════════════════════════
# 结果汇总
# ═══════════════════════════════════════════════════
print("=" * 50)
print("  分析结果")
print("=" * 50)

region_map = {
    'forehead': '额头',
    'right_cheek': '右脸颊',
    'left_cheek': '左脸颊',
    'chin': '下巴',
}

for eng, cn in region_map.items():
    rr = getattr(report, eng)
    if rr and rr.is_valid:
        print(f"\n  【{cn}】综合得分: {rr.total_score:.1f}")
        print(f"    痘痘: {rr.acne_score:.0f}  |  毛孔: {rr.pore_score:.0f}")
        print(f"    泛红: {rr.red_score:.0f}  |  均匀: {rr.even_score:.0f}")
        print(f"    原始值 — 痘痘:{rr.acne_raw:.1f}  毛孔:{rr.pore_raw:.1f}  泛红:{rr.red_raw:.1f}  均匀:{rr.even_raw:.1f}")
    else:
        print(f"\n  【{cn}】未检测到有效区域")

print(f"\n  ★ 面部综合评分: {report.face_score:.1f} / 100")
print(f"\n  总耗时: {t4 - t0:.2f}s")

# 清理
detector.close()

print("\n" + "=" * 50)
print("  测试完成")
print("=" * 50)
