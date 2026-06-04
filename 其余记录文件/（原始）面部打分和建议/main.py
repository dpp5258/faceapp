"""
启动入口 —— 加载配置 → 创建 Controller → 启动 Qt 事件循环
"""

import sys
import os
import traceback
from dotenv import load_dotenv


def main():
    print("=" * 50)
    print("[启动] AI 智能皮肤检测与护理顾问系统 正在启动...")
    print("=" * 50)

    # 1. 加载 .env 环境变量
    try:
        env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
        if not os.path.exists(env_path):
            print(f"[启动] ⚠️ 未找到 .env 文件: {env_path}")
            print("[启动] 请确保在项目根目录创建 .env 文件并设置 DASHSCOPE_API_KEY")
        load_dotenv(dotenv_path=env_path, override=True)
        print("[启动] ✅ .env 环境变量加载完成")
    except Exception as e:
        print(f"[启动] ⚠️ .env 加载异常: {e}")

    # 2. Windows GBK 终端 emoji 编码修复
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            print("[启动] ✅ Windows 终端编码已设为 UTF-8")
        except Exception as e:
            print(f"[启动] ⚠️ 终端编码设置失败: {e}")

    # 3. 检查 API Key
    api_key = os.getenv("DASHSCOPE_API_KEY")
    if not api_key:
        print("[启动] ❌ 未设置 DASHSCOPE_API_KEY，请在 .env 文件中配置")
        sys.exit(1)
    print(f"[启动] ✅ API Key 已加载 ({api_key[:8]}***)")

    # 4. 创建 QApplication（PyQt 必须在任何 Qt 操作前创建）
    try:
        from PyQt6.QtWidgets import QApplication
        app = QApplication(sys.argv)
        print("[启动] ✅ QApplication 创建成功")
    except ImportError as e:
        print(f"[启动] ❌ PyQt6 未安装或导入失败: {e}")
        print("[启动] 请运行: pip install PyQt6")
        sys.exit(1)
    except Exception as e:
        print(f"[启动] ❌ QApplication 初始化失败: {e}")
        traceback.print_exc()
        sys.exit(1)

    # 5. 创建 Controller（自动创建 View、FaceMesh、Agent、DataStore）
    try:
        from controller.app_controller import AppController
        controller = AppController(api_key=api_key)
        print("[启动] ✅ AppController 初始化完成")
    except ImportError as e:
        print(f"[启动] ❌ 模块导入失败: {e}")
        print("[启动] 请确保项目目录结构完整，依赖已安装")
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"[启动] ❌ AppController 初始化失败: {e}")
        traceback.print_exc()
        sys.exit(1)

    # 6. 显示窗口并进入事件循环
    try:
        controller.view.show()
        print("[启动] ✅ 主窗口已显示")
        print("[启动] 进入 Qt 事件循环...")
        print("=" * 50)
        exit_code = app.exec()
        print(f"[启动] 事件循环结束，退出码: {exit_code}")
        sys.exit(exit_code)
    except Exception as e:
        print(f"[启动] ❌ 窗口显示或事件循环异常: {e}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
