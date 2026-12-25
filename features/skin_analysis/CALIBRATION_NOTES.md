# 评分锚点与标定数据 — 必读

`calibration.json` 里存的是**每个指标的人群锚点**（p10 / p90），打分靠它把原始值映射成 0–100 分。
这份说明回答三个问题：它是什么、怎么来的、别人要怎么复现。

---

## 一、它是什么

```jsonc
{
  "algorithm_version": "cv-1.7.0",
  "sample_count": 3179,
  "source": "Kaggle: killa92/facial-skin-analysis-and-type-classification（3179 张五区域完整样本）",
  "created_at": "2026-12-15 22:43:39",
  "metrics": {
    "acne": { "good": 0.2268, "bad": 6.2875 },   // p10 → 100 分，p90 → 0 分
    "pore": { "good": 33.1871, "bad": 48.6871 },
    "red":  { "good": 7.1974, "bad": 17.5783 },
    "even": { "good": 9.0618, "bad": 32.1804 }
  }
}
```

映射规则（`analyzer.calculate_score`）：`good` 一端得 100，`bad` 一端得 0，中间线性，两端截断。
50 分对应两个锚点的中点。样本中位数由标定文件的 `median` 字段单独记录。

---

## 二、标定数据集

`cv-1.7.0` 使用 Facial Skin Analysis and Type Classification。归档含 4,093 张照片，标定脚本选用单人且五个评分区域、四项指标完整的照片。`calibration.json` 记录有效样本数和锚点。照片放在仓库外或被 Git 忽略的 `temp/` 目录。 [Kaggle 数据集](https://www.kaggle.com/datasets/killa92/facial-skin-analysis-and-type-classification)

日常检测读取仓库中的 `calibration.json`。重跑标定时将解压目录传给 `--dir`，并用 `--source` 记录来源。

---

## 三、什么时候必须重标定

**任何会改变原始指标数值的改动，都必须「先升版本 → 再重标定」**，顺序不能反：

| 会变的 | 例子 |
|---|---|
| 预处理 | 白平衡、高光去除、分辨率归一化长边 |
| 掩膜 | 区域多边形、嘴唇扣除、腐蚀核尺寸 |
| 特征 | HSV/LAB 阈值、高斯差分 sigma、统计口径（均值/中位数） |

流程：

```powershell
# 1) 先改 features/skin_analysis/config.py 的 ALGORITHM_VERSION（例如 cv-1.7.0 → cv-1.8.0）
# 2) 再重跑标定（数据集路径换成你自己的）
python scripts/calibrate.py --dir <数据集目录> --source "Kaggle: killa92/facial-skin-analysis-and-type-classification" --p-good 10 --p-bad 90 --seed 42
# 3) 校验落库口径与新锚点
python -m pytest tests -q
python scripts/schema_check.py
```

> 顺序反了会怎样：新锚点写在旧版本号下 → 历史记录仍标着旧版本 → 趋势会把
> "换了锚点"当成"皮肤变了"。`ALGORITHM_VERSION` 是趋势分组的第一个字段。

---

## 四、当前版本

| 版本 | 状态 |
|---|---|
| `cv-1.7.0` | 在用：鼻部独立计算四项指标及综合分，以 10% 权重计入全脸分；按五个评分区域重新标定（3,179 张） |

只有当前版本的锚点随仓库分发，旧版本锚点与冻结基线已归档、不再入库。
改动算法的版本规则见第三节：**先升版本号，再重标定**，顺序不能反。

标定后的分数随算法版本保存。Web 趋势只比较同一口径的记录。
