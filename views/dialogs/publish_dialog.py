"""
发布动态/内容的弹窗
功能：文案输入、图片上传、预览、发布
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QTextEdit, QPushButton, QLabel, 
    QHBoxLayout, QFileDialog, QFrame
)
from PyQt6.QtGui import QPixmap
from PyQt6.QtCore import Qt
from ..styles.style_manager import apply_global_style

class PublishDialog(QDialog):
    def __init__(self, user_id=None):
        super().__init__()
        self.setWindowTitle("✍️ 发布新动态")
        self.resize(500, 450)
        
        # 存储用户ID
        self.user_id = user_id
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)
        
        # ==================== 标题 ====================
        title_label = QLabel("发布新动态")
        title_label.setObjectName("title_label")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title_label)
        
        # ==================== 文案输入区域 ====================
        layout.addWidget(QLabel("📝 文案内容:"))
        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText("分享你的心情、颜值测评结果或护肤心得...")
        self.text_edit.setMinimumHeight(100)
        layout.addWidget(self.text_edit)
        
        # ==================== 图片上传区域 ====================
        img_layout = QHBoxLayout()
        
        # 图片预览框
        self.image_preview = QLabel("🖼️ 图片预览区域")
        self.image_preview.setObjectName("card_frame")
        self.image_preview.setFixedSize(150, 150)
        self.image_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_preview.setStyleSheet("color: #999; font-size: 10pt;")
        img_layout.addWidget(self.image_preview)
        
        # 右侧按钮组
        btn_group_layout = QVBoxLayout()
        
        btn_select_image = QPushButton("📷 选择图片")
        btn_select_image.setFixedWidth(120)
        btn_select_image.clicked.connect(self.select_image)
        btn_group_layout.addWidget(btn_select_image)
        
        btn_remove_image = QPushButton("❌ 移除图片")
        btn_remove_image.setFixedWidth(120)
        btn_remove_image.setObjectName("danger_btn")
        btn_remove_image.clicked.connect(self.remove_image)
        btn_group_layout.addWidget(btn_remove_image)
        
        btn_group_layout.addStretch()
        img_layout.addLayout(btn_group_layout)
        
        layout.addLayout(img_layout)
        
        # ==================== 底部操作按钮 ====================
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        btn_cancel = QPushButton("取消")
        btn_cancel.setFixedWidth(80)
        btn_cancel.clicked.connect(self.reject)  # 关闭弹窗
        btn_layout.addWidget(btn_cancel)
        
        btn_submit = QPushButton("✅ 发布")
        btn_submit.setObjectName("success_btn")
        btn_submit.setFixedWidth(80)
        btn_submit.clicked.connect(self.submit_post)  # 绑定发布事件
        btn_layout.addWidget(btn_submit)
        
        layout.addLayout(btn_layout)
        self.setLayout(layout)
        
        # 存储选中的图片路径
        self.selected_image_path = None
    
    # ==================== 图片处理方法 ====================
    
    def select_image(self):
        """选择本地图片并预览"""
        from utils.image_handler import save_uploaded_image
        
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择图片",
            "",
            "图片文件 (*.png *.jpg *.jpeg *.bmp *.gif)"
        )
        
        if file_path:
            # 使用工具函数保存图片并获取相对路径
            relative_path = save_uploaded_image(file_path, 'posts')
            
            if relative_path:
                self.selected_image_path = relative_path
                # 加载并显示图片
                pixmap = QPixmap(file_path)
                scaled_pixmap = pixmap.scaled(
                    150, 150, 
                    Qt.AspectRatioMode.KeepAspectRatio, 
                    Qt.TransformationMode.SmoothTransformation
                )
                self.image_preview.setPixmap(scaled_pixmap)
                print(f"[INFO] 已选择图片: {file_path} -> 上传至: {relative_path}")
            else:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "错误", "图片上传失败")
    
    def remove_image(self):
        """移除已选择的图片"""
        self.selected_image_path = None
        self.image_preview.clear()
        self.image_preview.setText("🖼️ 图片预览区域")
        print("[INFO] 已移除图片")
    
    # ==================== 预留方法（待实现逻辑） ====================
    
    def submit_post(self):
        """提交动态到数据库"""
        from Controllers.post_controller import PostController
        
        content = self.text_edit.toPlainText().strip()
        image_path = self.selected_image_path
        
        if not content and not image_path:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "提示", "请输入文案或选择图片")
            return
        
        # 检查 user_id
        if not self.user_id:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "错误", "用户未登录，无法发布")
            return
        
        # 调用控制器发布帖子
        success, message = PostController.create_post(
            user_id=self.user_id, 
            content=content, 
            image_path=image_path
        )
        
        if success:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(self, "成功", message)
            self.accept()  # 关闭弹窗并返回 Accepted
        else:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "错误", message)