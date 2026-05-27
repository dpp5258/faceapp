"""
应用入口文件
负责启动 PyQt6 应用并展示登录窗口
"""

import sys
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
