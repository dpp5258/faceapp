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
| 摊位 | 面相分析展示入口、吃苹果小游戏（这两块仍是原型，见下） |

### 检测流程（已接后端）

1. **登录**：`POST /api/user/login` → 令牌存 `sessionStorage`（关标签页即失效）
2. **上传**：`POST /api/assessments`（JPG / PNG / WebP，最大 8 MB，带 `Idempotency-Key`）。原图保存在服务端，可从历史查看，删除记录时一并清理。
3. **报告**：综合分、四项指标条、四个区域、拍摄质量检查、算法版本与耗时
4. **原图**：`GET /api/assessments/{id}/image` —— 需 Bearer 头，所以是 fetch 成 blob 再显示，不能直接 `<img src>`
5. **记录**：`GET /api/assessments` 分页列表，带缩略图和报告入口。
6. **趋势**：`GET /api/trend` 默认使用最新合格记录的口径，可按算法版本切换；每张图只使用同口径记录，至少三条才显示折线。

`gender` 与 `source`（`pc` / `mobile`）都会写进记录，其中 `capture_source` 是趋势曲线的分组口径之一。

## 仍是原型的部分（**不是**这块负责人做的）

- **面相分析**：3D 摊位已建好，点开只有一句"规划入口，尚未接入分析功能"。后端也**没有**对应接口与算法。
- **吃苹果小游戏**：弹窗里点 5 下过关，没有计时/难度/真实分数。

## 源文件

| 文件 | 用途 |
|---|---|
| `base-scene.html`、`enhance.py`、`build.py` | 场景模板与组装（`enhance.py` 用字符串注入拼装） |
| `skin-home.js` / `.css` | 首页、肌肤档案、护理日记 |
| `districts.js` / `.css` | 岛上建筑、摊位与苹果小游戏 |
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

加新模块请在 `enhance.py` 末尾按同样方式注入，不要动 `districts.js`（小游戏与面相都在里面）。

## 已知限制

- `index.html` 是 700 KB 单文件（Three.js 内联），改一行都会产生整文件 diff。
  要改这个行为得把 `three.min.js` 改成外链，需要同步改 `enhance.py`。
- 没有做 AI 护肤建议（后端有 SSE 接口，但 `EventSource` 不能带 Bearer 头，要改成 fetch 流式读取）。

后续接口对接应遵循仓库 `CONTRIBUTING.md`，检测算法与业务仍由现有后端负责。
