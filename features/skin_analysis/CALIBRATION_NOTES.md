# 评分锚点与标定数据 — 必读

`calibration.json` 里存的是**每个指标的人群锚点**（p10 / p90），打分靠它把原始值映射成 0–100 分。
这份说明回答三个问题：它是什么、怎么来的、别人要怎么复现。

---

## 一、它是什么

```jsonc
{
  "algorithm_version": "cv-1.4.0",
  "sample_count": 3863,
  "source": "temp\archive\skin_type_classification_dataset (3863 张四区域完整样本)",
  "created_at": "2026-12-02 23:58:48",
  "metrics": {
    "acne": { "good": 0.1158, "bad": 6.2943 },   // p10 → 100 分，p90 → 0 分
    "pore": { "good": 0.8185, "bad": 2.2885 },
    "red":  { "good": 7.3981, "bad": 18.7314 },
    "even": { "good": 14.9944, "bad": 38.3985 }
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
# 1) 先改 features/skin_analysis/config.py 的 ALGORITHM_VERSION（例如 cv-1.4.0 → cv-1.5.0）
# 2) 再重跑标定（数据集路径换成你自己的）
python scripts/calibrate.py --dir <数据集目录> --source "Kaggle: killa92/facial-skin-analysis-and-type-classification" --p-good 10 --p-bad 90 --seed 42
# 3) 校验落库口径与新锚点
python -m pytest tests -q
python scripts/schema_check.py
```

> 顺序反了会怎样：新锚点写在旧版本号下 → 历史记录仍标着旧版本 → 趋势会把
> "换了锚点"当成"皮肤变了"。`ALGORITHM_VERSION` 是趋势分组的第一个字段。

---

## 四、版本史（摘自 `config.py`）

| 版本 | 变更 |
|---|---|
| cv-1.0.0 | 初版 |
| cv-1.1.0 | 修白平衡、区域掩膜统计含黑边、异常返回 0 被判满分、额头按脸宽缩放、分辨率归一化 |
| cv-1.2.0 | 四项指标改为相对/归一化度量；评分改数据标定锚点映射 |
| cv-1.3.0 | 锚点改用**人群分布**（p10/p90），不再需要 K 旋钮 |
| cv-1.4.0 | **区域掩膜扣掉嘴唇**（嘴唇又红又暗命中痘痘/泛红判据，导致下巴痘痘分恒为 0）；锚点随之重标定 |

| cv-1.5.0 / cv-1.5.1 | 更新四个评分区域，新增独立鼻区并修正左颊边界；重新标定 |
| cv-1.6.0 | 排除饱和高光，痘痘和泛红使用连续像素权重，毛孔使用细纹理与较粗纹理的响应比；重新标定 |
| cv-1.7.0 | 鼻部独立计算四项指标及综合分，以 10% 权重计入全脸分；按五个评分区域重新标定 |

`tests/fixtures/baselines/baseline_v9_cv160.json` 对应 `cv-1.6.0`。测试按实际评分版本匹配冻结基线。
标定后的分数随算法版本保存。Web 趋势只比较同一口径的记录。
