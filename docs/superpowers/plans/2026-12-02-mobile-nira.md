# Mobile NIRA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 将已确认的米白暖棕视觉和四栏流程实现为可连接现有服务的 Flutter Android 客户端。

**Architecture:** 保留 Flutter / Dio / image_picker 和现有评分接口，新增统一主题、响应数据适配和趋势筛选。四栏使用保留状态的导航；认证由应用根处理，检测报告与历史详情复用。

**Tech Stack:** Flutter、Dart、Dio、FastAPI、SQLite；图表用 CustomPainter。

**Spec:** `temp/页面设计.md`；视觉以 `temp/NIRA — Longitudinal Skin Intelligence.jpg`、`temp/页面样例/index.html` 为准（用户已确认）。

## Global Constraints

- 首页 / 检测 / 记录 / 我的；记录分历史和趋势。
- 背景 #f7f3ee，主色 #d48b5c，文字 #332922；真实四项指标，不使用水分/油脂百分比。
- 手机不运行 CV、不新增业务数据库，照片和结果由电脑保存。
- 上传使用实际字节进度，服务端计算用不定进度；重试复用同一幂等键。
- 趋势只比较同算法、分辨率、帧数、来源和区域完整度的有效记录；无数据不填零。
- 沿用现有系统相机入口（image_picker）；自定义取景覆盖层不影响检测能力，可独立迭代。三帧仍按顺序拍摄。
- 本轮实现文档主要流程；资料编辑、双照片对比及高级 AI 趋势分析属于后续扩展，不放置无效入口。

## Review Focus

- 缺失/非有限分数应显示缺失，不变成 0。
- 401 返回登录并清理旧会话，换服务器不带旧令牌；错误密码不触发全局过期。
- 窄屏和较大字号下卡片、环图、底栏不溢出。
- 单帧与三帧、旧算法与新算法不混入同一趋势。
- 用户取消拍照、重复点击、超时重试和页面离开后回调均应安全。

### Task 1: 数据契约与趋势

**Files:** `mobile/lib/core/assessment.dart`、`mobile/test/assessment_test.dart`、`services/history_service.py`、`tests/test_mobile_contract.py`

**Interfaces:** `Assessment(Map<String,dynamic>)` 提供可空 score、metric(key)、time、comparableWith；`comparableSeries(items, days, now)` 供首页和趋势使用。

- [x] 先测试缺失分数、嵌套/平铺指标、无效日期以及版本/帧数不兼容；运行确认失败。
- [x] 历史摘要补充 frame_count、capture_source，测试真实临时数据库 API 返回。
- [x] 实现适配与筛选，运行上述测试确认通过。

### Task 2: 视觉与报告

**Files:** `mobile/lib/ui/*`、`mobile/lib/pages/report_page.dart`、`mobile/test/report_page_test.dart`

**Interfaces:** `SkinTheme`、`SurfaceCard`、`ScoreRing`、`MetricGrid`、`TrendChart`；`ReportPage(result)` 保持原调用契约。

- [x] 添加缺失分数、320 宽和大字号报告测试，先确认失败。
- [x] 实现暖色主题、定宽环图、响应卡片、区域图示、真实建议和质量提示。
- [x] 保留既有报告契约测试并运行完整 Flutter suite。

### Task 3: 认证与四栏流程

**Files:** `mobile/lib/main.dart`、`mobile/lib/core/api_client.dart`、`mobile/lib/pages/{connect_page,auth_page,home_page,detect_page,history_page,profile_page}.dart`、`mobile/test/app_flow_test.dart`

**Interfaces:** ApiClient 增加 register/profile/clearSession 和全局认证失效通知；ConnectPage 回传独立 ApiClient；HomePage 提供四栏壳。

- [x] 先测试导航、无记录引导、连接/登录校验、401 和切换服务的令牌边界。
- [x] 分离连接与登录/注册、启动恢复、首页、检测准备/照片确认/真实进度、历史/趋势、个人页/连接设置/隐私/关于。
- [x] 历史保留分页并显示请求失败；趋势按需完整加载且保留真实时间间隔；网络失败保留已有会话内数据。
- [x] 运行 Flutter test、analyze、Android APK build；用渲染截图检查真实尺寸。

## Execution notes

用户已提供设计与风格选择并要求实现，直接在当前 develop 工作目录执行。当前移动端及服务层均未提交，不能用 HEAD 新建 worktree 丢失现有实现；不清理、不暂存、不提交用户已有修改。以本文件记录范围与验证，不添加不必要依赖。

执行结果：Task 1 / 2 / 3 完成；Flutter 17 tests passed；Python 58 passed / 2 xfailed；Android release 0.2.0+2 编译成功。已进行独立只读代码复核并修正有证据的六类问题，细节和剩余范围见 `docs/移动端方案/20-NIRA前端改版.md`。为避免不完整区域组合混用，趋势保守仅纳入 quality_flag=ok 的四区域完整记录；代价是 partial 暂不画趋势，但仍保留详情。没有执行提交、合并、推送或发布。

