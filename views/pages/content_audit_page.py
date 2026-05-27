"""
内容（帖子）审核页（管理员）
功能：待审核帖子列表、批准/驳回操作
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, 
    QPushButton, QHBoxLayout, QHeaderView, QMessageBox
)
from PyQt6.QtCore import Qt
from ..styles.style_manager import apply_global_style
from Controllers.post_controller import PostController

class ContentAuditPage(QWidget):
    def __init__(self, admin_info=None):
        super().__init__()
        
        # 存储管理员信息
        self.admin_info = admin_info or {}
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        # ==================== 标题 ====================
        title_label = QLabel("📝 内容审核管理")
        title_label.setObjectName("title_label")
        layout.addWidget(title_label)
        
        # ==================== 待审核帖子列表 ====================
        self.audit_table = QTableWidget()
        self.audit_table.setColumnCount(5)
        self.audit_table.setHorizontalHeaderLabels(["用户", "帖子内容", "发布时间", "状态", "操作"])
        
        # 设置列宽
        header = self.audit_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)  # 用户列自适应
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)          # 内容列拉伸
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)  # 时间列自适应
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # 状态列自适应
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)  # 操作列自适应
        
        layout.addWidget(self.audit_table)
        
        # 绑定双击事件，查看完整内容
        self.audit_table.cellDoubleClicked.connect(self.show_post_detail)
        
        self.setLayout(layout)
        
        # 初始化时加载待审核帖子
        self.load_pending_posts()
    
    def load_pending_posts(self):
        """加载待审核的帖子列表"""
        try:
            posts = PostController.get_pending_posts()
            
            # 清空表格
            self.audit_table.setRowCount(0)
            
            if not posts:
                # 如果没有待审核帖子，显示提示
                self.audit_table.setRowCount(1)
                no_data_item = QTableWidgetItem("暂无待审核的帖子")
                no_data_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.audit_table.setItem(0, 0, no_data_item)
                # 合并单元格
                self.audit_table.setSpan(0, 0, 1, 5)
                return
            
            # 填充数据
            for i, post in enumerate(posts):
                self.audit_table.insertRow(i)
                
                # 用户名
                username_item = QTableWidgetItem(post['username'])
                self.audit_table.setItem(i, 0, username_item)
                
                # 内容（截断显示）
                content = post['content']
                if len(content) > 50:
                    content = content[:50] + "..."
                content_item = QTableWidgetItem(content)
                self.audit_table.setItem(i, 1, content_item)
                
                # 发布时间
                time_item = QTableWidgetItem(str(post['create_time']))
                self.audit_table.setItem(i, 2, time_item)
                
                # 状态
                status_item = QTableWidgetItem("⏳ 待审核")
                self.audit_table.setItem(i, 3, status_item)
                
                # 操作按钮
                btn_widget = QWidget()
                btn_layout = QHBoxLayout(btn_widget)
                btn_layout.setContentsMargins(0, 0, 0, 0)
                btn_layout.setSpacing(5)
                
                btn_pass = QPushButton("✅ 通过")
                btn_pass.setObjectName("success_btn")
                btn_pass.setFixedWidth(70)
                btn_pass.clicked.connect(lambda checked, pid=post['id']: self.approve_post(pid))
                
                btn_reject = QPushButton("❌ 驳回")
                btn_reject.setObjectName("danger_btn")
                btn_reject.setFixedWidth(70)
                btn_reject.clicked.connect(lambda checked, pid=post['id']: self.reject_post(pid))
                
                btn_layout.addWidget(btn_pass)
                btn_layout.addWidget(btn_reject)
                self.audit_table.setCellWidget(i, 4, btn_widget)
            
            print(f"[INFO] 加载了 {len(posts)} 条待审核帖子")
        except Exception as e:
            print(f"[ERROR] 加载待审核帖子失败: {e}")
            QMessageBox.warning(self, "错误", f"加载待审核帖子失败: {str(e)}")
    
    # ==================== 交互逻辑方法 ====================
    
    def show_post_detail(self, row, col):
        """双击表格单元格查看完整文案"""
        if col == 1:  # 仅在点击“帖子内容”列时触发
            # 检查是否是“暂无数据”行
            if self.audit_table.rowCount() == 1 and self.audit_table.columnCount() > 0:
                 item = self.audit_table.item(0, 0)
                 if item and item.text() == "暂无待审核的帖子":
                     return

            content_item = self.audit_table.item(row, 1)
            user_item = self.audit_table.item(row, 0)
            
            if not content_item or not user_item:
                return

            content = content_item.text()
            user = user_item.text()
            
            from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QTextEdit, QPushButton
            
            dialog = QDialog(self)
            dialog.setWindowTitle(f"帖子详情 - {user}")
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
    
    def approve_post(self, post_id):
        """批准帖子"""
        reply = QMessageBox.question(
            self,
            "确认操作",
            "确定要通过这条帖子吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            admin_id = self.admin_info.get('id') if self.admin_info else None
            success, message = PostController.approve_post(post_id, admin_id)
            
            if success:
                QMessageBox.information(self, "成功", message)
                # 刷新列表
                self.load_pending_posts()
            else:
                QMessageBox.warning(self, "失败", message)
    
    def reject_post(self, post_id):
        """驳回帖子"""
        reply = QMessageBox.question(
            self,
            "确认操作",
            "确定要驳回这条帖子吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            admin_id = self.admin_info.get('id') if self.admin_info else None
            success, message = PostController.reject_post(post_id, admin_id)
            
            if success:
                QMessageBox.information(self, "成功", message)
                # 刷新列表
                self.load_pending_posts()
            else:
                QMessageBox.warning(self, "失败", message)
