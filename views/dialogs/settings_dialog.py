"""
个人设置弹窗
功能：修改昵称、头像、密码、背景音乐开关、退出登录等
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
    QPushButton, QCheckBox, QFileDialog, QFrame, QMessageBox
)
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import Qt
from ..styles.style_manager import apply_global_style

class SettingsDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("⚙️ 个人设置")
        self.resize(450, 500)
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(12)
        
        # ==================== 标题 ====================
        title_label = QLabel("⚙️ 个人设置")
        title_label.setObjectName("title_label")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # ==================== 头像设置区域 ====================
        avatar_frame = QFrame()
        avatar_frame.setObjectName("card_frame")
        avatar_layout = QHBoxLayout(avatar_frame)
        
        # 头像预览
        self.avatar_preview = QLabel("👤")
        self.avatar_preview.setObjectName("avatar_placeholder")
        self.avatar_preview.setFixedSize(80, 80)
        self.avatar_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar_layout.addWidget(self.avatar_preview)
        
        # 头像操作按钮
        avatar_btn_layout = QVBoxLayout()
        
        btn_change_avatar = QPushButton("📷 更换头像")
        btn_change_avatar.setFixedWidth(120)
        btn_change_avatar.clicked.connect(self.change_avatar)
        avatar_btn_layout.addWidget(btn_change_avatar)
        
        btn_remove_avatar = QPushButton("❌ 移除头像")
        btn_remove_avatar.setFixedWidth(120)
        btn_remove_avatar.setObjectName("danger_btn")
        btn_remove_avatar.clicked.connect(self.remove_avatar)
        avatar_btn_layout.addWidget(btn_remove_avatar)
        
        avatar_btn_layout.addStretch()
        avatar_layout.addLayout(avatar_btn_layout)
        
        layout.addWidget(avatar_frame)
        
        # ==================== 昵称修改 ====================
        nickname_layout = QHBoxLayout()
        nickname_layout.addWidget(QLabel("👤 昵称:"))
        self.nickname_input = QLineEdit()
        self.nickname_input.setPlaceholderText("请输入新昵称")
        self.nickname_input.setText("AI_探索者")  # 默认值（后续从数据库加载）
        nickname_layout.addWidget(self.nickname_input)
        layout.addLayout(nickname_layout)
        
        # ==================== 手机号显示（只读） ====================
        phone_layout = QHBoxLayout()
        phone_layout.addWidget(QLabel("📱 手机号:"))
        self.phone_label = QLabel("138****8000")  # 脱敏显示
        self.phone_label.setStyleSheet("color: #999;")
        phone_layout.addWidget(self.phone_label)
        phone_layout.addStretch()
        layout.addLayout(phone_layout)
        
        # ==================== 密码修改 ====================
        pwd_layout = QHBoxLayout()
        pwd_layout.addWidget(QLabel("🔒 新密码:"))
        self.new_pwd_input = QLineEdit()
        self.new_pwd_input.setPlaceholderText("留空则不修改")
        self.new_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        pwd_layout.addWidget(self.new_pwd_input)
        layout.addLayout(pwd_layout)
        
        confirm_pwd_layout = QHBoxLayout()
        confirm_pwd_layout.addWidget(QLabel("🔒 确认密码:"))
        self.confirm_pwd_input = QLineEdit()
        self.confirm_pwd_input.setPlaceholderText("再次输入新密码")
        self.confirm_pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        confirm_pwd_layout.addWidget(self.confirm_pwd_input)
        layout.addLayout(confirm_pwd_layout)
        
        # ==================== 背景音乐开关 ====================
        bgm_layout = QHBoxLayout()
        bgm_layout.addWidget(QLabel("🎵 背景音乐:"))
        self.bgm_checkbox = QCheckBox("启用背景音乐")
        self.bgm_checkbox.setChecked(True)  # 默认开启
        bgm_layout.addWidget(self.bgm_checkbox)
        bgm_layout.addStretch()
        layout.addLayout(bgm_layout)
        
        # ==================== 分割线 ====================
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        line.setStyleSheet("color: #333;")
        layout.addWidget(line)
        
        # ==================== 底部操作按钮 ====================
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        btn_logout = QPushButton("🚪 退出登录")
        btn_logout.setObjectName("danger_btn")
        btn_logout.setFixedWidth(100)
        btn_logout.clicked.connect(self.logout)
        btn_layout.addWidget(btn_logout)
        
        btn_cancel = QPushButton("取消")
        btn_cancel.setFixedWidth(80)
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_cancel)
        
        btn_save = QPushButton("💾 保存")
        btn_save.setObjectName("success_btn")
        btn_save.setFixedWidth(80)
        # TODO: 绑定保存事件
        # btn_save.clicked.connect(self.save_settings)
        btn_layout.addWidget(btn_save)
        
        layout.addLayout(btn_layout)
        self.setLayout(layout)
        
        # 存储选中的头像路径
        self.selected_avatar_path = None
    
    # ==================== 头像处理方法 ====================
    
    def change_avatar(self):
        """选择本地图片作为头像"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择头像",
            "",
            "图片文件 (*.png *.jpg *.jpeg *.bmp)"
        )
        
        if file_path:
            self.selected_avatar_path = file_path
            # 加载并显示头像
            pixmap = QPixmap(file_path)
            scaled_pixmap = pixmap.scaled(
                80, 80, 
                Qt.AspectRatioMode.KeepAspectRatio, 
                Qt.TransformationMode.SmoothTransformation
            )
            self.avatar_preview.setPixmap(scaled_pixmap)
            print(f"[INFO] 已选择头像: {file_path}")
    
    def remove_avatar(self):
        """移除头像，恢复默认占位符"""
        self.selected_avatar_path = None
        self.avatar_preview.clear()
        self.avatar_preview.setText("👤")
        print("[INFO] 已移除头像")
    
    # ==================== 预留方法（待实现逻辑） ====================
    
    def save_settings(self):
        """保存设置到数据库"""
        # TODO:
        # 1. 获取昵称: nickname = self.nickname_input.text()
        # 2. 获取新密码: new_pwd = self.new_pwd_input.text()
        # 3. 获取头像路径: avatar_path = self.selected_avatar_path
        # 4. 获取背景音乐状态: bgm_enabled = self.bgm_checkbox.isChecked()
        # 5. 调用 UserModel.update_user_info(user_id, nickname, new_pwd, avatar_path, bgm_enabled)
        # 6. 关闭弹窗: self.accept()
        
        nickname = self.nickname_input.text()
        new_pwd = self.new_pwd_input.text()
        confirm_pwd = self.confirm_pwd_input.text()
        
        # 验证密码一致性
        if new_pwd and new_pwd != confirm_pwd:
            QMessageBox.warning(self, "错误", "两次输入的密码不一致！")
            return
        
        print(f"[TODO] 保存设置:")
        print(f"  - 昵称: {nickname}")
        print(f"  - 新密码: {'***' if new_pwd else '未修改'}")
        print(f"  - 头像: {self.selected_avatar_path or '未修改'}")
        print(f"  - 背景音乐: {'开启' if self.bgm_checkbox.isChecked() else '关闭'}")
        # self.accept()  # 关闭弹窗并返回 Accepted
    
    def logout(self):
        """退出登录"""
        reply = QMessageBox.question(
            self,
            "确认退出",
            "确定要退出登录吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            print("[INFO] 用户退出登录")
            # TODO: 
            # 1. 清除会话/Token
            # 2. 关闭主窗口
            # 3. 重新打开登录窗口
            self.reject()
            # self.parent().close()  # 关闭主窗口
