"""
修改密码对话框
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton, 
    QHBoxLayout, QMessageBox
)
from PyQt6.QtCore import Qt
from Controllers.user_controller import UserController


class ChangePasswordDialog(QDialog):
    def __init__(self, user_id, parent=None):
        super().__init__(parent)
        
        self.user_id = user_id
        self.setWindowTitle("🔒 修改密码")
        self.setFixedSize(400, 250)
        self.setModal(True)
        
        layout = QVBoxLayout()
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)
        
        # 标题
        title_label = QLabel("修改登录密码")
        title_label.setStyleSheet("font-size: 14pt; font-weight: bold; color: #B89BFF;")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # 旧密码输入
        old_pwd_layout = QVBoxLayout()
        old_pwd_label = QLabel("旧密码：")
        old_pwd_label.setStyleSheet("color: #666;")
        old_pwd_layout.addWidget(old_pwd_label)
        
        self.old_password_input = QLineEdit()
        self.old_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.old_password_input.setPlaceholderText("请输入当前密码")
        self.old_password_input.setFixedHeight(35)
        old_pwd_layout.addWidget(self.old_password_input)
        layout.addLayout(old_pwd_layout)
        
        # 新密码输入
        new_pwd_layout = QVBoxLayout()
        new_pwd_label = QLabel("新密码：")
        new_pwd_label.setStyleSheet("color: #666;")
        new_pwd_layout.addWidget(new_pwd_label)
        
        self.new_password_input = QLineEdit()
        self.new_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_password_input.setPlaceholderText("请输入新密码（至少6位）")
        self.new_password_input.setFixedHeight(35)
        new_pwd_layout.addWidget(self.new_password_input)
        layout.addLayout(new_pwd_layout)
        
        # 确认新密码
        confirm_pwd_layout = QVBoxLayout()
        confirm_pwd_label = QLabel("确认新密码：")
        confirm_pwd_label.setStyleSheet("color: #666;")
        confirm_pwd_layout.addWidget(confirm_pwd_label)
        
        self.confirm_password_input = QLineEdit()
        self.confirm_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_password_input.setPlaceholderText("请再次输入新密码")
        self.confirm_password_input.setFixedHeight(35)
        confirm_pwd_layout.addWidget(self.confirm_password_input)
        layout.addLayout(confirm_pwd_layout)
        
        # 按钮区域
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        cancel_btn = QPushButton("取消")
        cancel_btn.setFixedHeight(40)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        confirm_btn = QPushButton("确认修改")
        confirm_btn.setObjectName("success_btn")
        confirm_btn.setFixedHeight(40)
        confirm_btn.clicked.connect(self.handle_change_password)
        btn_layout.addWidget(confirm_btn)
        
        layout.addLayout(btn_layout)
        
        self.setLayout(layout)
    
    def handle_change_password(self):
        """处理修改密码逻辑"""
        old_password = self.old_password_input.text().strip()
        new_password = self.new_password_input.text().strip()
        confirm_password = self.confirm_password_input.text().strip()
        
        # 验证输入
        if not old_password:
            QMessageBox.warning(self, "提示", "请输入旧密码")
            return
        
        if not new_password:
            QMessageBox.warning(self, "提示", "请输入新密码")
            return
        
        if len(new_password) < 6:
            QMessageBox.warning(self, "提示", "新密码至少需要6个字符")
            return
        
        if new_password != confirm_password:
            QMessageBox.warning(self, "提示", "两次输入的新密码不一致")
            return
        
        if old_password == new_password:
            QMessageBox.warning(self, "提示", "新密码不能与旧密码相同")
            return
        
        # 调用控制器修改密码
        # ⚠️ Q4 修复：原来走 UserController.update_password（直接比对明文），
        # 哈希账号即使输对旧密码也会提示"旧密码错误"。现在统一走 auth_service。
        from Controllers.auth_controller import AuthController
        success, message = AuthController.handle_change_password(
            self.user_id,
            old_password,
            new_password,
            confirm_password
        )
        
        if success:
            QMessageBox.information(self, "成功", message)
            self.accept()  # 关闭对话框并返回成功
        else:
            QMessageBox.warning(self, "失败", message)
