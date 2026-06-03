import cv2
import mediapipe as mp
import numpy as np
import os

# ====================== (此处粘贴你原有的核心算法函数) ======================
# 为了计算基准，我们需要复用你的检测逻辑。
# 请从你的 skin_analyzer2.py 中复制以下函数的定义：
# get_landmarks, create_face_region_masks, white_balance
# analyze_acne_standard, analyze_pore_standard, analyze_redness_standard, analyze_evenness_standard

# <--- 在这里粘贴你 skin_analyzer2.py 中的函数代码 --->
# (为了简洁，此处省略，实际运行时必须包含)

# ====================== 1. 面部关键点提取 ======================
def get_landmarks(img, face_mesh):
    try:
        if img is None or img.size == 0:
            return None, 0, 0
        h, w = img.shape[:2]
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        results = face_mesh.process(img_rgb)
        if not results.multi_face_landmarks:
            return None, h, w
        landmarks = results.multi_face_landmarks[0].landmark
        pts = np.array([[int(lm.x * w), int(lm.y * h)] for lm in landmarks], dtype=np.int32)
        return pts, h, w
    except Exception as e:
        print(f"[错误] 人脸关键点检测失败：{str(e)}")
        return None, 0, 0

# ====================== 2. 精准面部区域分割 ======================
def create_face_region_masks(pts, h, w):
    try:
        mask = np.zeros((h, w), dtype=np.uint8)
        forehead = np.array([pts[33], pts[263], [pts[263][0], max(0, pts[263][1] - 120)], [pts[33][0], max(0, pts[33][1] - 120)]], np.int32)
        cv2.fillPoly(mask, [forehead], 1)
        right_cheek = pts[[127, 137, 177, 215, 194, 168, 33]]
        cv2.fillPoly(mask, [right_cheek], 2)
        left_cheek = pts[[356, 366, 401, 435, 416, 393, 263]]
        cv2.fillPoly(mask, [left_cheek], 3)
        chin = pts[[148, 152, 377, 394, 365, 321, 294, 276, 132, 122]]
        cv2.fillPoly(mask, [chin], 4)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        return mask
    except Exception as e:
        print(f"[错误] 区域分割失败：{str(e)}")
        return None

# ====================== 3. 皮肤预处理 ======================
def white_balance(img):
    try:
        result = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        avg_a = np.average(result[:, :, 1])
        avg_b = np.average(result[:, :, 2])
        result[:, :, 1] -= ((avg_a - 128) * (result[:, :, 0] / 255.0) * 1.1)
        result[:, :, 2] -= ((avg_b - 128) * (result[:, :, 0] / 255.0) * 1.1)
        return cv2.cvtColor(result, cv2.COLOR_LAB2BGR)
    except:
        return img

def remove_highlight(img_roi):
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        mask = (gray > 240).astype(np.uint8) * 255
        img_roi[mask == 255] = np.median(img_roi, axis=(0, 1))
        return img_roi
    except:
        return img_roi

# ====================== 4. 皮肤检测算法（已校准） ======================
def analyze_acne_standard(img_roi):
    try:
        img_roi = remove_highlight(img_roi)
        hsv = cv2.cvtColor(img_roi, cv2.COLOR_BGR2HSV)
        mask1 = cv2.inRange(hsv, (0, 50, 50), (15, 255, 255))
        mask2 = cv2.inRange(hsv, (165, 50, 50), (180, 255, 255))
        acne_mask = cv2.bitwise_or(mask1, mask2)
        acne_mask = cv2.medianBlur(acne_mask, 3)
        return cv2.countNonZero(acne_mask) / acne_mask.size * 100
    except:
        return 0.0

def analyze_pore_standard(img_roi):
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (3, 3), 0)
        g1 = cv2.GaussianBlur(gray, (9, 9), 0)
        g2 = cv2.GaussianBlur(gray, (3, 3), 0)
        pore = cv2.absdiff(g1, g2)
        return np.var(pore)
    except:
        return 0.0

def analyze_redness_standard(img_roi):
    try:
        lab = cv2.cvtColor(img_roi, cv2.COLOR_BGR2LAB)
        a_channel = lab[:, :, 1]
        return np.mean(a_channel) - 128  # 校准：128→0
    except:
        return 0.0

def analyze_evenness_standard(img_roi):
    try:
        gray = cv2.cvtColor(img_roi, cv2.COLOR_BGR2GRAY)
        return np.std(gray)
    except:
        return 0.0

# ====================== 5. 标准化评分 ======================
def normalize_score(value, min_val, max_val):
    try:
        score = 100 - np.clip((value - min_val) / (max_val - min_val) * 100, 0, 100)
        return round(float(score), 1)
    except:
        return 50.0

# ====================== 6. 主分析函数（权重校准） ======================
def analyze_skin(img, region_mask):
    try:
        regions = {"forehead": (region_mask == 1), "right_cheek": (region_mask == 2), "left_cheek": (region_mask == 3), "chin": (region_mask == 4)}
        result = {}
        img = white_balance(img)
        for name, mask_bool in regions.items():
            mask = mask_bool.astype(np.uint8)
            if np.sum(mask) < 200:
                result[name] = {"无效": "区域像素不足"}
                continue
            roi = cv2.bitwise_and(img, img, mask=mask)
            coords = cv2.findNonZero(mask)
            if coords is None:
                result[name] = {"无效": "未找到有效区域"}
                continue
            x, y, w, h = cv2.boundingRect(coords)
            crop = roi[y:y+h, x:x+w]
            acne = analyze_acne_standard(crop)
            pore = analyze_pore_standard(crop)
            red = analyze_redness_standard(crop)
            even = analyze_evenness_standard(crop)
            # 权重：毛孔/均匀度降权，泛红校准，上限150
            result[name] = {
                "痘痘(越低越好)": round(acne, 2),
                "毛孔(越低越好)": round(pore, 2),
                "泛红(越低越好)": round(red, 2),
                "均匀(越低越好)": round(even, 2),
                "综合皮肤评分": normalize_score((acne + pore/300 + red/2 + even/5), 0, 150)
            }
        return result
    except Exception as e:
        print(f"[错误] 皮肤分析失败：{str(e)}")
        return {}

# ====================== 新增：批量处理文件夹的核心逻辑 ======================
def process_folder(folder_path, gender_name):
    print(f"\n[INFO] 正在处理 {gender_name} 文件夹: {folder_path}")
    
    # 1. 初始化MediaPipe
    mp_face_mesh = mp.solutions.face_mesh
    face_mesh = mp_face_mesh.FaceMesh(static_image_mode=True, max_num_faces=1, refine_landmarks=True)

    # 2. 存储所有检测到的数据
    all_acne = []
    all_pore = []
    all_red = []
    all_even = []

    # 3. 遍历文件夹内所有图片
    valid_extensions = ('.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff')
    image_files = [f for f in os.listdir(folder_path) if f.lower().endswith(valid_extensions)]

    if not image_files:
        print(f"[警告] 在 {folder_path} 中未找到图片文件！")
        return None

    for img_file in image_files:
        img_path = os.path.join(folder_path, img_file)
        print(f"  正在分析图片: {img_file} ...")
        
        img = cv2.imread(img_path)
        if img is None:
            print(f"  [警告] 无法读取图片: {img_file}")
            continue

        pts, h, w = get_landmarks(img, face_mesh)
        if pts is None:
            print(f"  [警告] 未检测到人脸: {img_file}")
            continue

        region_mask = create_face_region_masks(pts, h, w)
        if region_mask is None:
            continue

        # 简化分析，只取左脸颊区域作为代表 (区域3)
        # 你可以根据需要修改为代表右脸颊(2)或额头(1)
        cheek_mask = (region_mask == 3).astype(np.uint8)
        if np.sum(cheek_mask) < 200:
            continue

        roi = cv2.bitwise_and(img, img, mask=cheek_mask)
        coords = cv2.findNonZero(cheek_mask)
        x, y, w, h = cv2.boundingRect(coords)
        crop = roi[y:y+h, x:x+w]

        # 获取指标
        acne = analyze_acne_standard(crop)
        pore = analyze_pore_standard(crop)
        red = analyze_redness_standard(crop)
        even = analyze_evenness_standard(crop)

        # 收集数据 (排除异常值，例如检测失败返回0的情况)
        if acne > 0 and pore > 0 and red > -100: # 简单过滤
            all_acne.append(acne)
            all_pore.append(pore)
            all_red.append(red)
            all_even.append(even)

    # 4. 计算并返回最终基准值
    if all_acne:
        print(f"\n--- {gender_name} 数据统计 ---")
        print(f"有效样本数: {len(all_acne)}")
        print(f"痘痘基准 (acne): 平均值 = {np.mean(all_acne):.2f}, 标准差 = {np.std(all_acne):.2f}")
        print(f"毛孔基准 (pore): 平均值 = {np.mean(all_pore):.2f}, 标准差 = {np.std(all_pore):.2f}")
        print(f"泛红基准 (red): 平均值 = {np.mean(all_red):.2f}, 标准差 = {np.std(all_red):.2f}")
        print(f"均匀基准 (even): 平均值 = {np.mean(all_even):.2f}, 标准差 = {np.std(all_even):.2f}")
        
        return {
            "acne": np.mean(all_acne),
            "pore": np.mean(all_pore),
            "red": np.mean(all_red),
            "even": np.mean(all_even)
        }
    else:
        print(f"[错误] 未能从 {gender_name} 文件夹中提取到有效数据。")
        return None

# ====================== 主程序 ======================
if __name__ == "__main__":
    # 定义文件夹路径
    MALE_DIR = "male"
    FEMALE_DIR = "female"

    male_data = None
    female_data = None

    # 处理男性数据集
    if os.path.exists(MALE_DIR):
        male_data = process_folder(MALE_DIR, "Male")
    else:
        print(f"[提示] 未找到文件夹: {MALE_DIR}")

    # 处理女性数据集
    if os.path.exists(FEMALE_DIR):
        female_data = process_folder(FEMALE_DIR, "Female")
    else:
        print(f"[提示] 未找到文件夹: {FEMALE_DIR}")

    # 输出最终建议的代码常量
    print("\n" + "="*50)
    print("       请将以下参数复制到你的主程序中")
    print("="*50)

    if male_data:
        print(f"## 男性基准参数 (Male Baseline)")
        print(f"MALE_IDEAL_ACNE = {male_data['acne']:.2f}  # 痘痘基准")
        print(f"MALE_IDEAL_PORE = {male_data['pore']:.2f}  # 毛孔基准")
        print(f"MALE_IDEAL_RED = {male_data['red']:.2f}    # 泛红基准")
        print(f"MALE_IDEAL_EVEN = {male_data['even']:.2f}  # 均匀度基准")
        print()

    if female_data:
        print(f"## 女性基准参数 (Female Basimeline)")
        print(f"FEMALE_IDEAL_ACNE = {female_data['acne']:.2f}  # 痘痘基准")
        print(f"FEMALE_IDEAL_PORE = {female_data['pore']:.2f}  # 毛孔基准")
        print(f"FEMALE_IDEAL_RED = {female_data['red']:.2f}    # 泛红基准")
        print(f"FEMALE_IDEAL_EVEN = {female_data['even']:.2f}  # 均匀度基准")