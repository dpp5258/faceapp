#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
吃苹果游戏 - 重构版启动脚本
"""
import sys
import os
import traceback

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
from views.fun_windows.game_window import GameWindow


def main():
    print("正在启动吃苹果游戏...")
    try:
        app = QApplication(sys.argv)
        print("QApplication创建成功")
        
        # 创建游戏窗口
        window = GameWindow()
        print("游戏窗口创建成功")
        
        # 显示窗口
        window.show()
        print("游戏窗口显示成功")
        
        print("游戏启动完成，等待用户交互...")
        # 启动事件循环
        exit_code = app.exec()
        print(f"游戏退出，退出码: {exit_code}")
        
        return exit_code
        
    except ImportError as e:
        error_msg = f"模块导入失败: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        print("请确保所有依赖模块都已正确安装并放置在正确位置")
        return 1
    except Exception as e:
        error_msg = f"游戏启动异常: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        return 1


if __name__ == "__main__":
    sys.exit(main())