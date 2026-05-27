# views/pages/announcement_management_page.py
"""
公告管理页面（管理员）
功能：发布公告、查看历史公告、编辑和删除公告
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTextEdit, QPushButton, 
    QHBoxLayout, QTableWidget, QTableWidgetItem, QHeaderView, 
    QMessageBox, QDialog
)
from PyQt6.QtCore import Qt
from ..styles.style_manager import apply_global_style
from Controllers.announcement_controller import AnnouncementController
from models.security_logs_model import SecurityLogModel


class AnnouncementManagementPage(QWidget):
    def __init__(self, admin_info=None):
        super().__init__()
        
        # 存储管理员信息
        self.admin_info = admin_info or {}
        self.admin_id = self.admin_info.get('id')
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # ==================== 标题 ====================
        title_label = QLabel("📢 公告管理中心")
        title_label.setObjectName("title_label")
        layout.addWidget(title_label)
        
        # ==================== 发布公告区域 ====================
        publish_card = QWidget()
        publish_card.setObjectName("card_frame")
        publish_layout = QVBoxLayout(publish_card)
        
        # 标题输入
        title_layout = QHBoxLayout()
        title_layout.addWidget(QLabel("📋 公告标题:"))
        self.title_input = QTextEdit()
        self.title_input.setMaximumHeight(40)
        self.title_input.setPlaceholderText("请输入公告标题")
        title_layout.addWidget(self.title_input)
        publish_layout.addLayout(title_layout)
        
        # 内容输入
        content_layout = QHBoxLayout()
        content_layout.addWidget(QLabel("📝 公告内容:"))
        self.content_input = QTextEdit()
        self.content_input.setMinimumHeight(100)
        self.content_input.setPlaceholderText("请输入公告内容")
        content_layout.addWidget(self.content_input)
        publish_layout.addLayout(content_layout)
        
        # 发布按钮
        btn_publish = QPushButton("📤 发布公告")
        btn_publish.setObjectName("success_btn")
        btn_publish.setFixedHeight(40)
        btn_publish.clicked.connect(self.publish_announcement)
        publish_layout.addWidget(btn_publish)
        
        layout.addWidget(publish_card)
        
        # ==================== 历史公告列表 ====================
        list_title = QLabel("📋 历史公告")
        list_title.setStyleSheet("font-weight: bold; color: #B89BFF;")
        layout.addWidget(list_title)
        
        self.announcement_table = QTableWidget()
        self.announcement_table.setColumnCount(4)
        self.announcement_table.setHorizontalHeaderLabels(["标题", "内容", "发布时间", "操作"])
        
        # 设置列宽
        header = self.announcement_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)  # 标题自适应
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)          # 内容拉伸
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)  # 时间自适应
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # 操作自适应
        
        layout.addWidget(self.announcement_table)
        
        self.setLayout(layout)
        
        # 加载历史公告
        self.load_announcements()
    
    def publish_announcement(self):
        """发布公告"""
        title = self.title_input.toPlainText().strip()
        content = self.content_input.toPlainText().strip()
        
        if not title or not content:
            QMessageBox.warning(self, "提示", "请填写标题和内容")
            return
        
        # 调用控制器发布公告
        success, message = AnnouncementController.create_announcement(title, content)
        
        if success:
            # 记录操作日志
            if self.admin_id:
                SecurityLogModel.create_log(
                    self.admin_id,
                    'publish_announcement',
                    f'发布新公告: {title}'
                )
            
            QMessageBox.information(self, "成功", message)
            
            # 清空输入框
            self.title_input.clear()
            self.content_input.clear()
            
            # 刷新公告列表
            self.load_announcements()
        else:
            QMessageBox.warning(self, "错误", message)
    
    def load_announcements(self):
        """加载历史公告"""
        try:
            announcements = AnnouncementController.get_latest_announcement()
            
            # 清空表格
            self.announcement_table.setRowCount(0)
            
            # 填充数据
            for i, ann in enumerate(announcements):
                self.announcement_table.insertRow(i)
                
                # 标题
                title_item = QTableWidgetItem(ann['title'])
                self.announcement_table.setItem(i, 0, title_item)
                
                # 内容（截断显示）
                content = ann['content']
                if len(content) > 50:
                    content = content[:50] + "..."
                content_item = QTableWidgetItem(content)
                self.announcement_table.setItem(i, 1, content_item)
                
                # 发布时间
                time_item = QTableWidgetItem(str(ann['create_time']))
                self.announcement_table.setItem(i, 2, time_item)
                
                # 操作按钮
                btn_widget = QWidget()
                btn_layout = QHBoxLayout(btn_widget)
                btn_layout.setContentsMargins(5, 5, 5, 5)
                btn_layout.setSpacing(5)
                
                btn_edit = QPushButton("✏️ 编辑")
                btn_edit.setFixedWidth(60)
                btn_edit.clicked.connect(lambda checked, aid=ann['id']: self.edit_announcement(aid))
                
                btn_delete = QPushButton("🗑️ 删除")
                btn_delete.setObjectName("danger_btn")
                btn_delete.setFixedWidth(60)
                btn_delete.clicked.connect(lambda checked, aid=ann['id']: self.delete_announcement(aid))
                
                btn_layout.addWidget(btn_edit)
                btn_layout.addWidget(btn_delete)
                btn_layout.addStretch()
                
                self.announcement_table.setCellWidget(i, 3, btn_widget)
                
        except Exception as e:
            print(f"[ERROR] 加载公告失败: {e}")
            QMessageBox.warning(self, "错误", f"加载公告失败: {str(e)}")
    
    def edit_announcement(self, ann_id):
        """编辑公告"""
        # 获取公告详情
        announcement = AnnouncementController.get_announcement_by_id(ann_id)
        if not announcement:
            QMessageBox.warning(self, "错误", "公告不存在")
            return
        
        # 创建编辑对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("编辑公告")
        dialog.resize(600, 400)
        
        layout = QVBoxLayout(dialog)
        
        title_label = QLabel("编辑公告")
        title_label.setObjectName("title_label")
        layout.addWidget(title_label)
        
        # 标题输入
        layout.addWidget(QLabel("标题:"))
        title_input = QTextEdit()
        title_input.setMaximumHeight(40)
        title_input.setPlainText(announcement['title'])
        layout.addWidget(title_input)
        
        # 内容输入
        layout.addWidget(QLabel("内容:"))
        content_input = QTextEdit()
        content_input.setPlainText(announcement['content'])
        layout.addWidget(content_input)
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(dialog.close)
        btn_layout.addWidget(btn_cancel)
        
        btn_save = QPushButton("保存")
        btn_save.setObjectName("success_btn")
        btn_save.clicked.connect(lambda: self.save_edited_announcement(ann_id, title_input.toPlainText().strip(), content_input.toPlainText().strip(), dialog))
        btn_layout.addWidget(btn_save)
        
        layout.addLayout(btn_layout)
        
        dialog.exec()
    
    def save_edited_announcement(self, ann_id, new_title, new_content, dialog):
        """保存编辑后的公告"""
        if not new_title or not new_content:
            QMessageBox.warning(dialog, "提示", "请填写标题和内容")
            return
        
        success, message = AnnouncementController.update_announcement(ann_id, new_title, new_content)
        
        if success:
            # 记录操作日志
            if self.admin_id:
                SecurityLogModel.create_log(
                    self.admin_id,
                    'edit_announcement',
                    f'编辑公告 ID:{ann_id}'
                )
            
            QMessageBox.information(dialog, "成功", message)
            dialog.close()
            self.load_announcements()  # 刷新列表
        else:
            QMessageBox.warning(dialog, "错误", message)
    
    def delete_announcement(self, ann_id):
        """删除公告"""
        reply = QMessageBox.question(
            self,
            "确认删除",
            "确定要删除这条公告吗？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            success, message = AnnouncementController.delete_announcement(ann_id)
            
            if success:
                # 记录操作日志
                if self.admin_id:
                    SecurityLogModel.create_log(
                        self.admin_id,
                        'delete_announcement',
                        f'删除公告 ID:{ann_id}'
                    )
                
                QMessageBox.information(self, "成功", message)
                self.load_announcements()  # 刷新列表
            else:
                QMessageBox.warning(self, "错误", message)