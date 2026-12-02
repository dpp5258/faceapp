# NIRA 视觉前端改版记录

日期：2026-12-02。移动端版本：0.2.0+2。

用户已确认：以 NIRA 图片和 HTML 的米白暖棕为视觉标准，沿用《页面设计.md》的四栏流程。保留 SkinTrack 暂定名称和现有评分算法。本轮不修改桌面端视觉。

## 本轮实现

- 统一米白背景、暖棕强调色、圆角卡片、分段评分环、四指标卡和浮动四栏导航。
- 启动恢复电脑配置与登录状态；连接、测试连接、登录、注册分开。IP 和算法信息收纳到连接设置或报告说明。
- 首页展示真实最新记录、四指标和近期同口径记录预览；零记录、加载、网络失败都有对应状态。
- 检测准备、系统相机单张或顺序拍摄三帧、相册选择、全部照片确认、真实上传进度、等待分析、报告。
- 确认前不上传；采集/上传期间禁用重复操作及底栏；失败后保留照片，复用原幂等键重试，成功后清空待提交照片。
- 报告复用新检测与历史详情；缺失数值显示“—”，不伪装成零；保留四区域得分、质量提示、已有建议与算法说明。
- 历史分页、时间范围、详情；趋势可以切换综合分与四指标，按真实时间间隔画点，支持三次移动平均和首末差值。
- 个人页接入真实账号与记录次数，提供连接设置、数据与隐私、关于和退出。

## 数据与会话边界

历史摘要原来缺少 `frame_count` 和 `capture_source`，已补充返回，不新增数据库列。趋势完整加载后绘图，排除演示数据、缺失值、无效日期及未来时间。

只比较 `data_status=ok`、`quality_flag=ok`、四指标齐全，且算法版本、分析长边、帧数、来源完全一致的记录。`partial` 未提供精确区域组合，全部不纳入趋势；详情仍可查看。首页预览仅限最近 20 条，明确标注，完整趋势见记录页。

登录过期只由当前请求对应的 401 触发。换电脑先无令牌测试连接。旧客户端失活，令牌写入与条件删除串行，迟到的旧 401 不会删除重新登录或另一台电脑的新令牌。网络超时及 500 不冒充登录过期。详情请求防连点，并验证发起栏仍在前台，避免切栏后突然弹出报告。

手机仍只长期保存电脑地址和令牌，不新增业务数据库。image_picker/系统可能有临时照片缓存，隐私页如实说明。评分继续用痘痘、纹理（原 pore_score 图像代理）、泛红、均匀度，未照搬参考图的水分、油脂等项目。

## 验证

- Flutter 完整测试：17 项通过（包括 320dp / 1.6倍字号报告、320dp / 2倍字号趋势日期、空态导航、注册校验、旧 401 竞态、拍照取消与确认、重试幂等键）。
- Python：在 conda `faceapp` 环境执行完整 pytest，58 passed、2 xfailed，退出码 0。默认 base 环境缺 python-multipart 且 Qt DLL 不兼容，不能用于本项目完整验证。专用环境退出时仍有 MediaPipe 析构清理提示，未影响测试结果。
- 使用 Flutter 测试渲染器生成 390×844 组件截图并检查首页、报告、趋势和准备页；截图数据明确标注为示例，仅存在开发工具中。
- Android release APK 本机编译；最终命令与结果见下方验证补记。

截图工具：`mobile/tool/capture_ui.dart`。Windows 下执行 `flutter test tool/capture_ui.dart`，结果输出 `mobile/.ui-previews/`。工具使用本机微软雅黑与 Flutter Material 图标字体，生产包不包含此示例入口。

## 与完整视觉文档的边界

本轮是可用主流程首版，尚未逐项覆盖文档全部 19 个页面。系统相机仍是 image_picker 提供的原生界面，没有自定义实时取景覆盖层；三帧是依次拍摄，不是连续视频采样。

资料编辑、记录删除、双照片对比、高级 AI 趋势解读、雷达图与可点击面部分区示意属于后续工作。没有生成 AI 建议的记录会说明状态；不会用静态示例冒充 AI 输出。当前区域页保留图标与真实分区列表。

当前没有 adb 连接设备。真机相机权限、系统回收后的取图恢复、弱网及端到端耗时尚需实测。现有算法单帧噪声与两项已知 xfail 不由这次视觉改版解决。

## 主要文件

视觉：`mobile/lib/ui/skin_theme.dart`、`components.dart`。
流程：`mobile/lib/main.dart`、`mobile/lib/pages/*`。
契约：`mobile/lib/core/api_client.dart`、`assessment.dart`、`store.dart`。

当前工作目录原有大量未提交开发，保留原状、不清理、不自动提交。原移动端 lib/test/pubspec 已复制至忽略目录 `mobile/.ui-before-20261202/` 便于对照。

## Windows 构建环境补记

本机新版 jni 依赖通过 CMake/ninja 编译，默认用户目录含中文时，arm64 构建会报 `FindFirstFileExA` 路径错误。复用原有英文缓存和镜像，不改依赖版本、不修改全局环境：

```powershell
$env:PUB_CACHE = 'C:\pubcache'
$env:PUB_HOSTED_URL = 'https://pub.flutter-io.cn'
$env:FLUTTER_STORAGE_BASE_URL = 'https://storage.flutter-io.cn'
$env:JAVA_HOME = 'C:\Program Files\Zulu\zulu-21'
$env:ANDROID_HOME = 'C:\Android\Sdk'
cd D:\vscodecoding\faceapp\mobile
flutter pub get --offline
flutter build apk --release --no-pub
```

其他机器先准备相应路径；缓存未预装时去掉 `--offline`。`flutter analyze --no-fatal-infos` 的剩余 13 条 info 均为当前 Flutter 3.50 SDK 对 `material.dart` 的迁移提示，没有 error 或 warning。本轮保留项目现有 Material API，不在视觉改版中切换预发布 UI 库。

最终 release 构建成功（33.9 秒，约 50.3 MB），产物 `mobile/build/app/outputs/flutter-apk/app-release.apk`，版本 0.2.0+2。SHA-256：`EDDEB971EC9FA7DF9EAE568F7E4E5F3AB870B2A399293B2DC33E81FE99BF130E`。

独立代码复核发现的旧会话迟到 401、partial 趋势混用、详情跨栏与连点、连接错误误判登录过期、窄屏日期及单个平均点不可见均已修正。自动化测试覆盖核心复现路径，未把未实测的真机行为列为通过。
