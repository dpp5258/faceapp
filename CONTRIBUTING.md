# 开发规范 · CONTRIBUTING

> 这份文件是**本项目的唯一权威规范**。写代码前先读第 1、9 节；加接口前读第 4 节；动算法前读第 5 节。
> 规范与代码不一致时：**要么改代码，要么改这份文件**，不要让两者长期分叉。

---

## 0. 项目是什么，现在有哪几端

局域网（或本机）皮肤检测系统：**电脑负责全部计算与数据，其它端只做采集与展示**。

| 端 | 技术 | 状态 | 入口 |
|---|---|---|---|
| 算法 + 业务 | Python（`features/` + `services/`） | ✅ | — |
| 桌面端 | PyQt6 | 🗄 已归档（tag `desktop-final`） | 源码不在工作区 |
| 后端 | FastAPI | ✅ 17 条接口（账号自助已补齐） | `python -m uvicorn backend.main:app` |
| 手机端 | Flutter | 🗄 已归档（tag `mobile-v0.5.0`） | 源码不在工作区 |
| Web 端 | HTML / CSS / JavaScript / Three.js | ✅ **检测已接后端**（登录/上传/报告/记录）；面相与小游戏仍是原型 | `http://<电脑IP>:8000/web/` |

**核心架构决定（不要推翻）**：算法与业务只有一份，写在同一处；任何宿主（HTTP，或归档的桌面端）都只是「表皮」。

---

## 1. 分层与依赖方向（铁律）

```
        features/            纯算法，零 Qt、零网络、零 SQL
            ↑
        services/            业务编排，可被任何宿主调用
            ↑
        backend/routers/     HTTP 表皮（只做边界，不写业务）

（归档的桌面端当年也是挂在 services/ 之上，见 tag desktop-final）
```

**依赖只能从上往下，禁止反向**：

| 规则 | 说明 |
|---|---|
| `features/` 不许 import `services/`、`Controllers/`、`views/`、`backend/`、PyQt6 | 两条测试专门守：`tests/test_layering.py`（AST 静态查**真实** import，注释里提到 PyQt6 不算）；`tests/test_p2_services.py`（在**全新解释器的子进程**里 import 各 service，一旦把 Qt 拉进来就失败） |
| `services/` 不许 import `backend/` | 服务层要能被任何宿主复用；`tests/test_layering.py` 守着（历史上 `UPLOAD_DIR` 就反向依赖过，见 §2.1） |
| `backend/routers/` 不许写业务逻辑 | 路由只做：解析入参 → 调 service → 组装响应 |
| 所有 SQL 只走 `models/db.py` | 禁止任何地方再出现 `sqlite3.connect(...)` |

**判断方法**：如果你在 `backend/routers/` 里写了一个 `if` 判断业务规则，那就是写错层了 —— 把它挪进 `services/`。

---

## 2. 目录职责速查

| 目录 | 放什么 | 不放什么 |
|---|---|---|
| `features/` | CV 算法、锚点标定、LLM 提示词 | 数据库、Qt、HTTP |
| `services/` | 业务编排、鉴权、趋势、导出、备份 | Qt 控件、HTTP 细节 |
| `models/` | 表结构与 CRUD（统一走 `db.py`）、**路径唯一真源 `paths.py`** | 业务判断 |
| `backend/routers/` | HTTP 边界：校验、鉴权、错误码 | 业务逻辑 |
| `web/` | 网页（Three.js，由后端挂到 `/web`） | 后端逻辑 |
| `scripts/` | 运维/迁移/标定/一次性工具 | 被运行时 import 的业务代码 |
| `tests/` | 自动测试 | 需要人工看的手工脚本（命名 `*_manual.py`） |
| `docs/` | 环境手册等长期有效文档 | 运行时依赖 |

### 2.1 路径只允许写在一处：`models/paths.py`

```
BASE_DIR / DB_DIR / DB_PATH / UPLOAD_DIR / BACKUP_DIR
TEMP_DIR / MODEL_ASSET_DIR / FACE_LANDMARKER_PATH
```

**禁止**在别处再拼一遍 `os.path.join(BASE_DIR, 'databases', 'face_system.db')`
——历史上这句话被算了三份（backend/config、models/db、services/backup_service），
而且 `services/` 为了拿 `UPLOAD_DIR` 反向 import 了 `backend`，破坏层依赖。

`paths.py` 只依赖 `os`，处于依赖图最底层，任何层都可以引用它。
（`scripts/` 里的 `DEFAULT_DB` 是独立 CLI 的默认值，暂时例外。）

### 2.2 迁移脚本只用于升级**老库**

`scripts/migrate_v2…v8.py` 的作用是把**已有的老数据库**逐版升到当前 schema。

**新环境不需要它们** —— 直接跑：

```powershell
python scripts/create_tables.py     # 一步产出最新 schema
```

`migrate_all.py` 只串了 v2…v5；v6 是被 `test_p5_burst.py` 单独测的；
v7（删遗留表 `announcements` / `user_posts`）是一次性操作，已执行完并删除；
v8（新建 `sessions` 表）也不在链上，老库升级时单独跑。
不要把 `create_tables.py` 换成迁移链。

---

## 3. 代码规范

### 3.1 通用

| 项 | 规定 |
|---|---|
| 编码 | UTF-8（无 BOM） |
| 行尾 | 仓库内统一 LF，工作区 Windows 用 CRLF（git 自动转换，见 `.gitattributes`） |
| 缩进 | Python 4 空格；Dart/YAML/JSON 2 空格 |
| 注释语言 | **中文**。注释写「为什么」，不写「做了什么」 |
| 命名 | 文件/函数/变量 蛇形（Python）、驼峰（Dart）；类名大驼峰 |

### 3.2 Python

| 项 | 规定 |
|---|---|
| 类型注解 | 新增函数的**参数与返回值都要标**；老代码不必回头补 |
| 错误处理 | 不要 `except Exception: pass`。至少 `except Exception as e: print(f'[WARN] ... {e}')` |
| 静默失败 | 禁止。要么抛错，要么打日志，要么返回可判定的状态 |
| 打印 | 运行时用户可见的提示用中文；调试输出用 `print(f'[模块名] ...')` |
| 依赖 | 新增第三方包必须同时更新 `requirements.txt`，并说明为什么需要 |

### 3.3 HTTP 接口

| 项 | 规定 |
|---|---|
| 错误格式 | 统一 `{"detail": {"code": "...", "message": "..."}}`，`code` 给程序，`message` 给人看 |
| 状态码 | 401 未登录 / 403 无权限 / 404 不存在或不属于你 / 422 输入有问题（含多脸、无人脸）/ 500 服务端错 |
| 越权 | **一律返回 404**，不要用 403 泄露「这条记录存在」 |
| 幂等 | 会创建记录的上传接口必须支持 `Idempotency-Key` |
| 认证 | 除 `/api/ping`、`/api/qr*`、`/api/user/login`、`/api/user/register` 外，全部要令牌 |

---

## 4. 新增一个后端接口的标准动作（5 步，缺一不可）

```text
① services/ 里加函数          ← 业务逻辑只写在这里，将来任何前端都能用
② 写测试（先写测试更好）        ← tests/test_<router>.py，正常 + 越权各一条
③ backend/routers/ 加路由     ← 只做：解析 → 调 service → 组装响应
④ 跑全量测试                   ← python -m pytest tests -q 必须全绿
⑤ 更新文档                     ← README 的接口表 + 相关 docs/
```

自查清单：

- [ ] 路由函数里没有业务 `if`
- [ ] 越权访问返回 404
- [ ] 错误走统一格式（`_err(...)`）
- [ ] 测试覆盖：正常路径、未登录、别人的数据
- [ ] 这个 service 不依赖 `Request`/`UploadFile` 之类 HTTP 对象（否则换个宿主就用不了）

---

## 5. 改动算法的规范（顺序不能反）

**任何会影响分数的改动，必须先升版本、再重标定：**

```powershell
# 1) features/skin_analysis/config.py → ALGORITHM_VERSION 加一版（cv-1.4.0 → cv-1.5.0）
# 2) python scripts/calibrate.py --dir <数据集> --p-good 10 --p-bad 90 --seed 42
# 3) python -m pytest tests -q
```

**顺序反了会怎样**：新锚点写在旧版本号下 → 趋势把「换了锚点」当成「皮肤变了」。
详见 `features/skin_analysis/CALIBRATION_NOTES.md`。

会触发重标定的改动：预处理（白平衡/高光/归一化长边）、区域掩膜、特征阈值、统计口径。
只改界面、文案、导出格式**不需要**升版本。

---

## 6. 测试标准

**必须写测试的改动：**

| 改了什么 | 至少要有 |
|---|---|
| 新增/修改 HTTP 接口 | 正常 + 未登录 + 越权 |
| 改评分 / 掩膜 / 口径 | 断具体数值的测试（跟冻结基线比） |
| 改鉴权 / 令牌 | 过期、注销、改密后旧令牌失效 |
| 改前后端契约（字段名/结构） | 两侧同时改，并更新跨语言 fixture |

```powershell
python -m pytest tests -q        # 后端（180 passed / 2 xfailed）
```

**⚠️ 真人样本与标定数据集都不入库**（隐私 + 体积）：

- `tests/fixtures/same_person/` 缺失时，相关测试**自动 skip**（用 `conftest.sample_images()`）
- 所以定稿前请在**有样本的机器**上跑一遍全量，别只看 CI 绿

---

## 7. 提交与分支

```
feat/<模块>-<简述>    例：feat/backend-user-service
fix/<问题>-<简述>     例：fix/trend-empty-state
```

| 规则 | 说明 |
|---|---|
| 不直推 `develop` | 一律走 PR；CI 绿 + 至少一人 review 后合并 |
| `main` 只快进 | 从 `develop` `--ff-only` 合并，不单独提交 |
| 提交信息 | `<type>(<范围>): <做了什么>`，正文写**为什么**改、怎么验证的 |
| 一个提交一件事 | 不要把「重构 + 新功能 + 文档」混在一起 |
| 版本锚点用 tag | 分支是开发线，tag 才是版本（如 `computer-v1.0`、`mobile-v0.5.0`） |

---

## 8. 数据与密钥红线

| 红线 | 原因 |
|---|---|
| `.env` 永不入库，Key 只经 `scripts/set_ai_key.py` 写入 | 历史上 `.env` 被提交过，Key 进了公开仓库历史 |
| `databases/`、`uploads/`、`backups/`、`tests/fixtures/same_person/` 永不入库 | 真实账号、手机号、人脸照片 |
| **不要 `git checkout` 到 `computer-v1.0` 等老 ref** | 那棵树里含旧 `databases/face_system.db`，检出会覆盖活库。看老代码用 `git worktree` |
| 不要在真库上做破坏性测试 | 用 `tmp_path` + `monkeypatch.setattr(db, 'DB_PATH', ...)` |
| 备份/导出文件放仓库外 | 例如 `%USERPROFILE%\faceapp_safety\` |

---

## 9. 明确禁止的 10 件事

1. ❌ 在 `backend/` 里重新实现打分、掩膜、区域划分（算法只有 `features/` 一份）
2. ❌ 让前端/客户端跑 CV 模型（瘦客户端是刻意设计）
3. ❌ 把管理端（跨用户数据、封禁）开放给**非本机**来源 —— 管理接口只能挂在 `/api/admin/*`，
   只认「本机回环（127.0.0.1 / ::1）+ 管理员令牌」（`backend/auth.py: current_admin`）。
   允许本机回环的管理接口（前端可直接调），但**不允许**把它绑到 `0.0.0.0` 或让反代转发进来：
   那等于把后台挂到网络上，「管理员不进入局域网/手机」这条边界就没了
4. ❌ 用 `except: pass` 吞掉异常
6. ❌ 提交生成的 `__pycache__` / `build/` / `.pytest_cache`
7. ❌ 在 `backend/routers/` 里直接 `sqlite3.connect` / 拼 SQL（只允许 `services/` → `models/db.py`）
8. ❌ 用 CDN 引入前端依赖（局域网可能没有外网）
9. ❌ 在没升级 `ALGORITHM_VERSION` 的情况下改评分口径
10. ❌ 直接改已冻结的基线文件（`tests/fixtures/baselines/*.json`）来让测试变绿

---

## 10. 常见任务速查

| 我要… | 去哪 |
|---|---|
| 加一个字段到检测记录 | `scripts/create_tables.py` + 新 `migrate_vN.py` + `schema_spec.py` + service + 测试 |
| 改路径 / 加目录 | **只改 `models/paths.py`**（第 2.1 节） |
| 加一个 HTTP 接口 | 第 4 节的 5 步 |
| 改评分权重 | `features/skin_analysis/config.py`，然后第 5 节（升版本 + 重标定） |
| 看/取桌面端代码（已归档） | `git worktree add ..\faceapp-desktop desktop-final` |
| 改手机端（已归档） | 先 `git worktree add ..\faceapp-mobile mobile-v0.5.0` 取回源码 |
| 查算法口径 | `features/skin_analysis/config.py`（权重/版本）+ `CALIBRATION_NOTES.md`（锚点来源） |
| 查历史复盘 | `docs/移动端方案/` 已随客户端移除，用 `git log --diff-filter=D -- 'docs/移动端方案/**'` 找到提交再从 `git show <提交>^:...` 取 |
| 加依赖 | `requirements.txt` 加一条（写清理由）+ `requirements.lock.txt` 加精确版本（**算真实闭包，不是整机 `pip freeze`**） |
