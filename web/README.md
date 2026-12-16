# SkinScope · 智能肌肤分析与管理平台

皮肤检测与长期护理记录平台，包含 Three.js 小岛、医院、小游戏和动画工作室。业务页面使用原生 HTML、CSS、JavaScript 和系统字体，无需 npm 或外部 CDN。

## 启动与构建

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
python web/build.py
```

打开 `http://127.0.0.1:8000/` 进入首页，`/web/` 也可直接打开。手机使用同一局域网的电脑 IP，连接诊断信息在 `/connect/`。页面由 FastAPI 同源托管，不能通过另一端口的静态服务器直接调用 API。修改独立 CSS/JS 后刷新即可；修改首页 HTML 或小岛源文件后运行构建。

构建将 `landing.html` 复制为 `index.html`，将 Three.js 场景与岛屿模块组装为 `island.html`。两个成品均随代码提交，`scene.html` 是忽略的中间产物。不需要重启后端。

## 页面与流程

| 地址 | 用途 |
|---|---|
| `/web/` | 最近检测、肌肤趋势提示和日常护理入口 |
| `/web/account/` | 登录、肌肤档案、账户安全和个人数据导出 |
| `/web/detect/` | 上传照片、摄像头连拍、质量检查和检测 |
| `/web/report/?id=编号` | 原图、分区评分、疑似点位、泛红、纹理、亮度差异和护理建议 |
| `/web/analysis.html?record=编号` | 旧报告链接，自动转到统一报告 |
| `/web/records/` | 时间筛选、同口径趋势、双报告对比和按日期组织的护理日记 |
| `/web/care/?view=diary`、`/web/care/?view=profile` | 旧地址，跳转到肌肤记录或个人中心 |
| `/web/island.html` | 3D 小岛和医院，提供检测与记录的场景入口 |
| `/web/studio/` | 摄像头驱动岛民动画、角色切换与 GIF 导出 |

首页 → 检测 → 未登录时进入个人中心 → 检测 → 独立报告 → 历史记录。小岛的检测按钮和医院检测台也进入完整检测页。旧的 `/web/?view=detect` 打开首页，`/web/?view=records` 仍可打开肌肤记录。

账号令牌保存在 `sessionStorage`。关闭标签页后需要重新登录，服务器记录按账号隔离。使用 `from=clinic` 或 `from=island` 保留场景返回入口。


### 小岛新增互动

岛民码头提供登岛动画、登录、注册和切换账号。风车事务所管理身份卡、会话、活动、浏览器环境设置和数据，系统信息可打开 `/connect` 设备连接页。雷雨和观景模式在岛上切换。护理木屋保留同一账号的日记和护理计划，医院的完整影像对比使用独立对比工作台。普通首页仍在 `/web/`，小岛深链接使用 `/web/island.html`，例如 `/web/island.html?office=1`。

## 接口与数据约定

- `POST /api/user/register`、`/api/user/login`：账号入口。
- `POST /api/assessments` 与 `/api/assessments/burst` 分别接受单张照片和连拍帧。连拍的可视化及质量提示来自代表帧，评分来自有效帧汇总。
- `POST /api/assessments/quality` 返回清晰度、曝光及可用的姿态检查，不存储原图或创建报告。
- `GET /api/assessments/{id}`：完整报告。全脸字段为 `redness_score` / `uniform_score`，分区字段为 `red_score` / `even_score`。
- `GET /api/assessments/{id}/image`：受保护原图，以带 Bearer 的 fetch 获取 blob。
- `GET /api/assessments` 支持分页和时间筛选。`GET /api/assessments/compare` 校验两条记录归属及检测口径。
- `GET /api/trend` 默认使用最新合格记录的口径，支持通过 `algorithm_version` 选择版本。至少有三条同口径记录才显示折线。
- 详细分析从 `POST /api/assessments/{id}/ai` 流式读取护肤建议。

- `/api/user/care` 提供护理日记和肌肤档案。新环境由建表脚本初始化，旧环境在首次写入时增量建表。

旧记录里缺失的图像分析和质量检查会在报告中标明。`quality_flag=ok` 表示该评分版本的分区指标完整。报告详情及图像接口校验记录归属。

> 原先的「面相分析小摊」入口已在 2026-12 改建为「岛民动画工作室」。
> 面相解读本身仍未实现，需求见课程文档 `01 需求分析` 的 FR-06。

## 源文件

| 文件 | 用途 |
|---|---|
| `landing.html`、`platform/landing.css`、`platform/landing.js` | 网站介绍首页、护肤主题人像 |
| `platform/platform.css`、`platform/platform.js` | 共享字体、配色、控件、可折叠导航和页脚 |
| `account/` | 账号管理和登录注册 |
| `detect/index.html`、`workspace.css`、`workspace.js` | 完整检测工作台 |
| `detect/api.js` | 共享接口与会话管理 |
| `report/`、`detect/analysis.js`、`detect/report-raster.js` | 三栏报告工作区、分区交互和影像缩放 |
| `records/`、`account/` | 检测历史、护理日记、账号设置和肌肤档案 |
| `base-scene.html`、`enhance.py`、`build.py` | 动画小岛场景与组装 |
| `skin-home.js` / `.css` | 岛屿界面和业务页面跳转 |
| `districts.js` / `.css` | 建筑入口和苹果小游戏 |
| `interior.js` / `.css`、`staff.js` | 三维诊室与动物医护 |
| `nature.js`、`atmosphere.js`、`ocean.js` | 花园、动物、天空和海水 |
| `studio/` | 岛民绘制、相机追踪、GIF 导出 |
| `three.min.js` | 本地 Three.js r128，保留 MIT 许可 |

小岛模块由 `enhance.py` 拼入共享脚本作用域；新增独立模块应使用 IIFE，避免全局变量冲突。修改小岛请改源文件后构建，不要直接修改生成的 `island.html`。

## 动画工作室

在 localhost、127.0.0.1 或 HTTPS 下允许摄像头，完成正脸校准后，眨眼、挑眉、张嘴和转头会驱动 3D 岛民。录制仅保留页面内动作数据，相机画面在浏览器内处理。支持角色切换、台词编辑、3 秒循环 GIF 导出。MediaPipe Tasks Vision 和 gifenc 均使用项目内依赖。

## 当前边界

- 摄像头需要 localhost、127.0.0.1 或 HTTPS。质量检查由用户主动发起，使用现有清晰度、曝光和姿态算法。遮挡由用户参照拍摄提示检查。
- `cv-1.7.0` 起，鼻部同时显示在报告分区评分和记录对比中，占全脸评分的 10%。旧版报告的鼻部评分显示为「—」。趋势按评分版本和拍摄口径分组。泛红图会排除唇眼区域，眼镜和头发仍可能干扰观察。
