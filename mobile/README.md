# FaceApp 手机端（Flutter）

> **状态：NIRA 暖色视觉首版，0.2.0+2**（2026-12-02）
> - 首页 / 检测 / 记录（历史、趋势）/ 我的；连接与登录注册独立。
> - 17 项 Flutter 测试覆盖导航、缺失值、窄屏、会话竞态、照片确认与幂等重试。
> - 详细范围、验证与剩余工作见 `docs/移动端方案/20-NIRA前端改版.md`。
> - 环境：Flutter 3.50.1 / Dart 3.14.0 / Android SDK 36.0.0 / platform android-36 / JDK 21

## 一、它是什么

瘦客户端：**拍照、确认、上传、报告、历史和同口径趋势**。所有计算（MediaPipe 478 关键点、四区域分割、评分、落库）
都在电脑上完成，手机端不装任何 CV 模型、不存业务数据库、不持 API Key。

## 二、文件结构

```
mobile/
├── pubspec.yaml                     # 依赖：dio / image_picker / shared_preferences
├── lib/
│   ├── main.dart                    # 入口 + 主题
│   ├── core/
│   │   ├── api_client.dart          # 与后端契约一一对应；统一错误码 → 中文提示
│   │   └── store.dart               # 只存服务器地址与令牌
│   └── pages/
│       ├── connect_page.dart        # 连接 / 测试连接 / 设置
│       ├── auth_page.dart           # 登录 / 注册
│       ├── home_page.dart           # 四栏壳 / 首页概览
│       ├── detect_page.dart         # 准备 / 拍照 / 确认 / 上传进度
│       ├── profile_page.dart        # 个人信息 / 隐私 / 关于 / 退出
│       ├── report_page.dart         # 综合分 + 四指标 + 四区域 + 质量提示
│       └── history_page.dart        # 分页历史 → 详情
└── README.md
```

## 三、装环境（Windows，只做 Android）

```powershell
# 1) Flutter SDK：解压到纯英文短路径（例如 D:\sdk\flutter），把 flutter\bin 加入 PATH
# 2) Android Studio：安装时勾选 Android SDK / Platform-Tools / Build-Tools
[Environment]::SetEnvironmentVariable('ANDROID_HOME',"$env:LOCALAPPDATA\Android\Sdk",'User')
[Environment]::SetEnvironmentVariable('JAVA_HOME','C:\Program Files\Zulu\zulu-21','User')

# 3) 国内镜像（否则 pub get 会卡）
[Environment]::SetEnvironmentVariable('PUB_HOSTED_URL','https://pub.flutter-io.cn','User')
[Environment]::SetEnvironmentVariable('FLUTTER_STORAGE_BASE_URL','https://storage.flutter-io.cn','User')

flutter doctor -v          # Android toolchain 一项不能红
flutter doctor --android-licenses
```

## 四、生成原生壳并运行

`android/` 已用 `flutter create . --platforms=android` 生成（并已改好 AndroidManifest），
后续只需：

```powershell
cd D:\vscodecoding\faceapp\mobile
flutter pub get
flutter devices            # 真机开 USB 调试后应能看到
flutter run
```

本机 Windows 构建须使用英文 Pub 缓存（`$env:PUB_CACHE='C:\pubcache'`）与对应镜像（`$env:PUB_HOSTED_URL='https://pub.flutter-io.cn'`），避免 jni/CMake 访问中文用户目录失败。完整命令见 `docs/移动端方案/20-NIRA前端改版.md`。

### 4.1 本机实测环境（2026-12-01）

| 组件 | 版本 / 位置 |
|---|---|
| Flutter / Dart | 3.50.1 / 3.14.0 → `C:\dev\flutter` |
| Android SDK | platform-tools 37.0.3、platforms;android-36、build-tools;36.0.0 → `C:\Android\Sdk` |
| JDK | Zulu 21.0.8（`JAVA_HOME` 已设） |

```powershell
# 每次打开新终端（当前用户环境变量已持久化，新终端会自动带上）
flutter doctor -v
```

### 4.2 已改好的 AndroidManifest（关键两项）

```xml
<uses-permission android:name="android.permission.INTERNET" />
<uses-permission android:name="android.permission.CAMERA" />
<application ... android:usesCleartextTraffic="true">
```

不加 `usesCleartextTraffic` 会报 `Cleartext HTTP traffic not permitted`；
不加 `INTERNET` 则所有请求直接失败。

## 五、打包 APK

```powershell
flutter build apk --release
# 产物：build\app\outputs\flutter-apk\app-release.apk
adb install -r build\app\outputs\flutter-apk\app-release.apk
```

体积预期 20 MB 上下（没有模型和 OpenCV，这是瘦客户端的好处）。

## 六、和后端的契约

| 手机动作 | 调用 | 说明 |
|---|---|---|
| 连接 | `GET /api/ping` | 返回 `server_ip`/`all_ips`，用于核对是否填错网卡 |
| 登录 | `POST /api/user/login` | 令牌存 `shared_preferences`；401 统一回登录页 |
| 检测 | `POST /api/assessments` | 自动带 `Idempotency-Key`：**弱网重试不会重复建记录** |
| 历史 | `GET /api/assessments?page=&size=` | 只返回自己的记录 |
| 详情 | `GET /api/assessments/{id}` | 越权返回 404（服务端校验归属） |
| 原图 | `GET /api/assessments/{id}/image` | 需令牌，走 `responseType: bytes` |

错误统一是 `{code, message}`，`api_client.dart` 里已映射成中文提示
（`NO_FACE`、`IMAGE_TOO_LARGE`、`UNAUTHORIZED` 等）。

## 七、还没验证 / 待补

1. **没编译过**：本机无 Flutter SDK，代码按 Flutter 3.x 语法手写，首次 `flutter run` 可能需要小修。
2. **拍照质量**：`image_picker` 的 `maxWidth/maxHeight/imageQuality` 只影响上传体积；
   **真正的分析口径由服务端归一化到长边 1200**，所以客户端压缩不会影响可比性。
3. **趋势图**（`fl_chart`）属于 P5，尚未接入。
4. **离线**：手机端不存业务数据，断网/断电脑时只能提示，无法查看历史（历史在电脑上）。
5. **HTTPS**：当前明文 HTTP，仅限局域网自测；正式部署必须 HTTPS。
