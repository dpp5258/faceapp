"""
应用入口文件
负责启动 PyQt6 应用并展示登录窗口
"""

import os
import sys
from dotenv import load_dotenv

# 显式指定 .env 路径，避免 CWD 变化导致找不到
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(dotenv_path=_env_path, override=True)
print(f"[启动] .env 加载: {_env_path}")
print(f"[启动] API Key: {'已配置' if os.getenv('DASHSCOPE_API_KEY') else '未配置'}")
from PyQt6.QtWidgets import QApplication
from views.login_window import LoginWindow

def show_login_window():
    """显示登录窗口，并在登录后根据角色打开对应的主窗口"""
    login_window = LoginWindow()
    login_window.show()
    
    # 进入事件循环，等待用户操作
    return login_window

if __name__ == "__main__":
    # 创建应用实例
    app = QApplication(sys.argv)
    
    # 显示登录窗口
    login_window = show_login_window()
    
    # 进入事件循环
    sys.exit(app.exec())
