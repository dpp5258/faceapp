"""
用户审核与账号管理页（管理员）
功能：新用户审核、账号封禁/删除、信息修改
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, 
    QPushButton, QHBoxLayout, QHeaderView
)
from ..styles.style_manager import apply_global_style

class UserAuditPage(QWidget):
    def __init__(self):
        super().__init__()
        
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
        
        # 硬编码假数据（后续从数据库动态加载）
        self.user_table.setRowCount(4)
        
        # 第 1 条数据（待审核用户）
        self.user_table.setItem(0, 0, QTableWidgetItem("new_user_01"))
        self.user_table.setItem(0, 1, QTableWidgetItem("13800138000"))
        self.user_table.setItem(0, 2, QTableWidgetItem("2026-05-20 10:00"))
        self.user_table.setItem(0, 3, QTableWidgetItem("⏳ 待审核"))
        self.user_table.setItem(0, 4, QTableWidgetItem("-"))
        
        btn_widget_0 = QWidget()
        btn_layout_0 = QHBoxLayout(btn_widget_0)
        btn_layout_0.setContentsMargins(0, 0, 0, 0)
        btn_layout_0.setSpacing(5)
        
        btn_approve_0 = QPushButton("✅ 通过")
        btn_approve_0.setObjectName("success_btn")
        btn_approve_0.setFixedWidth(70)
        # TODO: 绑定通过事件
        # btn_approve_0.clicked.connect(lambda: self.approve_user(0))
        
        btn_reject_0 = QPushButton("❌ 拒绝")
        btn_reject_0.setObjectName("danger_btn")
        btn_reject_0.setFixedWidth(70)
        # TODO: 绑定拒绝事件
        # btn_reject_0.clicked.connect(lambda: self.reject_user(0))
        
        btn_layout_0.addWidget(btn_approve_0)
        btn_layout_0.addWidget(btn_reject_0)
        self.user_table.setCellWidget(0, 5, btn_widget_0)
        
        # 第 2 条数据（已批准用户）
        self.user_table.setItem(1, 0, QTableWidgetItem("User_A"))
        self.user_table.setItem(1, 1, QTableWidgetItem("13900139000"))
        self.user_table.setItem(1, 2, QTableWidgetItem("2026-05-19 15:30"))
        self.user_table.setItem(1, 3, QTableWidgetItem("✅ 正常"))
        self.user_table.setItem(1, 4, QTableWidgetItem("88.5"))
        
        btn_widget_1 = QWidget()
        btn_layout_1 = QHBoxLayout(btn_widget_1)
        btn_layout_1.setContentsMargins(0, 0, 0, 0)
        btn_layout_1.setSpacing(5)
        
        btn_edit_1 = QPushButton("✏️ 编辑")
        btn_edit_1.setFixedWidth(70)
        # TODO: 绑定编辑事件
        # btn_edit_1.clicked.connect(lambda: self.edit_user(1))
        
        btn_ban_1 = QPushButton("🚫 封禁")
        btn_ban_1.setObjectName("danger_btn")
        btn_ban_1.setFixedWidth(70)
        # TODO: 绑定封禁事件
        # btn_ban_1.clicked.connect(lambda: self.ban_user(1))
        
        btn_delete_1 = QPushButton("🗑️ 删除")
        btn_delete_1.setObjectName("danger_btn")
        btn_delete_1.setFixedWidth(70)
        # TODO: 绑定删除事件
        # btn_delete_1.clicked.connect(lambda: self.delete_user(1))
        
        btn_layout_1.addWidget(btn_edit_1)
        btn_layout_1.addWidget(btn_ban_1)
        btn_layout_1.addWidget(btn_delete_1)
        self.user_table.setCellWidget(1, 5, btn_widget_1)
        
        # 第 3 条数据
        self.user_table.setItem(2, 0, QTableWidgetItem("User_B"))
        self.user_table.setItem(2, 1, QTableWidgetItem("13700137000"))
        self.user_table.setItem(2, 2, QTableWidgetItem("2026-05-18 14:20"))
        self.user_table.setItem(2, 3, QTableWidgetItem("✅ 正常"))
        self.user_table.setItem(2, 4, QTableWidgetItem("92.3"))
        
        btn_widget_2 = QWidget()
        btn_layout_2 = QHBoxLayout(btn_widget_2)
        btn_layout_2.setContentsMargins(0, 0, 0, 0)
        btn_layout_2.setSpacing(5)
        
        btn_edit_2 = QPushButton("✏️ 编辑")
        btn_edit_2.setFixedWidth(70)
        btn_ban_2 = QPushButton("🚫 封禁")
        btn_ban_2.setObjectName("danger_btn")
        btn_ban_2.setFixedWidth(70)
        btn_delete_2 = QPushButton("🗑️ 删除")
        btn_delete_2.setObjectName("danger_btn")
        btn_delete_2.setFixedWidth(70)
        
        btn_layout_2.addWidget(btn_edit_2)
        btn_layout_2.addWidget(btn_ban_2)
        btn_layout_2.addWidget(btn_delete_2)
        self.user_table.setCellWidget(2, 5, btn_widget_2)
        
        # 第 4 条数据（被封禁用户）
        self.user_table.setItem(3, 0, QTableWidgetItem("User_D"))
        self.user_table.setItem(3, 1, QTableWidgetItem("13600136000"))
        self.user_table.setItem(3, 2, QTableWidgetItem("2026-05-17 13:10"))
        self.user_table.setItem(3, 3, QTableWidgetItem("🚫 已封禁"))
        self.user_table.setItem(3, 4, QTableWidgetItem("75.0"))
        
        btn_widget_3 = QWidget()
        btn_layout_3 = QHBoxLayout(btn_widget_3)
        btn_layout_3.setContentsMargins(0, 0, 0, 0)
        btn_layout_3.setSpacing(5)
        
        btn_unban_3 = QPushButton("✅ 解封")
        btn_unban_3.setObjectName("success_btn")
        btn_unban_3.setFixedWidth(70)
        # TODO: 绑定解封事件
        # btn_unban_3.clicked.connect(lambda: self.unban_user(3))
        
        btn_delete_3 = QPushButton("🗑️ 删除")
        btn_delete_3.setObjectName("danger_btn")
        btn_delete_3.setFixedWidth(70)
        
        btn_layout_3.addWidget(btn_unban_3)
        btn_layout_3.addWidget(btn_delete_3)
        self.user_table.setCellWidget(3, 5, btn_widget_3)
        
        layout.addWidget(self.user_table)
        
        # 绑定双击事件，查看用户详细信息
        self.user_table.cellDoubleClicked.connect(self.show_user_detail)
        
        self.setLayout(layout)
    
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

    # ==================== 预留方法（待实现逻辑） ====================
    
    def approve_user(self, row_index):
        """批准用户注册"""
        # TODO: 调用 UserModel.update_user_status(username, 'approved')
        print(f"[TODO] 批准第 {row_index} 行用户")
    
    def reject_user(self, row_index):
        """拒绝用户注册"""
        # TODO: 调用 UserModel.delete_user(username)
        print(f"[TODO] 拒绝第 {row_index} 行用户")
    
    def edit_user(self, row_index):
        """编辑用户信息"""
        # TODO: 弹出对话框修改用户昵称、手机号等
        print(f"[TODO] 编辑第 {row_index} 行用户")
    
    def ban_user(self, row_index):
        """封禁用户"""
        # TODO: 调用 UserModel.update_user_status(username, 'banned')
        print(f"[TODO] 封禁第 {row_index} 行用户")
    
    def unban_user(self, row_index):
        """解封用户"""
        # TODO: 调用 UserModel.update_user_status(username, 'approved')
        print(f"[TODO] 解封第 {row_index} 行用户")
    
    def delete_user(self, row_index):
        """删除用户"""
        # TODO: 调用 UserModel.delete_user(username)
        print(f"[TODO] 删除第 {row_index} 行用户")
