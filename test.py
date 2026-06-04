"""
完整流水线测试脚本 —— CV人脸检测 + LLM皮肤分析
用法:
  python test.py                      # 只测CV + LLM (用默认图片)
  python test.py "D:\图片.jpg"         # 指定图片
  python test.py --llm-only            # 跳过CV，仅测LLM API
  python test.py --model qwen-max      # 指定LLM模型
"""
import os
import sys
import traceback

# ── 安全打印 ──
def safe_print(msg):
    try:
        print(msg)
    except (OSError, UnicodeEncodeError):
        pass

# ── 参数解析 ──
llm_only = "--llm-only" in sys.argv
test_model = "qwen-plus"
for i, arg in enumerate(sys.argv):
    if arg == "--model" and i + 1 < len(sys.argv):
        test_model = sys.argv[i + 1]

TEST_IMAGE = r"D:\python课设\实验\test.jpg"
for arg in sys.argv[1:]:
    if arg.endswith(('.jpg', '.png', '.jpeg', '.bmp')):
        TEST_IMAGE = arg

print("=" * 50)
print("   AI皮肤检测 —— 完整流水线测试")
print("=" * 50)

# ============================================================
# 阶段A: 环境检查
# ============================================================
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
except Exception as e:
    print(f"  mediapipe: 导入失败 - {e}")

# dashscope
try:
    import dashscope
    print(f"  dashscope: {dashscope.__version__ if hasattr(dashscope, '__version__') else 'installed'} [OK]")
except Exception as e:
    print(f"  dashscope: 导入失败 - {e}")

# dotenv & API Key
api_key = None
try:
    from dotenv import load_dotenv
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    load_dotenv(dotenv_path=env_path, override=True)
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if api_key:
        print(f"  API Key: {api_key[:10]}...{api_key[-4:]} [OK]")
    else:
        print(f"  API Key: 未配置 [FAIL]")
except Exception as e:
    print(f"  dotenv: {e}")


# ============================================================
# 阶段D: face_recognition 128维特征提取测试
# ============================================================
print(f"\n[D] face_recognition 128维特征提取测试")
print("-" * 30)

# 关键：在 import face_recognition 之前禁用 GPU
# 否则 dlib 尝试加载 cudnn.dll 会导致 Windows 上崩溃/卡死
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"

feat_test_img = r"D:\python课设\实验\test.jpg"
try:
    import face_recognition
    print(f"  face_recognition: installed [OK]")
except ImportError as e:
    print(f"  face_recognition: 未安装 [FAIL] — {e}")
    print(f"  请运行: pip install face-recognition")

if "face_recognition" in sys.modules:
    import numpy as np
    import cv2

    if not os.path.exists(feat_test_img):
        print(f"  图片不存在: {feat_test_img}")
    else:
        print(f"  图片: {feat_test_img} ({os.path.getsize(feat_test_img)/1024:.1f} KB)")

        img_bgr = cv2.imdecode(
            np.fromfile(feat_test_img, dtype=np.uint8), cv2.IMREAD_COLOR
        )
        if img_bgr is None:
            print("  [FAIL] 图片解码失败")
        else:
            print(f"  解码: {img_bgr.shape[1]}x{img_bgr.shape[0]}, {img_bgr.shape[2]}通道")
            print("  调用 face_recognition.face_locations()...")
            rgb = np.ascontiguousarray(img_bgr[:, :, ::-1])
            face_locs = face_recognition.face_locations(rgb)
            print(f"  检测到人脸: {len(face_locs)} 张")

            if len(face_locs) == 0:
                print("  [FAIL] 未检测到人脸")
            else:
                print("  face_locations 完成, 进入 face_encodings...")
                print("  (dlib CNN 模型首次调用需加载, 请等待...)")
                sys.stdout.flush()

                # 诊断: 模型路径和 dlib 版本
                try:
                    import face_recognition_models
                    import dlib
                    rec_model = face_recognition_models.face_recognition_model_location()
                    print(f"  dlib 版本: {dlib.__version__}")
                    print(f"  识别模型路径: {rec_model}")
                    print(f"  识别模型存在: {os.path.exists(rec_model)}")
                    if os.path.exists(rec_model):
                        print(f"  识别模型大小: {os.path.getsize(rec_model)/1024/1024:.1f} MB")
                except Exception as diag_e:
                    print(f"  诊断信息获取异常: {diag_e}")

                sys.stdout.flush()
                print("  调用 face_recognition.face_encodings()...")
                sys.stdout.flush()

                try:
                    encodings = face_recognition.face_encodings(rgb, face_locs)
                    print(f"  encoding 调用完成, 返回 {len(encodings)} 个向量")
                except Exception as enc_e:
                    print(f"  [FAIL] face_encodings 异常: {enc_e}")
                    traceback.print_exc()
                    encodings = []

                if len(encodings) == 0:
                    print("  [FAIL] 特征提取结果为空")
                else:
                    vec = encodings[0]
                    print(f"  [OK] 提取成功! 维度={vec.shape[0]}")
                    print(f"  前10维: {vec[:10].tolist()}")
                    print(f"  逗号分隔文本 (128维):")
                    print(",".join(f"{v:.8f}" for v in vec.tolist()))

print("\n" + "=" * 50)
print("  测试完成")
print("=" * 50)
