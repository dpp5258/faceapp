"""
用户审核与账号管理页（管理员）
功能：新用户审核、账号封禁/删除、信息修改
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, 
    QPushButton, QHBoxLayout, QHeaderView, QMessageBox
)
from ..styles.style_manager import apply_global_style
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from Controllers.user_controller import UserController
from models.user_model import UserModel

class UserAuditPage(QWidget):
    def __init__(self, admin_info=None):
        super().__init__()
        
        # 存储管理员信息
        self.admin_info = admin_info
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        # ==================== 标题 ====================
        title_label = QLabel("👥 用户账号管理")
        title_label.setObjectName("title_label")
        layout.addWidget(title_label)
        
        # ==================== 用户列表表格 ====================
        self.user_table = QTableWidget()
        self.user_table.setColumnCount(6)
        self.user_table.setHorizontalHeaderLabels(["用户名", "手机号", "注册时间", "状态", "颜值分", "操作"])
        
        # 设置列宽
        header = self.user_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)  # 用户名自适应
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)  # 手机号自适应
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)  # 时间自适应
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # 状态自适应
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)  # 颜值分自适应
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)          # 操作列拉伸
        
        # 从数据库加载用户数据
        self.load_users_data()
        
        layout.addWidget(self.user_table)
        
        # 绑定双击事件，查看用户详细信息
        self.user_table.cellDoubleClicked.connect(self.show_user_detail)
        
        self.setLayout(layout)
    
    def load_users_data(self):
        """从数据库加载用户数据"""
        users = UserController.get_all_users()
        self.user_table.setRowCount(len(users))
        
        for row_idx, user in enumerate(users):
            # user 结构: (id, username, password, phone, face_vector, role, status, create_time)
            user_id, username, _, phone, _, _, status, create_time = user
            
            # 获取该用户的颜值分（如果有测评记录）
            from models.assessments_model import AssessmentModel
            assessments = AssessmentModel.get_all_assessments_by_user(user_id)
            avg_score = "-"
            if assessments:
                total_score = sum(assessment[2] for assessment in assessments)  # assessment[2] 是 beauty_score
                avg_score = f"{total_score / len(assessments):.1f}"
            
            # 设置表格项
            self.user_table.setItem(row_idx, 0, QTableWidgetItem(str(username)))
            self.user_table.setItem(row_idx, 1, QTableWidgetItem(str(phone) if phone else "-"))
            self.user_table.setItem(row_idx, 2, QTableWidgetItem(str(create_time)))
            
            # 根据状态显示不同的文本
            status_text = self.format_status_display(status)
            self.user_table.setItem(row_idx, 3, QTableWidgetItem(status_text))
            
            self.user_table.setItem(row_idx, 4, QTableWidgetItem(avg_score))
            
            # 根据用户状态创建对应的操作按钮
            btn_widget = self.create_action_buttons(user_id, status, row_idx)
            self.user_table.setCellWidget(row_idx, 5, btn_widget)
    
    def format_status_display(self, status):
        """将状态值转换为显示文本"""
        status_map = {
            'pending': '⏳ 待审核',
            'approved': '✅ 正常',
            'banned': '🚫 已封禁',
            'rejected': '❌ 已拒绝'
        }
        return status_map.get(status, status)
    
    def create_action_buttons(self, user_id, status, row_idx):
        """根据用户状态创建对应的操作按钮"""
        btn_widget = QWidget()
        btn_layout = QHBoxLayout(btn_widget)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        btn_layout.setSpacing(5)
        
        if status == 'pending':
            # 待审核用户：通过、拒绝
            btn_approve = QPushButton("✅ 通过")
            btn_approve.setObjectName("success_btn")
            btn_approve.setFixedWidth(70)
            btn_approve.clicked.connect(lambda: self.approve_user(user_id, row_idx))
            
            btn_reject = QPushButton("❌ 拒绝")
            btn_reject.setObjectName("danger_btn")
            btn_reject.setFixedWidth(70)
            btn_reject.clicked.connect(lambda: self.reject_user(user_id, row_idx))
            
            btn_layout.addWidget(btn_approve)
            btn_layout.addWidget(btn_reject)
        
        elif status == 'approved':
            # 已批准用户：编辑、封禁、删除
            btn_edit = QPushButton("✏️ 编辑")
            btn_edit.setFixedWidth(70)
            btn_edit.clicked.connect(lambda: self.edit_user(user_id, row_idx))
            
            btn_ban = QPushButton("🚫 封禁")
            btn_ban.setObjectName("danger_btn")
            btn_ban.setFixedWidth(70)
            btn_ban.clicked.connect(lambda: self.ban_user(user_id, row_idx))
            
            btn_delete = QPushButton("🗑️ 删除")
            btn_delete.setObjectName("danger_btn")
            btn_delete.setFixedWidth(70)
            btn_delete.clicked.connect(lambda: self.delete_user(user_id, row_idx))
            
            btn_layout.addWidget(btn_edit)
            btn_layout.addWidget(btn_ban)
            btn_layout.addWidget(btn_delete)
        
        elif status == 'banned':
            # 已封禁用户：解封、删除
            btn_unban = QPushButton("✅ 解封")
            btn_unban.setObjectName("success_btn")
            btn_unban.setFixedWidth(70)
            btn_unban.clicked.connect(lambda: self.unban_user(user_id, row_idx))
            
            btn_delete = QPushButton("🗑️ 删除")
            btn_delete.setObjectName("danger_btn")
            btn_delete.setFixedWidth(70)
            btn_delete.clicked.connect(lambda: self.delete_user(user_id, row_idx))
            
            btn_layout.addWidget(btn_unban)
            btn_layout.addWidget(btn_delete)
        
        else:
            # 其他状态：显示删除按钮
            btn_delete = QPushButton("🗑️ 删除")
            btn_delete.setObjectName("danger_btn")
            btn_delete.setFixedWidth(70)
            btn_delete.clicked.connect(lambda: self.delete_user(user_id, row_idx))
            
            btn_layout.addWidget(btn_delete)
        
        return btn_widget
    
    # ==================== 交互逻辑方法 ====================
    
    def show_user_detail(self, row, col):
        """双击表格单元格查看用户完整信息"""
        username = self.user_table.item(row, 0).text()
        phone = self.user_table.item(row, 1).text()
        reg_time = self.user_table.item(row, 2).text()
        status = self.user_table.item(row, 3).text()
        score = self.user_table.item(row, 4).text()
        
        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton
        
        dialog = QDialog(self)
        dialog.setWindowTitle(f"用户详情 - {username}")
        dialog.resize(350, 250)
        
        d_layout = QVBoxLayout(dialog)
        
        info_labels = [
            f"用户名: {username}",
            f"手机号: {phone}",
            f"注册时间: {reg_time}",
            f"当前状态: {status}",
            f"颜值评分: {score}"
        ]
        
        for info in info_labels:
            label = QLabel(info)
            label.setStyleSheet("font-size: 11pt; padding: 5px;")
            d_layout.addWidget(label)
        
        d_layout.addStretch()
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(dialog.close)
        d_layout.addWidget(close_btn)
        
        dialog.exec()

    # ==================== 用户管理功能实现 ====================
    
    def approve_user(self, user_id, row_index):
        """批准用户注册"""
        admin_id = self.admin_info.get('id') if self.admin_info else None
        success, message = UserController.approve_user(user_id, admin_id)
        
        if success:
            QMessageBox.information(self, "成功", message)
            # 刷新表格数据
            self.load_users_data()
        else:
            QMessageBox.warning(self, "错误", message)
    
    def reject_user(self, user_id, row_index):
        """拒绝用户注册"""
        admin_id = self.admin_info.get('id') if self.admin_info else None
        success, message = UserController.reject_user(user_id, admin_id)
        
        if success:
            QMessageBox.information(self, "成功", message)
            # 刷新表格数据
            self.load_users_data()
        else:
            QMessageBox.warning(self, "错误", message)
    
    def edit_user(self, user_id, row_index):
        """编辑用户信息"""
        # 获取用户信息
        from models.user_model import UserModel
        from models.security_logs_model import SecurityLogModel
        from ..dialogs.edit_profile_dialog import EditProfileDialog

        # 获取用户详细信息
        user_data = UserModel.get_user_by_id(user_id)
        if not user_data:
            QMessageBox.warning(self, "错误", "用户不存在")
            return

        # 构造用户信息字典
        user_info = {
            'id': user_data[0],
            'username': user_data[1],
            'phone': user_data[3],
            'role': user_data[5],
            'status': user_data[6],
            'create_time': user_data[7]
        }

        # 弹出编辑对话框，操作者是管理员
        admin_id = self.admin_info.get('id') if self.admin_info else None
        dialog = EditProfileDialog(user_info, self, operator_id=admin_id)
        if dialog.exec():
            # 编辑成功后刷新数据
            self.load_users_data()
            
            # 记录管理员编辑用户信息的日志
            if admin_id:
                SecurityLogModel.create_log(
                    admin_id,
                    'admin_edit_user',
                    f'管理员编辑了用户 {user_id} 的信息'
                )
    
    def ban_user(self, user_id, row_index):
        """封禁用户"""
        reply = QMessageBox.question(
            self, "确认封禁", f"确定要封禁用户ID为 {user_id} 的账户吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            admin_id = self.admin_info.get('id') if self.admin_info else None
            success, message = UserController.ban_user(user_id, admin_id)
            
            if success:
                QMessageBox.information(self, "成功", message)
                # 刷新表格数据
                self.load_users_data()
            else:
                QMessageBox.warning(self, "错误", message)
    
    def unban_user(self, user_id, row_index):
        """解封用户"""
        reply = QMessageBox.question(
            self, "确认解封", f"确定要解封用户ID为 {user_id} 的账户吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            admin_id = self.admin_info.get('id') if self.admin_info else None
            success, message = UserController.unban_user(user_id, admin_id)
            
            if success:
                QMessageBox.information(self, "成功", message)
                # 刷新表格数据
                self.load_users_data()
            else:
                QMessageBox.warning(self, "错误", message)
    
    def delete_user(self, user_id, row_index):
        """删除用户"""
        reply = QMessageBox.question(
            self, "确认删除", f"确定要删除用户ID为 {user_id} 的账户吗？此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            admin_id = self.admin_info.get('id') if self.admin_info else None
            success, message = UserController.delete_user(user_id, admin_id)
            
            if success:
                QMessageBox.information(self, "成功", message)
                # 刷新表格数据
                self.load_users_data()
            else:
                QMessageBox.warning(self, "错误", message)