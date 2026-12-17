# SkinScope 前端说明

SkinScope 提供专业版与小岛版。专业版集中展示检测、影像报告、历史对比和护理记录。小岛版通过 Three.js 场景进入同一套检测和护理功能，并提供码头、游戏中心和动画工作室。页面使用原生 HTML、CSS 和 JavaScript，可直接由 FastAPI 托管。

## 启动与构建

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
python web/build.py
```

打开 `http://127.0.0.1:8000/` 选择版本，`/web/` 可直达专业版。手机使用同一局域网的电脑 IP，连接诊断信息在 `/connect/`。页面由 FastAPI 同源托管，不能通过另一端口的静态服务器直接调用 API。修改独立 CSS/JS 后刷新即可；修改首页 HTML 或小岛源文件后运行构建。

构建将 `landing.html` 复制为 `index.html`，将 Three.js 场景与岛屿模块组装为 `island.html`。两个成品均随代码提交，`scene.html` 是忽略的中间产物。不需要重启后端。

## 专业版与小岛版

`/` 是 SkinScope 版本选择页。专业版打开 `/web/`，选择小岛版打开 `/web/island.html?arrival=boat`，可播放一次登岛动画。已登录用户靠岸后进入场景，访客可登录、注册或先体验。减少动态效果、关闭登岛动画或直接打开小岛深链接时，可直接进入场景。

专业版与小岛版共用账号、会话、报告、肌肤档案、日记和计划。小岛医院先展示简明报告，切换到专业版时用同一个记录编号打开详细报告。肌肤状态和快捷栏的收起状态保存在当前浏览器。

本机服务启动后，可在装有 Chrome 和 Python Playwright 的环境运行 `python scripts/check_dual_mode.py`，模拟账号及检测数据验证页面往返。安装后端依赖后，可在仓库根目录运行 `python -m scripts.check_dual_care`。它用临时数据库和模拟检测报告验证跨模式读写、身份卡同步、活动日志、会话退出、账号隔离及影像对比登录回跳。

### 旧数据兼容与回归

- 升级前备份数据库和上传目录。可先对数据库副本执行 `python scripts/migrate_all.py --db 路径 --check`，补齐双模式依赖的表和索引。第一次读取护理数据时按账号及旧条目编号导入日记，保留原始时间。两种时间格式按实际时间合并排序。此操作针对单个数据库，不会合并两份独立库。
- 完整账号导出增加 `care_plan_tasks`。旧记录缺少照片或分区结果时仍可查看可用的指标。异常建议和演示数据不可直接导入新计划，已保存的计划保留。
- 回归命令为 `python -m pytest -q tests` 和 `node --test tests/*.test.mjs`。上述浏览器脚本使用本机 8000 端口，覆盖旧报告缺图、五项分数同排、新版模型来源标注和两种模式间的往返。

## 页面与流程

| 地址 | 用途 |
|---|---|
| `/` | 选择专业版或小岛版 |
| `/web/` | 专业版首页，显示最近检测、趋势提示和护理入口 |
| `/connect/` | 设备连接、诊断和扫码入口 |
| `/web/account/` | 登录、切换账号、头像、昵称、签名、登录名和手机号 |
| `/web/account/?view=security` | 查看登录会话、退出其他会话和修改密码 |
| `/web/account/?view=activity` | 登录、操作与灯塔日志，支持查看更早的活动 |
| `/web/account/?view=privacy` | 导出个人数据和前往风车管理照片 |
| `/web/detect/` | 上传照片、摄像头连拍、质量检查和检测 |
| `/web/report/?id=编号` | 原图、分区评分、疑似点位、泛红、纹理、亮度差异和护理建议 |
| `/web/analysis.html?record=编号` | 小岛简明报告，五项参考分和专业报告入口 |
| `/web/records/` | 时间筛选、同口径趋势与双报告对比 |
| `/web/records/?view=diary` | 按日期查看护理日记，上传照片或引用检测照片 |
| `/web/records/?view=plan` | 本周事项、执行备注和往周计划，可携带 `&record=编号` 选择报告建议 |
| `/web/account/?view=profile` | 最近检测、近 30 天日记统计与自述肤质 |
| `/web/care/?view=diary`、`/web/care/?view=profile` | 旧地址，跳转到肌肤记录或个人中心 |
| `/web/island.html` | 小岛版首页，含医院、码头、护理木屋、灯塔和风车 |
| `/web/arcade/` | 岛民游戏中心 |
| `/web/studio/` | 摄像头驱动岛民动画、角色切换与 GIF 导出 |

首页 → 检测 → 未登录时进入个人中心 → 检测 → 独立报告 → 历史记录。小岛的检测按钮和医院检测台打开诊室弹窗。点击「专业检测」可进入完整检测页，并返回诊室。旧的 `/web/?view=detect` 打开首页，`/web/?view=records` 仍可打开肌肤记录。

专业个人中心与风车事务所共用 `/api/office`，头像和栏目映射在 `shared/identity.js`。从个人中心进入风车会打开对应栏目，活动日志保留分类。肌肤档案、护理日记和计划可直接往返护理木屋。通过这些临时入口切换不会改变默认首页。从对比页打开报告或中途登录，返回时会保留两份报告的编号和医院来源。

账号令牌保存在 `sessionStorage`。关闭标签页后需要重新登录，服务器记录按账号隔离。使用 `from=clinic` 或 `from=island` 保留场景返回入口。


### 隐私保护与灯塔守护

在专业版左下角点击「隐私保护」盾牌，或在小岛点击灯塔。默认关闭，点击开启后才申请摄像头权限。本机使用 `127.0.0.1` 或 `localhost`，跨设备使用摄像头需要 HTTPS。画面在本机通过 MediaPipe 统计入镜人数，守护模块不上传视频或照片。它只遮挡本站页面，不能锁定操作系统，也不核对入镜者身份。

| 灵敏度 | 多人轻提示 | 多人弹窗 | 多人模糊 / 锁定 | 离席模糊 / 锁定 |
|---|---|---|---|---|
| 宽松 | 30 秒 | 60 秒 | 120 / 180 秒 | 60 / 120 秒 |
| 标准 | 15 秒 | 30 秒 | 60 / 120 秒 | 30 / 60 秒 |
| 严格 | 5 秒 | 10 秒 | 15 / 30 秒 | 10 / 20 秒 |

- 默认启用多人、离席、模糊和锁定四个选项。风险解除并持续 5 秒后取消模糊。登录后锁定需当前账号密码，访客点击即可解锁。选项随账号保存，活动日志可在个人中心或风车查看。
- 开启和手动暂停状态保存在当前标签页。同一标签页切换专业版、小岛、报告、游戏和工作室时沿用状态。后台标签页停止守护采样，恢复期间先遮挡内容，首帧到达后再显示。中途断流会锁定，解锁后需手动恢复。
- 检测拍照、面部游戏和动画捕捉在申请摄像头前调用 `FaceCamera.claim`，关闭摄像头、取消或失败时释放。临时让出摄像头期间不计入守护计时。支持 `BroadcastChannel` 的浏览器还能协调同源标签页，其他标签页拍摄期间先遮挡本页。
- 使用 `python -m scripts.check_dual_guard` 可在临时数据库与 Chrome 合成视频流上验证本地模型加载、分级遮挡、密码解锁、摄像头交接和手动暂停。人数变化由测试模拟，不评估真实人脸识别准确率。

### 小岛版场景与游戏

岛民码头提供登岛动画、登录、注册和切换账号。风车事务所管理身份卡、会话、活动、浏览器环境设置和数据，系统信息可打开 `/connect` 设备连接页。雷雨和观景模式在岛上切换。护理木屋保留同一账号的日记和护理计划，医院的完整影像对比使用独立对比工作台。小岛深链接可携带场景参数，例如 `/web/island.html?office=1`。

岛民游戏中心包含吃苹果、面部操、摇头赛车和眨眼接豆。面部操使用摄像头跟练，另三款也支持按键。`arcade-1.1` 更新了吃苹果、摇头赛车和眨眼接豆的分数换算。当前口径最高分单独保存，最近 200 局明细滚动时仍保留各游戏最高分。积分存于当前浏览器，按当前计分口径计算。[游戏设计](../docs/arcade-design.md)

## 接口与数据约定

- `POST /api/user/register`、`/api/user/login`：账号入口。
- `POST /api/assessments` 接收单张原照，最多 24 MiB、长边 8000 像素、4000 万像素。`POST /api/assessments/burst` 支持最多 8 帧，每帧最多 8 MiB，总量最多 24 MiB。连拍的可视化及质量提示来自代表帧，评分通过有效帧逐项取中位数。
- `POST /api/assessments/quality` 返回清晰度、曝光及可用的姿态检查，不存储原图或创建报告。
- `GET /api/assessments/{id}`：完整报告。全脸字段为 `redness_score` / `uniform_score`，分区字段为 `red_score` / `even_score`。
- `GET /api/assessments/{id}/image`：受保护原图，以带 Bearer 的 fetch 获取 blob。
- `GET /api/assessments` 支持分页和时间筛选。`GET /api/assessments/compare` 校验两条记录归属及检测口径。
- `GET /api/trend` 默认使用最新合格记录的口径，支持通过 `algorithm_version` 选择版本。至少有三条同口径记录才显示折线。
- 详细分析从 `POST /api/assessments/{id}/ai` 流式读取护肤建议。

- 两种模式共用 `/api/care` 的档案、日记和每周计划，以及 `web/shared/care*.js` 中的日期、统计、图片选择和计划逻辑。文字日记最多 500 字，超过 300 字时使用兼容接口 `/api/user/care/diary`。配图日记最多 300 字，支持单张 JPG、PNG（8 MB 以内）或引用本账号的检测照片。删除来源报告后，日记保留文字，引用的原图不可用。

旧记录里缺失的图像分析和质量检查会在报告中标明。`quality_flag=ok` 表示该评分版本的分区指标完整。报告详情及图像接口校验记录归属。

## 源文件

| 文件 | 用途 |
|---|---|
| `entry.html`、`assets/brand/` | SkinScope 版本选择页与品牌资源 |
| `landing.html`、`platform/landing.css`、`platform/landing.js` | 专业版首页源文件 |
| `platform/platform.css`、`platform/platform.js` | 共享字体、配色、控件、可折叠导航和页脚 |
| `account/` | 账号管理和登录注册 |
| `detect/index.html`、`workspace.css`、`workspace.js` | 完整检测工作台 |
| `detect/api.js` | 共享接口与会话管理 |
| `report/`、`detect/analysis.js`、`detect/report-raster.js` | 三栏报告工作区、分区交互和影像缩放 |
| `records/`、`account/` | 检测历史、护理日记、护理计划、账号设置和肌肤档案 |
| `base-scene.html`、`enhance.py`、`build.py` | 动画小岛场景与组装 |
| `skin-home.js` / `.css` | 岛屿界面和业务页面跳转 |
| `districts.js` / `.css`、`arcade/` | 场景入口和岛民游戏中心 |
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
