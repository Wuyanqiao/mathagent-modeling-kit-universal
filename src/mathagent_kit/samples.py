"""Reproducible, artificial data for style choices. Never import workspace data."""

from __future__ import annotations

import numpy as np
import pandas as pd


def examples():
    """Each entry specifies a scientific question and only the variables it needs."""
    rng = np.random.default_rng(112)
    group = np.repeat(["低温", "中温", "高温"], 52)
    porosity = np.repeat([11, 18, 26], 52) + rng.normal(0, 2.6, len(group))
    strength = 78 - 1.5 * porosity + rng.normal(0, 3.7, len(group))
    yield "joint", pd.DataFrame({"工况": group, "孔隙率": porosity, "抗压强度": strength}), dict(
        goal="不同工况下强度与孔隙率的联合范围在哪里重叠？",
        x="孔隙率",
        y="抗压强度",
        group="工况",
        order=["低温", "中温", "高温"],
        units={"孔隙率": "%", "抗压强度": "MPa"},
    )

    rng = np.random.default_rng(113)
    pred = np.sort(rng.uniform(10, 95, 145))
    err = 7 * np.sin(pred / 12) + rng.normal(size=len(pred)) * (1 + 0.105 * pred)
    yield "calibration", pd.DataFrame({"负荷预测": pred, "负荷实测": pred + err}), dict(
        goal="负荷水平升高时预测偏差与误差幅度如何变化？",
        predicted="负荷预测",
        actual="负荷实测",
        units={"负荷预测": "MW", "负荷实测": "MW"},
    )

    rng = np.random.default_rng(114)
    slot = np.arange(12 * 50)
    anomaly = np.sin((slot + 2) / 9) + 0.25 * np.cos(slot / 3) + rng.normal(0, 0.47, size=len(slot))
    anomaly += 4.2 * np.exp(-(((slot - 379) / 8) ** 2)) - 2.7 * np.exp(-(((slot - 234) / 15) ** 2))
    value = 18 + 6 * np.sin(slot * np.pi / 6) + anomaly
    yield "seasonality", pd.DataFrame(
        {"年份": 1970 + slot // 12, "月份": slot % 12 + 1, "海温": value}
    ), dict(
        goal="高温异常能持续几个月？", x="月份", time="年份", y="海温", monthly=True, units={"海温": "°C"}
    )

    rng = np.random.default_rng(115)
    t = np.arange(0, 61, 2)
    upstream = 15 + 65 * np.exp(-(((t - 18) / 7) ** 2)) + 33 * np.exp(-(((t - 36) / 5) ** 2))
    downstream = 18 + 49 * np.exp(-(((t - 26) / 10) ** 2)) + 21 * np.exp(-(((t - 44) / 7) ** 2))
    q = np.r_[upstream, downstream] + rng.normal(0, 1.3, size=2 * len(t))
    q[8 + len(t)] = np.nan  # A missing gauge reading interrupts both the path and its differences.
    yield "trajectory", pd.DataFrame(
        {"时间": np.tile(t, 2), "流量": q, "站点": np.repeat(["上游", "下游"], len(t))}
    ), dict(
        goal="沿程两站流量峰值与相邻增量的时间差有多大？",
        time="时间",
        y="流量",
        group="站点",
        order=["上游", "下游"],
        units={"时间": "h", "流量": "m³/s"},
    )

    rng = np.random.default_rng(116)
    a = rng.normal(35, 6, 24)
    b = a + rng.normal(-2, 6, 24)
    yield "paired", pd.DataFrame(
        {
            "通勤时长": np.r_[a, b],
            "乘客": np.tile(np.arange(len(a)), 2),
            "线路": np.repeat(["原线路", "新线路"], len(a)),
        }
    ), dict(
        goal="同一乘客切换线路后节省了多少时间，是否也有人耗时增加？",
        y="通勤时长",
        group="线路",
        pair="乘客",
        order=["原线路", "新线路"],
        units={"通勤时长": "min"},
    )

    rng = np.random.default_rng(117)
    rows = [rng.lognormal(mean=m, sigma=s, size=52) for m, s in [(1.8, 0.28), (2.25, 0.36), (2.6, 0.25)]]
    yield "distribution", pd.DataFrame(
        {"响应时长": np.concatenate(rows), "方式": np.repeat(["本地", "边缘", "云端"], 52)}
    ), dict(
        goal="三种计算方式的响应时长差异集中于中位数还是长尾？",
        y="响应时长",
        group="方式",
        order=["本地", "边缘", "云端"],
        units={"响应时长": "ms"},
    )

    rng = np.random.default_rng(118)
    rate = np.repeat(np.arange(20, 91, 10), [5, 8, 4, 7, 8, 5, 6, 5])
    energy = np.round(0.8 + 0.0007 * rate**2 + rng.gamma(1.8, 0.005 * rate), 2)
    yield "frontier", pd.DataFrame({"产率": rate, "能耗": energy}), dict(
        goal="提升产率的能耗代价如何，同产率下还有多少改进空间？",
        x="产率",
        y="能耗",
        directions=["max", "min"],
        units={"产率": "kg/h", "能耗": "kWh"},
    )

    rng = np.random.default_rng(119)
    regions = ["河西", "海滨", "南山", "北湾", "东港", "西郊", "湖东"]
    simulations = rng.normal(
        [14, 19, 21, 26, 32, 36, 38], [4, 6, 2, 4, 3, 7, 2], size=(500, len(regions))
    )
    lo, centre, hi = np.quantile(simulations, [0.1, 0.5, 0.9], axis=0)
    yield "interval", pd.DataFrame({"片区": regions, "节水量": centre, "低": lo, "高": hi}), dict(
        goal="各片区的节水量和情景不确定性有何差异？",
        x="片区",
        y="节水量",
        lower="低",
        upper="高",
        interval_kind="每区 500 次模拟的中位数和第 10 至 90 百分位区间",
        units={"节水量": "万立方米"},
    )

    rng = np.random.default_rng(120)
    heat, rain, wind, noise = rng.normal(size=(4, 125))
    factors = pd.DataFrame(
        {
            "气温": 18 + 3 * heat,
            "降雨": np.exp(rain),
            "湿度": 55 + 6 * rain - 4 * heat,
            "日照": 8 + heat - 1.5 * rain + 0.7 * noise,
            "风速": np.exp(wind),
            "蒸发": np.exp(0.6 * heat + 0.4 * wind - 0.3 * rain),
        }
    )
    factors.loc[4:14, "日照"] = np.nan
    factors.loc[38:45, "风速"] = np.nan
    yield "matrix", factors, dict(
        goal="环境变量之间的关联结构及其有效样本量有何差异？", columns=list(factors)
    )


_EN = dict(
    zip(
        "工况 低温 中温 高温 孔隙率 抗压强度 负荷预测 负荷实测 年份 月份 海温 时间 流量 站点 上游 下游 通勤时长 乘客 线路 原线路 新线路 响应时长 方式 本地 边缘 云端 产率 能耗 片区 节水量 低 高 河西 海滨 南山 北湾 东港 西郊 湖东 气温 降雨 湿度 日照 风速 蒸发 万立方米".split(),
        "Group Low Medium High Porosity Strength Forecast Reading Year Month SST Time Flow Site Upstream Downstream Duration Rider Route Old New Latency Mode Local Edge Cloud Rate Energy Area Savings Lower Upper West Beach South Bay Port Suburb Lake Temp Rain RH Sun Wind Evap 10⁴m³".split(),
        strict=True,
    )
)


def display_sample(design, language):
    for key, frame, brief in examples():
        if key != design:
            continue
        if language == "zh":
            return frame, brief

        def translate(val):
            if isinstance(val, list):
                return [translate(x) for x in val]
            if isinstance(val, dict):
                return {translate(k): translate(v) for k, v in val.items()}
            return _EN.get(val, val)

        for col in frame:
            if not pd.api.types.is_numeric_dtype(frame[col]):
                frame[col] = frame[col].map(translate)
        return frame.rename(columns=_EN), translate(brief)
    raise ValueError("请从 menu 中选择一个设计。")
