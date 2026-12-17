# 管理接口（`/api/admin/*`）

管理员后台的**后端部分**。前端还没接（见 `README.md` 已知限制第 4 条），这份文档就是给前端对接用的。

代码位置：

| 层 | 文件 | 职责 |
|---|---|---|
| 路由（表皮） | `backend/routers/admin.py` | HTTP ↔ service 翻译、错误码映射、接口清单内省 |
| 业务（规则） | `services/admin_service.py` | 查询、校验、白名单、审计（**不 import FastAPI / backend**） |
| 鉴权依赖 | `backend/auth.py` → `current_admin` / `require_local` | 本机回环 + 管理员令牌 |
| 测试 | `tests/test_admin.py` | 15 条：边界、保护规则、接口清单、日志分类 |

---

## 1. 边界：谁能调，为什么

```
本机浏览器（127.0.0.1 / ::1）
   └─ POST /api/admin/login  {username, password}
         ├─ 不是管理员 → 403 ADMIN_ONLY
         └─ 是管理员   → 200 {token}   ← 12 小时滑动的普通会话令牌，落 sessions 表
   └─ 其他 /api/admin/*  Authorization: Bearer <token>
         ├─ 来源不是本机 → 403 ADMIN_LOCAL_ONLY（先判来源，不查库）
         ├─ 没有/过期令牌 → 401 UNAUTHORIZED
         ├─ 账号被禁用   → 403 ACCOUNT_DISABLED
         └─ 角色不是管理员 → 403 ADMIN_ONLY

局域网 / 手机
   └─ POST /api/user/login        （role=admin）→ 403 ADMIN_LOCAL_ONLY
   └─ 任何 /api/admin/*                         → 403 ADMIN_LOCAL_ONLY
```

两条边界互不串：

* **管理员令牌不能访问 `/api/user/*`** —— `current_user` 会拒（403 `ADMIN_LOCAL_ONLY`），
  这是原来就有的规则，没变。
* **普通用户令牌不能访问 `/api/admin/*`** —— `current_admin` 会拒（403 `ADMIN_ONLY`）。

⚠️ 判「本机」只用 socket 对端地址（`request.client.host ∈ {127.0.0.1, ::1, ::ffff:127.0.0.1}`），
**不看 User-Agent、不看任何请求头**（都可伪造），也不解析 `X-Forwarded-For`。
如果将来在前面挂反向代理，`client.host` 会变成代理地址（可能也是回环）——
那种部署下必须由代理自己挡掉 `/api/admin/`。

服务默认 `--host 127.0.0.1`，局域网本来也连不上；`--host 0.0.0.0` 时靠上面这层兜底。

---

## 2. 快速开始

```bash
# 1) 管理员登录（必须在运行后端的那台机器上，用 127.0.0.1 / localhost 访问）
curl -s -X POST http://127.0.0.1:8000/api/admin/login \
     -H 'Content-Type: application/json' \
     -d '{"username":"dpp","password":"你的管理员口令"}'
# → {"token":"...","token_type":"Bearer","expires_in":43200,"user":{...}}

# 2) 之后每个请求都带令牌
curl -s http://127.0.0.1:8000/api/admin/users?size=20 \
     -H 'Authorization: Bearer <token>'
```

没有管理员账号时用脚本建（沿用原来的做法）：

```bash
python scripts/create_user.py --username myadmin --role admin --random-password --save-to temp/pw.txt
```

> 前端注意：令牌放 `sessionStorage` 之类的地方，退出时调 `/api/admin/logout` 让它失效。
> **不要**把管理员令牌写进 `localStorage` 长期留着 —— 它等于后台钥匙（虽然只在同一浏览器可用，
> 但同源的任何脚本都拿得到）。

---

## 3. 接口一览

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/api/admin/login` | 管理员登录（仅本机回环） |
| `POST` | `/api/admin/logout` | 注销当前令牌 |
| `GET` | `/api/admin/users` | 账号列表（分页 / 搜索 / 角色状态筛选）+ 统计 |
| `POST` | `/api/admin/users` | 建账号（不给密码就生成随机强口令，只返回一次） |
| `GET` | `/api/admin/users/{id}` | 账号详情（资料 + 计数 + 最近 5 条日志） |
| `PATCH` | `/api/admin/users/{id}` | 改资料（用户名/手机号）、角色、状态 |
| `POST` | `/api/admin/users/{id}/password` | 重置密码（`token_version+1`，该账号已登录会话全部作废） |
| `GET` | `/api/admin/endpoints` | 接口清单（方法 / 路径 / 摘要 / 鉴权要求） |
| `GET` | `/api/admin/system` | 系统状态（库体检 + 计数 + 算法口径 + AI 配置） |
| `GET` | `/api/admin/logs` | 用户日志（登录 / 操作 / 灯塔三分类，可筛选分页） |
| `GET` | `/api/admin/logs/summary` | 日志分类与类型计数（做筛选项） |

错误统一 `{"detail": {"code": "...", "message": "..."}}`。

### 3.1 账号列表 `GET /api/admin/users`

查询参数：`q`（匹配用户名或手机号）、`role`（`user`/`admin`）、`status`（`approved`/`pending`/`banned`）、
`page`（≥1）、`size`（1–200，默认 50）。

```json
{
  "items": [
    { "id": 1, "username": "root", "phone": null, "role": "admin", "status": "approved",
      "create_time": "2026-12-17 17:24:34", "records": 0, "last_login": "2026-12-17 17:24:35",
      "password_state": "hashed" }
  ],
  "total": 3, "page": 1, "size": 3,
  "summary": { "total": 3, "approved": 3, "pending": 0, "blocked": 0, "admins": 1 }
}
```

* **永远不返回密码**，只给 `password_state`：`hashed` / `plaintext`（历史遗留待升级）/ `missing`。
* `records` = 该账号的检测记录数；`last_login` = 最近一次 `login` 日志的时间。

### 3.2 账号详情 `GET /api/admin/users/{id}`

在上面那些字段之外加 `logs`（日志总条数）、`sessions`（当前有效会话数）、`recent_logs`（最近 5 条，带 `category`）。

### 3.3 建账号 `POST /api/admin/users`

```json
{ "username": "bob", "password": "可省略", "role": "user", "status": "approved", "phone": "13800000000" }
```

响应 `{ "ok": true, "user": {...}, "generated_password": "WCrPYz8RfnjY7DpY" }`。
`generated_password` **只在自动生成时非 null，且只出现这一次**（自己给了 `password` 就是 null）。
用户名 2–20 位（与「改名」同一条规则）。

### 3.4 改账号 `PATCH /api/admin/users/{id}`

```json
{ "username": "alice2", "phone": "13911112222", "role": "user", "status": "banned" }
```

四个字段都可选、至少给一个（否则 400 `NOTHING_TO_UPDATE`）。`phone` 传 `""` = 解绑。

| 保护 | 触发条件 | 错误码 / 状态 |
|---|---|---|
| 状态白名单 | `status ∉ {approved, pending, banned}` | 400 `BAD_STATUS` |
| 角色白名单 | `role ∉ {user, admin}` | 400 `BAD_ROLE` |
| 不能改自己 | `id == 当前管理员`（改角色或状态） | 403 `SELF_LOCKOUT` |
| 不能撤掉最后一个管理员 | 目标是最后一个可用管理员且要降权 / 封禁 | 403 `LAST_ADMIN` |
| 手机号位数 | `phone` 非 11 位（复用 `user_service`） | 400 `BAD_PHONE` |
| 重名 | 用户名被别人占用 | 400 `USERNAME_TAKEN` |

生效方式（前端可以直接告诉用户）：

* `status=banned` → **立刻**生效：已签发的令牌在下一次请求就被 403 `ACCOUNT_DISABLED` 拦下，
  同时 `/api/user/login` 也进不来。
* `role=user`（降权）→ **立刻**生效：`current_admin` 每次都读库判角色，不等令牌过期。

### 3.5 重置密码 `POST /api/admin/users/{id}/password`

请求体可空 `{}` 或 `{"password": "新口令"}`（6–64 位）。

```json
{ "ok": true, "user_id": 2, "username": "alice", "generated_password": "Cywx3KGfxUgPLS6d" }
```

`token_version` 递增 → 该账号**所有已签发的令牌立即失效**（包括正在别的设备上登录着的）。

### 3.6 接口清单 `GET /api/admin/endpoints`

```json
{
  "total": 71,
  "by_auth": { "admin": 9, "local": 2, "user": 43, "optional": 0, "public": 17 },
  "items": [
    { "path": "/api/admin/users", "methods": ["GET"], "name": "list_users",
      "summary": "账号列表（分页 / 搜索 / 筛选）", "tags": ["admin"], "auth": "admin" },
    { "path": "/api/ping", "methods": ["GET"], "name": "ping",
      "summary": "连通性测试（手机心跳）", "tags": ["system"], "auth": "public" }
  ]
}
```

* 数据来自 **FastAPI 路由表**（`app.routes` + 依赖注入树），不是手写清单 —— 新增接口自动出现。
* `auth` 含义：`admin` 管理员令牌 + 本机回环｜`local` 仅本机回环（登录/退出）｜`user` 需登录｜
  `optional` 可带可不带｜`public` 完全公开。

### 3.7 系统状态 `GET /api/admin/system`

```json
{
  "db_path": "databases\\face_system.db", "db_exists": true, "db_size_mb": 0.12,
  "integrity": "ok", "journal_mode": "wal",
  "tables": ["assessments", "users", "..."],
  "counts": { "users": 4, "assessments": 0, "logs": 14, "sessions": 2 },
  "errors": [],
  "algorithm_version": "cv-1.7.0",
  "calibration": { "algorithm_version": "cv-1.7.0", "matched": true, "sample_count": 3179, "...": "..." },
  "ai": { "provider": "deepseek", "model": "deepseek-chat", "enabled": true },
  "algorithm_versions": [{ "version": "cv-1.6.0", "n": 10 }],
  "python": "3.9.25"
}
```

只读体检（`PRAGMA integrity_check` / `journal_mode`），不修任何东西。某一项取不到时写进 `errors` 数组，不会让整个接口 500。

### 3.8 用户日志 `GET /api/admin/logs`

查询参数：`category`（`login` / `action` / `lighthouse`）、`log_type`（精确匹配）、
`user_id`、`since` / `until`（`YYYY-MM-DD`，含当天）、`q`（匹配 details 或用户名）、
`page`、`size`（1–200，默认 50）。

```json
{
  "items": [
    { "id": 10, "user_id": 2, "username": "alice", "log_type": "lighthouse_unlock_failed",
      "category": "lighthouse", "details": "口令错误，未解除锁定", "create_time": "2026-12-17 17:24:36" }
  ],
  "total": 2, "page": 1, "size": 3,
  "categories": { "login": "登录日志", "action": "操作日志", "lighthouse": "灯塔日志" }
}
```

三个分类（对应前端三个页签）：

| 分类 | 包含的 `log_type` |
|---|---|
| `login` 登录日志 | `login`、`login_failed`、`logout`、`register`、`admin_login`、`admin_login_failed` |
| `lighthouse` 灯塔日志 | `lighthouse_settings`、`lighthouse_unlock`、`lighthouse_unlock_failed`、`guard_notice`、`guard_warn`、`guard_away`、`guard_blur`、`guard_locked`、`guard_unlock` |
| `action` 操作日志 | 其余全部：`change_password`、`update_username`、`update_phone`、`skin_profile`、`plan_add/edit/copy`、`export`、`export_*`、`delete_photo`、`office_profile`、`logout_others`、`play_*`（游园）、`admin_create_user`、`admin_set_status`、`admin_set_role`、`admin_reset_password` … |

**未知的 `log_type` 自动归 `action`** —— 以后新增日志种类不用改分类表也不会漏。

### 3.9 日志计数 `GET /api/admin/logs/summary`

```json
{
  "total": 14,
  "categories": [ { "key": "login", "label": "登录日志", "n": 8 },
                  { "key": "action", "label": "操作日志", "n": 4 },
                  { "key": "lighthouse", "label": "灯塔日志", "n": 2 } ],
  "types": [ { "log_type": "login", "category": "login", "n": 3 }, "..." ]
}
```

三个分类之和 = `total`；`types` 直接拿来做下拉筛选项。

---

## 4. 审计：管理动作也会留痕

每一条管理写操作都写 `security_logs`（`user_id` = **操作者**，`details` 写清目标）：

| `log_type` | 什么时候写 | `details` 样子 |
|---|---|---|
| `admin_login` / `admin_login_failed` | 管理登录成功 / 失败 | `管理员登录（本机）` / `alice 不是管理员` |
| `admin_create_user` | 建账号 | `管理员创建账号 carol(#4)，角色 user，状态 approved` |
| `admin_set_status` | 改状态 | `管理员把 alice(#2) 的状态 approved → banned` |
| `admin_set_role` | 改角色 | `管理员把 alice(#2) 的角色 user → admin` |
| `admin_reset_password` | 重置密码 | `管理员重置了 alice(#2) 的密码（其已登录会话全部作废）` |
| `update_username` / `update_phone` | 改资料（自己改或管理员代改） | `修改用户 2 的手机号: 139…`（复用 `user_service` 的审计） |
| `lighthouse_settings` | 改防窥设置 | `防窥设置：灵敏度=strict，多人入镜=True，离席保护=True，模糊=True，锁定=True` |
| `lighthouse_unlock` / `lighthouse_unlock_failed` | 口令解锁成功 / 失败 | `口令解除锁定` / `口令错误，未解除锁定` |

**日志里不出现任何口令**（用户口令、解锁口令、生成的新口令都不写）。

---

## 5. 给前端接的价值与坑

* 列表页的数据一次就能画完：`GET /users` 自带 `summary`，`GET /logs` 自带 `categories`，
  不需要再拼第二个请求。
* 三个页签对应 `category=login|action|lighthouse`；筛选下拉用 `/logs/summary` 的 `types`。
* 分页是 `page` / `size`，`total` 用于显示总条数；`size` 上限 200（超了 422）。
* **前端调用必须走 127.0.0.1 / localhost**：开发时如果用 `http://<局域网IP>:8000`，
  管理接口会 403 `ADMIN_LOCAL_ONLY` —— 这不是 bug，是边界。
* 「不能改自己」是刻意的：管理界面里不要给自己那一行画「封禁 / 降权」按钮，
  直接调会拿到 403 `SELF_LOCKOUT`。
* `generated_password` 只在响应里出现一次，前端要提示用户「现在就记下来」。
