# 肌肤小岛 · 皮肤健康检测网站（faceapp）

> **一个以皮肤检测为中心的皮肤健康网站：拍一张，看分数，追踪变化。**
> 检测有严格的口径标准（同一份算法、同一套标定、按口径分组才画趋势），
> 目的是让人能**追踪并记录自己的皮肤状态**，而不只是玩一次就忘。
> 另有一组基于面部扫描的趣味功能（3D 小岛、小游戏、面相分析），负责把使用门槛降下来。
>
> 本仓库同时包含**后端**（算法 / 业务 / 数据 / HTTP，Python）与**前端**（`web/`，Three.js）。
> 启动后端后打开 `http://<电脑IP>:8000/web/` 就是完整网站。
> 早期桌面端（PyQt6）与手机端（Flutter）已归档到 tag，见[版本锚点](#版本锚点)。

## 定位

**一句话**：以皮肤检测为中心、关注皮肤健康的网站——检测要严格标准，状态要能追踪，外加基于面部扫描的趣味功能。

| 层次 | 内容 | 主/辅 |
|---|---|---|
| **核心** | 皮肤检测：痘痘 / 毛孔 / 泛红 / 均匀度四项指标 + 0–100 综合分，五区域加权 | 主体 |
| **核心** | 追踪：按**口径**分组的历史曲线 | 主体——"关注健康"靠它落地 |
| **外壳** | 3D 童话小岛与卡通医院：让检测不像体检表 | 降低门槛 |
| **趣味** | 基于面部扫描的小游戏、面相分析 | 附加价值，不是卖点 |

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

本项目是一个**皮肤健康网站**，架构上是**瘦客户端**：浏览器只负责拍照上传与展示，
**人脸检测、区域分割、评分、趋势口径、AI 建议全部在服务端完成**。
这一节描述的是服务端（也就是本仓库的主要部分）的能力。

| 能力 | 说明 |
|---|---|
| 皮肤分析 | MediaPipe 478 关键点 → 五区域掩膜（额头/左右颊/下巴/鼻部）→ 痘痘、毛孔、泛红、均匀度 → 0–100 综合分 |
| 多帧连拍 | 收 3–5 帧逐项取中位数降噪；任意一帧出现多脸则**整组拒绝** |
| 图像质量门禁 | 曝光/模糊/人脸过小/多脸 → 可执行的中文提示（当前策略：只告警不拦截） |
| 护肤建议 | 规则模式（离线、可解释）+ 在线 AI 增强（OpenAI 兼容、SSE 流式、失败自动退回规则） |
| 趋势 | 按**口径**分组：算法版本、分析长边、帧数、来源、质量标记五项一致才是同一条曲线 |
| 账号 | 注册 / 登录 / 改密 / 改资料；PBKDF2-HMAC-SHA256（200,000 次）；令牌落库（**重启不掉线**）；改密后旧令牌全部失效 |
| 数据 | 历史分页、详情、原图、删除、JSON 导出、zip 备份与还原 |
| 审计 | 登录、改密、改资料、导出、删除全部写 `security_logs` |

**为什么客户端可以很薄**：算力与信任都被切到服务端，客户端没有模型、没有业务库、没有 API Key。

---

## 分层与依赖方向

```
features/          纯算法：零 Qt、零网络、零 SQL
    ↑
services/          业务编排：任何宿主都能调
    ↑
backend/routers/   只做 HTTP 边界：解析入参 → 调 service → 组装响应
    ↑
models/            唯一 SQL 出口（models/db.py）
```

铁律（详见 [`CONTRIBUTING.md`](CONTRIBUTING.md)）：

| 规则 | 说明 |
|---|---|
| `features/` 不许 import `services/` / `backend/` / PyQt6 | 两条测试守着：`tests/test_layering.py`（AST 静态查真实 import）、`tests/test_p2_services.py`（**全新解释器的子进程**里 import 服务层，拉起 Qt 就失败） |
| `services/` 不许 import `backend/` | 服务层要能被任何宿主复用（归档的桌面端当年调的就是它）；`tests/test_layering.py` 守着 |
| `backend/routers/` 不许写业务逻辑 | 路由里出现业务 `if` 就是写错层了 |
| 所有 SQL 只走 `models/db.py` | 禁止任何地方再出现 `sqlite3.connect(...)` |

---

## 目录结构

```
faceapp/
├── backend/                    1,523   HTTP 外壳
│   ├── main.py                        FastAPI 应用 + 落地页
│   ├── auth.py                        令牌依赖 + **管理员远程拒绝**
│   ├── qr.py                          局域网 IP 探测 + 二维码（指向 /web/）
│   ├── config.py                      路径、上传上限、允许格式
│   └── routers/                       auth / assessment / ai / trend / export / system
│
├── services/                   2,298   业务层（唯一实现）
│   ├── assessment_service.py          分析主链：质量门禁 → CV → 打分 → 入库
│   ├── user_service.py                改用户名/手机号（校验 + 查重 + 审计）
│   ├── auth_service.py                PBKDF2 / 明文兼容升级 / 令牌落库 + 滑动续期
│   ├── history_service.py             历史、详情、趋势口径分组
│   ├── quality_service.py             拍摄质量判定（只告警不拦截）
│   ├── recommendation_service.py      规则模式 + AI 增强双模
│   ├── export_service.py              JSON 导出（递归擦除凭据）
│   └── backup_service.py              zip 备份 / 校验 / 还原
│
├── features/                   1,308   算法层（零 Qt）
│   └── skin_analysis/
│       ├── analyzer.py                CV 引擎：掩膜 → LAB/HSV/DoG → 四项原始指标
│       ├── calibration.py             锚点映射：原始值 → 0–100
│       ├── calibration.json           人群锚点（p10/p90）
│       ├── config.py                  权重、区域权重、算法版本、归一化长边
│       ├── agent.py                   LLM 建议（OpenAI 兼容流式）
│       └── schemas.py                 共享类型
│
├── models/                       179   数据层
│   ├── db.py                          **唯一 SQL 出口**（绝对路径 + WAL + busy_timeout）
│   └── assessments_model.py           检测记录读写
│
├── scripts/                    1,933   运维与数据脚本
│   ├── create_tables.py               建表（幂等）
│   ├── create_user.py                 建账号（--random-password 不回显）
│   ├── migrate_v2…v8.py               逐版迁移（**仅老库升级**，新环境用 create_tables；v7 已删）
│   ├── schema_check.py                实库 vs 规格 体检
│   ├── calibrate.py                   重新标定锚点
│   ├── backup.py                      备份 / 恢复
│   └── set_ai_key.py                  交互式写 Key（getpass）
│
├── tests/                             自动化测试与回归基线
├── docs/                              设计与实施文档（见文档索引）
├── databases/                         运行库（已 gitignore）
├── uploads/                           用户原图（已 gitignore）
└── .github/workflows/ci.yml           CI：pytest
```

**合计 64 个 `.py` / 11,184 行。**

---

## 核心链路

### 1. 拍摄质量与多脸拦截

| 闸 | 判据 | 不通过 |
|---|---|---|
| 格式 / 体积 | 扩展名白名单；`MAX_UPLOAD_BYTES` = 8 MB | 400 |
| 像素规模 | 长边 ≤ `MAX_IMAGE_EDGE` = 8000 | 413 |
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
当前算法版本为 `cv-1.7.0`。影响分数的改动需要先升版本、再重标定，
见 `features/skin_analysis/CALIBRATION_NOTES.md`。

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
桌面端（已归档）──► services.auth_service.login() ──► 本地直连 SQLite（不经网络）
远程客户端 ──────► POST /api/user/login ──────────► role=admin ? 403 ADMIN_LOCAL_ONLY
```

**管理员能力从不进入网络**，靠的是**传输边界**而不是设备识别。
所以在当前只保留后端的仓库里：管理员既拿不到令牌，也没有管理界面。

| 项 | 实现 |
|---|---|
| 口令哈希 | `pbkdf2_sha256$200000$salt$digest` |
| 明文兼容 | 旧明文库可登录，成功后**自动升级** |
| 令牌 | 落 `sessions` 表（只存 sha256），12 小时**空闲**窗口，滑动续期，**后端重启不掉线** |
| 强制下线 | 改密后 `token_version` 递增，旧令牌立即作废 |

### 6. 扫码打开网页版

```
二维码内容 = http://<当前局域网IP>:8000/web/（每次请求实时计算 ⇒ DHCP 换 IP 也不会指向旧地址）
落地页      = http://<当前局域网IP>:8000/        （显示地址 + 「打开网页版」按钮）
```

手机用**系统相机**扫终端里打印的二维码 → 直接进网页版 → 右上角「个人中心」登录或注册 → 检测。

平台首页为 `/web/`，完整检测工作台为 `/web/detect/`，独立报告为 `/web/report/?id=编号`，历史记录与趋势为 `/web/records/`；原有动画小岛保留在 `/web/island.html`。`python web/build.py` 同时生成平台首页和小岛页面。`web/platform/` 提供共享玻璃样式与导航。

个人中心地址为 `/web/account/`，支持注册后自动登录、修改用户名、修改密码和退出登录。检测页不展示账号卡片，未登录时点击检测会跳转个人中心；历史记录仍按账号隔离。

> 2026-12 删掉了手机端遗留的 `faceapp://connect` 深链与「在 App 中打开」按钮：
> 手机 App 已归档（tag `mobile-v0.5.0`），没有任何东西响应那个 scheme，
> 手机上点它毫无反应。现在二维码与落地页都直接指向 `/web/`。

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
| `sessions` | token_hash, user_id, create_time, last_seen, expires_at, token_version, ua, ip | 登录会话（**只存 sha256**，删用户级联删除） |

遗留表 `announcements` / `user_posts` 已于 2026-12-03 从实库删除
（一次性脚本用后已删除，被删内容归档在 `backups/legacy_tables_archive_*.json`）。

---

## HTTP 接口

全部挂在 `0.0.0.0:8000`。除登录 / 注册 / 心跳 / 二维码外都需要 `Authorization: Bearer <token>`。
在线文档：`http://<IP>:8000/docs`。

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/` | 落地页（局域网地址 + 「打开网页版」按钮） |
| `GET` | `/web/` | **网页版首页**（平台介绍、检测和小岛入口） |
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
| `GET` | `/api/trend` | 趋势：口径 + 点 + 无法出图的原因 |
| `GET` | `/api/export` | 本人全部数据 JSON |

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

启动后终端打印当前局域网地址与该地址的**二维码**（手机相机一扫直接进网页版）。
浏览器打开 `http://<电脑IP>:8000/web/` 就是完整网站；`/` 是落地页；
`/docs` 是接口文档。

> 局域网访问需要在 Windows 防火墙放行 8000 端口；网络若开了"客户端隔离"，其它设备看不到这台机器。

---

## 测试

```bash
python -m pytest tests/ -q
```

| 项 | 结果 |
|---|---|
| 本地（有真人样本） | **208 passed / 2 xfailed**（含 `tests/test_layering.py` 的 4 条分层守卫） |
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
| 3 | 质量门禁不拦截 | 阈值是暂定值，缺真实坏样本 |
| 4 | **管理能力目前没有入口** | 原桌面管理端已随 `desktop-final` 归档；要恢复得重建前端或做 Web 管理端 |
| 5 | 运行库仍在仓库目录内 | 靠 `.gitignore` + 纪律，尚未彻底挪出 |
| 6 | 用户名长度不一致 | 注册 1–6 位，改名 2–20 位 |

---

## 文档索引

| 文档 | 内容 |
|---|---|
| `docs/environment.md` | **环境配置手册**：Python 3.9.25 / conda `faceapp` / 49 个依赖 / 一键验证 |
| `CONTRIBUTING.md` | 开发约定：分层铁律、新增接口 5 步、测试要求、8 条数据红线 |
| `web/README.md` | **前端说明**：怎么打开、检测流程、仍是原型的部分 |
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
