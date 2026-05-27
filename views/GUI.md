# Views 视图层架构说明文档

本文档详细说明了 `views/` 目录下所有文件的职责、功能和依赖关系，便于后续开发、维护和团队协作。

---

## 📁 目录结构

```
views/
├── __init__.py             # 包初始化文件
│
├── styles/                 # 样式管理目录
│   ├── __init__.py         # 包初始化文件
│   ├── style_manager.py    # 全局样式管理器（StyleManager 类）
│   └── style.qss           # QSS 样式表文件（暗夜紫金主题）
│
├── pages/                  # 页面组件目录
│   ├── __init__.py         # 包初始化文件
│   ├── home_page.py        # 主页（普通用户）
│   ├── square_page.py      # 广场页（普通用户）
│   ├── fun_page.py         # 趣味功能页（普通用户）
│   ├── profile_page.py     # 个人中心页（普通用户）
│   ├── history_page.py     # 历史记录页（普通用户）
│   ├── user_audit_page.py  # 用户审核与账号管理页（管理员）
│   └── content_audit_page.py # 内容（帖子）审核页（管理员）
│
├── main_window.py          # 普通用户主窗口框架
├── login_window.py         # 登录窗口
├── register_window.py      # 注册窗口
│
├── admin_window.py         # 管理员后台主窗口
│
└── dialogs/                # 弹窗组件目录
    ├── __init__.py         # 包初始化文件
    ├── publish_dialog.py   # 发布动态/内容的弹窗
    ├── game_window.py      # 面部体感游戏的独立窗口
    └── settings_dialog.py  # 个人设置弹窗
```

---

## 🔧 核心文件说明

### 1. **基础配置文件**

#### `styles/style_manager.py`
- **作用**：全局样式管理器，负责加载和应用 QSS 样式表。
- **核心类**：
  - `StyleManager`：单例模式，提供样式加载、缓存、应用功能。
  - `apply_global_style(widget)`：便捷函数，为任意 QWidget 应用全局样式。
- **使用示例**：
  ```python
  from ..styles.style_manager import apply_global_style
  
  class MyWindow(QWidget):
      def __init__(self):
          super().__init__()
          apply_global_style(self)  # 应用全局样式
  ```

#### `styles/style.qss`
- **作用**：QSS（Qt Style Sheets）样式表文件，定义全局 UI 样式。
- **主题风格**：暗夜紫金 · 轻奢贵族主题。
- **主要样式**：
  - 全局背景色：`#121212`（深黑）
  - 主色调：`#9368E9`（紫色）
  - 成功按钮：`#00FF9C`（绿色）
  - 危险按钮：`#FF4444`（红色）
  - 卡片容器：圆角边框、深色背景
  - 输入框、按钮、表格、滚动条等控件的统一样式

---

### 2. **主窗口与登录模块**

#### `main_window.py`
- **类名**：`MainWindow(QMainWindow)`
- **作用**：普通用户的主窗口框架，包含顶部导航栏和页面切换逻辑。
- **核心功能**：
  - 顶部导航栏：主页、广场、趣味、个人四个按钮。
  - 页面堆叠器：使用 `QStackedWidget` 管理四个子页面。
  - 页面切换：点击导航按钮切换对应页面（索引 0-3）。
- **依赖模块**：
  - `pages.home_page.HomePage`
  - `pages.square_page.SquarePage`
  - `pages.fun_page.FunPage`
  - `pages.profile_page.ProfilePage`
- **待实现逻辑**：
  - 绑定按钮点击事件到页面切换（已实现伪代码）。
  - 根据用户权限动态显示/隐藏某些页面。

#### `login_window.py`
- **类名**：`LoginWindow(QWidget)`
- **作用**：登录与注册窗口，支持用户名密码登录和人脸登录（预留）。
- **核心功能**：
  - 登录表单：用户名输入框、密码输入框（密文显示）。
  - 记住密码复选框。
  - 登录按钮（触发验证逻辑）。
  - 注册入口（预留切换逻辑）。
- **待实现逻辑**：
  - 登录按钮点击事件：调用 `UserModel.get_password_by_username()` 验证密码。
  - 注册页面切换逻辑。
  - 人脸登录功能（集成 OpenCV 摄像头）。

---

### 3. **普通用户页面模块（pages/）**

#### `pages/home_page.py`
- **类名**：`HomePage(QWidget)`
- **作用**：主页，展示颜值测评结果、配对建议等功能。
- **核心功能**：
  - 摄像头画面占位符（预留 OpenCV 集成接口）。
  - 上次测评结果卡片（颜值分、肤质类型）。
  - AI 分析进度条。
  - 功能按钮：开始颜值测评、颜值配对。
- **待实现逻辑**：
  - "开始颜值测评"按钮：调用摄像头拍照 → 提取人脸特征 → 调用 AI 算法评分 → 存入数据库。
  - "颜值配对"按钮：查询数据库中相似肤质/颜值的用户并展示。

#### `pages/square_page.py`
- **类名**：`SquarePage(QWidget)`
- **作用**：广场页，展示系统公告和用户动态流。
- **核心功能**：
  - 动态列表：使用 `QTableWidget` 模拟（后续替换为自定义列表组件）。
  - 底部发布按钮：打开发布动态弹窗。
- **待实现逻辑**：
  - 动态数据加载：调用 `UserPostModel.get_approved_posts()` 获取已批准帖子。
  - 点赞功能：更新数据库中的点赞数。
  - 发布按钮点击事件：打开 `dialogs.publish_dialog.PublishDialog`。

#### `pages/fun_page.py`
- **类名**：`FunPage(QWidget)`
- **作用**：趣味功能页，提供游戏入口和防窥开关。
- **核心功能**：
  - 面部体感游戏组：游戏说明 + "开始游戏"按钮。
  - 屏幕防窥组：防窥说明 + 启用复选框。
- **待实现逻辑**：
  - "开始游戏"按钮：打开 `dialogs.game_window.GameWindow`。
  - 防窥复选框状态变化：启动/停止后台摄像头监测线程。

#### `pages/profile_page.py`
- **类名**：`ProfilePage(QWidget)`
- **作用**：个人中心页，展示用户信息和功能入口。
- **核心功能**：
  - 顶部个人信息：头像、昵称、ID。
  - 设置按钮：打开个人设置弹窗。
  - 功能列表：我的发布、历史记录、账号安全、退出登录。
- **待实现逻辑**：
  - 头像加载：从数据库读取 `avatar_path` 并显示图片。
  - 功能列表项点击事件：跳转到对应页面或打开弹窗。
  - 设置按钮点击事件：打开 `dialogs.settings_dialog.SettingsDialog`。

#### `pages/history_page.py`
- **类名**：`HistoryPage(QWidget)`
- **作用**：历史记录页，展示用户的历史发布，支持查看、修改、删除。
- **核心功能**：
  - 历史发布列表表格：包含发布时间、文案内容、图片状态、点赞数、操作列。
  - 每条记录的"操作"列嵌入两个按钮："✏️ 编辑"和"🗑️ 删除"。
  - 删除操作前弹出确认对话框（`QMessageBox.question()`）。
- **待实现逻辑**：
  - 数据加载：调用 `UserPostModel.get_user_posts(user_id)` 获取当前用户的所有帖子。
  - "编辑"按钮点击事件：打开发布弹窗并填充原有内容，调用 `UserPostModel.update_post()` 更新。
  - "删除"按钮点击事件：调用 `UserPostModel.delete_post(post_id)` 删除帖子并刷新表格。

---

### 4. **注册窗口模块**

#### `register_window.py`
- **类名**：`RegisterWindow(QWidget)`
- **作用**：注册窗口，提供新用户注册表单。
- **核心功能**：
  - 输入框：用户名（4-16位）、手机号、密码（6-20位）、确认密码。
  - 注册按钮：触发注册逻辑，包含基础表单验证。
  - "返回登录"链接：切换回登录窗口。
- **表单验证规则**：
  - 所有字段必填。
  - 用户名长度：4-16 位字母数字。
  - 密码长度：6-20 位。
  - 两次密码必须一致。
- **待实现逻辑**：
  - 注册按钮点击事件：调用 `UserModel.create_user(username, phone, password)` 创建用户。
  - 注册成功后提示并自动跳转到登录窗口。
  - 手机号格式验证（正则表达式）。

---

### 5. **管理员后台模块**

#### `admin_window.py`
- **类名**：`AdminWindow(QMainWindow)`
- **作用**：管理员专属后台主窗口，目前仅展示用户审核表格。
- **核心功能**：
  - 标题："用户注册审核管理"。
  - 审核表格：展示待审核用户列表（用户名、手机号、注册时间、操作）。
  - 操作按钮：通过（绿色）、拒绝（红色）。
- **待实现逻辑**：
  - 表格数据加载：调用 `UserModel` 查询状态为 `pending` 的用户。
  - "通过"按钮点击事件：更新用户状态为 `approved`。
  - "拒绝"按钮点击事件：删除用户或标记为 `rejected`。
  - 扩展标签页：添加"内容审核"、"日志管理"、"公告管理"等标签页。

#### `user_audit_page.py`
- **类名**：`UserAuditPage`（待实现）
- **作用**：用户审核与账号管理页（管理员）。
- **核心功能**（待实现）：
  - 待审核用户列表。
  - 已注册用户管理（封禁、删除、重置密码）。
- **当前状态**：空框架，需补充 PyQt6 代码。

#### `content_audit_page.py`
- **类名**：`ContentAuditPage`（待实现）
- **作用**：内容（帖子）审核页（管理员）。
- **核心功能**（待实现）：
  - 待审核帖子列表。
  - 批准/驳回操作。
- **当前状态**：空框架，需补充 PyQt6 代码。

---

### 6. **弹窗组件模块（dialogs/）**

#### `dialogs/__init__.py`
- **作用**：使 `dialogs` 成为一个合法的 Python 包。

#### `dialogs/publish_dialog.py`
- **类名**：`PublishDialog(QDialog)`
- **作用**：发布动态/内容的弹窗。
- **核心功能**：
  - 文本输入框：用户输入动态文案。
  - 取消按钮：关闭弹窗。
  - 发布按钮：提交内容到数据库。
- **待实现逻辑**：
  - 发布按钮点击事件：调用 `UserPostModel.create_post()` 存入数据库。
  - 图片上传功能（预留）。

#### `dialogs/game_window.py`
- **类名**：`GameWindow`（待实现）
- **作用**：面部体感游戏的独立窗口。
- **核心功能**（待实现）：
  - 游戏画面区域（OpenCV 渲染）。
  - 得分显示、暂停/重新开始按钮。
- **当前状态**：空框架，需补充 PyQt6 + OpenCV 代码。

#### `dialogs/settings_dialog.py`
- **类名**：`SettingsDialog`（待实现）
- **作用**：个人设置弹窗。
- **核心功能**（待实现）：
  - 修改昵称、头像、密码。
  - 背景音乐开关。
  - 隐私设置（如防窥灵敏度）。
- **当前状态**：空框架，需补充 PyQt6 代码。

---

## 🔗 依赖关系图

```
main.py (应用入口)
  ├─> views.login_window.LoginWindow (登录窗口)
  │     └─> views.register_window.RegisterWindow (注册窗口)
  │           └─> views.login_window.LoginWindow (返回登录)
  │
  └─> views.main_window.MainWindow (普通用户主窗口)
        ├─> views.pages.home_page.HomePage (主页)
        ├─> views.pages.square_page.SquarePage (广场页)
        │     ├─> views.dialogs.publish_dialog.PublishDialog (发布弹窗)
        │     └─> views.pages.history_page.HistoryPage (历史记录页)
        ├─> views.pages.fun_page.FunPage (趣味页)
        │     └─> views.dialogs.game_window.GameWindow (游戏窗口)
        └─> views.pages.profile_page.ProfilePage (个人中心)
              └─> views.dialogs.settings_dialog.SettingsDialog (设置弹窗)
  
  └─> views.admin_window.AdminWindow (管理员后台)
        ├─> views.pages.content_audit_page.ContentAuditPage (内容审核)
        ├─> views.pages.user_audit_page.UserAuditPage (用户管理)
        └─> views.pages.profile_page.ProfilePage (个人中心-复用)
```

---

## 📝 开发注意事项

1. **样式应用**：所有 QWidget 子类必须在 `__init__()` 中调用 `apply_global_style(self)` 以应用全局样式。
2. **导入路径规范**：
   - 页面文件：`from .pages.xxx import XxxPage`
   - 样式文件：`from .styles.style_manager import apply_global_style`
   - 弹窗文件：`from .dialogs.xxx import XxxDialog`
3. **信号槽连接**：按钮点击、复选框状态变化等交互事件需通过 `connect()` 绑定到具体方法。
4. **数据加载**：避免在 UI 线程中执行耗时操作（如数据库查询），建议使用 `QThread` 或异步加载。
5. **路径规范**：所有文件路径使用 `os.path.join()` 或 `pathlib` 拼接，避免硬编码绝对路径。
6. **异常处理**：数据库操作、文件读写等可能失败的操作需包裹在 `try-except` 中。

---

## 🚀 后续开发计划

1. **✅ 已完成页面**：
   - [x] `history_page.py`（历史记录页）
   - [x] `register_window.py`（注册窗口）
   - [x] `content_audit_page.py`（内容审核页）
   - [x] `user_audit_page.py`（用户管理页）
   - [x] `publish_dialog.py`（发布弹窗，含图片上传）
   - [x] `settings_dialog.py`（设置弹窗，含头像/密码修改）

2. **⏳ 待完善空框架**：
   - [ ] `game_window.py`（面部体感游戏窗口）

3. **接入模型层逻辑**：
   - [ ] 登录验证（`UserModel.get_password_by_username()`）
   - [ ] 注册功能（`UserModel.create_user()`）
   - [ ] 动态数据加载（`UserPostModel.get_approved_posts()`）
   - [ ] 发布动态（`UserPostModel.create_post()`）
   - [ ] 历史记录加载（`UserPostModel.get_user_posts()`）
   - [ ] 编辑/删除帖子（`UserPostModel.update_post()` / `delete_post()`）
   - [ ] 用户审核（`UserModel.update_user_status()`）
   - [ ] 内容审核（`UserPostModel.update_post_status()`）
   - [ ] 个人信息修改（`UserModel.update_user_info()`）

4. **集成 OpenCV 功能**：
   - [ ] 人脸登录（摄像头抓拍 + 特征比对）
   - [ ] 颜值测评（拍照 + AI 评分）
   - [ ] 面部体感游戏（关键点识别 + 动作控制）
   - [ ] 屏幕防窥（实时监测 + 陌生人检测）

---

*最后更新时间：2026-05-20*
