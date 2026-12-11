"""Align traces by completed search iteration and by elapsed solver time."""
import csv
import gzip
from hashlib import blake2b
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
ARMS=("frozen","accelerated")
BINARY = re.compile(r'"([0-9a-f]{256,})"')


def compact(source):
    """Keep semantic fleet identity without retaining the unused native buffer tails."""
    def fingerprint(match):
        packed=bytes.fromhex(match[1])
        end=packed.find(b"\xff\xff\xff\xff")
        if end>=0:
            packed=packed[:end+4]
        return '"'+blake2b(packed,digest_size=16).hexdigest()+'"'
    chunks=[]
    carry=""
    with gzip.open(source,"rt",encoding="utf-8") as stream:
        for data in iter(lambda:stream.read(1024*1024),""):
            combined=carry+data
            end=combined.rfind('",')+1
            if end<=0:
                carry=combined
                continue
            chunks.append(BINARY.sub(fingerprint,combined[:end]))
            carry=combined[end:]
    chunks.append(BINARY.sub(fingerprint,carry))
    return json.loads("".join(chunks))


def difference(left,right):
    for l,r in zip(left,right):
        if l["entry"]!=r["entry"]:
            return l["iteration"],"input_fleet"
        for i,(a,b) in enumerate(zip(l["raw"],r["raw"])):
            if a[:2]!=b[:2]:
                return l["iteration"],l["calls"][i]["kind"]+"_input"
            if a[2]!=b[2]:
                return l["iteration"],l["calls"][i]["kind"]+"_output"
        if len(l["raw"])!=len(r["raw"]):
            return l["iteration"],"extra_operator"
        if l.get("score")!=r.get("score") or l.get("delivered")!=r.get("delivered"):
            return l["iteration"],"wall_clock_acceptance"
    return None,None


def detail(trace, iteration):
    if iteration is None:
        return None
    row=trace[iteration-1]
    return {k:v for k,v in row.items() if k not in ("raw","entry")}


def past(history,field,threshold):
    return next((e for e in reversed(history) if e[field]<=threshold),None)


def export(name, rows):
    with (HERE/f"{name}.csv").open("w",encoding="utf-8-sig",newline="") as out:
        csv.DictWriter(out,fieldnames=list(rows[0])).writeheader()
        writer=csv.DictWriter(out,fieldnames=list(rows[0]))
        writer.writerows(rows)


def analyze(rows):
    summaries,seconds,iterations=[],[],[]
    for row in rows:
        left,right=(row["wall"][arm] for arm in ARMS)
        a,b=left["trace"],right["trace"]
        common=min(len(a),len(b))
        step,kind=difference(a,b)
        controlled,controlled_kind=difference(*(row["fixed"][arm]["trace"] for arm in ARMS))
        labels=dict(mother=row["mother"],seed=row["seed"],cpu=row["cpu"])
        lhist,rhist=left["history"],right["history"]
        for t in (1,2,5,10,15,20,25,30,35,40,45,50,55,59,60):
            l,r=(past(h,"elapsed_s",t) for h in (lhist,rhist))
            seconds.append(dict(**labels,seconds=t,frozen_U=l["U"] if l else None,
                           accelerated_U=r["U"] if r else None,
                           delta_U=r["U"]-l["U"] if l and r else None))
        aligned_at=set((0,common,min(common,(step or common)),max(0,(step or common)-1)))
        aligned_at.update(range(25,common,25))
        for i in sorted(aligned_at):
            l,r=(past(h,"iteration",i) for h in (lhist,rhist))
            iterations.append(dict(**labels,iteration=i,frozen_U=l["U"],accelerated_U=r["U"],
                                   delta_U=r["U"]-l["U"],frozen_time_s=l["elapsed_s"],
                                   accelerated_time_s=r["elapsed_s"]))
        common_delta=next(q["delta_U"] for q in reversed(iterations) if q["iteration"]==common)
        summaries.append(dict(**labels,frozen_first_s=left["first"],accelerated_first_s=right["first"],
            frozen_iterations=len(a),accelerated_iterations=len(b),common_iterations=common,
            first_difference_iteration=step,first_difference_kind=kind,fixed_diagnostic_iterations=row["fixed_limit"],
            fixed_first_difference=controlled,fixed_first_difference_kind=controlled_kind,
            same_iteration_delta_U=common_delta,wall_delta_U=rhist[-1]["U"]-lhist[-1]["U"],
            archived_delta_U=row["archived"]["accelerated"]["end"]-row["archived"]["frozen"]["end"],
            frozen_difference_detail=json.dumps(detail(a,step),ensure_ascii=False),
            accelerated_difference_detail=json.dumps(detail(b,step),ensure_ascii=False),
            frozen_audited_states=left["audit"]["states"],accelerated_audited_states=right["audit"]["states"]))
    export("逐种子对齐",summaries)
    export("等墙钟对齐",seconds)
    export("等迭代对齐",iterations)
    print(json.dumps(summaries,ensure_ascii=False,indent=2))


if __name__=="__main__":
    analyze([compact(p) for p in sorted((HERE/"run01").glob("*.json.gz"))])
