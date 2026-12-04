# 肌肤检测双端系统 · faceapp

> **手机拍一张，电脑算一次，两端看同一份结果。**
> 局域网内的双端皮肤检测系统：电脑端负责全部计算与数据管理，手机端只做拍摄与查看，手机上不跑任何 CV。

<p>
<img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
<img alt="PyQt6" src="https://img.shields.io/badge/Desktop-PyQt6-41CD52">
<img alt="FastAPI" src="https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white">
<img alt="Flutter" src="https://img.shields.io/badge/Mobile-Flutter%203.50-02569B?logo=flutter&logoColor=white">
<img alt="SQLite" src="https://img.shields.io/badge/Storage-SQLite%20WAL-003B57?logo=sqlite&logoColor=white">
</p>

---

## 目录

- [这是什么](#这是什么)
- [三端职责](#三端职责)
- [功能现状](#功能现状)
- [架构](#架构)
- [目录结构](#目录结构)
- [核心链路](#核心链路)
- [数据库](#数据库)
- [HTTP 接口](#http-接口)
- [运行](#运行)
- [测试](#测试)
- [分支与版本锚点](#分支与版本锚点)
- [数据与密钥安全](#数据与密钥安全)
- [已知限制](#已知限制)
- [文档索引](#文档索引)

---

## 这是什么

一个**局域网双端**皮肤检测应用。手机连上同一 Wi-Fi，扫电脑上的二维码，拍照上传；电脑端做全部图像分析与评分，结果同时回给手机和电脑。数据只有一份，存在电脑上的 SQLite 里。

设计上刻意做了一次**算力与信任的切分**：

| | 手机端 | 电脑端 |
|---|---|---|
| 拍摄上传 | ✅ 主入口 | ✅ 摄像头也支持 |
| 人脸检测 / 区域掩膜 / 评分 | ❌ **一律不跑** | ✅ 全部在这里 |
| 看报告 / 翻历史 | ✅ 只读 | ✅ 只读（列表 + 详情） |
| 趋势曲线 | ✅ 只读 | ❌ 不画（只出数字） |
| 用户管理 / 审计 | ❌ 登录都进不来 | ✅ 仅电脑端 |

手机端之所以能做得这么薄，是因为它把"算不动"这件事变成了优势：没有模型、没有权限争议、没有本地数据残留，换手机也不用迁移。

---

## 三端职责

| 端 | 技术 | 入口 | 说明 |
|---|---|---|---|
| **桌面端** | PyQt6 | `main.py` | 登录、拍摄/选图、评分报告、**记录列表与详情**、个人中心；管理员进管理端（**桌面端不画趋势曲线**） |
| **后端** | FastAPI + uvicorn | `python -m uvicorn backend.main:app` | 给手机端用的 HTTP/SSE 接口，`0.0.0.0:8000` 监听整个局域网 |
| **手机端** | Flutter 3.50（15 个 dart 文件 / 3,102 行） | `mobile/` | APK 直装；扫码自动填地址；只调 HTTP 接口 |
| **存储** | SQLite（WAL） | `databases/face_system.db` | 桌面端与后端**两个进程共用同一个库** |

桌面端与后端**不互相调用**——两个进程各自经过 `models/db.py` 直连同一个 SQLite。这是"单写入口"策略的一部分（见[核心链路](#核心链路)）。

---

## 功能现状

### ✅ 已实现

| 模块 | 能力 |
|---|---|
| **皮肤分析** | MediaPipe 478 关键点 → 四区域掩膜（额头 / 左右颊 / 下巴）→ 痘痘、毛孔、泛红、均匀度四项指标 → 0–100 综合分 |
| **多帧连拍** | `POST /api/assessments/burst` 收连拍帧（建议 3–5 张）逐项取中位数降噪；任意一帧出现多脸则**整组拒绝**（不做部分采用），有效帧不足半数报错；`frame_count` 进趋势口径 |
| **图像质量门禁** | 曝光 / 模糊 / 人脸过小 / 多张脸——不合格给可执行的中文提示，不让废片进档案 |
| **多脸拦截** | 检测上限 3 张脸，超过直接 422 拒绝，而不是悄悄只取第一张 |
| **护肤建议** | 规则模式（离线、可解释，每条建议带触发指标与档位）+ 在线 AI 增强（OpenAI 兼容端点，SSE 流式，失败自动退回规则模式） |
| **记录页（桌面）** | 分页列表 + 四区域得分 + 拍摄口径 + AI 建议 + 原图预览；**只读**，不做删除（P5-9 补回，此前只能看最新一条） |
| **趋势** | 按**口径**分组出图（手机端画曲线；电脑端只有数字，不画图）：算法版本、分析长边、帧数、来源、质量标记五项一致才算同一条曲线 |
| **账号** | 注册 / 登录 / 改密 / 改手机号；PBKDF2-HMAC-SHA256（200,000 次）哈希；内存令牌 12 小时 |
| **管理员** | 独立管理端（用户管理 / 全站记录 / 安全日志 / 系统状态四页签），**只在电脑端存在** |
| **审计** | 登录、改密、换手机号、导出、管理端操作全部写 `security_logs` |
| **扫码直连** | 二维码 + `faceapp://connect?host=…&port=…` 深链，扫完点"在 App 中打开"自动填地址 |
| **数据导出** | `GET /api/export` 导出本人全部数据为 JSON，递归擦除凭据字段 |
| **备份恢复** | `scripts/backup.py` 打 zip（db + uploads）、校验、还原 |

### ❌ 已下线（代码已删除，别在文档里找了）

面部匹配（128 维向量）· 屏幕防窥 · 吃苹果游戏 · 内容广场 / 发帖 · 公告系统 · 人脸登录（从未实现）

这些功能出现在早期版本与 `docs/三大功能设计.md` 里。`users.face_vector` 列**仍然存在但已不再写入**（删列会让 `SELECT *` 的位置索引整体前移，风险大于收益）。

### ⚠️ 现状规模

| 项 | 数量 |
|---|---:|
| Python 文件 / 行数（不含 mobile、temp） | **90 个 / 14,660 行** |
| ├ 测试 | 21 个 / 4,578 行 |
| ├ 服务层 | 8 个 / 2,175 行 |
| ├ 脚本 | 16 个 / 1,932 行 |
| ├ 界面 | 14 个 / 2,060 行 |
| ├ 后端 | 12 个 / 1,402 行 |
| ├ 算法 | 7 个 / 1,308 行 |
| ├ 控制器 | 6 个 / 702 行 |
| └ 模型 + 工具 + 入口 | 6 个 / 477 行 |
| Flutter | 15 个 / 3,102 行 |
| 数据库表 | 3 张（`users` / `assessments` / `security_logs`） |

---

## 架构

### 数据流

```
        ┌──────────────┐                    ┌───────────────────────────────┐
        │  手机端 APK   │  HTTP / SSE        │        电脑（同一台）          │
        │  Flutter     │ ─────────────────► │  ┌─────────────────────────┐  │
        │              │   0.0.0.0:8000     │  │ FastAPI  backend/       │  │
        │  只拍照 · 只读 │ ◄───────────────── │  │  → services/            │  │
        └──────────────┘   报告 / 趋势      │  │  → features/ (CV, AI)   │  │
                                            │  └───────────┬─────────────┘  │
        ┌──────────────┐                    │              │ models/db.py  │
        │  桌面端 PyQt6 │  本地直连，不走 HTTP │  ┌───────────▼─────────────┐  │
        │  拍摄 · 报告   │ ◄───────────────── │  │  SQLite  WAL 单库        │  │
        │  趋势 · 管理端 │                    │  │  databases/face_system.db│  │
        └──────────────┘                    │  └─────────────────────────┘  │
                                            └───────────────────────────────┘
```

### 分层（MVC + F）

| 层 | 目录 | 规矩 |
|---|---|---|
| **V** 视图 | `views/` | 只碰 Qt，不写 SQL、不算分 |
| **C** 控制 | `Controllers/` | 编排：取数 → 调服务 → 回填界面 |
| **M** 模型 | `models/` | 唯一 SQL 出口，统一走 `models/db.py` |
| **F** 算法 | `features/` | **纯逻辑，零 Qt 依赖**，可脱离界面单独测试 |
| **服务** | `services/` | 桌面端与后端共用的业务层（授权、分析、趋势、导出、备份） |
| **后端** | `backend/` | 只给手机端用的 HTTP 外壳，业务逻辑一律下沉到 `services/` |

`features/` 不依赖 Qt 是硬约束——有测试专门在**全新解释器的子进程**里 import 各 service，一旦某处偷偷把 PyQt 拉进来就会失败。

---

## 目录结构

```
faceapp/
├── main.py                       70   桌面端入口（CUDA 禁用 + AI 状态 + 登录窗）
├── requirements.txt                   Python 依赖（numpy 锁 <2，见文件内注释）
├── .env.example                       AI 配置模板（真实 .env 不入库）
│
├── views/                      2,060   V 层
│   ├── login_window.py                登录窗（按角色分流 MainWindow / AdminWindow）
│   ├── register_window.py             注册窗
│   ├── main_window.py                 普通用户主窗（3 页：主页 / 记录 / 个人）
│   ├── admin_window.py                管理端（4 页签，仅电脑端）
│   ├── pages/                         home_page / history_page / profile_page
│   ├── dialogs/                       change_password / edit_profile
│   └── styles/                        style_manager（QSS）
│
├── Controllers/                  702   C 层
│   ├── auth_controller.py             登录 / 注册 / 退出
│   ├── assessment_controller.py       拍摄 → 分析 → 入库 编排
│   ├── user_controller.py             资料 / 手机号
│   ├── admin_controller.py            管理端取数（用户 / 记录 / 日志 / 系统状态）
│   └── workers.py                     AI 流式后台线程
│
├── models/                       321   M 层
│   ├── db.py                          **唯一 SQL 出口**（绝对路径 + WAL + busy_timeout）
│   ├── user_model.py                  按 id / 用户名查询、改昵称、改手机号
│   ├── assessments_model.py           取最新记录、回写 AI 内容与数据状态
│   └── security_logs_model.py         写审计日志
│
├── features/                   1,308   F 层（零 Qt）
│   └── skin_analysis/
│       ├── analyzer.py                CV 引擎：掩膜 → LAB/HSV/DoG → 四项原始指标
│       ├── calibration.py             锚点映射：原始值 → 0–100（读写 calibration.json）
│       ├── calibration.json           人群锚点（p10/p90），**升版本必须重标定**
│       ├── config.py                  权重、区域权重、算法版本、归一化长边
│       ├── agent.py                   LLM 护肤建议（OpenAI 兼容流式）
│       └── schemas.py                 RegionResult / AnalysisReport 等类型
│
├── services/                   2,175   业务层（两端共用）
│   ├── assessment_service.py          分析主链：质量门禁 → CV → 打分 → 入库
│   ├── auth_service.py                PBKDF2 哈希 / 明文兼容升级 / 内存令牌
│   ├── history_service.py             历史、详情、趋势口径分组
│   ├── quality_service.py             拍摄质量判定（当前策略：只告警不拦截）
│   ├── recommendation_service.py      规则模式 + AI 增强双模
│   ├── export_service.py              JSON 导出（递归擦除凭据）
│   └── backup_service.py              zip 备份 / 校验 / 还原
│
├── backend/                    1,402   HTTP 外壳（仅手机端）
│   ├── main.py                        FastAPI 应用 + 落地页 / 前端页
│   ├── auth.py                        令牌依赖 + **管理员远程拒绝**
│   ├── qr.py                          局域网 IP 探测 + 深链 + 二维码
│   ├── config.py                      路径、上传上限、允许格式
│   ├── static/index.html              手机浏览器可用的网页版界面
│   └── routers/                       auth / assessment / ai / trend / export / system
│
├── scripts/                    1,932   运维与数据脚本
│   ├── create_tables.py               建表（幂等）
│   ├── create_user.py                 建账号（--random-password 不回显）
│   ├── migrate_v2…v7.py               逐版迁移（默认演练，--apply 才动手）
│   ├── migrate_all.py                 按序跑全部迁移
│   ├── schema_check.py                实库 vs 规格 的一致性体检
│   ├── calibrate.py                   重新标定锚点（产出 calibration.json）
│   ├── backup.py                      备份 / 恢复
│   ├── set_ai_key.py                  交互式写 Key（getpass，不留 shell 历史）
│   └── audit_dataset.py               数据集分布审计
│
├── tests/                      4,578   后端与跨语言契约测试（21 个文件）
├── mobile/                            Flutter 手机端（15 dart / 3,102 行）
├── docs/                              设计与实施文档（见文档索引）
├── databases/                         运行库（.db / -wal / -shm 均已 gitignore）
├── uploads/                           用户原图（已 gitignore）
└── assets/music/                      背景音乐
```

---

## 核心链路

### 1. 拍摄质量与多脸拦截

上传先过三道闸，**不合格的片子不写档案**：

| 闸 | 判据 | 不通过 |
|---|---|---|
| 格式 / 体积 | 扩展名白名单；`MAX_UPLOAD_BYTES` = 8 MB | 400 |
| 像素规模 | 长边 ≤ `MAX_IMAGE_EDGE` = 8000 | 413 |
| 解码 | 实际能解出图像 | 400 `DECODE_FAILED` |
| **人脸数量** | 检测上限 `DETECT_NUM_FACES` = **3**；检出 >1 张直接拒 | **422 `MULTIPLE_FACES`** |
| 人脸 / 区域尺寸 | 区域有效像素 < `MIN_REGION_PIXELS` | 422 |

多脸必须是 422（"你的输入有问题，重拍"），不能落成 500（"服务器出错"）——这个区分有专门的测试守着。

质量门禁 `quality_service` 目前是**只告警不拦截**（`enforce=False`）：阈值是按常识给的暂定值，还没用真实坏样本标定过，所以结果里带 `quality_report` 但不改 `quality_flag`。

### 2. CV 皮肤分析（口径最要紧的部分）

```
原图
 └─ 归一化长边 1200（NORMALIZE_LONG_EDGE）
     └─ MediaPipe FaceLandmarker 478 关键点
         └─ 四区域掩膜（值 1..4，按脸宽缩放，**扣掉嘴唇**）
             └─ 每区域四项原始指标：痘痘 / 毛孔 / 泛红 / 均匀度
                 └─ 锚点映射（人群 p10 → 100 分，p90 → 0 分）
                     └─ 区域内加权 → 区域间加权 → 综合分
```

**权重**（`features/skin_analysis/config.py`）：

| 指标权重 | 值 | | 区域权重 | 值 |
|---|---:|---|---|---:|
| 痘痘 `acne` | 0.30 | | 额头 `forehead` | 0.25 |
| 毛孔 `pore` | 0.30 | | 右颊 `right_cheek` | 0.30 |
| 泛红 `red` | 0.20 | | 左颊 `left_cheek` | 0.30 |
| 均匀度 `even` | 0.20 | | 下巴 `chin` | 0.15 |

**锚点不是手填的**：`scripts/calibrate.py` 从外部皮肤数据集的 3,863 张样本里取每个指标的 p10 / p90，写进 `calibration.json`。所以 **50 分 ≈ 人群中位数**，分数有了可解释的含义，不再依赖"理想基准值"这类拍脑袋常数。

**`ALGORITHM_VERSION = "cv-1.4.0"`** —— 任何影响分数的参数变更都必须**先升版本、再重标定**。版本史写在 `config.py` 里，其中 cv-1.4.0 是"下巴掩膜扣掉嘴唇"（嘴唇又红又暗，恰好命中痘痘/泛红判据，导致下巴痘痘分长期恒为 0）。

### 3. 趋势口径

趋势不是把历史记录连成线就算完——**换了口径的分数不能画在同一条曲线上**。

| 口径字段 | 含义 |
|---|---|
| `algorithm_version` | 算法版本变了，分数不可比 |
| `analysis_edge` | 分析时实际长边（已归一化到 ≤1200） |
| `frame_count` | 1 = 单张，>1 = 连拍中位数 |
| `capture_source` | `pc` / `mobile` |
| `quality_flag` | 质量标记 |

同口径不足 `TREND_MIN_POINTS = 3` 条时**不出图**，而是返回一条能看懂的原因（"最新记录的口径是「算法 cv-1.4.0 · 分析长边 580 · 1 帧 · 手机」，同口径只有 1 条"），而不是给一条误导性的两点直线。

这套口径在 Python 与 Dart 两侧各写一份，靠共享 fixture 锁死一致性——**跨语言漂移会被测试抓到**。

### 4. 护肤建议（双模）

| 模式 | 触发 | 特点 |
|---|---|---|
| **规则** | 默认；断网 / 无 Key / AI 失败时自动走 | 离线、可解释：每条建议带触发指标与档位 |
| **在线 AI** | `.env` 配了 Key | OpenAI 兼容 `/chat/completions`，SSE 流式推送，失败自动退回规则模式 |

**没有任何 Key 也能跑完整流程**——检测、评分、趋势全部正常，只是建议走规则模式。Key 通过 `scripts/set_ai_key.py` 交互式写入（`getpass`，不回显、不进 shell 历史、绝不打印 Key 本身）。

### 5. 认证与管理边界

```
桌面端登录 ──► services.auth_service.login() ──► SQLite（本地直连，无网络）
手机端登录 ──► POST /api/user/login ──────────► role=admin ? 403 ADMIN_LOCAL_ONLY
```

**管理员能力从不进入网络**，靠的是**传输边界**而不是设备识别——不需要判断"这是不是手机"，只要请求走了 HTTP，管理员就拿不到令牌。

细节：先校验密码再拦角色，这样管理员账号也能借一次登录把历史明文口令洗成 PBKDF2；代价仅是"密码对了才会看到 403"。

| 项 | 实现 |
|---|---|
| 口令哈希 | `pbkdf2_sha256$200000$salt$digest` |
| 明文兼容 | 旧明文库可登录，成功后**自动升级**为哈希 |
| 令牌 | 内存字典，12 小时 TTL，**重启即失效**（单机场景可接受） |
| 强制下线 | 改密后 `token_version` 递增，旧令牌立即作废 |

### 6. 扫码直连

```
电脑端/浏览器显示二维码  ──  内容是 http://<当前局域网IP>:8000
        │                          每次请求实时计算 ⇒ DHCP 换 IP 也不会指向旧地址
        ├─ 用手机相机扫 → 打开网页版界面（backend/static/index.html，21277 字节）
        └─ 点「在 App 中打开」 → faceapp://connect?host=…&port=… → APK 自动填地址
```

深链只接受**私有网段**地址（10/8、172.16/12、192.168/16、100.64/10、169.254/16），拒绝域名与 `127.0.0.1`——填不合法就静默忽略，不开天窗。

### 7. 导出与备份

| 能力 | 入口 | 说明 |
|---|---|---|
| 整库备份 | `python scripts/backup.py create [--keep N]` | zip = db 快照 + uploads；含校验，`list` 可列出、`check` 可校验 |
| 还原 | `python scripts/backup.py restore <zip>` | 还原前自动再备份一次 |
| 个人数据导出 | `GET /api/export` 或桌面端「导出数据」 | JSON，`schema=faceapp.export`，递归擦除 `password` / `face_vector` / `token_version`，并写审计日志 |

---

## 数据库

单库 `databases/face_system.db`，WAL 模式，桌面端与后端两个进程共用。唯一入口 `models/db.py`（绝对路径 + `busy_timeout` + 短事务）。

| 表 | 字段 | 说明 |
|---|---|---|
| `users` | id, username, password, phone, face_vector, role, status, create_time, token_version | `password` 为 PBKDF2 哈希；`face_vector` 列保留但**已不写入** |
| `assessments` | id, user_id, beauty_score, skin_score, acne_score, pore_score, redness_score, uniform_score, skin_type, suggestion, image_path, region_metrics, capture_source, algorithm_version, quality_flag, image_width, image_height, analysis_edge, is_demo, data_status, idempotency_key, frame_count, create_time | 一条检测记录；趋势口径字段全在这里 |
| `security_logs` | id, user_id, log_type, details, create_time | 登录 / 改密 / 换手机号 / 导出 / 管理端操作 |

**两张遗留表已删除**：`announcements`、`user_posts` 于 2026-12-03 从实库移除（内容是归档过的，不是丢失），删除脚本 `scripts/migrate_v7.py` 刻意要求 `--force` 才肯删有数据的表。`scripts/schema_spec.py` 仍把它们登记为 `LEGACY_TABLES`，用于识别**尚未迁移的老库**（只提示、不报错）。

---

## HTTP 接口

全部挂在 `0.0.0.0:8000`。除登录 / 注册 / 心跳 / 二维码外都需要 `Authorization: Bearer <token>`。

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/` 、`/app` | 落地页、手机浏览器可用界面 |
| `GET` | `/api/ping` | 心跳（手机连上后先探连通） |
| `GET` | `/api/info` | 服务与数据诊断 |
| `GET` | `/api/connection` | 连接信息（局域网 IP / URL / 深链） |
| `GET` | `/api/qr.png`、`/api/qr.svg` | 连接二维码 |
| `POST` | `/api/user/login` | 登录（**管理员 → 403**） |
| `POST` | `/api/user/register` | 注册（写死 `role=user`） |
| `GET` | `/api/user/profile` | 本人资料 + 统计 |
| `PATCH` | `/api/user/profile` | 改用户名 / 手机号（`phone` 传空串 = 解绑） |
| `POST` | `/api/user/password` | 改密码（旧令牌全部失效，返回新令牌） |
| `POST` | `/api/user/logout` | 注销当前令牌 |
| `POST` | `/api/assessments` | 上传单张图并检测（支持 `Idempotency-Key`） |
| `POST` | `/api/assessments/burst` | 连拍 3–5 帧，取中位数 |
| `GET` | `/api/assessments` | 分页历史（`{total, page, size, items}`） |
| `GET` | `/api/assessments/{id}` | 单条详情（归属校验，越权 404） |
| `DELETE` | `/api/assessments/{id}` | 删本人一条记录（连带清理 `uploads/` 下的原图） |
| `GET` | `/api/assessments/{id}/image` | 原图（归属校验） |
| `POST` | `/api/assessments/{id}/ai` | 为该条记录生成建议（**SSE 流式**） |
| `GET` | `/api/trend` | 趋势：口径 + 点 + 无法出图的原因 |
| `GET` | `/api/export` | 本人全部数据 JSON（`download=1` 触发附件下载） |

错误统一为 `{"detail": {"code": "...", "message": "..."}}`，`code` 供客户端分支，`message` 直接给人看。

> **账号自助已全部走 HTTP**（2026-12-04）：改密 / 改资料 / 删记录以前只有桌面端能做
> （逻辑在 `Controllers/user_controller.py`，直连 SQLite）。现已下沉到
> `services/user_service.py`，桌面端与 HTTP 用**同一份**实现 —— 任何前端（Web 或手机）
> 都不必再依赖桌面端才能改自己的资料。

---

## 运行

### 0. 前置

- Python **3.9+**（本项目在 3.9.25 下验证）
- Windows 上 `face-recognition` 需要 Visual Studio Build Tools + CMake（可选，缺失只影响已下线的向量功能）
- 手机端开发另需 Flutter 3.50+ 与 Android SDK

### 1. 装依赖

```bash
# 推荐：按锁定版本装（任何人装出同一套版本，分数才可比）
pip install -r requirements.lock.txt

# 或者只要一个能跑的环境（版本有下限、无精确锁定）
pip install -r requirements.txt
```

> 为什么两份：`requirements.txt` 是给人看的（写清 numpy 为什么锁 <2 这类原因），
> `requirements.lock.txt` 是给 pip 用的（逐包 `==` 精确版本，由 `pip freeze` 得来并去掉本机 wheel 路径）。
> 测试里有若干断言比对**具体分数值**，版本漂移会误报。

### 1.5 关于仓库里"没有"的两样东西

| 缺的 | 为什么 | 影响 |
|---|---|---|
| `tests/fixtures/same_person/` 真人照片 | 隐私，且体积大，`.gitignore:72` 挡住 | 依赖它的测试**自动 skip**（本地与 CI 都是），其余用例照常跑 |
| 标定数据集（3,863 张） | 同上 | 只能用现成锚点打分；**改口径要重标定时才需要**它，见 `features/skin_analysis/CALIBRATION_NOTES.md` |

### 2. 配置 AI（可选，不配也能跑）

```bash
# 复制模板
Copy-Item .env.example .env

# 或者交互式写入（推荐：不回显、不进 shell 历史、写完自动联网校验）
python scripts/set_ai_key.py --provider deepseek
python scripts/set_ai_key.py --check        # 只校验现有 Key
```

统一支持任何 OpenAI 兼容端点（DeepSeek / DashScope / 自建），用 `AI_BASE_URL` + `AI_MODEL` 覆盖即可。

### 3. 初始化数据库与账号

```bash
python scripts/create_tables.py

python scripts/create_user.py --username demo --password demo123456
python scripts/create_user.py --username myadmin --role admin --random-password --save-to temp/pw.txt
python scripts/create_user.py --list
```

口令一律以 PBKDF2 哈希入库；`--random-password` 不在终端回显。

### 4. 启动

```bash
# 电脑端（桌面界面）
python main.py

# 后端（手机端需要；监听整个局域网）
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

启动后终端会打印当前局域网地址与二维码；也可以浏览器打开 `http://<电脑IP>:8000/` 看落地页。

### 5. 手机端

```bash
cd mobile
flutter pub get
flutter build apk --release --split-per-abi     # 或 flutter build apk --release
```

产物在 `mobile/build/app/outputs/flutter-apk/`。装好后：

1. 手机与电脑连**同一 Wi-Fi**
2. 扫电脑上的二维码 → 点「在 App 中打开」→ 地址自动填好
3. 用 `demo` 之类的普通账号登录（**管理员账号在手机上登不进来，这是设计如此，不是故障**）

> 局域网访问需要在 Windows 防火墙放行 8000 端口；若公司网络开了"客户端隔离"，手机与电脑即使同 Wi-Fi 也互相不可见。

---

## 测试

```bash
python -m pytest tests/ -q          # 后端 + 契约 + 跨语言一致性（桌面端 UI 也在这里）
cd mobile && flutter test            # Flutter 单测
```

当前状态：

| 套件 | 结果 |
|---|---|
| 后端 `pytest` | **214 passed / 2 xfailed**（本地，含真人样本） |
| 同一套测试在新克隆 / CI 上 | 通过数下降、**约 45 项自动 skip**（缺真人样本），仍然 0 失败 |
| Flutter `flutter test` | **60 passed** |

**CI**：`.github/workflows/ci.yml` 在 push / PR 到 `develop`、`main` 时跑这两个套件。
两个 job 分别是 `pytest`（ubuntu + 无头 Qt）和 `flutter analyze + test`。

> CI 的三个已知覆盖缺口（都是有意为之，不是 bug）：
> ① 真人样本不入库 → 分数口径相关的测试在 CI 上 skip；
> ② 没有 `.env` → AI 相关测试走规则模式分支（这本身就要验）；
> ③ CI 的 OpenCV / numpy 版本必须与本地一致，否则断言具体分数的测试会误报 —— 所以用 `requirements-ci.txt` 钉死版本。

两个 `xfail` 是**真实已知缺陷**，不是摆设：

| 测试 | 目标 | 现状 |
|---|---|---|
| `test_intra_person_skin_score_noise` | 同一人 10 张照片综合分极差 ≤ 2.0 | 未达标 |
| `test_brightness_robustness` | 亮度 ±20% 扰动后综合分平均极差 ≤ 2.0 | 约 4.6 |

痘痘指标对光照特别敏感是主因，留给后续重标定。

**跨语言漂移守卫**：`tests/fixtures/private_ip_cases.json` 同时被 Python 与 Dart 测试读取，两侧对"哪些地址算私有网段"的判断必须一致，改一边不改另一边会立刻红。趋势口径字段同理。

---

## 分支与版本锚点

| ref | 类型 | 用途 |
|---|---|---|
| **`develop`** | 分支 | **开发主线**，所有提交落这里 |
| `main` | 分支 | 发布镜像，GitHub 默认分支；**只从 `develop` 快进，不单独提交** |
| **`computer-v1.0`** | **tag**（附注） | **Python 电脑端第一版**的锚点，指向 `bce1a2f`（2026-12-01） |

早期曾用两个分支（`computer-python-v1.0`、`mobile-v1.0`）做版本留存，现已删除——**tag 才是版本锚点，分支是开发线**。版本留存方式：

```bash
# 看第一版代码（另开目录，不碰当前工作区）
git worktree add ..\faceapp-py-v1 computer-v1.0

# 用完清理
git worktree remove ..\faceapp-py-v1
```

> ⚠️ **不要 `git checkout computer-v1.0`。** 那个提交的树里含有 `databases/face_system.db`，检出去会用 2026-06 的旧库覆盖你现在的运行库；反过来，检出任一**不含**该文件的 ref 又会把它删掉。两个方向都会动你的数据。想看老代码只用 `git worktree`。

`mobile-v1.0` 等手机端 1.0 完成时再建：

```bash
git branch mobile-v1.0 <那时的提交> && git push -u origin mobile-v1.0
```

### 多人协作约定

> 📘 **完整规范见 [`CONTRIBUTING.md`](CONTRIBUTING.md)** —— 分层铁律、新增接口的 5 步、
> 算法改动流程、测试要求、8 条数据红线、10 条明确禁止。这里只放最常用的部分。

```
feat/<模块>-<简述>      例：feat/history-page、feat/backend-user-service
fix/<问题>-<简述>       例：fix/ai-status-message
      │
      ├─ PR 到 develop（不要直接推 develop）
      ├─ CI 必须绿（pytest 214 项 + flutter 60 项）
      └─ 至少一人 review 后合并
```

| 规则 | 说明 |
|---|---|
| `develop` 受保护 | 只接受 PR 合并，不接受直推 |
| `main` 只快进 | 从 `develop` `--ff-only` 合并，不单独提交 |
| 提交信息 | `<type>(<范围>): <做了什么>`，正文写清**为什么**改、验证了什么 |
| 动算法必升版本 | 任何影响分数的改动：先 `ALGORITHM_VERSION` +1，再重标定，见 `features/skin_analysis/CALIBRATION_NOTES.md` |
| 别提交 lock 的 URL 变化 | 用了 Pub 镜像后 `pubspec.lock` 会被改写，提交前 `git checkout mobile/pubspec.lock` |

---

## 数据与密钥安全

这里写的是**踩过的坑**，不是免责声明。

| 规则 | 原因 |
|---|---|
| `.env` 永不入库；模板只放 `.env.example` | 早期 `.env` 被提交过，Key 进了公开历史。两个历史 Key 实测为「一个 401 无效、一个欠费」，均已停用；**再换新 Key 前记得在控制台确认旧 Key 已删除** |
| `databases/*.db`、`-wal`、`-shm`、`uploads/`、`backups/` 全部 gitignore | 库里是真实账号、手机号；`uploads/` 是真实人脸照 |
| **活库不要跟着分支切** | 曾因 `git checkout` + 快进合并把 5.97 MB 运行库换成 4 KB 空库，靠备份恢复。复盘见 `docs/移动端方案/33-遗留表清理与数据丢失复盘.md` |
| Key 只经 `scripts/set_ai_key.py` 写入 | 避免出现在命令行参数、shell 历史、聊天记录、截图里 |
| 备份放仓库外 | `%USERPROFILE%\faceapp_safety\`、`%USERPROFILE%\faceapp_archive\` 之类位置 git 完全碰不到 |

`.gitignore` 只能挡"提交"，**挡不住 checkout / merge / reset**——这是上面那次事故的根因，也是"把运行库挪出仓库"被列为待办的原因。

---

## 已知限制

| # | 限制 | 说明 |
|---|---|---|
| 1 | 同一人分数稳定性不足 | 见上节两个 xfail，光照敏感 |
| 2 | 额头区域偏差 | 实测偏差约 30.8，成因未定位，暂保持原样 |
| 3 | 质量门禁不拦截 | 阈值是暂定值，缺真实坏样本标定 |
| 4 | 手机端不能导出数据 | 导出只有桌面端与 HTTP 接口 |
| 5 | 令牌存内存 | 后端重启即全部失效；单机场景可接受 |
| 6 | APK 是 debug 签名 | 换 release 签名必须先卸载旧包 |
| 7 | 运行库仍在仓库目录内 | 靠 `.gitignore` + 纪律，尚未彻底挪出 |
| 8 | 用户名长度不一致 | 注册 1–6 位，改名 2–20 位 |
| 9 | 桌面端没有趋势曲线 | 记录列表与详情已有（P5-9 补回），但趋势只画在手机端；电脑端只出数字 |
| 10 | 评分基准里残留 8 个死常量 | `MALE_IDEAL_*` / `FEMALE_IDEAL_*` 仍被 import，但打分已改走人群锚点，实际未使用 |

---

## 文档索引

设计文档集中在 `docs/移动端方案/`（**33 篇**，`README.md` 是索引）。最值得先看的几篇：

| 文档 | 内容 |
|---|---|
| `01-现状调研.md` | 起点：当时有什么、缺什么 |
| `02-产品定位.md` · `03-功能清单与取舍.md` | 为什么砍掉一半功能 |
| `04-功能实现方法设计.md` | 双端方案的技术选型 |
| `08-双端互联实现.md` | 局域网互联的具体做法 |
| `17-人群锚点重标定.md` · `28-区域掩膜修复与锚点重标定.md` | 评分口径的两次大修 |
| `23-多脸拦截修复.md` | 为什么多脸必须 422 |
| `26-趋势口径统一.md` | 趋势为什么按口径分组 |
| `29-管理员权限边界.md` | 管理员为什么只在电脑端 |
| `30-扫码直连.md` | 二维码与深链 |
| `31-P5-7清理记录.md` | 裁剪了哪些代码、为什么 |
| `32-JSON导出.md` | 导出格式与凭据擦除 |
| `33-遗留表清理与数据丢失复盘.md` | **那次数据丢失的完整复盘** |

其他：`docs/environment.md`（环境）、`docs/三大功能设计.md`（早期设计，对应功能已下线）、`docs/问题/`（Q1–Q4 复核记录）。
