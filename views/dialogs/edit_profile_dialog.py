"""
编辑个人资料对话框
功能：修改用户名、手机号
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, 
    QHBoxLayout, QMessageBox
)
from PyQt6.QtCore import Qt
from Controllers.user_controller import UserController


class EditProfileDialog(QDialog):
    def __init__(self, user_info, parent=None, operator_id=None):
        super().__init__(parent)
        
        self.user_info = user_info
        self.user_id = user_info.get('id')
        self.operator_id = operator_id  # 操作者ID，用于记录日志
        
        self.setWindowTitle("✏️ 编辑资料")
        self.setFixedSize(400, 280)
        self.setModal(True)
        
        layout = QVBoxLayout()
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)
        
        # 标题
        title_label = QLabel("编辑个人资料")
        title_label.setStyleSheet("font-size: 14pt; font-weight: bold; color: #B89BFF;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # 用户名输入
        username_layout = QVBoxLayout()
        username_label = QLabel("昵称：")
        username_label.setStyleSheet("color: #666;")
        username_layout.addWidget(username_label)
        
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("请输入昵称（2-20个字符）")
        self.username_input.setFixedHeight(35)
        # 预填充当前用户名
        current_username = user_info.get('username', '')
        self.username_input.setText(current_username)
        username_layout.addWidget(self.username_input)
        layout.addLayout(username_layout)
        
        # 手机号输入
        phone_layout = QVBoxLayout()
        phone_label = QLabel("手机号：")
        phone_label.setStyleSheet("color: #666;")
        phone_layout.addWidget(phone_label)
        
        self.phone_input = QLineEdit()
        self.phone_input.setPlaceholderText("请输入11位手机号（可选）")
        self.phone_input.setFixedHeight(35)
        # 预填当前手机号
        from Controllers.user_controller import UserController
        user_data = UserController.get_user_info(self.user_id)
        if user_data and user_data.get('phone'):
            self.phone_input.setText(user_data['phone'])
        phone_layout.addWidget(self.phone_input)
        layout.addLayout(phone_layout)
        
        # 提示信息
        tip_label = QLabel("💡 提示：头像上传功能暂未开放")
        tip_label.setStyleSheet("color: #999; font-size: 9pt;")
        tip_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(tip_label)
        
        # 按钮区域
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        cancel_btn = QPushButton("取消")
        cancel_btn.setFixedHeight(40)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        save_btn = QPushButton("保存修改")
        save_btn.setObjectName("success_btn")
        save_btn.setFixedHeight(40)
        save_btn.clicked.connect(self.handle_save_profile)
        btn_layout.addWidget(save_btn)
        
        layout.addLayout(btn_layout)
        
        self.setLayout(layout)
    
    def handle_save_profile(self):
        """处理保存资料逻辑"""
        new_username = self.username_input.text().strip()
        new_phone = self.phone_input.text().strip()
        
        # 验证用户名
        if not new_username:
            QMessageBox.warning(self, "提示", "昵称不能为空")
            return
        
        if len(new_username) < 2:
            QMessageBox.warning(self, "提示", "昵称至少需要2个字符")
            return
        
        if len(new_username) > 20:
            QMessageBox.warning(self, "提示", "昵称不能超过20个字符")
            return
        
        # 验证手机号（如果填写了）
        if new_phone and len(new_phone) != 11:
            QMessageBox.warning(self, "提示", "手机号格式不正确，应为11位数字")
            return
        
        # 更新用户名
        if new_username != self.user_info.get('username'):
            success, message = UserController.update_username(self.user_id, new_username)
            if not success:
                QMessageBox.warning(self, "失败", f"修改昵称失败：{message}")
                return
        
        # 更新手机号
        if new_phone != self.user_info.get('phone', ''):
            success, message = UserController.update_phone(self.user_id, new_phone if new_phone else None)
            if not success:
                QMessageBox.warning(self, "失败", f"修改手机号失败：{message}")
                return
        
        QMessageBox.information(self, "成功", "资料修改成功！")
        self.accept()  # 关闭对话框并返回成功