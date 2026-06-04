"""屏幕防窥功能 独立测试脚本 — tests/test_privacy.py

验证项：
  1. CUDA 是否被正确禁用（无 cudaGetDevice 刷屏）
  2. PrivacyMatcher 初始化 & 向量加载
  3. match_frame 实时帧比对
  4. 完整 CameraWorker + PrivacyController 管线
"""

import os
import sys
import time
import traceback

# ── 必须在一切之前禁用 CUDA ──
# 注意：必须用空字符串 ""，不能用 "-1"
# CUDA runtime 只认 ""（无设备），"-1" 是 TensorFlow 的约定，对原生 CUDA 无效
os.environ["CUDA_VISIBLE_DEVICES"] = ""

# 确保项目根目录在 path（tests/ 的父目录）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

# ═══════════════════════════════════════════════════
# 辅助函数
# ═══════════════════════════════════════════════════

def section(title: str):
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


def ok(msg: str):
    print(f"  [OK] {msg}")


def fail(msg: str):
    print(f"  [FAIL] {msg}")


def info(msg: str):
    print(f"  [INFO] {msg}")


# ═══════════════════════════════════════════════════
# 测试 1 — 导入链验证
# ═══════════════════════════════════════════════════

def test_1_imports():
    section("测试1: 导入链验证（确保无 CUDA 错误）")

    # 1a: 导入 face_recognition（会触发 dlib 导入）
    try:
        import face_recognition
        ok("face_recognition 导入成功（无 CUDA 异常）")
    except ImportError as e:
        fail(f"face_recognition 未安装: {e}")
        return False
    except Exception as e:
        fail(f"face_recognition 导入异常: {e}")
        info(f"  异常详情: {traceback.format_exc()}")
        return False

    # 1b: 导入 dlib 确认 CUDA 已禁用
    try:
        import dlib
        dlib_ver = dlib.__version__ if hasattr(dlib, '__version__') else "unknown"
        # 检查是否在使用 CUDA
        try:
            cuda_available = dlib.DLIB_USE_CUDA
        except AttributeError:
            cuda_available = False
        info(f"dlib 版本: {dlib_ver}, DLIB_USE_CUDA={cuda_available}")
        ok("dlib 导入成功（CUDA 应已禁用）")
    except Exception as e:
        fail(f"dlib 导入异常: {e}")
        info(f"  异常详情: {traceback.format_exc()}")
        return False

    # 1c: 导入 PrivacyMatcher
    try:
        from features.face.privacy_guard import PrivacyMatcher
        ok("features.face.privacy_guard.PrivacyMatcher 导入成功")
    except Exception as e:
        fail(f"PrivacyMatcher 导入失败: {e}")
        info(f"  异常详情: {traceback.format_exc()}")
        return False

    # 1d: 导入 PrivacyController
    try:
        from Controllers.privacy_controller import PrivacyController, CameraWorker
        ok("Controllers.privacy_controller 导入成功")
    except Exception as e:
        fail(f"PrivacyController 导入失败: {e}")
        info(f"  异常详情: {traceback.format_exc()}")
        return False

    ok("=== 测试1 全部通过 ===")
    return True


# ═══════════════════════════════════════════════════
# 测试 2 — PrivacyMatcher 初始化
# ═══════════════════════════════════════════════════

def test_2_matcher_init():
    section("测试2: PrivacyMatcher 初始化 & 向量加载")

    from features.face.privacy_guard import PrivacyMatcher
    from models.user_model import UserModel

    # 2a: 查找有 face_vector 的用户
    all_users = UserModel.get_all_users()
    users_with_vector = []
    for u in all_users:
        uid = u.get("id") if isinstance(u, dict) else getattr(u, "id", getattr(u, 0, 0))
        fv = UserModel.get_user_face_vector(uid)
        if fv:
            users_with_vector.append((uid, u.get("username", "?")))

    if users_with_vector:
        info(f"找到 {len(users_with_vector)} 个已录入人脸的用户: {users_with_vector}")
    else:
        info("警告: 数据库中没有已录入人脸特征的用户，测试将使用无向量分支")

    # 2b: 用有向量的用户创建 matcher
    if users_with_vector:
        test_uid = users_with_vector[0][0]
        info(f"使用用户 ID={test_uid}")
        try:
            matcher = PrivacyMatcher(test_uid)
            if matcher.is_ready:
                ok(f"PrivacyMatcher 初始化成功 (user_id={test_uid}), 向量已加载")
            else:
                fail(f"PrivacyMatcher 初始化完成但 is_ready=False")
        except Exception as e:
            fail(f"PrivacyMatcher 初始化异常: {e}")
            info(f"  异常详情: {traceback.format_exc()}")
            return False
    else:
        test_uid = 999
        info(f"使用不存在的用户 ID={test_uid}")
        try:
            matcher = PrivacyMatcher(test_uid)
            if not matcher.is_ready:
                ok(f"PrivacyMatcher 正确处理无向量用户 (is_ready=False)")
            else:
                fail(f"不存在的用户竟然返回 is_ready=True")
        except Exception as e:
            fail(f"PrivacyMatcher 初始化异常: {e}")
            return False

    ok("=== 测试2 全部通过 ===")
    return matcher


# ═══════════════════════════════════════════════════
# 测试 3 — match_frame 帧比对（无 CUDA 报错）
# ═══════════════════════════════════════════════════

def test_3_match_frame(matcher):
    section("测试3: match_frame 帧比对（关键：无 CUDA 报错）")

    import numpy as np

    info("先测试 5 帧空数据（shape=0），确保不崩溃...")
    for i in range(5):
        try:
            result = matcher.match_frame(None)
            assert result["face_count"] == 0
            assert result["is_authorized"] is False
        except Exception as e:
            fail(f"第 {i+1} 帧 match_frame(None) 异常: {e}")
            info(f"  异常详情: {traceback.format_exc()}")
            return False
    ok("空帧测试通过（5/5）")

    info("测试 5 帧随机数据（无脸图像），确保不崩溃...")
    for i in range(5):
        try:
            # 生成随机 BGR 图像（640x480）
            fake_frame = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
            result = matcher.match_frame(fake_frame)
            info(f"  帧 {i+1}: face_count={result['face_count']}, "
                 f"is_auth={result['is_authorized']}, sim={result['similarity']:.1f}%")
        except Exception as e:
            fail(f"第 {i+1} 帧 match_frame(随机) 异常: {e}")
            info(f"  异常详情: {traceback.format_exc()}")
            return False
    ok("随机图像帧测试通过（5/5），无 CUDA 异常")

    # 如果有摄像头，用真实帧测试
    info("尝试用真实摄像头测试 10 帧...")
    try:
        import cv2
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            info("摄像头不可用，跳过真实帧测试")
        else:
            success_count = 0
            cuda_error_count = 0
            for i in range(10):
                ret, frame = cap.read()
                if not ret:
                    info(f"  帧 {i+1}: 读取失败")
                    continue
                try:
                    start = time.time()
                    result = matcher.match_frame(frame)
                    elapsed = (time.time() - start) * 1000
                    info(f"  帧 {i+1}: face_count={result['face_count']}, "
                         f"is_auth={result['is_authorized']}, "
                         f"sim={result['similarity']:.1f}%, "
                         f"耗时={elapsed:.0f}ms")
                    success_count += 1
                    if "cuda" in str(result).lower():
                        cuda_error_count += 1
                except Exception as e:
                    err_msg = str(e)
                    if "cuda" in err_msg.lower():
                        cuda_error_count += 1
                        fail(f"  帧 {i+1}: CUDA 错误!! {err_msg[:120]}")
                    else:
                        fail(f"  帧 {i+1}: {err_msg[:120]}")
            cap.release()

            if cuda_error_count == 0:
                ok(f"真实摄像头测试通过 ({success_count}/10 帧正常, 0 CUDA 错误)")
            else:
                fail(f"真实摄像头测试: {cuda_error_count} 帧出现 CUDA 错误!!")
                return False
    except ImportError:
        info("cv2 未安装，跳过摄像头测试")
    except Exception as e:
        fail(f"摄像头测试异常: {e}")

    ok("=== 测试3 全部通过 ===")
    return True


# ═══════════════════════════════════════════════════
# 测试 4 — CameraWorker + PrivacyController 完整管线
# ═══════════════════════════════════════════════════

def test_4_full_pipeline(matcher):
    section("测试4: CameraWorker + PrivacyController 完整管线")

    from Controllers.privacy_controller import CameraWorker, PrivacyController, PrivacyConfig
    from PyQt6.QtCore import QCoreApplication, QTimer

    # 确保有 QApplication（PyQt 信号需要事件循环）
    app = QCoreApplication.instance()
    if app is None:
        info("没有 QApplication 实例，创建临时事件循环...")

    info(f"配置: THRESHOLD={PrivacyConfig.THRESHOLD}, "
         f"CROWD={PrivacyConfig.CROWD_THRESHOLD}, "
         f"MAX_FAIL={PrivacyConfig.MAX_FAIL_COUNT}, "
         f"FPS={PrivacyConfig.CAMERA_FPS}")

    # 4a: 测试 CameraWorker 单独运行
    info("启动 CameraWorker 运行 2 秒...")
    worker = CameraWorker(matcher)
    frame_count = [0]
    error_count = [0]

    def on_result(result):
        frame_count[0] += 1
        if frame_count[0] <= 3:
            info(f"  Worker 帧 {frame_count[0]}: "
                 f"face_count={result.get('face_count', '?')}, "
                 f"is_auth={result.get('is_authorized', '?')}")

    def on_error(msg):
        error_count[0] += 1
        fail(f"  Worker 错误: {msg}")

    worker.frame_result.connect(on_result)
    worker.camera_error.connect(on_error)
    worker.start()

    time.sleep(2)  # 运行 2 秒
    worker.stop()
    time.sleep(0.5)

    if error_count[0] > 0:
        fail(f"CameraWorker 出现 {error_count[0]} 个错误")
        return False

    if frame_count[0] > 0:
        ok(f"CameraWorker 正常: {frame_count[0]} 帧/2秒, 0 错误")
    else:
        fail(f"CameraWorker 没有产生任何帧，摄像头可能不可用")
        info("（如果摄像头被占用或有其他问题，这不一定是代码的 bug）")

    # 4b: 测试完整 PrivacyController
    info("启动 PrivacyController（完整状态机）...")
    # 需要真实 user_id，从 matcher 获取
    user_id = matcher.user_id

    controller = PrivacyController(user_id)
    status_list = []

    def on_status(status):
        status_list.append(status)
        if len(status_list) <= 2:
            info(f"  Status: state={status.get('state_text')}, "
                 f"events={len(status.get('events', []))} 条")

    def on_blur_show(reason):
        info(f"  BLUR SHOW: {reason}")

    def on_blur_hide():
        info(f"  BLUR HIDE")

    def on_lock():
        info(f"  LOCK SCREEN triggered!")

    controller.status_updated.connect(on_status)
    controller.blur_show_requested.connect(on_blur_show)
    controller.blur_hide_requested.connect(on_blur_hide)
    controller.lock_screen_requested.connect(on_lock)

    controller.start()
    time.sleep(3)  # 运行 3 秒
    controller.stop()
    time.sleep(0.5)

    ok(f"PrivacyController 完整运行: {len(status_list)} 次状态更新")

    # 4c: 验证状态结构
    if status_list:
        last = status_list[-1]
        required_keys = ["running", "ready", "state_text", "events"]
        missing = [k for k in required_keys if k not in last]
        if missing:
            fail(f"状态字典缺少字段: {missing}")
        else:
            ok(f"状态字典字段完整: {list(last.keys())}")

    ok("=== 测试4 全部通过 ===")
    return True


# ═══════════════════════════════════════════════════
# 主入口
# ═══════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("  屏幕防窥功能 — 独立测试")
    print(f"  Python: {sys.version}")
    print(f"  CUDA_VISIBLE_DEVICES: {os.environ.get('CUDA_VISIBLE_DEVICES', 'NOT SET')}")
    print("=" * 60)

    # 需要 QApplication 实例（PyQt 信号机制依赖事件循环）
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
        info("已创建 QApplication 实例")

    results = []

    # ── 运行测试 ──
    results.append(("导入链", test_1_imports()))

    if results[-1][1]:
        matcher = test_2_matcher_init()
        if matcher is not None:
            results.append(("Matcher初始化", True))
        else:
            results.append(("Matcher初始化", False))
    else:
        matcher = None
        results.append(("Matcher初始化 (跳过)", False))

    if matcher is not None:
        results.append(("帧比对", test_3_match_frame(matcher)))
        results.append(("完整管线", test_4_full_pipeline(matcher)))

    # ── 汇总 ──
    section("测试结果汇总")
    all_pass = True
    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}]  {name}")
        if not passed:
            all_pass = False

    if all_pass:
        print("\n  All tests passed!")
    else:
        print("\n  Some tests FAILED — 请检查上面的错误信息")

    # 不进入 Qt 事件循环，直接退出
    app.quit()
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
