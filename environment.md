# AI颜值社交桌面端 — 完整环境配置手册（Windows + Miniconda）
**全程顺序不能乱**，包含**国内镜像（最快）** + **国外官方源**两套方案，一键复制运行，适配你的所有项目依赖。

## 一、前置准备
1. 你已安装 **Miniconda/Anaconda**
2. 已创建并激活虚拟环境：`faceapp`
3. **激活环境命令**（每次打开终端先运行）：
```bash
conda activate faceapp
```

---

# 二、核心规则（必看）
1. **先卸载干净 dlib**（防止CPU/GPU冲突）
2. **优先用 conda 装 dlib**（Windows 100%不报错）
3. **固定依赖版本**，完全匹配你的项目要求
4. 国内用户用**清华镜像**，国外用**官方源**

---

# 三、完整安装顺序（复制直接运行）
## 【方案A：国内用户 — 清华镜像（最快，推荐）】
### 步骤1：彻底清理旧 dlib（必须执行）
```bash
pip uninstall dlib -y
conda uninstall dlib -y
```

### 步骤2：安装 dlib（二选一，CPU / GPU 版）
#### 选项1：安装 CPU 版 dlib（无显卡/通用稳定）
```bash
conda install -c conda-forge dlib=19.24.2 -y
```

#### 选项2：安装 GPU 版 dlib（NVIDIA显卡 + CUDA加速）
```bash
conda install -c conda-forge dlib=19.24.2=cuda* -y
```

### 步骤3：安装项目所有依赖（清华镜像）
```bash
pip install PyQt6>=6.5 opencv-python>=4.8 numpy>=1.24 -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install face-recognition>=1.4.0 -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install mediapipe>=0.10.7 protobuf>=3.20,<4.0 -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install dashscope>=1.17 python-dotenv>=1.0 -i https://pypi.tuna.tsinghua.edu.cn/simple
```

---

## 【方案B：国外用户 — 官方源（无镜像）】
### 步骤1：彻底清理旧 dlib
```bash
pip uninstall dlib -y
conda uninstall dlib -y
```

### 步骤2：安装 dlib
#### CPU 版
```bash
conda install -c conda-forge dlib=19.24.2 -y
```
#### GPU 版
```bash
conda install -c conda-forge dlib=19.24.2=cuda* -y
```

### 步骤3：安装项目所有依赖（官方源）
```bash
pip install PyQt6>=6.5 opencv-python>=4.8 numpy>=1.24
pip install face-recognition>=1.4.0
pip install mediapipe>=0.10.7 protobuf>=3.20,<4.0
pip install dashscope>=1.17 python-dotenv>=1.0
```

---

# 四、环境验证（一键检查是否全部配齐）
复制运行下面代码，**全部输出 True 代表环境 100% 配置完成**：
```bash
python -c "
import PyQt6
import cv2
import numpy
import face_recognition
import mediapipe
import protobuf
import dashscope
import dotenv
import dlib

print('PyQt6:', True)
print('opencv-python:', True)
print('numpy:', True)
print('face-recognition:', True)
print('mediapipe:', True)
print('protobuf <4.0:', int(protobuf.__version__[0]) < 4)
print('dashscope:', True)
print('python-dotenv:', True)
print('dlib 正常:', True)
print('dlib CUDA加速:', dlib.cuda.get_num_devices() > 0)
"
```

---

# 五、最终环境清单（你将获得）
✅ Python 3.9+
✅ PyQt6 >=6.5
✅ opencv-python >=4.8
✅ numpy >=1.24
✅ **face-recognition >=1.4.0**
✅ **dlib 19.24.2（CPU/GPU二选一）**
✅ mediapipe >=0.10.7
✅ protobuf 3.20~<4.0
✅ dashscope >=1.17
✅ python-dotenv >=1.0

---

### 总结
1. **先清 dlib → 再装 dlib → 最后装所有依赖**
2. 国内用**清华镜像**，国外用**官方源**
3. CPU/GPU dlib 二选一即可
4. 运行验证代码，**全True=配置完成**

我可以直接给你生成一个 **一键安装批处理文件（.bat）**，双击就能全自动配好所有环境，你要吗？