"""
历史记录页（普通用户）
功能：查看、修改、删除自己的历史发布
"""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, 
    QPushButton, QHBoxLayout, QHeaderView, QMessageBox, QDialog, QTextEdit
)
from PyQt6.QtGui import QPixmap
from ..styles.style_manager import apply_global_style
from Controllers.post_controller import PostController

class HistoryPage(QWidget):
    def __init__(self, user_info=None):
        super().__init__()
        
        # 存储用户信息
        self.user_info = user_info or {}
        self.user_id = self.user_info.get('id')
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        # ==================== 标题 ====================
        title_label = QLabel("📜 我的历史记录")
        title_label.setObjectName("title_label")
        layout.addWidget(title_label)
        
        # ==================== 历史发布列表 ====================
        self.history_table = QTableWidget()
        self.history_table.setColumnCount(6)
        self.history_table.setHorizontalHeaderLabels(["发布时间", "文案内容", "图片", "状态", "点赞数", "操作"])
        
        # 设置列宽
        header = self.history_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)  # 时间自适应
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)          # 内容拉伸
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)  # 图片自适应
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # 状态自适应
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)  # 点赞数自适应
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)  # 操作自适应
        
        layout.addWidget(self.history_table)
        
        # 绑定双击事件，查看完整文案
        self.history_table.cellDoubleClicked.connect(self.show_post_detail)
        
        self.setLayout(layout)
        
        # 加载历史记录数据
        self.load_history_data()
    
    def load_history_data(self):
        """从数据库加载用户的历史记录"""
        if not self.user_id:
            print("[WARNING] 用户未登录，无法加载历史记录")
            return
        
        # 调用控制器获取用户的所有帖子
        posts = PostController.get_user_posts(self.user_id)
        
        # 清空表格
        self.history_table.setRowCount(0)
        
        # 动态填充数据
        for post in posts:
            row_position = self.history_table.rowCount()
            self.history_table.insertRow(row_position)
            
            # 发布时间
            create_time = post['create_time']
            time_str = create_time[:19] if isinstance(create_time, str) else str(create_time)[:19]
            time_item = QTableWidgetItem(time_str)
            # 存储帖子ID到 UserRole，方便后续操作
            time_item.setData(Qt.ItemDataRole.UserRole, post['id'])
            self.history_table.setItem(row_position, 0, time_item)
            
            # 文案内容（截断显示）
            content = post['content'] or ''
            display_content = content[:30] + '...' if len(content) > 30 else content
            self.history_table.setItem(row_position, 1, QTableWidgetItem(display_content))
            
            # 图片状态
            has_image = "✅ 有图片" if post['image_path'] else "❌ 无图片"
            self.history_table.setItem(row_position, 2, QTableWidgetItem(has_image))
            
            # 审核状态
            status = post['status']
            status_map = {
                'pending': '⏳ 待审核',
                'approved': '✅ 已通过',
                'rejected': '❌ 已驳回'
            }
            status_text = status_map.get(status, status)
            self.history_table.setItem(row_position, 3, QTableWidgetItem(status_text))
            
            # 点赞数（暂时固定为0，后续可扩展）
            self.history_table.setItem(row_position, 4, QTableWidgetItem("❤️ 0"))
            
            # 操作按钮
            btn_widget = QWidget()
            btn_layout = QHBoxLayout(btn_widget)
            btn_layout.setContentsMargins(0, 0, 0, 0)
            btn_layout.setSpacing(5)
            
            btn_edit = QPushButton("✏️ 编辑")
            btn_edit.setFixedWidth(70)
            btn_edit.clicked.connect(lambda checked, pid=post['id']: self.edit_post(pid))
            
            btn_delete = QPushButton("🗑️ 删除")
            btn_delete.setObjectName("danger_btn")
            btn_delete.setFixedWidth(70)
            btn_delete.clicked.connect(lambda checked, pid=post['id']: self.delete_post(pid))
            
            btn_layout.addWidget(btn_edit)
            btn_layout.addWidget(btn_delete)
            self.history_table.setCellWidget(row_position, 5, btn_widget)
    
    # ==================== 交互逻辑方法 ====================
    
    def show_post_detail(self, row, col):
        """双击表格单元格查看完整文案"""
        if col == 1:  # 仅在点击"文案内容"列时触发
            # 从第一列获取帖子ID
            time_item = self.history_table.item(row, 0)
            post_id = time_item.data(Qt.ItemDataRole.UserRole) if time_item else None
            
            if not post_id:
                return
            
            # 根据ID查询帖子详情
            from models.user_posts_model import UserPostModel
            post = UserPostModel.get_post_by_id(post_id)
            content = post[2] if post else ''
            
            dialog = QDialog(self)
            dialog.setWindowTitle("动态详情")
            dialog.resize(500, 300)
            
            d_layout = QVBoxLayout(dialog)
            d_layout.addWidget(QLabel("完整内容："))
            
            text_view = QTextEdit()
            text_view.setPlainText(content)
            text_view.setReadOnly(True)
            d_layout.addWidget(text_view)
            
            close_btn = QPushButton("关闭")
            close_btn.clicked.connect(dialog.close)
            d_layout.addWidget(close_btn)
            
            dialog.exec()

    # ==================== 交互逻辑方法 ====================
    
    def edit_post(self, post_id):
        """编辑历史发布"""
        # 1. 获取该帖子的详细信息
        from models.user_posts_model import UserPostModel
        post = UserPostModel.get_post_by_id(post_id)
        
        if not post:
            QMessageBox.warning(self, "错误", "帖子不存在")
            return
        
        # post 结构: (id, user_id, content, image_path, status, create_time)
        content = post[2] or ''
        image_path = post[3]
        
        # 2. 打开发布弹窗并填充原有内容
        from ..dialogs.publish_dialog import PublishDialog
        
        dialog = PublishDialog(user_id=self.user_id)
        
        # 填充原有内容
        dialog.text_edit.setPlainText(content)
        
        # 如果有图片，加载预览
        if image_path:
            from utils.image_handler import get_full_image_path
            abs_image_path = get_full_image_path(image_path)
            
            dialog.selected_image_path = image_path
            pixmap = QPixmap(abs_image_path)
            scaled_pixmap = pixmap.scaled(
                150, 150, 
                Qt.AspectRatioMode.KeepAspectRatio, 
                Qt.TransformationMode.SmoothTransformation
            )
            dialog.image_preview.setPixmap(scaled_pixmap)
        
        # 修改弹窗标题和按钮文本
        dialog.setWindowTitle("✏️ 编辑动态")
        
        # 找到发布按钮并修改文本和行为
        for btn in dialog.findChildren(QPushButton):
            if btn.text() == "✅ 发布":
                btn.setText("💾 保存")
                # 移除原有的 clicked 连接
                try:
                    btn.clicked.disconnect()
                except:
                    pass
                # 绑定新的保存逻辑
                btn.clicked.connect(lambda: self.save_edited_post(post_id, dialog))
                break
        
        dialog.exec()
    
    def save_edited_post(self, post_id, dialog):
        """保存编辑后的帖子"""
        content = dialog.text_edit.toPlainText().strip()
        image_path = dialog.selected_image_path
        
        if not content and not image_path:
            QMessageBox.warning(dialog, "提示", "请输入文案或选择图片")
            return
        
        # 调用控制器更新帖子（会自动将状态改为待审核）
        success, message = PostController.update_post(
            post_id=post_id,
            content=content,
            image_path=image_path,
            user_id=self.user_id
        )
        
        if success:
            QMessageBox.information(dialog, "成功", message)
            dialog.accept()
            # 刷新表格数据
            self.load_history_data()
        else:
            QMessageBox.warning(dialog, "错误", message)
    
    def delete_post(self, post_id):
        """删除历史发布"""
        reply = QMessageBox.question(
            self,
            "确认删除",
            "确定要删除这条动态吗？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # 调用控制器删除帖子
            success, message = PostController.delete_post(
                post_id=post_id,
                user_id=self.user_id
            )
            
            if success:
                QMessageBox.information(self, "成功", message)
                # 刷新表格数据
                self.load_history_data()
            else:
                QMessageBox.warning(self, "错误", message)