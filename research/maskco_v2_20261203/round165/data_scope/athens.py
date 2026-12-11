"""Inventory original pharmaceutical orders and directed road matrices by operating day."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent


def matrix(z,day,kind,ids):
    f=f"time_and_distance_matrices/day_{day}/{kind}_{day}.xlsx"
    a=pd.read_excel(BytesIO(z.read(f)),index_col=0)
    return a.loc[ids,ids].to_numpy(dtype=float)


def main():
    records=[]
    with ZipFile(HERE/"original/athens_15310106.zip") as archive:
        orders=pd.read_excel(BytesIO(archive.read("orders/orders.xlsx")),sheet_name=None)
        for day,(_,sheet) in enumerate(orders.items(),1):
            o=sheet[sheet.NODE_ID.notna()]
            ids=[0,*o.NODE_ID.astype(int)]
            distance=matrix(archive,day,"distance_matrix",ids)
            fast,typical,slow=[matrix(archive,day,"time_matrix_"+s,ids) for s in ("optimistic","mostlikely","pessimistic")]
            mask=(distance>0)&(typical>0)
            records.append(dict(day=day,customers=len(o),total_kg=o.WEIGHT.sum(),min_kg=o.WEIGHT.min(),
                max_kg=o.WEIGHT.max(),distinct_weights=o.WEIGHT.nunique(),service_min=o.SERVICE_TIME.min(),
                service_max=o.SERVICE_TIME.max(),latest_window_min=o.LAT.min(),latest_window_max=o.LAT.max(),
                typical_median_arc_min=np.median(typical[mask]),pessimistic_to_typical_median=np.median((slow[mask]/typical[mask])),
                min_to_max_ratio=float(np.mean(slow[mask])/np.mean(fast[mask])),
                late_on_direct_departure_zero_typical=int((typical[0,1:]>o.LAT.to_numpy()).sum()),
                late_on_direct_departure_zero_pessimistic=int((slow[0,1:]>o.LAT.to_numpy()).sum())))
    a=pd.DataFrame(records)
    a.to_csv(HERE/"athens_days.csv",index=False)
    lines=["# 雅典药品配送公开数据的规模与适用范围","",
           f"作者原件覆盖九个运营日，每日有 {a.customers.min()}–{a.customers.max()} 个原始配送订单。"
           f"运营系统记录订单重量（每日合计 {a.total_kg.min():,.1f}–{a.total_kg.max():,.1f} kg）及体积。作者按收货方类别赋予服务分钟与时窗，并通过交通 API 生成有向道路公里和乐观、典型、悲观三档行驶分钟。"
           "这批数据适合检验自然规模下的实际载重与交通不确定性。原三规模比较从一百客起，各天分别低于该规模。药品货值和温控品质损失需要单独标定。","",
           "| 日 | 客户 | 总重量 kg | 单件重量范围 kg | 服务分钟范围 | 悲观/典型道路弧时长中位比 |",
           "|---:|---:|---:|---:|---:|---:|"]
    for r in a.itertuples(index=False):
        lines.append(f"| {r.day} | {r.customers} | {r.total_kg:,.1f} | {r.min_kg:.2f}–{r.max_kg:.2f} | "
                     f"{r.service_min}–{r.service_max} | {r.pessimistic_to_typical_median:.2f} |")
    lines+=["","按订单原编号对齐道路矩阵的行、列与仓库 0。仅用典型时长及距离均为正的有向弧计算表中比值。"
            "这里报告的是实际数据范围和道路条件，未将不同日期拼接成虚构的大规模同日调度。","",
            "[作者公开数据，固定版本 v2](https://zenodo.org/records/15310106) · [原始压缩档](original/athens_15310106.zip) · [逐日字段统计](athens_days.csv)"]
    (HERE/"雅典运营数据.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(lines[2],flush=True)


if __name__=="__main__":
    main()
