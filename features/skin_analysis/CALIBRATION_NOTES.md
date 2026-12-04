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
所以 **50 分 ≈ 人群百分位中位**，分数有统计含义，不再是"手填理想值"。

---

## 二、⚠️ 标定数据集不在仓库里

`sample_count = 3863` 的样本来自一个外部皮肤数据集，`source` 字段里写的是它当年的
**历史路径**（`temp/archive/skin_type_classification_dataset`）—— 那个目录已经不在仓库里了
（2026-12-04 清理时移出）：

| 项 | 位置 |
|---|---|
| 当前存放 | **`D:\faceapp_data\calibration_dataset`**（163.7 MiB / 4,095 个文件，仅开发机本地） |
| 是否入库 | ❌ 不入库：体积大 + 里面是真人皮肤照片 |

**结论**：新克隆的仓库里 **只有标定结果，没有标定原料**。

| 你想做的事 | 能不能做 |
|---|---|
| 正常跑检测、出分、看趋势 | ✅ 能，用现成的 `calibration.json` |
| 跑全部测试 | ✅ 能（少数需要真人照片的测试会自动 skip，见 `tests/conftest.py`） |
| **改算法口径后重新标定** | ❌ 不能，得先拿到数据集 |

**⚠️ 数据集只有这一份（在开发机的 `D:\faceapp_data\` 下），删了就得重新找数据源。**
换机器或重装系统前先拷走。获取方式找项目 owner（文档里不放下载链接与凭据）。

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
python scripts/calibrate.py --dir <数据集目录> --p-good 10 --p-bad 90 --seed 42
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

改动后的验收：`tests/fixtures/baselines/baseline_v6_cv140.json` 是 cv-1.4.0 的冻结基线，
`tests/test_p2_services.py::test_service_score_matches_frozen_baseline` 会比对它。
