# FaceApp 手机端（Flutter）

> **状态：0.5.0+5（2026-12-04）** · 15 个 dart 文件 / 3,102 行 · 60 项测试
>
> 当前形态是**局域网瘦客户端**：拍照 → 上传电脑 → 电脑算 → 回来看结果。
> 「模型跑在手机上」的端侧方案仍在调研，**尚未实现**。

---

## 一、它是什么

四种能力，全部依赖电脑上的后端：

| 能力 | 说明 |
|---|---|
| 连接电脑 | 扫码（深链自动填地址）或手动填 `IP:端口` |
| 拍照 / 选图 | 相机或相册，可连拍 3–5 帧让服务端取中位数降噪 |
| 看报告 | 综合分 + 四项指标 + 四区域得分 + 质量提示 + AI 护肤建议 |
| 看历史与趋势 | 分页历史、详情、同口径趋势曲线（口径判定在服务端） |

**手机端不装任何 CV 模型、不存业务数据库、不持 API Key。**
所有计算（MediaPipe 478 关键点、四区域分割、评分、落库）都在电脑上完成。

## 二、与后端的接口对照

| 手机动作 | 调用 | 说明 |
|---|---|---|
| 连接 | `GET /api/ping` | 返回 `server_ip`/`all_ips`，用于核对是否填错网卡 |
| 登录 | `POST /api/user/login` | 令牌存 `shared_preferences`；401 统一回登录页 |
| 检测 | `POST /api/assessments` | 自动带 `Idempotency-Key`：**弱网重试不会重复建记录** |
| 连拍 | `POST /api/assessments/burst` | 3–5 帧，服务端逐项取中位数 |
| 历史 | `GET /api/assessments?page=&size=` | 只返回自己的记录 |
| 详情 | `GET /api/assessments/{id}` | 越权返回 404（服务端校验归属） |
| 原图 | `GET /api/assessments/{id}/image` | 需令牌，走 `responseType: bytes` |
| 趋势 | `GET /api/trend` | 服务端给结论 + 原因 + 计数，客户端不自己算 |
| AI 建议 | `POST /api/assessments/{id}/ai` | SSE 推流，失败自动降级为规则建议 |

错误统一是 `{code, message}`，`api_client.dart` 里已映射成中文提示
（`NO_FACE`、`MULTIPLE_FACES`、`IMAGE_TOO_LARGE`、`ADMIN_LOCAL_ONLY` 等）。

---

## 三、文件结构

```
mobile/
├── pubspec.yaml                   # dio / image_picker / shared_preferences
├── lib/
│   ├── main.dart              195 # 入口、主题、页面路由、深链监听
│   ├── core/
│   │   ├── api_client.dart    392 # 与后端契约一一对应；错误码 → 中文提示
│   │   ├── assessment.dart    188 # 记录模型 + 口径（protocol）判定 + 趋势诊断文案
│   │   ├── connect_link.dart  109 # faceapp://connect 深链解析（只接受私有网段）
│   │   ├── deep_link.dart      59 # MethodChannel('faceapp/deeplink') 封装
│   │   └── store.dart          55 # 只存服务器地址与令牌
│   ├── pages/
│   │   ├── connect_page.dart  184 # 连接 / 测试连接 / 扫码填入提示
│   │   ├── auth_page.dart     153 # 登录 / 注册
│   │   ├── home_page.dart     278 # 四栏壳 + 首页概览
│   │   ├── detect_page.dart   268 # 准备 / 拍照 / 确认 / 上传进度 / 连拍
│   │   ├── report_page.dart   264 # 综合分 + 四指标 + 四区域 + 质量提示
│   │   ├── history_page.dart  371 # 分页历史 + 详情 + 趋势曲线
│   │   └── profile_page.dart  165 # 个人信息 / 隐私 / 关于 / 退出
│   └── ui/
│       ├── components.dart    350 # 通用组件
│       └── skin_theme.dart     71 # NIRA 暖色主题
├── tool/capture_ui.dart           # 开发用截图工具（字体路径可用环境变量覆盖）
└── test/                          # 60 项测试
```

---

## 四、装环境（Windows，只做 Android）

```powershell
# 1) Flutter SDK：解压到纯英文短路径（如 D:\sdk\flutter），把 flutter\bin 加进 PATH
# 2) Android SDK：装 Android Studio 时勾选 SDK / Platform-Tools / Build-Tools
#    只用命令行工具装也可以，见 docs/移动端方案/07-环境搭建与打包.md

$sdk = "$env:LOCALAPPDATA\Android\Sdk"           # ← 换成你的实际路径
[Environment]::SetEnvironmentVariable('ANDROID_HOME',     $sdk, 'User')
[Environment]::SetEnvironmentVariable('ANDROID_SDK_ROOT', $sdk, 'User')
[Environment]::SetEnvironmentVariable('JAVA_HOME', '<你的 JDK 目录>', 'User')

flutter doctor -v          # Android toolchain 一项不能红
flutter doctor --android-licenses
```

### ⚠️ 关于 Pub 镜像（很重要）

`pubspec.lock` 里的下载地址**应该指向官方 `https://pub.dev`**，不要提交镜像地址
（`pub.flutter-io.cn` 之类），否则别人 clone 下来 `flutter pub get` 会被强制走镜像，
镜像慢或挂了就卡住。

如果你确实需要镜像：

```powershell
$env:PUB_HOSTED_URL = 'https://pub.flutter-io.cn'
flutter pub get
git checkout mobile/pubspec.lock     # ← 别把 URL 变化提交上去
```

### ⚠️ Windows 中文用户名

若 `%USERPROFILE%` 含中文（如 `C:\Users\张三`），打 release 包时 ninja 可能报路径错误。
把 Pub 缓存挪到纯英文路径：

```powershell
$env:PUB_CACHE = 'C:\pubcache'       # ← 换成你自己的路径
```

---

## 五、运行与打包

```powershell
cd <repo>\mobile
flutter pub get

flutter run                                   # 真机（USB 调试或无线调试）
flutter build apk --release --split-per-abi    # 按 ABI 拆分，体积小
flutter build apk --release                    # 通用包，什么机器都能装
```

产物在 `build/app/outputs/flutter-apk/`：

| 文件 | 用途 |
|---|---|
| `app-arm64-v8a-release.apk` | 绝大多数现代手机 |
| `app-armeabi-v7a-release.apk` | 老 32 位机 |
| `app-x86_64-release.apk` | 模拟器 |
| `app-release.apk` | 通用包 |

> ⚠️ 当前仍是 **debug 签名**（`CN=Android Debug`）。将来换 release 签名时，
> 必须先卸载旧包，否则会因签名不一致装不上。

### 真机没有数据线怎么办

Android 11+ 支持**无线调试**，不需要 USB：

```powershell
# 手机：设置 → 关于手机 → 连点"版本号"7 次 → 开发者选项 → 无线调试 → 使用配对码配对
adb pair 192.168.x.x:xxxxx      # 填手机屏幕上的配对码
adb connect 192.168.x.x:5555
adb devices
```

---

## 六、扫码直连

```
电脑端显示二维码（内容 = http://<电脑局域网IP>:8000）
 ├─ 手机相机扫 → 打开网页版界面
 └─ 点「在 App 中打开」→ faceapp://connect?host=…&port=… → 本 App 自动填好地址
```

深链只接受**私有网段**（10/8、172.16/12、192.168/16、100.64/10、169.254/16），
拒绝域名与 `127.0.0.1`；不合法就静默忽略，不会把错地址塞进去。

---

## 七、测试

```powershell
cd mobile
flutter test          # 60 项
flutter analyze       # 静态检查：14 条 info（全是 material.dart 弃用提示），0 warning / 0 error
```

覆盖：四栏导航、缺失值与空态、窄屏布局、会话竞态、照片确认流程、幂等重试、
趋势诊断文案、深链解析（与 Python 侧共享 `tests/fixtures/private_ip_cases.json`，
改一边不改另一边会立刻红）。

---

## 八、已知限制

| # | 限制 |
|---|---|
| 1 | 离开电脑后端完全不可用（无本地缓存、无本地算法） |
| 2 | 不能导出数据（桌面端有「导出数据」，手机端没有） |
| 3 | 管理员账号在手机上登录不了 —— 设计如此（后端 403 `ADMIN_LOCAL_ONLY`） |
| 4 | 应用图标仍是 Flutter 默认图标 |
| 5 | APK 是 debug 签名 |

端侧化的可行性与工作量评估见 `docs/移动端方案/`（调研中）。
