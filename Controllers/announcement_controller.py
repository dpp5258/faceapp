"""
公告控制器 (Announcement Controller)
负责处理系统公告的查询、发布等业务逻辑
"""

import sys
import os
# 将项目根目录添加到路径，确保能导入 models
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.announcements_model import AnnouncementModel
from models.security_logs_model import SecurityLogModel


class AnnouncementController:
    
    @staticmethod
    def get_latest_announcement():
        """
        获取最新的系统公告
        :return: list - 公告列表，每个元素为字典
        """
        announcements = AnnouncementModel.get_all_announcements()
        
        result = []
        for ann in announcements:
            # ann 结构: (id, title, content, create_time)
            ann_id = ann[0]
            title = ann[1]
            content = ann[2]
            create_time = ann[3]
            
            result.append({
                'id': ann_id,
                'title': title,
                'content': content,
                'create_time': create_time
            })
        
        return result
    
    @staticmethod
    def get_announcement_by_id(ann_id):
        """
        根据ID获取单个公告
        :param ann_id: 公告ID
        :return: dict - 公告信息，如果不存在返回None
        """
        ann = AnnouncementModel.get_announcement_by_id(ann_id)
        
        if ann:
            return {
                'id': ann[0],
                'title': ann[1],
                'content': ann[2],
                'create_time': ann[3]
            }
        return None
    
    @staticmethod
    def create_announcement(title, content, operator_id=None):
        """
        创建新公告（管理员功能）
        :param title: 公告标题
        :param content: 公告内容
        :param operator_id: 操作者ID（用于日志记录）
        :return: (bool, str) - 是否成功, 提示信息
        """
        if not title or not content:
            return False, "标题和内容不能为空"
        
        try:
            success = AnnouncementModel.create_announcement(title, content)
            if success:
                # 记录安全日志
                if operator_id:
                    SecurityLogModel.create_log(
                        operator_id,
                        'publish_announcement',
                        f'发布新公告: {title}'
                    )
                return True, "公告发布成功"
            else:
                return False, "公告发布失败"
        except Exception as e:
            return False, f"公告发布失败: {str(e)}"
    
    @staticmethod
    def update_announcement(ann_id, new_title, new_content, operator_id=None):
        """
        更新公告（管理员功能）
        :param ann_id: 公告ID
        :param new_title: 新标题
        :param new_content: 新内容
        :param operator_id: 操作者ID（用于日志记录）
        :return: (bool, str) - 是否成功, 提示信息
        """
        if not new_title or not new_content:
            return False, "标题和内容不能为空"
        
        try:
            success = AnnouncementModel.update_announcement(ann_id, new_title, new_content)
            if success:
                # 记录安全日志
                if operator_id:
                    SecurityLogModel.create_log(
                        operator_id,
                        'edit_announcement',
                        f'编辑公告 ID:{ann_id}'
                    )
                return True, "公告更新成功"
            else:
                return False, "公告更新失败"
        except Exception as e:
            return False, f"公告更新失败: {str(e)}"
    
    @staticmethod
    def delete_announcement(ann_id, operator_id=None):
        """
        删除公告（管理员功能）
        :param ann_id: 公告ID
        :param operator_id: 操作者ID（用于日志记录）
        :return: (bool, str) - 是否成功, 提示信息
        """
        try:
            success = AnnouncementModel.delete_announcement(ann_id)
            if success:
                # 记录安全日志
                if operator_id:
                    SecurityLogModel.create_log(
                        operator_id,
                        'delete_announcement',
                        f'删除公告 ID:{ann_id}'
                    )
                return True, "公告删除成功"
            else:
                return False, "公告删除失败"
        except Exception as e:
            return False, f"公告删除失败: {str(e)}"