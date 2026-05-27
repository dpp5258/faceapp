#d:\python课设\实验\utils\image_handler.py
import os
import shutil
from datetime import datetime

# 获取项目根目录
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))

def save_uploaded_image(file_path, category='posts'):
    """
    保存上传的图片到指定分类目录
    :param file_path: 原始文件路径
    :param category: 分类目录 ('posts', 'assessments', etc.)
    :return: 相对路径字符串，如果失败返回None
    """
    try:
        # 创建上传目录
        upload_dir = os.path.join(PROJECT_ROOT, 'uploads', category)
        os.makedirs(upload_dir, exist_ok=True)
        
        # 生成唯一文件名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        file_ext = os.path.splitext(file_path)[1]
        new_filename = f'{category}_img_{timestamp}{file_ext}'
        new_file_path = os.path.join(upload_dir, new_filename)
        
        # 复制文件到上传目录
        shutil.copy2(file_path, new_file_path)
        
        # 返回相对于项目根目录的路径
        relative_path = os.path.relpath(new_file_path, PROJECT_ROOT)
        return relative_path
        
    except Exception as e:
        print(f"[ERROR] 保存图片失败: {e}")
        return None

def get_full_image_path(relative_path):
    """
    根据相对路径获取完整文件路径
    :param relative_path: 相对路径
    :return: 完整文件路径
    """
    if relative_path and (relative_path.startswith(('uploads', 'assets'))):
        return os.path.join(PROJECT_ROOT, relative_path)
    else:
        return relative_path

def validate_image_file(file_path):
    """
    验证图片文件是否有效
    :param file_path: 图片文件路径
    :return: True if valid, False otherwise
    """
    if not file_path:
        return False
    
    # 检查文件扩展名
    valid_extensions = ('.png', '.jpg', '.jpeg', '.bmp', '.gif')
    if not file_path.lower().endswith(valid_extensions):
        return False
    
    # 检查文件是否存在
    if not os.path.exists(file_path):
        return False
    
    return True