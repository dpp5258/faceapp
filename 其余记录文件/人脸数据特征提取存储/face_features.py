import os
import json
import cv2
import face_recognition
from datetime import datetime
import warnings

# --- 新增的修复代码 ---
# 1. 忽略 pkg_resources 的弃用警告
warnings.filterwarnings("ignore", message=".*pkg_resources is deprecated.*")
# 2. 强制 dlib 使用 CPU 模式，解决 cudnn.dll 缺失问题
os.environ['CUDA_VISIBLE_DEVICES'] = '-1'
# --- 代码新增结束 ---

# 保持你原有的函数定义和主程序逻辑不变 ...
def extract_face_feature_to_json(image_name, input_folder="uploads", output_file="face_features.json"):
    """
    提取指定图片的人脸128维特征，并以文本格式存入JSON文件。
    """
    # 2. 设置环境变量，强制 dlib 使用纯 CPU 模式 (解决 DLL 加载失败的核心步骤)
    os.environ['CUDA_VISIBLE_DEVICES'] = '-1'

    # 3. 检查并加载 face_recognition 底层模型
    try:
        _ = face_recognition.face_encodings
        print("✅ 人脸识别模型加载成功 (当前模式: CPU)。")
    except Exception as e:
        print(f"❌ 模型加载失败: {e}")
        return

    # 4. 构建图片完整路径并检查文件是否存在
    image_path = os.path.join(input_folder, image_name)
    if not os.path.exists(image_path):
        print(f"❌ 图片加载失败: 找不到文件 '{image_path}'，请检查路径和文件名是否正确。")
        return

    # 5. 使用 OpenCV 读取图片
    image = cv2.imread(image_path)
    if image is None:
        print(f"❌ 图片加载失败: 无法读取 '{image_name}'，文件可能已损坏或格式不支持。")
        return
    
    rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

    # 6. 识别图片并提取128维特征向量
    try:
        # 检测人脸位置
        face_locations = face_recognition.face_locations(rgb_image)
        
        if len(face_locations) == 0:
            print(f"⚠️ 识别失败: 在图片 '{image_name}' 中未检测到任何人脸。")
            return
        elif len(face_locations) > 1:
            print(f"⚠️ 提示: 在图片 '{image_name}' 中检测到 {len(face_locations)} 张人脸，将默认提取第一张人脸的特征。")
        
        # 提取人脸特征编码 (128维向量)
        face_encodings = face_recognition.face_encodings(rgb_image, face_locations)
        
        if len(face_encodings) == 0:
            print(f"❌ 提取失败: 无法从检测到的人脸中提取特征向量。")
            return
            
        feature_vector = face_encodings[0].tolist()
        print(f"✅ 成功提取到128维特征向量，前5个数值为: {feature_vector[:5]}...")

    except Exception as e:
        print(f"❌ 特征提取过程中发生未知错误: {e}")
        return

    # 7. 封装数据并写入 JSON 文件
    result_data = {
        "图片名称": image_name,
        "向量转化后的文本": feature_vector,
        "当前时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    try:
        existing_data = []
        if os.path.exists(output_file):
            with open(output_file, 'r', encoding='utf-8') as f:
                try:
                    existing_data = json.load(f)
                    if not isinstance(existing_data, list):
                        existing_data = [existing_data]
                except json.JSONDecodeError:
                    print("⚠️ 原有JSON文件格式异常，将创建新文件。")
        
        existing_data.append(result_data)

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(existing_data, f, ensure_ascii=False, indent=4)
        
        print(f"✅ 特征提取完成！数据已成功保存至 '{output_file}'。")

    except Exception as e:
        print(f"❌ 写入JSON文件失败: {e}")

# ================= 执行函数 =================
if __name__ == "__main__":
    target_image = "test.jpg" 
    extract_face_feature_to_json(target_image)