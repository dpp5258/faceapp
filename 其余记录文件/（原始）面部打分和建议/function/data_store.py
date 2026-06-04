"""
JSON 持久化服务 —— 皮肤分析记录增删查
纯 I/O 模块，无 Qt/CV/LLM 依赖
"""

import json
import os
import traceback
from datetime import datetime
from typing import Optional


class DataStore:
    """管理 skin_records.json 的读写"""

    def __init__(self, file_path: str = "skin_records.json"):
        """
        Args:
            file_path: JSON 文件路径（相对 cwd 或绝对路径）
        """
        self._file_path = os.path.abspath(file_path)
        print(f"[数据存储] ✅ 初始化完成 (路径: {self._file_path})")

    def append_record(self, skin_type: str, core_suggestion: str) -> None:
        """
        追加一条皮肤分析记录

        Args:
            skin_type: 皮肤类型总结
            core_suggestion: 核心护肤建议
        """
        record = {
            "timestamp": datetime.now().isoformat(),
            "skin_type": skin_type,
            "core_suggestion": core_suggestion,
        }

        try:
            data = self.load_all()
            data.append(record)
            self._write_all(data)
            print(f"[数据存储] ✅ 已追加记录 (当前共 {len(data)} 条)")
        except Exception as e:
            print(f"[数据存储] ❌ JSON 文件保存失败: {e}")
            traceback.print_exc()

    def load_all(self) -> list:
        """
        读取全部历史记录

        Returns:
            记录列表；文件不存在或损坏时返回空列表
        """
        if not os.path.exists(self._file_path):
            print(f"[数据存储] 文件不存在，将创建新文件: {self._file_path}")
            return []
        try:
            with open(self._file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    print(f"[数据存储] ⚠️ 文件为空: {self._file_path}")
                    return []
                data = json.loads(content)
                if isinstance(data, list):
                    return data
                print(f"[数据存储] ⚠️ JSON 根节点不是列表，类型: {type(data).__name__}")
                return []
        except json.JSONDecodeError as e:
            print(f"[数据存储] ❌ JSON 解析失败: {e}，将使用空列表")
            return []
        except OSError as e:
            print(f"[数据存储] ❌ 文件读取失败: {e}")
            return []

    def clear(self) -> None:
        """清空所有记录（供测试用）"""
        try:
            self._write_all([])
            print("[数据存储] ✅ 所有记录已清空")
        except Exception as e:
            print(f"[数据存储] ❌ 清空失败: {e}")

    def _write_all(self, data: list) -> None:
        """写入完整记录列表"""
        try:
            with open(self._file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except OSError as e:
            print(f"[数据存储] ❌ 文件写入失败 ({self._file_path}): {e}")
            raise
