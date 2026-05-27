"""
帖子控制器 (Post Controller)
负责处理用户发帖、审核、查询等业务逻辑
"""

import sys
import os
# 将项目根目录添加到路径，确保能导入 models
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.user_posts_model import UserPostModel
from models.user_model import UserModel
from models.security_logs_model import SecurityLogModel


class PostController:
    
    @staticmethod
    def create_post(user_id, content, image_path=None):
        """
        发布新帖子
        :param user_id: 用户ID
        :param content: 帖子内容
        :param image_path: 图片路径（可选）
        :return: (bool, str) - 是否成功, 提示信息
        """
        # 1. 基础验证
        if not content and not image_path:
            return False, "请输入文案或选择图片"
        
        if len(content) > 500:
            return False, "文案内容不能超过500个字符"
        
        # 2. 调用模型层创建帖子
        success = UserPostModel.create_post(user_id, content, image_path)
        
        if success:
            # 3. 记录安全日志
            SecurityLogModel.create_log(
                user_id, 
                'post', 
                f'发布新帖子: {content[:30]}...' if content else '发布图片帖子'
            )
            return True, "发布成功！等待管理员审核"
        else:
            return False, "发布失败，请稍后重试"
    
    @staticmethod
    def get_approved_posts():
        """
        获取广场展示的已批准帖子（含用户名）
        :return: list - 帖子列表，每个元素为字典
        """
        posts = UserPostModel.get_approved_posts()
        
        result = []
        for post in posts:
            # post 结构: (id, user_id, content, image_path, status, create_time)
            post_id = post[0]
            user_id = post[1]
            content = post[2]
            image_path = post[3]
            status = post[4]
            create_time = post[5]
            
            # 获取用户名
            user = UserModel.get_user_by_id(user_id)
            username = user[1] if user else '未知用户'
            
            result.append({
                'id': post_id,
                'user_id': user_id,
                'username': username,
                'content': content,
                'image_path': image_path,
                'status': status,
                'create_time': create_time
            })
        
        return result
    
    @staticmethod
    def get_user_posts(user_id):
        """
        获取指定用户的所有帖子（包括待审核和已批准）
        :param user_id: 用户ID
        :return: list - 帖子列表
        """
        posts = UserPostModel.get_posts_by_user(user_id)
        
        result = []
        for post in posts:
            # post 结构: (id, user_id, content, image_path, status, create_time)
            post_id = post[0]
            content = post[2]
            image_path = post[3]
            status = post[4]
            create_time = post[5]
            
            result.append({
                'id': post_id,
                'user_id': user_id,
                'content': content,
                'image_path': image_path,
                'status': status,
                'create_time': create_time
            })
        
        return result
    
    @staticmethod
    def update_post(post_id, content, image_path=None, user_id=None):
        """
        编辑帖子
        :param post_id: 帖子ID
        :param content: 新内容
        :param image_path: 新图片路径
        :param user_id: 用户ID（用于权限验证和日志）
        :return: (bool, str) - 是否成功, 提示信息
        """
        if not content and not image_path:
            return False, "请输入文案或选择图片"
        
        success = UserPostModel.update_post(post_id, content, image_path)
        
        if success and user_id:
            # 记录安全日志
            SecurityLogModel.create_log(
                user_id,
                'post_edit',
                f'编辑帖子 ID:{post_id}'
            )
            return True, "修改成功，已提交审核"
        elif success:
            return True, "修改成功，已提交审核"
        else:
            return False, "修改失败"
    
    @staticmethod
    def delete_post(post_id, user_id=None):
        """
        删除帖子
        :param post_id: 帖子ID
        :param user_id: 用户ID（用于日志记录）
        :return: (bool, str) - 是否成功, 提示信息
        """
        success = UserPostModel.delete_post(post_id)
        
        if success and user_id:
            # 记录安全日志
            SecurityLogModel.create_log(
                user_id,
                'post_delete',
                f'删除帖子 ID:{post_id}'
            )
            return True, "删除成功"
        elif success:
            return True, "删除成功"
        else:
            return False, "删除失败"
    
    @staticmethod
    def approve_post(post_id, admin_id=None):
        """
        批准帖子（管理员操作）
        :param post_id: 帖子ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        success = UserPostModel.update_post_status(post_id, 'approved')
        
        if success and admin_id:
            # 记录安全日志
            SecurityLogModel.create_log(
                admin_id,
                'post_approve',
                f'批准帖子 ID:{post_id}'
            )
            return True, "已通过"
        elif success:
            return True, "已通过"
        else:
            return False, "操作失败"
    
    @staticmethod
    def reject_post(post_id, admin_id=None):
        """
        驳回帖子（管理员操作）
        :param post_id: 帖子ID
        :param admin_id: 管理员ID
        :return: (bool, str) - 是否成功, 提示信息
        """
        success = UserPostModel.update_post_status(post_id, 'rejected')
        
        if success and admin_id:
            # 记录安全日志
            SecurityLogModel.create_log(
                admin_id,
                'post_reject',
                f'驳回帖子 ID:{post_id}'
            )
            return True, "已驳回"
        elif success:
            return True, "已驳回"
        else:
            return False, "操作失败"
    
    @staticmethod
    def get_pending_posts():
        """
        获取所有待审核的帖子（管理员使用）
        :return: list - 帖子列表
        """
        posts = UserPostModel.get_pending_posts()
        
        result = []
        for post in posts:
            # post 结构: (id, user_id, content, image_path, status, create_time)
            post_id = post[0]
            user_id = post[1]
            content = post[2]
            image_path = post[3]
            status = post[4]
            create_time = post[5]
            
            # 获取用户名
            user = UserModel.get_user_by_id(user_id)
            username = user[1] if user else '未知用户'
            
            result.append({
                'id': post_id,
                'user_id': user_id,
                'username': username,
                'content': content,
                'image_path': image_path,
                'status': status,
                'create_time': create_time
            })
        
        return result
