import sys
import importlib

# 需要检查的包列表
packages_to_check = [
    'PyQt6',
    'PyQt6.QtCore',
    'PyQt6.QtGui',
    'PyQt6.QtWidgets',
    'PyQt6.sip',
]

print("--- 开始检查环境清理情况 ---")
all_clean = True

for pkg_name in packages_to_check:
    try:
        # 尝试导入模块
        module = importlib.import_module(pkg_name)
        # 如果导入成功，说明没删干净
        print(f"[❌ 残留] {pkg_name} 仍然存在！路径: {getattr(module, '__file__', 'N/A')}")
        all_clean = False
    except ModuleNotFoundError:
        # 这是我们要的结果
        print(f"[✅ 正常] {pkg_name} 已移除")
    except Exception as e:
        # 出现其他错误（如 DLL 加载失败），说明文件还在但坏了
        print(f"[⚠️ 异常] {pkg_name} 存在但损坏: {e}")
        all_clean = False

print("-" * 30)
if all_clean:
    print("🎉 恭喜！环境已彻底清理干净，可以重新安装。")
else:
    print("⚠️ 警告：检测到残留或损坏的文件，建议手动删除 site-packages 下的对应文件夹后再试。")