"""
广场页（普通用户）
功能：公告展示、动态流、点赞互动、历史记录
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem, 
    QPushButton, QHBoxLayout, QTextEdit, QFrame, QHeaderView, QMessageBox
)
from PyQt6.QtCore import Qt
from ..styles.style_manager import apply_global_style
from Controllers.post_controller import PostController
from Controllers.announcement_controller import AnnouncementController

class SquarePage(QWidget):
    def __init__(self, user_info=None):
        super().__init__()
        
        # 存储当前用户信息
        self.user_info = user_info or {}
        
        # 应用全局样式
        apply_global_style(self)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        
        # ==================== 顶部导航栏 ====================
        top_bar = QHBoxLayout()
        
        # 标题
        title_label = QLabel(" 广场动态")
        title_label.setObjectName("title_label")
        top_bar.addWidget(title_label)
        
        top_bar.addStretch()
        
        # 历史记录按钮
        btn_history = QPushButton("📜 历史记录")
        btn_history.setFixedWidth(100)
        btn_history.clicked.connect(self.open_history_page)  # 绑定点击事件
        top_bar.addWidget(btn_history)
        
        layout.addLayout(top_bar)
        
        # ==================== 公告展示区域 ====================
        announcement_card = QFrame()
        announcement_card.setObjectName("card_frame")
        announcement_card.setMinimumHeight(120)  # 设置最小高度，防止视觉挤压
        announcement_layout = QVBoxLayout(announcement_card)
        
        ann_title = QLabel("🔔 最新公告")
        ann_title.setStyleSheet("font-weight: bold; color: #B89BFF;")
        announcement_layout.addWidget(ann_title)
        
        # 公告内容（硬编码示例，后续从数据库加载）
        self.announcement_text = QTextEdit()
        self.announcement_text.setReadOnly(True)
        self.announcement_text.setPlainText("欢迎使用 AI 颜值社交系统！\n"
                                           "新功能：面部体感游戏已上线，快来体验吧！\n"
                                           "系统将于今晚 24:00 进行维护。")
        self.announcement_text.setFixedHeight(80)  # 固定高度，超出部分显示滚动条
        self.announcement_text.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)  # 需要时显示垂直滚动条
        self.announcement_text.setStyleSheet("background-color: transparent; border: none;")
        announcement_layout.addWidget(self.announcement_text)
        
        layout.addWidget(announcement_card)
        
        # ==================== 动态列表（表格） ====================
        self.post_table = QTableWidget()
        self.post_table.setColumnCount(5)
        self.post_table.setHorizontalHeaderLabels(["用户", "内容", "图片", "发布时间", "操作"])
        
        # 设置列宽
        header = self.post_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)  # 用户列自适应
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)          # 内容列拉伸
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)  # 图片列自适应
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)  # 时间列自适应
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)  # 操作列自适应
        
        # 硬编码假数据（后续从数据库动态加载）
        self.post_table.setRowCount(3)
        
        # 第 1 条数据
        self.post_table.setItem(0, 0, QTableWidgetItem("User_A"))
        self.post_table.setItem(0, 1, QTableWidgetItem("今天颜值测评90分！开心～"))
        self.post_table.setItem(0, 2, QTableWidgetItem("2026-05-20 15:30"))
        # 点赞按钮
        btn_like_0 = QPushButton("❤️ 12")
        btn_like_0.setFixedWidth(80)
        # TODO: 绑定点赞事件
        # btn_like_0.clicked.connect(lambda: self.handle_like(0))
        self.post_table.setCellWidget(0, 3, btn_like_0)
        
        # 第 2 条数据
        self.post_table.setItem(1, 0, QTableWidgetItem("User_B"))
        self.post_table.setItem(1, 1, QTableWidgetItem("分享我的护肤心得，混合性皮肤要注意控油补水平衡。"))
        self.post_table.setItem(1, 2, QTableWidgetItem("2026-05-20 14:20"))
        btn_like_1 = QPushButton("❤️ 8")
        btn_like_1.setFixedWidth(80)
        self.post_table.setCellWidget(1, 3, btn_like_1)
        
        # 第 3 条数据
        self.post_table.setItem(2, 0, QTableWidgetItem("User_C"))
        self.post_table.setItem(2, 1, QTableWidgetItem("第一次玩面部游戏，太有趣了！"))
        self.post_table.setItem(2, 2, QTableWidgetItem("2026-05-20 13:10"))
        btn_like_2 = QPushButton("❤️ 5")
        btn_like_2.setFixedWidth(80)
        self.post_table.setCellWidget(2, 3, btn_like_2)
        
        layout.addWidget(self.post_table)
        
        # ==================== 底部发布按钮 ====================
        bottom_layout = QHBoxLayout()
        bottom_layout.addStretch()
        
        btn_publish = QPushButton("✍️ 发布动态")
        btn_publish.setObjectName("success_btn")
        btn_publish.setFixedWidth(120)
        btn_publish.setMinimumHeight(40)
        btn_publish.clicked.connect(self.open_publish_dialog)  # 绑定点击事件
        bottom_layout.addWidget(btn_publish)
        
        layout.addLayout(bottom_layout)
        
        # 绑定双击事件，查看完整动态内容
        self.post_table.cellDoubleClicked.connect(self.show_post_detail)
        
        self.setLayout(layout)
        
        # 初始化时加载数据
        self.load_announcements()
        self.load_posts()
    
    def load_announcements(self):
        """加载系统公告"""
        try:
            announcements = AnnouncementController.get_latest_announcement()
            if announcements:
                # 显示最新的公告内容
                latest_ann = announcements[0]
                display_text = f"【{latest_ann['title']}】\n{latest_ann['content']}"
                self.announcement_text.setPlainText(display_text)
            else:
                self.announcement_text.setPlainText("暂无系统公告")
        except Exception as e:
            print(f"[ERROR] 加载公告失败: {e}")
            self.announcement_text.setPlainText("公告加载失败，请稍后重试")

    def load_posts(self):
        """加载广场动态列表"""
        try:
            posts = PostController.get_approved_posts()
            
            # 清空表格
            self.post_table.setRowCount(0)
            
            # 填充数据
            for i, post in enumerate(posts):
                self.post_table.insertRow(i)
                
                # 用户名
                username_item = QTableWidgetItem(post['username'])
                self.post_table.setItem(i, 0, username_item)
                
                # 内容（截断显示）
                content = post['content']
                if len(content) > 50:
                    content = content[:50] + "..."
                content_item = QTableWidgetItem(content)
                self.post_table.setItem(i, 1, content_item)
                
                # 图片状态
                has_image = "🖼️ 有" if post.get('image_path') else "❌ 无"
                image_item = QTableWidgetItem(has_image)
                image_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.post_table.setItem(i, 2, image_item)
                
                # 发布时间
                time_item = QTableWidgetItem(str(post['create_time']))
                self.post_table.setItem(i, 3, time_item)
                
                # 点赞按钮（预留）
                btn_like = QPushButton(f"❤️ 0")
                btn_like.setFixedWidth(80)
                # TODO: 绑定点赞事件
                self.post_table.setCellWidget(i, 4, btn_like)
            
            print(f"[INFO] 加载了 {len(posts)} 条动态")
        except Exception as e:
            print(f"[ERROR] 加载动态失败: {e}")
            QMessageBox.warning(self, "错误", f"加载动态失败: {str(e)}")

    # ==================== 交互逻辑方法 ====================
    
    def show_post_detail(self, row, col):
        """双击表格单元格查看完整文案"""
        if col == 1:  # 仅在点击“内容”列时触发
            content = self.post_table.item(row, 1).text()
            user = self.post_table.item(row, 0).text()
            
            from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QTextEdit, QPushButton
            from PyQt6.QtCore import Qt
            
            dialog = QDialog(self)
            dialog.setWindowTitle(f"动态详情 - {user}")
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

    # ==================== 预留方法（待实现逻辑） ====================
    
    def open_history_page(self):
        """打开历史记录页面（查看/修改/删除自己的发布）"""
        from ..pages.history_page import HistoryPage
        from PyQt6.QtWidgets import QDialog, QVBoxLayout
        
        # 创建对话框
        dialog = QDialog(self)
        dialog.setWindowTitle("📜 我的历史记录")
        dialog.resize(900, 600)
        
        # 创建布局
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # 创建历史记录页面并传入用户信息
        history_page = HistoryPage(user_info=self.user_info)
        layout.addWidget(history_page)
        
        # 显示对话框
        dialog.exec()
    
    def handle_like(self, row_index):
        """处理点赞操作"""
        # TODO: 更新数据库中的点赞数，并刷新按钮显示
        print(f"[TODO] 点赞第 {row_index} 行帖子")
    
    def open_publish_dialog(self):
        """打开发布动态弹窗"""
        from ..dialogs.publish_dialog import PublishDialog
        
        user_id = self.user_info.get('id') if self.user_info else None
        dialog = PublishDialog(user_id=user_id)
        
        if dialog.exec():  # 用户点击"发布"并成功
            # 刷新动态列表
            self.load_posts()