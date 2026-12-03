"""
个人中心页（普通用户）
功能：个人信息展示、编辑资料、修改密码、导出数据、背景音乐开关、退出登录

P5-7 清理掉的死 UI：
  · 「📜 历史记录」按钮 —— 对应页面已在 P5-5 删除，点下去只会弹「功能开发中」
  · 「我的发布 / 我的收藏 / 消息通知」三个菜单项 —— 同属已裁掉的社交功能，全是空壳
  · admin 专属菜单分支 —— 管理员进 AdminWindow，不会走到这里

P5-4：新增「📤 导出数据」—— 补上 JSON 导出这个唯一缺口（服务层见
`services/export_service.py`）。
"""

import os

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QHBoxLayout, 
    QListWidget, QFrame, QMessageBox, QFileDialog
)
from PyQt6.QtCore import Qt
from ..styles.style_manager import apply_global_style
from Controllers.user_controller import UserController
from services import export_service

class ProfilePage(QWidget):
    def __init__(self, user_info=None):
        super().__init__()
        
        # 存储当前用户信息
        self.user_info = user_info or {}
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # ==================== 顶部个人信息卡片 ====================
        info_card = QFrame()
        info_card.setObjectName("card_frame")
        info_layout = QVBoxLayout(info_card)
        info_layout.setSpacing(10)
        
        # 标题
        title_label = QLabel("👤 个人中心")
        title_label.setObjectName("title_label")
        info_layout.addWidget(title_label)
        
        # 头像和基本信息区域
        header_layout = QHBoxLayout()
        
        # 头像占位符
        self.avatar_label = QLabel("头像")
        self.avatar_label.setObjectName("avatar_placeholder")
        self.avatar_label.setFixedSize(100, 100)
        self.avatar_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_label.setStyleSheet("""
            QLabel#avatar_placeholder {
                background-color: #E8E0FF;
                border: 3px solid #B89BFF;
                border-radius: 50px;
                font-size: 14pt;
                color: #B89BFF;
            }
        """)
        header_layout.addWidget(self.avatar_label)
        
        # 用户详细信息
        detail_layout = QVBoxLayout()
        detail_layout.setSpacing(8)
        
        self.username_label = QLabel("加载中...")
        self.username_label.setStyleSheet("font-size: 14pt; font-weight: bold; color: #333;")
        detail_layout.addWidget(self.username_label)
        
        self.user_id_label = QLabel("ID: -")
        self.user_id_label.setStyleSheet("color: #666;")
        detail_layout.addWidget(self.user_id_label)
        
        self.phone_label = QLabel("手机: 未绑定")
        self.phone_label.setStyleSheet("color: #666;")
        detail_layout.addWidget(self.phone_label)
        
        self.role_label = QLabel("角色: 普通用户")
        self.role_label.setStyleSheet("color: #666;")
        detail_layout.addWidget(self.role_label)
        
        header_layout.addLayout(detail_layout)
        header_layout.addStretch()
        
        info_layout.addLayout(header_layout)
        
        layout.addWidget(info_card)
        
        # ==================== 功能按钮区域 ====================
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        
        btn_edit_profile = QPushButton("✏️ 编辑资料")
        btn_edit_profile.setFixedHeight(40)
        btn_edit_profile.clicked.connect(self.edit_profile)
        btn_layout.addWidget(btn_edit_profile)
        
        btn_change_password = QPushButton("🔒 修改密码")
        btn_change_password.setFixedHeight(40)
        btn_change_password.clicked.connect(self.change_password)
        btn_layout.addWidget(btn_change_password)

        btn_export = QPushButton("📤 导出数据")
        btn_export.setFixedHeight(40)
        btn_export.setToolTip("把你这台电脑上的全部记录导出成一个 JSON 文件")
        btn_export.clicked.connect(self.export_data)
        btn_layout.addWidget(btn_export)
        
        # 添加背景音乐控制按钮
        from utils.bgm_manager import BGMManager
        self.bgm_manager = BGMManager()
        self.btn_bgm_control = QPushButton("🎵 背景音乐")
        self.btn_bgm_control.setFixedHeight(40)
        self.btn_bgm_control.clicked.connect(self.toggle_bgm)
        btn_layout.addWidget(self.btn_bgm_control)
        
        layout.addLayout(btn_layout)
        
        # 初始化背景音乐按钮状态
        self.update_bgm_button_state()
        
        # ==================== 功能列表 ====================
        list_title = QLabel("⚙️ 功能菜单")
        list_title.setStyleSheet("font-weight: bold; color: #B89BFF; margin-top: 10px;")
        layout.addWidget(list_title)
        
        self.function_list = QListWidget()

        # P5-7：只剩三项真正能用的。
        # 原来还有「我的发布 / 我的收藏 / 消息通知」，对应的社交功能已在 P5-5 删除，
        # 点下去只会弹「功能开发中…」，属于纯空壳，已移除。
        self.function_list.addItems([
            "❓ 帮助与反馈",
            "🎵 背景音乐开关",
            "🚪 退出登录"
        ])
        
        self.function_list.itemClicked.connect(self.handle_menu_click)
        layout.addWidget(self.function_list)
        
        self.setLayout(layout)
        
        # 初始化时加载用户信息
        self.load_user_info()
    
    def load_user_info(self):
        """加载并显示用户信息"""
        if not self.user_info:
            self.username_label.setText("未登录")
            return
        
        try:
            user_id = self.user_info.get('id')
            if not user_id:
                return
            
            # 从数据库获取最新用户信息
            user_data = UserController.get_user_info(user_id)
            
            if user_data:
                # 更新界面显示
                self.username_label.setText(f"昵称: {user_data['username']}")
                self.user_id_label.setText(f"ID: {user_data['id']}")
                
                # 手机号
                phone = user_data.get('phone')
                if phone:
                    self.phone_label.setText(f"手机: {phone}")
                else:
                    self.phone_label.setText("手机: 未绑定")
                
                # 角色
                role = user_data.get('role', 'user')
                role_text = "管理员" if role == 'admin' else "普通用户"
                self.role_label.setText(f"角色: {role_text}")
                
                print(f"[INFO] 已加载用户信息: {user_data['username']}")
            else:
                print("[WARNING] 无法获取用户信息")
        except Exception as e:
            print(f"[ERROR] 加载用户信息失败: {e}")
    
    def edit_profile(self):
        """编辑个人资料"""
        if not self.user_info or not self.user_info.get('id'):
            QMessageBox.warning(self, "提示", "请先登录")
            return
        
        from ..dialogs.edit_profile_dialog import EditProfileDialog
        dialog = EditProfileDialog(self.user_info, self)
        
        if dialog.exec():  # 用户点击保存并成功
            # 刷新页面显示
            self.load_user_info()
    
    def change_password(self):
        """修改密码"""
        if not self.user_info or not self.user_info.get('id'):
            QMessageBox.warning(self, "提示", "请先登录")
            return
        
        from ..dialogs.change_password_dialog import ChangePasswordDialog
        dialog = ChangePasswordDialog(self.user_info['id'], self)
        dialog.exec()

    def export_data(self):
        """导出我的全部数据为 JSON 文件（P5-4 的 JSON 导出）。

        只导出**当前登录账号自己**的记录 —— 查询全部带 `WHERE user_id = ?`，
        由 `services.export_service` 保证，且结果里不含任何凭据字段。
        """
        user_id = (self.user_info or {}).get('id')
        if not user_id:
            QMessageBox.warning(self, "提示", "请先登录")
            return

        try:
            payload = export_service.export_user(user_id)
        except Exception as e:                                # noqa: BLE001
            QMessageBox.warning(self, "导出失败", f"读取数据时出错：{e}")
            return

        if payload is None:
            QMessageBox.warning(self, "导出失败", "账号不存在")
            return

        default_dir = os.path.join(os.path.expanduser('~'), 'Downloads')
        if not os.path.isdir(default_dir):
            default_dir = os.path.expanduser('~')
        default_path = os.path.join(default_dir,
                                    export_service.filename_for(payload))

        path, _ = QFileDialog.getSaveFileName(
            self, "导出我的数据", default_path, "JSON 文件 (*.json)")
        if not path:
            return                                     # 用户取消了

        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(export_service.to_json_text(payload))
        except OSError as e:
            QMessageBox.warning(self, "导出失败", f"写入文件失败：{e}")
            return

        counts = payload.get('counts') or {}
        QMessageBox.information(
            self, "导出成功",
            f"已保存到：\n{path}\n\n"
            f"检测记录 {counts.get('assessments_in_file', 0)} 条"
            f"（其中演示数据 {counts.get('demo_records', 0)} 条）\n"
            f"审计日志 {counts.get('security_logs_in_file', 0)} 条\n\n"
            "文件里不含图片本体，也不含任何密码/令牌。")
    
    def handle_menu_click(self, item):
        """处理菜单点击事件（只有三项真正可用）"""
        text = item.text()

        if "帮助与反馈" in text:
            QMessageBox.information(self, "帮助", "如有问题请联系管理员")
        elif "背景音乐" in text:
            self.toggle_bgm()
            self.update_bgm_button_state()
        elif "退出登录" in text:
            self.logout()

    def toggle_bgm(self):
        """切换背景音乐状态"""
        if self.bgm_manager.is_enabled():
            self.bgm_manager.set_enabled(False)
            self.btn_bgm_control.setText("🔇 背景音乐: 关")
        else:
            self.bgm_manager.set_enabled(True)
            self.btn_bgm_control.setText("🔊 背景音乐: 开")
    
    def update_bgm_button_state(self):
        """更新背景音乐按钮状态"""
        if self.bgm_manager.is_enabled():
            self.btn_bgm_control.setText("🔊 背景音乐: 开")
        else:
            self.btn_bgm_control.setText("🔇 背景音乐: 关")
    
    def logout(self):
        """退出登录"""
        # 停止背景音乐
        if hasattr(self, 'bgm_manager'):
            self.bgm_manager.stop()
            
        reply = QMessageBox.question(
            self,
            "确认退出",
            "确定要退出登录吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # 获取主窗口并调用退出方法
            main_window = self.window()
            if main_window and hasattr(main_window, 'logout'):
                main_window.logout()
            else:
                QMessageBox.warning(self, "错误", "无法找到主窗口")