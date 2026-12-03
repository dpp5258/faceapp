# 32 · JSON 导出（补上 P5-4 的最后一块）

> 时间：2026-12-03
> P5-4「导出与备份」拆成三件事，前两件早在 P1 就做完了，只有第三件是 0 行：

| P5-4 组成 | 状态 |
|---|---|
| zip 备份（db + uploads） | ✅ P1：`services/backup_service.py` + `scripts/backup.py` |
| 恢复脚本（原子切换） | ✅ P1：`scripts/backup.py restore` |
| **JSON 导出** | ✅ **本文** |
| 桌面端导出入口 | ✅ 个人页「📤 导出数据」 |

---

## 一、导出 ≠ 备份

这两个词很容易混，但面向的完全是两件事：

| | 备份 `backup_service` | 导出 `export_service` |
|---|---|---|
| 形式 | zip（整库 + 图片） | 单个 JSON |
| 面向 | **灾难恢复** | **人读 / 迁移 / 核对** |
| 粒度 | 全部用户、全部表 | 一个用户的数据视图 |
| 字段 | 原始表结构 | 带语义、JSON 列已解析 |
| 含图片 | 是 | 否（只有路径） |

备份是用来"把库恢复回去"的；导出是给人看、给别的系统吃的。

---

## 二、导出内容

```jsonc
{
  "schema": "faceapp.export",
  "schema_version": 1,
  "exported_at": "2026-12-03T08:25:47",
  "generated_by": { "algorithm_version": "cv-1.4.0" },

  "user":  { "id": 7, "username": "demo", "phone": null,
             "role": "user", "status": "approved", "create_time": "..." },

  "counts": {
    "assessments_in_file": 17,
    "assessments_total_in_db": 17,
    "demo_records": 0,
    "security_logs_in_file": 27,
    "security_logs_total_in_db": 27,
    "logs_truncated": false
  },

  "trend": { /* history_service.trend_report() 的完整输出，含 status/reason/points */ },

  "assessments": [
    {
      "id": 1, "create_time": "...",
      "scores": { "skin": 54.8, "acne": 41.1, "pore": 63.7,
                  "redness": 43.4, "uniform": 73.5 },
      "skin_type": "...", "suggestion": "...",
      // 口径字段：决定这条记录能不能和别的记录画在同一条线上
      "algorithm_version": "cv-1.3.0", "capture_source": "single",
      "frame_count": 1, "analysis_edge": 1200,
      "quality_flag": "ok", "data_status": "ok", "is_demo": 0,
      "image": { "path": "uploads/xxx.jpg", "width": 900, "height": 1600 },
      "region_metrics": { "forehead": {...}, "left_cheek": {...},
                          "right_cheek": {...}, "chin": {...} }
    }
  ],

  "security_logs": [ { "id": 1, "log_type": "login",
                       "details": "...", "create_time": "..." } ],

  "notes": { /* 版本隔离、趋势准入规则、演示数据含义等自解释说明 */ }
}
```

设计上的三个细节：

- **分值分组**：数据库是 5 个扁平列（`skin_score`/`acne_score`/…），导出时
  收进 `scores` 对象。`region_metrics` 原本是 TEXT，导出时**解析成嵌套对象**，
  坏数据则保留成 `{"_unparsed": "..."}` 而不是让整个导出失败。
- **记录按时间升序**：给人读的东西要顺着时间线。
- **`notes` 让文件自解释**：包含版本不可比、趋势准入规则、演示数据含义。
  半年后拿到这个文件的人（包括未来的你）不用翻代码就知道那 12 条
  `algorithm_version = null` 的记录为什么算不进趋势。

---

## 三、三条硬约束

### 1. 绝不导出凭据

`password`（PBKDF2 哈希）、`face_vector`（已废弃但列还在）、`token_version`
一律剔除。实现不是"小心别加字段"，而是 `_scrub()` **递归删除**：

```python
FORBIDDEN_FIELDS = frozenset({'password', 'face_vector', 'token_version'})
```

将来谁往表里加了敏感列，导出里也不会自动漏出去。测试对**整份 JSON 文本**
做扫描，断言这四个字符串一个都不出现：

```
password         ✅ 未出现
face_vector      ✅ 未出现
token_version    ✅ 未出现
pbkdf2_sha256    ✅ 未出现
```

> 写这个守卫时踩了一个自己的坑：第一版 `notes.excluded_fields` 写的是
> 「凭据类字段（password / face_vector / token_version）已剔除」——
> **说明文字本身把这三个词带进了文件**，导致文本扫描假失败。
> 现在改成「已剔除全部凭据类字段（密码哈希、人脸特征向量、令牌版本号）」，
> 既保留了信息，又让「整份文件不含这些词」成为一条可机检的性质。

### 2. 只导出调用者自己的数据

所有查询都带 `WHERE user_id = ?`；接口**不接受 `user_id` 参数**，身份只来自令牌。

这是最容易被忽略的越权口子：如果做成 `GET /api/export?user_id=3`，
就等于「输入任意 id 拉别人的皮肤档案」——而皮肤档案算个人信息。

### 3. 不静默丢记录

默认**保留** `is_demo=1` 的演示记录（每条带 `is_demo` 标记）。
存档/迁移场景下「悄悄少了几条」比「多了几行演示数据」危险得多。

只要真实数据就传 `include_demo=0`，此时被排除的条数仍能从
`counts.assessments_total_in_db` 看出来，不会凭空消失。

---

## 四、接口

```
GET /api/export                        → JSON 对象（脚本/App 好解析）
GET /api/export?include_demo=0         → 排除演示记录
GET /api/export?download=1             → 带 Content-Disposition，浏览器直接存文件
```

需要 `Authorization: Bearer <token>`。

`download=1` 时返回：

```
Content-Type: application/json; charset=utf-8
Content-Disposition: attachment; filename="faceapp-demo-20261203082547.json"
Cache-Control: no-store
```

**导出会写一条审计**：`security_logs.log_type = 'export'`，
内容形如「导出数据：17 条记录 / 27 条日志」。导出会把一个人的全部记录
（含 AI 建议原文）一次性带走，是敏感动作，和改密、换手机号一样值得留痕 ——
用户自己在管理端「安全日志」页签里也能看到。

文件名做了 ASCII 白名单过滤：用户名允许中文，但**中文不能直接进文件名**
（Windows 上还有 `\ / : * ?` 等保留字符）。非 ASCII 用户名会退回 `user<id>`。

---

## 五、桌面端入口

个人页（`views/pages/profile_page.py`）新增「📤 导出数据」按钮：

```
✏️ 编辑资料   🔒 修改密码   📤 导出数据   🎵 背景音乐
```

点它 → 调 `export_service.export_user(当前用户 id)` → 弹保存对话框
（默认落在 `~/Downloads`，文件名由服务层生成）→ 写 UTF-8 文件 →
提示「记录 N 条（其中演示数据 M 条）/ 审计日志 K 条，文件里不含图片本体，
也不含任何密码/令牌」。

---

## 六、手机端：**没做**，说明原因

这一条要讲清楚，别让人以为漏了。

手机端**没有**应用内导出。原因是保存/分享文件必须引入插件：

| 方案 | 代价 |
|---|---|
| `path_provider` + `share_plus` | 2 个新依赖 + `pub get` + 重建 APK，且会再动一次 `pubspec.lock`（那 72 处镜像地址曾因一次没带 `PUB_HOSTED_URL` 的命令被整体改写） |
| 手机浏览器下载 `/api/export` | **做不到** —— 鉴权是 `Bearer` 头，浏览器地址栏带不了；塞进 query 会把令牌写进浏览器历史和服务器日志 |

而且数据本来就全部存在电脑上，桌面端导出是最自然的位置。
**如果你需要手机端导出，告诉我，我再评估加 `share_plus`（约 +1MB）。**

---

## 七、验证

| 项 | 结果 |
|---|---|
| `tests/test_export_service.py` | **21 项全绿** |
| 后端全量 | **183 passed / 2 xfailed** |
| 真实库导出（demo，17 条） | 47,127 字符 / 54,021 字节；4 个凭据词均未出现；`region_metrics` 解析出 4 个区域 |
| 桌面端冒烟 | 按钮 `['✏️ 编辑资料', '🔒 修改密码', '📤 导出数据', '🔇 背景音乐: 关']`，`export_data` 方法存在 |

测试覆盖的 21 项：

- 凭据不外泄（文本扫描 + 结构断言）、`_scrub` 递归（含列表里嵌套的字典）
- 只含自己的记录（alice 的导出里不能出现 bob 的图片路径）
- 结构完整（schema / counts / trend / assessments / security_logs / notes）
- `region_metrics` 解析、坏 JSON 不崩溃、记录按时间升序
- `include_demo` 默认包含 + 排除后总数仍可见
- 日志上限与 `logs_truncated`
- 中文不转义、文件名 ASCII 安全、中文用户名回退
- HTTP：401 无令牌 / 200 只有自己的 / `download=1` 的 attachment 头 /
  响应体无凭据 / 审计留痕 / `include_demo=0` 生效
