# 环境配置手册（肌肤检测后端）

> 目标：在一台干净的 Windows 机器上把本仓库跑起来。
> 全程只装**后端**需要的依赖——本项目没有桌面端、没有手机端，零 GUI 依赖。
>
> 本文件的所有版本号都来自**实测**（`faceapp` conda 环境，2026-12-04）。

---

## 一、实测运行环境

| 项 | 值 |
|---|---|
| 操作系统 | Windows 10.0.26300（Win11 内核）× 64 位 |
| Python | **3.9.25**（CPython，MSC v.1929 64 bit） |
| 环境管理器 | conda（Miniconda），环境名 **`faceapp`** |
| 解释器路径 | `D:\yingjian\miniconda\envs\faceapp\python.exe` |
| 数据库 | SQLite（WAL 模式），`databases/face_system.db` |
| 服务端口 | 8000（uvicorn） |
| 依赖数量 | **49 个包**（真实闭包，见 `requirements.lock.txt`） |

### ⚠️ 最容易踩的坑：PATH 上的 `python` 不是这个环境的

```powershell
PS> python -V
Python 3.11.9        # ← 另一个 Python，import fastapi 直接报错
```

**必须**先激活环境，或者每次写全路径：

```powershell
conda activate faceapp
# 或
& 'D:\yingjian\miniconda\envs\faceapp\python.exe' -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

---

## 二、从零安装

### 1. 创建并激活环境

```powershell
conda create -n faceapp python=3.9 -y
conda activate faceapp
python -V          # 必须显示 3.9.x
```

不建议直接用系统 Python 或 `pyenv`：本项目的分数口径是在 3.9.25 + 这套 wheel 上验证的。

### 2. 安装依赖

```powershell
cd D:\vscodecoding\faceapp

# 逐包精确锁定，任何人装出同一套版本
# ⚠️ --no-deps 是必须的，不是可选项（原因见 §二.3）
pip install --no-deps -r requirements.lock.txt
```

`requirements.txt` 是给人看的（写清每个包为什么存在、为什么锁版本），
`requirements.lock.txt` 才是给 pip 用的。**测试里有断言比对具体分数值**，
版本漂移会让分数微变而误报，所以请用 lock 文件。

国内网络慢可以加镜像（镜像只影响下载速度，不影响版本）：

```powershell
pip install --no-deps -r requirements.lock.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> Linux/CI 上额外需要 `libgl1 libglib2.0-0 libegl1`（OpenCV / MediaPipe 的运行时库），
> 见 `.github/workflows/ci.yml`。Windows 不需要。

### 3. 为什么必须加 `--no-deps`（**最容易装不起来的一步**）

lock 里有两个互相矛盾的元数据约束：

```
opencv-python        4.13.0.92  →  numpy>=2   (python_version >= "3.9")
opencv-contrib-python 4.13.0.92 →  numpy>=2   (python_version >= "3.9")
numpy                          →  锁在 1.26.4（分数口径的验证基准）
```

opencv 4.12 起把 numpy 约束抬到了 2.x。所以**不带 `--no-deps` 时 pip 的解析器
会直接拒绝**：

```
ERROR: Cannot install ... and numpy==1.26.4 because these package versions
       have conflicting dependencies.
ERROR: ResolutionImpossible
```

这不是警告，是装不上。三条出路：

| 方案 | 评价 |
|---|---|
| **`--no-deps`（本项目采用）** | lock 已是完整闭包（49 个含全部传递依赖），跳过求解即可 |
| 降 opencv 到 4.11.0.86 | 该版本约束是 `numpy>=1.19.3`，能解；但会改变分数口径，需重标定 |
| 升 numpy 到 2.x | 违背「验证过的组合」前提，同样要重标定 |

`pip check` 事后仍会报那两条冲突——**可以忽略**：运行时已验证 180 项测试通过
（numpy 1.26 的 ABI 对这个 opencv 构建是够用的）。

同理 `protobuf` 必须留在 3.20.x（mediapipe 0.10.35 不兼容 protobuf 4）。

---

## 三、配置 AI 护肤建议（可选）

不填任何 Key 也能完整运行：检测、评分、趋势、历史全部正常，
护肤建议自动走**本地规则模式**（离线、可解释、无外网依赖）。

要接真实 LLM：

```powershell
Copy-Item .env.example .env
python scripts/set_ai_key.py --provider deepseek    # 交互式输入，不回显
python scripts/set_ai_key.py --check                # 只校验现有 Key
```

`.env` 已在 `.gitignore` 里，**永远不会被提交**。支持四种写法：

| 变量 | 说明 |
|---|---|
| `DEEPSEEK_API_KEY` | DeepSeek |
| `DASHSCOPE_API_KEY` | 阿里云百炼 / 通义千问 |
| `AI_API_KEY` | 通用（优先级最高） |
| `AI_BASE_URL` + `AI_MODEL` | 显式覆盖，任何 OpenAI 兼容端点都行 |

---

## 四、初始化数据库与账号

```powershell
python scripts/create_tables.py
python scripts/create_user.py --username demo --password demo123456
python scripts/create_user.py --username myadmin --role admin --random-password --save-to temp/pw.txt
python scripts/create_user.py --list
```

`temp/` 不入库；`--save-to` 会自动创建该目录。

---

## 五、启动

```powershell
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

启动后终端会打印当前局域网地址与**该地址的二维码**（手机用系统相机扫一下直接进网页版）：

| 地址 | 内容 |
|---|---|
| `http://<电脑IP>:8000/web/` | **网页版前端**（登录、上传照片、看报告与历史） |
| `http://<电脑IP>:8000/` | 自动进入肌肤小岛 |
| `http://<电脑IP>:8000/connect` | 显示局域网地址、网页版入口和二维码链接 |
| `http://<电脑IP>:8000/docs` | Swagger 接口文档（可直接调试） |

> 局域网访问需要在 Windows 防火墙放行 8000 端口；
> 如果路由器/AP 开了"客户端隔离"，其它设备看不到这台机器。

---

## 六、环境验证（一键）

```powershell
python -c "
import sys, cv2, numpy, mediapipe, fastapi, httpx, segno, pydantic
print('python   ', sys.version.split()[0])
print('cv2      ', cv2.__version__)
print('numpy    ', numpy.__version__)
print('mediapipe', mediapipe.__version__)
print('fastapi  ', fastapi.__version__)
print('httpx    ', httpx.__version__)
print('pydantic ', pydantic.VERSION)
print('numpy<2  ', int(numpy.__version__.split('.')[0]) < 2)
"
```

再跑一遍测试，全绿即环境可用：

```powershell
python -m pytest tests -q
```

预期：**180 passed / 2 xfailed / 0 failed**
（在没有 `tests/fixtures/same_person/` 真人照片的机器上是 138 passed / 44 skipped，同样 0 失败）

---

## 七、仓库里"没有"的两样东西

| 缺的 | 为什么 | 影响 |
|---|---|---|
| `tests/fixtures/same_person/` 真人照片 | 隐私 + 体积，`.gitignore` 挡住 | 依赖它的测试**自动 skip**，不会红 |
| 标定数据集（3,863 张） | 同上 | 只能用现成锚点打分；**改口径要重标定时才需要**，见 `features/skin_analysis/CALIBRATION_NOTES.md` |

---

## 八、常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `ModuleNotFoundError: fastapi` | 用了 PATH 上的 Python 3.11 | `conda activate faceapp` |
| `pip check` 报 numpy 冲突 | opencv 元数据要求 numpy>=2 | **忽略**，见 §二.3 |
| MediaPipe 报模型加载失败 | protobuf 被升到 4.x | `pip install protobuf==3.20.3` |
| 模型路径含中文报错 | `.task` 已用 `model_asset_buffer` 规避 | 若自己改代码，保持 buffer 方式 |
| 手机连不上 | 防火墙 / 客户端隔离 | 放行 8000；同网段；关隔离 |
| 检测很慢（>10s） | 首次加载 MediaPipe 模型 | 正常，之后约 1–2s |

---

## 九、重建环境

环境彻底坏了就这么来一遍：

```powershell
conda deactivate
conda env remove -n faceapp -y
conda create -n faceapp python=3.9 -y
conda activate faceapp
pip install --no-deps -r requirements.lock.txt
```

数据库和上传文件在 `databases/` 与 `uploads/`，**不在环境里**，重建环境不影响数据。
重建前建议先备份：`python scripts/backup.py`。

---

## 附：历史说明

本文件此前是**桌面端 + 手机端时代**的安装说明（教装 PyQt6 / dlib / face-recognition /
dashscope）。那两个端都已归档（tag `desktop-final` / `mobile-v0.5.0`），
相关依赖全仓已无引用，因此整体重写为后端版本。
