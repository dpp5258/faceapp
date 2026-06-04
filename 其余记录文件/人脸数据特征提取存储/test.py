import face_recognition
import cv2
import numpy as np
from urllib.request import urlopen

print("正在从网络下载测试图片...")
# 1. 自动下载一张测试图片（比尔·盖茨的照片）
url = "https://upload.wikimedia.org/wikipedia/commons/thumb/a/a8/Bill_Gates_2017_%28cropped%29.jpg/440px-Bill_Gates_2017_%28cropped%29.jpg"
resp = urlopen(url)
image_data = np.asarray(bytearray(resp.read()), dtype="uint8")
# 使用 OpenCV 将下载的二进制数据解码为图片
image = cv2.imdecode(image_data, cv2.IMREAD_COLOR)

# 2. 将图片从 BGR 颜色空间转换为 RGB（face_recognition 库要求 RGB 格式）
rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

print("正在检测人脸并提取128维特征向量...")
try:
    # 3. 检测人脸位置并提取特征编码
    face_locations = face_recognition.face_locations(rgb_image)
    
    if len(face_locations) == 0:
        print("测试失败：未能在测试图片中检测到人脸。")
    else:
        # 提取第一张人脸的128维特征向量
        face_encodings = face_recognition.face_encodings(rgb_image, face_locations)
        feature_vector = face_encodings[0]
        
        print("\n" + "="*40)
        print("🎉 环境测试成功！face_recognition 运行正常！")
        print("="*40)
        print(f"检测到人脸数量: {len(face_locations)}")
        print(f"提取的特征向量维度: {feature_vector.shape}")
        print(f"特征向量前5个数值: {feature_vector[:5]}")
        print("="*40)
        
        # 4. 在图片上绘制人脸框并显示（按任意键关闭弹窗）
        for (top, right, bottom, left) in face_locations:
            cv2.rectangle(image, (left, top), (right, bottom), (0, 255, 0), 2)
        
        cv2.imshow("Face Recognition Test - Press any key to exit", image)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

except Exception as e:
    print(f"测试过程中发生错误: {e}")