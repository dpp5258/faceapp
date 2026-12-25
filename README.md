# SkinScope 面部皮肤智能检测与状态追踪平台

SkinScope 通过面部影像测量痘痘、毛孔、泛红和均匀度，保存检测报告与护理记录。用户可以复测、查看同口径趋势，并在两次报告之间对比影像和分区变化。

| 入口 | 功能 |
|---|---|
| `/` | 选择专业版或小岛版 |
| `/web/` | 专业版。检测工作台、详细报告、影像对比、肌肤记录和个人中心 |
| `/web/island.html` | 小岛版。可从医院、护理木屋、码头、灯塔、风车、游戏中心和动画工作室进入对应功能 |
| `/connect/` | 局域网地址、连接诊断和指向专业版的二维码 |

两版共用账号、登录会话、检测报告和肌肤档案。专业版适合集中查看影像和数据，小岛版提供基于场景的入口，并在护理木屋提供护理日记和每周计划。早期 PyQt6 桌面端与 Flutter 手机端已归档，见[版本锚点](#版本锚点)。

## 定位

| 范围 | 当前功能 |
|---|---|
| 皮肤测量 | 五个面部分区、四项参考分和综合分，报告展示原图、质量与可用影像证据 |
| 记录与护理 | 同口径趋势、影像对比、规则或 AI 护肤建议、肌肤档案、配图日记和每周计划 |
| 小岛互动 | 乘船登岛、场景探索、四款面部交互游戏和摄像头驱动的动画工作室 |
| 隐私与账号 | 账号会话、活动日志、个人资料及可选的灯塔守护。两版均可使用隐私保护 |

**边界（写死的，不要模糊）**：分数是计算机视觉算法的测量结果，**不是医学诊断**，
不能作为就医依据。这句话写在报告页脚和前端免责声明里。

**"严格标准"具体指什么**（都已落到代码与测试里，不是口号）：

| 标准 | 落在哪 |
|---|---|
| 分数由参考样本锚点映射算出 | `calibration.json`（有效样本的 p10/p90） |
| 改任何指标口径都必须升版本 + 重新标定 | `features/skin_analysis/config.py:47` + `CALIBRATION_NOTES.md` |
| 只有口径五项一致的数据才画在同一条趋势线上 | `history_service.TREND_PROTOCOL_FIELDS` |
| 连拍逐项取中位数降噪，任意一帧多脸则整组拒绝 | `assessment_service.analyze_burst` |
| 无人脸 / 多脸 / 过曝 / 模糊 / 倾斜在分析前拦 | `quality_service.check` |
| 分数口径有自动化回归守卫 | `tests/test_p0_measurement.py` |

**已知的量化缺口**（定位要求"能追踪"，所以这些是要修的，不是可以忽略的）：

| 缺陷 | 现状 | 目标 |
|---|---|---|
| 同人综合分极差 | 25.4 分（本地 12 张） | ≤ 2.0 |
| 亮度扰动鲁棒性 | 平均极差 7.50 分（本地 6 张） | ≤ 2.0 |
| 毛孔原始值相对极差 | 9.9%（本地 12 张） | ≤ 70% |

<p>
<img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
<img alt="FastAPI" src="https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white">
<img alt="SQLite" src="https://img.shields.io/badge/Storage-SQLite%20WAL-003B57?logo=sqlite&logoColor=white">
<img alt="MediaPipe" src="https://img.shields.io/badge/CV-MediaPipe%20478-0097A7">
</p>

---

## 目录

- [定位](#定位)
- [这是什么](#这是什么)
- [分层与依赖方向](#分层与依赖方向)
- [目录结构](#目录结构)
- [核心链路](#核心链路)
- [数据库](#数据库)
- [HTTP 接口](#http-接口)
- [运行](#运行)
- [测试](#测试)
- [版本锚点](#版本锚点)
- [数据与密钥安全](#数据与密钥安全)
- [已知限制](#已知限制)
- [文档索引](#文档索引)

---

## 这是什么

FastAPI 同源托管网页与 API。服务端负责皮肤检测、评分、归档和护肤建议。游戏、动画工作室和隐私守护在浏览器内使用 MediaPipe，视频帧在本地处理。

| 能力 | 说明 |
|---|---|
| 皮肤分析 | MediaPipe 478 关键点 → 五区域掩膜（额头/左右颊/下巴/鼻部）→ 痘痘、毛孔、泛红、均匀度 → 0–100 综合分 |
| 多帧连拍 | 收 3–5 帧逐项取中位数降噪；任意一帧出现多脸则**整组拒绝** |
| 图像质量 | 采集预检返回质量提示，正式检测拦截非法图像和多脸，高清测量按有效区域和质量阈值输出可用分项 |
| 护肤建议 | 规则模式（离线、可解释）+ 在线 AI 增强（OpenAI 兼容、SSE 流式、失败自动退回规则） |
| 趋势 | 按**口径**分组：算法版本、分析长边、帧数、来源、质量标记五项一致才是同一条曲线 |
| 账号 | 注册 / 登录 / 改密 / 改资料；PBKDF2-HMAC-SHA256（200,000 次）；令牌落库（**重启不掉线**）；改密后旧令牌全部失效 |
| 数据 | 历史分页、详情、原图、删除、JSON 导出、zip 备份与还原 |
| 审计 | 登录、改密、改资料、导出、删除全部写 `security_logs` |

---

## 分层与依赖方向

```
web/ → backend/routers/ → services/
                              ├── features/  图像分析与评分
                              └── models/    SQLite 与持久化
```

铁律（详见 [`CONTRIBUTING.md`](CONTRIBUTING.md)）：

| 规则 | 说明 |
|---|---|
| `features/` 不许 import `services/` / `backend/` / PyQt6 | 两条测试守着：`tests/test_layering.py`（AST 静态查真实 import）、`tests/test_p2_services.py`（**全新解释器的子进程**里 import 服务层，拉起 Qt 就失败） |
| `services/` 不许 import `backend/` | 服务层要能被任何宿主复用（归档的桌面端当年调的就是它）；`tests/test_layering.py` 守着 |
| `backend/routers/` 不许写业务逻辑 | 路由里出现业务 `if` 就是写错层了 |
| 业务数据访问使用 `models/db.py` | 统一连接、事务和 SQLite 路径配置 |

---

## 目录结构

```text
faceapp/
├── backend/                   FastAPI 应用、路由、双版入口和连接页
├── services/                  检测、历史对比、建议、账号、护理和其他业务
├── features/
│   ├── skin_analysis/        皮肤指标、高清分析、分区和图层
│   └── model_assets/          MediaPipe 人脸关键点模型
├── models/                    SQLite 连接、路径与检测记录读写
├── web/
│   ├── entry.html             专业版与小岛版选择页
│   ├── platform/              专业版样式和共享导航
│   ├── detect/ report/        检测工作台和详细报告
│   ├── records/ compare/      记录、护理日记、计划与影像对比
│   ├── account/ shared/       个人中心及两版共用业务
│   ├── island.html            小岛版入口，由 build.py 生成
│   ├── harbor/ lighthouse/    码头与灯塔
│   └── office/ arcade/ studio/  风车、游戏中心和工作室
├── scripts/                   初始化、迁移、校验、备份和模型实验
├── tests/                     Python 与 JavaScript 自动化测试
└── docs/                      技术说明与课程项目材料
```

---

## 核心链路

### 1. 拍摄质量与多脸拦截

| 闸 | 判据 | 不通过 |
|---|---|---|
| 格式 / 体积 | 单张原照最多 24 MiB。辅助连拍最多 8 帧，每帧最多 8 MiB，总量最多 24 MiB | 格式 400，体积 413 |
| 像素规模 | 最长边 8000 像素，总像素不超过 4000 万 | 413 |
| 解码 | 实际能解出图像 | 400 `DECODE_FAILED` |
| **人脸数量** | 检测上限 `DETECT_NUM_FACES` = **3**；检出 >1 张直接拒 | **422 `MULTIPLE_FACES`** |
| 人脸 / 区域尺寸 | 区域有效像素 < `MIN_REGION_PIXELS` | 422 |

多脸必须是 422（"输入有问题，重拍"），不能落成 500（"服务器出错"）—— 有测试守着。

### 2. CV 皮肤分析

```
原图 → 归一化长边 1200 → MediaPipe 478 关键点
     → 五区域掩膜（值 1..5，扣掉嘴唇）
     → 每区域四项原始指标：痘痘 / 毛孔 / 泛红 / 均匀度
     → 锚点映射（人群 p10 → 100 分，p90 → 0 分）
     → 区域内加权 → 区域间加权 → 综合分
```

| 指标权重 | 值 | | 区域权重 | 值 |
|---|---:|---|---|---:|
| 痘痘 `acne` | 0.30 | | 额头 `forehead` | 0.225 |
| 毛孔 `pore` | 0.30 | | 右颊 `right_cheek` | 0.27 |
| 泛红 `red` | 0.20 | | 左颊 `left_cheek` | 0.27 |
| 均匀度 `even` | 0.20 | | 下巴 `chin` | 0.135 |
| | | | 鼻部 `nose` | 0.10 |

`scripts/calibrate.py` 取有效参考样本各指标的 p10/p90，写进 `calibration.json`。50 分对应两个锚点的中点。
评分口径为 `cv-1.7.0`。高清影像证据使用独立的 `native-1.0.0`，在原照坐标上生成有效皮肤掩膜和局部测量图。可自行配置被 Git 忽略的 SegFormer-B0 ONNX 权重。未配置或加载失败时，使用 MediaPipe 关键点生成皮肤掩膜。配置和模型来源见[高清分析说明](docs/native-analysis.md)。评分口径变更流程见[标定说明](features/skin_analysis/CALIBRATION_NOTES.md)。

### 3. 趋势口径

| 口径字段 | 含义 |
|---|---|
| `algorithm_version` | 算法版本变了，分数不可比 |
| `analysis_edge` | 分析时实际长边（已归一化到 ≤1200） |
| `frame_count` | 1 = 单张，>1 = 连拍中位数 |
| `capture_source` | `pc` / `mobile` |
| `quality_flag` | 质量标记 |

同口径不足 `TREND_MIN_POINTS = 3` 条时**不出图**，而是返回一条能看懂的原因
（"最新记录的口径是「算法 cv-1.6.0 · 分析长边 580 · 1 帧」，同口径只有 1 条"），
而不是拉一条误导性的两点直线。

### 4. 护肤建议（双模）

| 模式 | 触发 | 特点 |
|---|---|---|
| **规则** | 默认；断网 / 无 Key / AI 失败时 | 离线、可解释：每条建议带触发指标与档位 |
| **在线 AI** | `.env` 配了 Key | OpenAI 兼容 `/chat/completions`，SSE 流式，失败自动退回规则模式 |

**没有 Key 也能跑完整流程**。Key 通过 `scripts/set_ai_key.py` 交互式写入
（`getpass`，不回显、不进 shell 历史、绝不打印 Key）。

### 5. 认证与管理边界

```
本机（127.0.0.1）──► POST /api/admin/login ──► role=admin ? 管理员令牌 : 403 ADMIN_ONLY
                    其他 /api/admin/* ─────► 只认「本机回环 + 管理员令牌」
局域网/手机 ──────► POST /api/user/login ──► role=admin ? 403 ADMIN_LOCAL_ONLY
                    POST /api/admin/* ────► 403 ADMIN_LOCAL_ONLY（先判来源，再查库）
```

**管理员能力不进入局域网、也不进入手机**，靠的是**传输边界**而不是设备识别：
管理接口挂在 `/api/admin/*`，只接受本机回环（127.0.0.1 / ::1）**并且**要管理员令牌；
`/api/user/login` 从来不为管理员签发令牌。管理接口清单见 `docs/admin-api.md`，
接口总表可以直接问 `/api/admin/endpoints`（读 FastAPI 路由表，新增接口自动出现）。

管理员账号仍可由本机脚本维护（`scripts/create_user.py`），两条路径并存：
批量/离线操作走脚本，交互式操作走本机管理接口。

| 项 | 实现 |
|---|---|
| 口令哈希 | `pbkdf2_sha256$200000$salt$digest` |
| 明文兼容 | 旧明文库可登录，成功后**自动升级** |
| 令牌 | 落 `sessions` 表（只存 sha256），12 小时**空闲**窗口，滑动续期，**后端重启不掉线** |
| 强制下线 | 改密后 `token_version` 递增，旧令牌立即作废 |

### 6. 进入专业版或小岛版

打开 [本机版本选择页](http://127.0.0.1:8000/) 可选择专业版或小岛版。专业版首页可直接进入检测、肌肤记录与个人中心。选小岛版时可播放登岛动画，直达 `/web/island.html` 可进入小岛场景。两版内均可切换，并按账号读取相同的检测记录。

设备连接页 `/connect/` 显示局域网地址及二维码，扫码可直达专业版 `/web/`。桌面浏览器可通过 localhost 或 127.0.0.1 使用摄像头，其他设备访问时摄像头需 HTTPS。页面路径和构建命令见[前端说明](web/README.md)。

### 7. 导出与备份

| 能力 | 入口 |
|---|---|
| 整库备份 | `python scripts/backup.py create [--keep N]`（zip = db + uploads） |
| 还原 | `python scripts/backup.py restore <zip>`（还原前自动再备份一次） |
| 个人数据导出 | `GET /api/export`（JSON，递归擦除 `password` / `face_vector` / `token_version`） |

---

## 数据库

单库 `databases/face_system.db`，WAL 模式。唯一入口 `models/db.py`。

| 表 | 字段 | 说明 |
|---|---|---|
| `users` | id, username, password, phone, face_vector, role, status, create_time, token_version | `password` 为 PBKDF2 哈希；`face_vector` 已不再写入 |
| `assessments` | id, user_id, 综合分与四指标、`region_metrics`、口径字段、`data_status`、`image_path` | 一条检测记录 |
| `security_logs` | id, user_id, log_type, details, create_time | 登录 / 改密 / 改资料 / 导出 / 删除 |
| `sessions` | token_hash, user_id, create_time, last_seen, expires_at, token_version, ua, ip | 登录会话，令牌以哈希形式保存 |
| `assessment_visuals` | assessment_id, payload | 分区、质量与可视化数据 |
| `assessment_visual_assets` | assessment_id, kind, image | 报告图层与派生图像 |
| `skin_profiles` | user_id, skin_type, concerns | 用户自述的肤质和关注点 |
| `care_diary`、`care_diary_images` | user_id, diary_id, note, photo, assessment_id | 护理日记、上传图片或关联的检测照片 |
| `care_plan_tasks` | user_id, week_start, text, completed, assessment_id | 周计划、完成状态与关联报告 |
| `office_cards` | user_id, nickname, avatar, signature | 风车和个人中心共用的身份卡 |
| `lighthouse_preferences` | user_id, preferences | 随账号保存的隐私保护选项 |

旧库可能保留用于迁移历史日记的 `care_entries`。游戏成绩和岛民积分保存于当前浏览器。

遗留表 `announcements` / `user_posts` 已于 2026-12-03 从实库删除
（一次性脚本用后已删除，被删内容归档在 `backups/legacy_tables_archive_*.json`）。

---

## HTTP 接口

账号私有数据使用 `Authorization: Bearer <token>` 并校验归属。OpenAPI 文档位于 `/docs`。

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/` | SkinScope 版本选择页 |
| `GET` | `/web/` · `/web/island.html` | 专业版与小岛版首页 |
| `GET` | `/connect/` | 设备连接信息和二维码 |
| `GET` | `/api/ping` · `/api/info` · `/api/connection` | 心跳 / 诊断 / 连接信息 |
| `GET` | `/api/qr.png` · `/api/qr.svg` | 连接二维码（内容 = `/web/` 地址） |
| `POST` | `/api/user/login` | 登录（**管理员 → 403**） |
| `POST` | `/api/user/register` | 注册（写死 `role=user`） |
| `GET` | `/api/user/profile` | 本人资料 + 统计 |
| `PATCH` | `/api/user/profile` | 改用户名 / 手机号（`phone` 传空串 = 解绑） |
| `POST` | `/api/user/password` | 改密码（旧令牌全部失效，返回新令牌） |
| `POST` | `/api/user/logout` | 注销当前令牌 |
| `POST` | `/api/assessments` · `/burst` | 单张检测 / 连拍中位数（支持 `Idempotency-Key`） |
| `GET` | `/api/assessments` | 分页历史 |
| `GET` `DELETE` | `/api/assessments/{id}` | 详情 / 删除（越权一律 404） |
| `GET` | `/api/assessments/{id}/image` | 原图（需令牌 → 客户端要用 blob，不能裸 `<img src>`） |
| `POST` | `/api/assessments/{id}/ai` | 生成建议（SSE 流式；`EventSource` 带不了头，用 fetch 读流） |
| `POST` | `/api/assessments/quality` | 图片预检，返回质量提示 |
| `GET` | `/api/assessments/compare?first=编号&second=编号` | 对比两条检测记录，返回可比性与可用结果 |
| `GET` | `/api/trend` | 趋势数据与测量口径 |
| 多种 | `/api/care` · `/api/care/diary/with-image` · `/api/care/plan` | 肌肤档案、护理日记、配图和周计划 |
| 多种 | `/api/office` · `/api/lighthouse/settings` · `/api/lighthouse/unlock` | 身份卡与活动、隐私保护配置和解锁 |
| `GET` | `/api/export` | 本人全部数据 JSON |
| `POST` | `/api/admin/login` | 管理员登录（**仅本机回环**；普通账号 → 403 `ADMIN_ONLY`） |
| `GET` `POST` | `/api/admin/users` | 账号列表（分页/搜索/筛选，**不返回密码**）/ 建账号 |
| `GET` `PATCH` | `/api/admin/users/{id}` | 账号详情 / 改资料·角色·状态（不能改自己、不能撤掉最后一个管理员） |
| `POST` | `/api/admin/users/{id}/password` | 重置密码（`token_version+1`，该账号已登录会话全部作废） |
| `GET` | `/api/admin/endpoints` | 接口清单（读 FastAPI 路由表，标注每条需要什么鉴权） |
| `GET` | `/api/admin/system` | 系统状态（数据库体检 + 计数 + 算法口径 + AI 配置） |
| `GET` | `/api/admin/logs` · `/logs/summary` | 用户日志（登录 / 操作 / 灯塔三分类，可筛选分页）/ 分类计数 |

`/api/admin/*` 全部要求「本机回环 + 管理员令牌」，详见 `docs/admin-api.md`。

错误统一为 `{"detail": {"code": "...", "message": "..."}}`。

---

## 运行

### 0. 前置

- Python **3.9+**（本项目在 3.9.25 下验证）
- 不需要任何 GUI 库：本项目零 PyQt 依赖

### 1. 装依赖

```bash
# 推荐：按锁定版本装（任何人装出同一套版本，分数才可比）
# ⚠️ 必须带 --no-deps，原因见下方说明
pip install --no-deps -r requirements.lock.txt

# 或者只要一个能跑的环境（版本有下限、无精确锁定）
pip install -r requirements.txt
```

> **为什么必须 `--no-deps`**：lock 里 `opencv==4.13` 的元数据要求 `numpy>=2`，
> 而本项目锁死的 `numpy==1.26.4` 是分数口径的验证基准。这两个约束在 pip 的
> 解析器里**无解**（不带 `--no-deps` 会直接 `ResolutionImpossible`）。
> 由于 lock 已列出全部 49 个传递依赖（完整闭包），`--no-deps` 反而是
> 最确定的装法：装出来的就是这 49 个精确版本，不做任何二次求解。
>
> `requirements.txt` 给人看（写清 numpy 为什么锁 <2）；`requirements.lock.txt` 给 pip 用。
> 测试里有断言比对**具体分数值**，版本漂移会误报。

### 1.5 仓库里"没有"的两样东西

| 缺的 | 为什么 | 影响 |
|---|---|---|
| `tests/fixtures/same_person/` 真人照片 | 隐私 + 体积，`.gitignore` 挡住 | 依赖它的测试**自动 skip**（本地与 CI 都是） |
| 标定数据集 | 同上 | 只能用现成锚点打分；**改口径要重标定时才需要**，见 `CALIBRATION_NOTES.md` |

### 2. 配置 AI（可选）

```bash
Copy-Item .env.example .env
python scripts/set_ai_key.py --provider deepseek    # 交互式，不回显
python scripts/set_ai_key.py --check                # 只校验现有 Key
```

### 3. 初始化数据库与账号

```bash
python scripts/create_tables.py
python scripts/create_user.py --username demo --password demo123456
python scripts/create_user.py --username myadmin --role admin --random-password --save-to temp/pw.txt
python scripts/create_user.py --list
```

### 4. 启动后端

```bash
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

本机打开 [SkinScope](http://127.0.0.1:8000/) 选择专业版或小岛版。局域网设备可通过 `/connect/` 查看连接信息和二维码。接口文档位于 `/docs`。

> 局域网访问需要在 Windows 防火墙放行 8000 端口；网络若开了"客户端隔离"，其它设备看不到这台机器。

---

## 测试

```bash
python -m pytest tests/ -q
node --test tests/*.test.mjs
```

| 项 | 结果 |
|---|---|
| 具备本地基准样本 | 执行同人复拍、亮度扰动和分数冻结等用例 |
| 新克隆 / CI（无本地照片） | 依赖本地照片的用例自动跳过 |

**CI**：`.github/workflows/ci.yml` 在 push / PR 到 `develop`、`main` 时跑 pytest。

两个 `xfail` 是**真实已知缺陷**：

| 测试 | 目标 | 现状 |
|---|---|---|
| `test_intra_person_skin_score_noise` | 同一人多张照片综合分极差 ≤ 2.0 | 未达标 |
| `test_brightness_robustness` | 亮度 ±20% 扰动后综合分平均极差 ≤ 2.0 | 7.50 分 |

---

## 版本锚点

| ref | 类型 | 内容 |
|---|---|---|
| **`develop`** | 分支 | **开发主线**，所有提交落这里 |
| `main` | 分支 | 发布镜像，**只从 `develop` 快进**，不单独提交 |
| **`desktop-final`** | tag | **电脑端（PyQt6）最后一版**（登录/主页/记录页/个人中心/管理端），2026-12-04 归档 |
| **`mobile-v0.5.0`** | tag | **手机端（Flutter）最后一版**，瘦客户端形态，2026-12-04 归档 |
| **`computer-v1.0`** | tag | Python 电脑端**第一版**（2026-12-01） |

取回归档的前端源码（**不要 checkout 到当前工作区**）：

```bash
git worktree add ..\faceapp-desktop desktop-final     # 电脑端
git worktree add ..\faceapp-mobile  mobile-v0.5.0     # 手机端
git worktree remove ..\faceapp-desktop                # 用完清理
```

> ⚠️ **不要 `git checkout computer-v1.0`**：那个提交的树里含有 `databases/face_system.db`，
> 检出去会用 2026-06 的旧库覆盖你现在的运行库；反过来 checkout 任一**不含**该文件的 ref 又会把它删掉。

### 多人协作约定

> 📘 **完整规范见 [`CONTRIBUTING.md`](CONTRIBUTING.md)**。

```
feat/<模块>-<简述>     fix/<问题>-<简述>  →  PR 到 develop  →  CI 绿  →  review  →  合并
```

| 规则 | 说明 |
|---|---|
| `develop` 受保护 | 只接受 PR 合并 |
| `main` 只快进 | 从 `develop` `--ff-only`，不单独提交 |
| 提交信息 | `<type>(<范围>): <做了什么>`，正文写清**为什么**改、验证了什么 |
| 动算法必升版本 | 先 `ALGORITHM_VERSION` +1，再重标定 |

---

## 数据与密钥安全

| 规则 | 原因 |
|---|---|
| `.env` 永不入库；Key 只经 `scripts/set_ai_key.py` 写 | 早期 `.env` 被提交过，Key 进了公开历史（两个历史 Key 实测「一个 401 无效、一个欠费」，均已停用） |
| `databases/`、`uploads/`、`backups/`、`tests/fixtures/same_person/` 永不入库 | 真实账号、手机号、人脸照片 |
| **不要 checkout 到老 ref** | 见上方版本锚点的警告 |
| 别在真库上做破坏性测试 | 用 `tmp_path` + `monkeypatch.setattr(db, 'DB_PATH', …)` |
| 备份/导出放仓库外 | 例如 `%USERPROFILE%\faceapp_safety\` |

---

## 已知限制

| # | 限制 | 说明 |
|---|---|---|
| 1 | 同一人分数稳定性不足 | 见两个 xfail，光照敏感 |
| 2 | 额头区域偏差 | 实测约 30.8，成因未定位 |
| 3 | 质量阈值需要更广的样本验证 | 高清分项按质量和可用皮肤区域筛选，未达到条件时可重拍 |
| 4 | **管理端只有后端接口，还没有界面** | 原桌面管理端已随 `desktop-final` 归档；管理能力现由 `/api/admin/*`（仅本机回环 + 管理员令牌）提供，见 `docs/admin-api.md`，前端未接 |
| 5 | 运行库仍在仓库目录内 | 靠 `.gitignore` + 纪律，尚未彻底挪出 |
| 6 | 用户名长度不一致 | 注册 1–6 位，改名 2–20 位 |

---

## 文档索引

| 文档 | 内容 |
|---|---|
| [需求分析](docs/课程项目文档/01-需求分析.md) | 目标用户、功能需求与验收场景 |
| [概要设计](docs/课程项目文档/02-概要设计.md) | 模块职责、页面路径、共用接口与错误约定 |
| [业务逻辑](docs/课程项目文档/03-业务逻辑.md) | 检测、可比性、护理、守护与数据操作规则 |
| [系统架构](docs/课程项目文档/04-系统架构.md) | 运行组件、代码分层、检测时序与部署 |
| [数据库设计](docs/课程项目文档/05-数据库设计.md) | 实体关系、关键字段、存储及迁移 |
| [照片质量模块修改请求与建议](docs/课程项目文档/06-照片质量模块修改请求与建议.md) | 待评审的报告布局、单项可用性说明、毛孔参考标准与验收清单 |
| [项目演示 v2.0](docs/课程项目文档/SkinScope-项目演示-v2.0.html) | 独立演示网页，下载后用桌面浏览器打开 |
| `docs/environment.md` | **环境配置手册**：Python 3.9.25 / conda `faceapp` / 49 个依赖 / 一键验证 |
| `CONTRIBUTING.md` | 开发约定：分层铁律、新增接口 5 步、测试要求、8 条数据红线 |
| [前端说明](web/README.md) | 双版本入口、页面路径、摄像头协调和构建 |
| [高清分析](docs/native-analysis.md) | 评分与高清影像口径、可选模型和配置 |
| [游戏设计](docs/arcade-design.md) | 游戏玩法、难度和 `arcade-1.1` 计分 |
| [管理接口](docs/admin-api.md) | `/api/admin/*`：本机边界、用户管理、接口清单、用户日志（登录/操作/灯塔） |
| [开题报告](docs/课程项目文档/开题报告.docx) · [开题汇报](docs/课程项目文档/开题汇报.pptx) | 需求、架构、阶段目标和团队分工 |
| `features/skin_analysis/CALIBRATION_NOTES.md` | 评分锚点怎么来的、重标定流程、版本历史 |
| `docs/face-region-landmark-template.md` | 五区域掩膜的关键点下标与几何约定 |

> 早期评审材料（`docs/课程实践功能要求表.xlsx`、`docs/问题/Q1–Q4` 等）已于 2026-12-05
> 随客户端归档一并移除，结论已过期。需要查时从 git 历史取：
> `git log --oneline --diff-filter=D -- 'docs/问题/**'`

> 客户端时代的 33 篇实施记录（原 `docs/移动端方案/`）已随手机端/桌面端一起从工作区移除。
> 需要查当时的算法口径或事故复盘时，从 git 历史里取：
>
> ```bash
> git log --oneline --diff-filter=D -- 'docs/移动端方案/**'   # 找到删除它的那次提交
> git show <那次提交>^:docs/移动端方案/26-趋势口径统一.md      # 取回某一篇
> ```
