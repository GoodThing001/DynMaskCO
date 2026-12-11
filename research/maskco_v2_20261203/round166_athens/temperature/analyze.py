"""Compare simultaneous ambient and fruit-core readings during recorded transport."""
from pathlib import Path
import json

import pandas as pd


HERE = Path(__file__).resolve().parent
CHANNELS = ("air", "center", "outer")


def matched_readings():
    records = []
    for name in CHANNELS:
        frame = pd.read_csv(HERE / "source" / f"{name}.csv", sep=";").dropna(how="all")
        frame.columns = ["time", name, "step"]
        frame["time"] = pd.to_datetime(frame.time, format="%d/%m/%y %H:%M")
        records.append(frame.set_index(["time", "step"], verify_integrity=True)[name])
    together = pd.concat(records, axis=1).sort_index().reset_index()
    if together[list(CHANNELS)].isna().any().any():
        raise ValueError("Time or logistics-stage labels do not match across the three channels")
    together["segment"] = together.step.ne(together.step.shift()).cumsum()
    return together


def describe(group):
    center_air = group.center - group.air
    return dict(readings=len(group), start=str(group.time.min()), last=str(group.time.max()),
                air_C=group.air.mean(), center_C=group.center.mean(), outer_C=group.outer.mean(),
                mean_center_minus_air_C=center_air.mean(), mean_abs_center_air_C=center_air.abs().mean(),
                max_abs_center_air_C=center_air.abs().max(),
                mean_abs_center_outer_C=(group.center - group.outer).abs().mean())


def main():
    together = matched_readings()
    transport = together[together.step == "T"]
    groups = list(transport.groupby("segment", sort=True))
    summary = pd.DataFrame([dict(leg=i, **describe(g)) for i, (_, g) in enumerate(groups, 1)])
    summary.to_csv(HERE / "per_leg.csv", index=False)
    total = describe(transport)
    record = json.loads((HERE / "source" / "record.json").read_text(encoding="utf-8"))
    lines = [
        "# 草莓运输中空气与货芯温度的现场对照", "",
        "Delahaye 等在法国跟踪同一托盘草莓，记录托盘上方空气、托盘中央果实和外侹果实的温度。"
        f"采用作者在 Recherche Data Gouv 发布的 V{record['version']} 原始通道，以现场论文图 4 的位置定义解释两个货芯通道。"
        "[数据](https://doi.org/10.57745/OSN23F) · [现场研究](https://doi.org/10.1016/j.ijrefrig.2023.06.011) · [原件与文件标识](source/record.json)", "",
        f"三个通道共有 {len(together):,} 个完全相同的日期、分钟及物流阶段。"
        f"按来源的运输标签 T，得到 {len(groups)} 段、{len(transport)} 个配对时刻，连续段内每分钟记录一次。"
        "按原始时间戳直接配对。运输汇总按记录分钟等权，未跨段补值。", "",
        "| 运输段 | 当地起止（末条记录） | 分钟记录 | 平均空气 °C | 平均中央货芯 °C | 平均外侧货芯 °C | 中央货芯与空气平均绝对差 °C | 最大绝对差 °C |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary.itertuples(index=False):
        lines.append(f"| {row.leg} | {row.start[5:16]} 至 {row.last[5:16]} | {row.readings} | {row.air_C:.2f} | "
                     f"{row.center_C:.2f} | {row.outer_C:.2f} | {row.mean_abs_center_air_C:.2f} | {row.max_abs_center_air_C:.2f} |")
    lines += ["", f"三个运输段合计，中央货芯比邻近空气平均高 {total['mean_center_minus_air_C']:.2f} °C，"
              f"同分钟平均绝对差为 **{total['mean_abs_center_air_C']:.2f} °C**，最大 **{total['max_abs_center_air_C']:.2f} °C**。"
              f"中央与外侧货芯的平均绝对差为 {total['mean_abs_center_outer_C']:.2f} °C。"
              "[逐段汇总](per_leg.csv)", "",
              "该批货物说明，用环境温度代表货芯会引入可观测偏差。统计范围是一条草莓供应链的三段运输。"
              "雅典订单没有与配送对应的药品温度和交付损耗，因而仍按研究情景评价品质与费用。"]
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(summary.to_string(index=False), total)


if __name__ == "__main__":
    main()
