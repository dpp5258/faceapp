# 肌肤小岛 · Web 前端

低多边形童话小岛、可探索的 3D 医院与肌肤观察界面。使用 HTML、CSS、原生 JavaScript 和 Three.js r128；第三方渲染组件已随项目保存，可以离线使用。

**皮肤检测已接上真实后端**（FastAPI + MediaPipe），不是演示假数据。

## 打开方式

### 推荐：由后端托管（同源，手机也能用）

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

然后浏览器打开：

```
http://127.0.0.1:8000/web/           # 本机
http://<电脑局域网IP>:8000/web/       # 手机/其他设备
```

后端在 `backend/main.py` 里把本目录挂到了 `/web`。**必须这样访问**：页面里的
`fetch('/api/...')` 是同源请求，而本服务没有 CORS 中间件——用
`python -m http.server` 另起端口打开会被浏览器拦下。

### 修改后重新构建

```bash
python web/build.py
```

构建只用 Python 标准库，不需要 npm，不联网。`index.html` 随代码提交，
`scene.html` 是中间产物（已 gitignore）。刷新浏览器即可看到改动，后端不用重启。

## 当前功能

| 区域 | 状态 |
|---|---|
| 小岛 | 拖动旋转、滚轮缩放、双指缩放、海浪、阳光、气球、动物动画 |
| 首页 | 自述肤质、关注方向、护理日记、肌肤档案、最近检测计数 |
| **医院（检测）** | 登录 → 选照片 → 上传 → 分析报告 → 我的记录与皮肤趋势 |
| 岛民动画工作室 | 摄像头驱动 3D 岛民，支持换角色回放和导出 3 秒循环 GIF |
| 摊位 | **岛民游戏中心**（4 款基于面部扫描的小游戏，见下） |

### 检测流程（已接后端）

1. **登录**：`POST /api/user/login` → 令牌存 `sessionStorage`（关标签页即失效）
2. **上传**：`POST /api/assessments`（JPG / PNG / WebP，最大 8 MB，带 `Idempotency-Key`）。原图保存在服务端，可从历史查看，删除记录时一并清理。
3. **报告**：综合分、四项指标条、四个区域、拍摄质量检查、算法版本与耗时
4. **原图**：`GET /api/assessments/{id}/image` —— 需 Bearer 头，所以是 fetch 成 blob 再显示，不能直接 `<img src>`
5. **记录**：`GET /api/assessments` 分页列表，带缩略图和报告入口。
6. **趋势**：`GET /api/trend` 默认使用最新合格记录的口径，可按算法版本切换；每张图只使用同口径记录，至少三条才显示折线。

`gender` 与 `source`（`pc` / `mobile`）都会写进记录，其中 `capture_source` 是趋势曲线的分组口径之一。

## 岛民动画工作室

从岛上的工作室入口进入。用本机 localhost / 127.0.0.1 或 HTTPS 打开后，允许摄像头访问，正对镜头完成校准。眨眼、挑眉、张嘴、歪头和转头会驱动 Three.js 里的 3D 岛民。录制只保留当前页面里的动作数据，相机画面在浏览器内处理。MediaPipe Tasks Vision 0.10.32 随页面提供，模型由 FastAPI 从已有的模型文件提供。

在舞台下方选择布丁熊、橘猫、垂耳兔、海獭、雪鸮、阿澈或小岚。同一段录制可以换角色反复回放。工作室会按录下的挑眉、张嘴、微笑和单眼眨动来推荐台词，台词可以手动编辑或清空。选择「生成 GIF」预览方形动图，再下载到本机。导出在浏览器完成，GIF 使用随项目提供的 gifenc 1.0.3 编码。

## 岛民游戏中心

从岛上的「岛民游戏中心」摊位进入（独立页面 ./arcade/）。4 款小游戏全部基于面部扫描的动作通道（复用工作室的 MediaPipe：motion.js 的 12 通道，不新增模型文件）：

| 游戏 | 用到的通道 | 玩法 | 时长 |
|---|---|---|---|
| 吃苹果 | 嘴的位置（人脸关键点 61/291） | 苹果落在脸上，碰到嘴就算吃到（2026-12-03 前的旧算法） | 3 条命 |
| 面部操 | brow / smile / jaw / yaw / pitch / roll | 跟着提示做 6 个动作并保持 | 约 40 s |
| 摇头赛车 | yaw | 左右转头控制小车躲障碍、接金币 | 45 s |
| 眨眼接豆 | leftBlink / rightBlink | 眨一下眼接住亮起的豆子 | 30 s |

- 每局 0–100 分，**岛民积分** = 4 款游戏各自最高分之和（满分 400），v1 存 localStorage（aceapp.arcade.v1）
- 摄像头不可用（http 局域网）时自动切**键盘兜底**（空格/方向键/E/S 等）
- 每页底部都有非医疗声明；积分不参与检测分与趋势

## 仍是原型的部分
（已无：吃苹果小游戏已替换为岛民游戏中心）

> 原先的「面相分析小摊」入口已在 2026-12 改建为「岛民动画工作室」。
> 面相解读本身仍未实现，需求见课程文档 `01 需求分析` 的 FR-06。

## 源文件

| 文件 | 用途 |
|---|---|
| `base-scene.html`、`enhance.py`、`build.py` | 场景模板与组装（`enhance.py` 用字符串注入拼装） |
| `skin-home.js` / `.css` | 首页、肌肤档案、护理日记 |
| `districts.js` / `.css` | 岛上建筑、摊位与苹果小游戏 |
| `studio/` | 独立的动画工作室、岛民绘制与相机追踪 |
| `nature.js`、`atmosphere.js`、`ocean.js` | 花园、动物、天空与海水 |
| `interior.js` / `.css`、`staff.js` | 三维诊室与动物医护 |
| `hospital.js` / `.css` | 医院面板与检测流程编排 |
| **`detect/api.js`** | **后端接口层**（登录/检测/历史/原图/错误码中文映射） |
| **`detect/report.js`** | **报告渲染**（分数、指标条、区域卡、质量检查） |
| **`detect/detect.css`** | **报告与登录区样式** |
| `glass.css` | 玻璃材质及公共界面样式 |
| `three.min.js` | Three.js r128，本地依赖，保留原始 MIT 许可声明 |

### 为什么新模块用 IIFE

`enhance.py` 把所有模块拼进同一个 `<script>`，**它们共享一个全局作用域**
（`root`、`districtDialog`、`mesh()` 等被 4~6 个文件共用）。`detect/` 下的两个文件
用 IIFE 包住，只往 `window.SkinIsland` 挂一个入口，避免和别人的变量互相踩。

加新模块请在 `enhance.py` 末尾按同样方式注入，岛上各建筑的入口在 `districts.js`。

## 已知限制

- `index.html` 是 700 KB 单文件（Three.js 内联），改一行都会产生整文件 diff。
  要改这个行为得把 `three.min.js` 改成外链，需要同步改 `enhance.py`。
- 没有做 AI 护肤建议（后端有 SSE 接口，但 `EventSource` 不能带 Bearer 头，要改成 fetch 流式读取）。

后续接口对接应遵循仓库 `CONTRIBUTING.md`，检测算法与业务仍由现有后端负责。
