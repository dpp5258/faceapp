"""
全局样式管理工具
负责加载和应用 QSS 样式表
"""

import os


class StyleManager:
    """样式管理器 - 单例模式"""
    
    _instance = None
    _stylesheet_cache = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    @staticmethod
    def load_stylesheet(file_path=None):
        """
        加载 QSS 样式文件
        
        Args:
            file_path: QSS 文件路径,默认为当前目录下的 style.qss
            
        Returns:
            str: QSS 样式字符串
        """
        if StyleManager._stylesheet_cache:
            return StyleManager._stylesheet_cache
        
        if file_path is None:
            # 默认加载同级目录下的 style.qss
            current_dir = os.path.dirname(os.path.abspath(__file__))
            file_path = os.path.join(current_dir, 'style.qss')
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                stylesheet = f.read()
                StyleManager._stylesheet_cache = stylesheet
                return stylesheet
        except FileNotFoundError:
            print(f"警告: 未找到样式文件 {file_path}")
            return ""
        except Exception as e:
            print(f"错误: 加载样式文件失败 - {e}")
            return ""
    
    @staticmethod
    def apply_stylesheet(widget, file_path=None):
        """
        为 widget 应用样式表
        
        Args:
            widget: PyQt6 控件对象
            file_path: QSS 文件路径(可选)
        """
        stylesheet = StyleManager.load_stylesheet(file_path)
        if stylesheet:
            widget.setStyleSheet(stylesheet)
    
    @staticmethod
    def clear_cache():
        """清除样式缓存(用于热更新)"""
        StyleManager._stylesheet_cache = None


# 便捷函数
def apply_global_style(app_or_widget):
    """
    快速应用全局样式
    
    Args:
        app_or_widget: QApplication 实例或任意 QWidget
    """
    StyleManager.apply_stylesheet(app_or_widget)
