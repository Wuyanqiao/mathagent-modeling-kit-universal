# 评价/决策类自检（TOPSIS/AHP/熵权法/排名打分必读）

## 专项检查清单

```
E1. [权重归一] 需要归一化的权重是否满足模型约定的数值容差？检查有限值与方向，不统一容忍 0.01 的误差。
E2. [一致性] 使用 AHP 时按矩阵阶数、RI 来源与预设 CR 标准检查；1/2 阶矩阵不盲算 0/0。
E3. [排名稳定] 权重微调后排名是否稳定？
E4. [指标方向] 正向/负向指标是否正确处理？
E5. [得分区分度] 小差异或并列可能真实存在，结合测量误差与扰动解释，不为拉开得分改权重或数据。
E6. [常识对照] 排名是否与题目暗示的常识严重矛盾（正负向反了）？
```

## 红旗信号

| 现象 | 可能原因 |
|------|---------|
| 权重之和不满足声明的归一化容差 | 检查数值精度和归一化步骤 |
| 所有方案得分差异 < 1% | 可能真实接近；先核对指标方向，不自动返工 |
| 排名与题目暗示的常识严重矛盾 | 正负向指标处理反了 |
| AHP CR 不满足预设标准 | 如实报告判断不一致，重新征询或采用有依据的替代方案；不篡改判断值凑通过 |

## 权重稳定性验证

```python
# 幅度、次数按本题方案与计算预算预先确定；这是例子，不是所有题必跑 20 次。
import numpy as np
base_weights = np.array([0.3, 0.25, 0.2, 0.15, 0.1])
# compute_rank 返回固定方案顺序对应的名次，不能返回排序后的方案 ID。
# 并列名次按事先声明的方法处理。
base_rank = compute_rank(base_weights)
rng = np.random.default_rng(seed)
shaken_ranks = []
for trial in range(n_trials):
    perturb = 1 + rng.uniform(-perturb_fraction, perturb_fraction, len(base_weights))
    w = base_weights * perturb
    w /= w.sum()
    shaken_ranks.append(compute_rank(w))

# 计算每个方案的排名变化范围
for idx in range(num_alternatives):
    ranks_at_idx = [r[idx] for r in shaken_ranks]
    span = max(ranks_at_idx) - min(ranks_at_idx)
    print(f"方案 {idx} 排名变化范围 {span} 名")  # 现象不是自动 FAIL
```

## 必产数据

稳定性试验复用已有同设置运行，不在多个质检层各重做一遍。只输出真实使用的方法字段；
未用 AHP 不填 ahp_cr，未运行扰动试验不得写稳定性通过。样本数量不足或排名不稳定须说明适用范围。

```json
{
  "method": "TOPSIS / AHP / 熵权法",
  "weights": {"指标1": 0.3, "指标2": 0.25, ...},
  "weights_sum": 1.0,
  "ahp_cr": 0.08,
  "scores": {"方案A": 0.85, "方案B": 0.72, ...},
  "ranking": ["方案A", "方案B", "方案C"],
  "stability": {"weight_perturb_pct": 10, "max_rank_change": 1}
}
```
