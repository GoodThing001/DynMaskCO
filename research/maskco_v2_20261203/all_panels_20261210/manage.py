"""Stage and observe the common-panel external comparison on the project host."""
import argparse
import ast
import json
from pathlib import Path
import shlex
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round163"))
import host

DEST = host.BASE / "_maskco_v2_20261208/all_panels_20261210"


def queue(c,s,name,argv):
    path=DEST/f"dispatch_{name}.sh"
    with s.file(str(path),"wx") as f:
        f.write(f"{shlex.join([str(a) for a in argv])} > {DEST}/{name}.log 2>&1\n"
                f"code=$?\necho $code > {DEST}/{name}.exit\nexit $code\n")
    host.transport.remote_exec(c,shlex.join(["tmux","new-session","-d","-s",f"maskco_all_panels_{name}","bash",str(path)]))


def observe(c,name):
    state = host.remote_python(c,f"""
from pathlib import Path
import json
p=Path({str(DEST)!r}); name={name!r}
def read(f, chars):
    return f.read_text(errors='replace')[-chars:] if f.is_file() else None
print(json.dumps(dict(exit=read(p/(name+'.exit'),30), tail=read(p/(name+'.log'),2400),
                      cells=sum(f.name!='compact.json.gz' for f in (p/name).glob('*.json.gz')),
                      failures=[dict(name=f.stem, log=read((p/name)/(f.stem+'.log'),2200))
                                for f in sorted((p/name).glob('*.failure'))][:7])))
""")
    return json.loads(state)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("bootstrap","stage","refresh","patch-vroom","run","status","watch","collect"))
    p.add_argument("name",nargs="?",default="bootstrap")
    a=p.parse_args()
    with host.connect() as c, c.open_sftp() as s:
        if a.action=="bootstrap":
            host.mkdir(s,DEST)
            for name in ("bootstrap.sh","pom.xml"):
                s.put(str(HERE/name),str(DEST/name))
            queue(c,s,a.name,["bash",DEST/"bootstrap.sh"])
            print("Submitted isolated external solver bootstrap",flush=True)
        elif a.action=="stage":
            source=HERE.parent/"round165/road"
            for name in ("RichRouting.java","external.py","existing_road.py","driver.py","panel.json","roads.npz","athens.cpp","compact.py"):
                s.put(str(HERE/name),str(DEST/name))
            for name in ("pricing.py","cap_run.py"):
                s.put(str(source/name),str(DEST/name))
            original=(source/"cap_run.py").read_text(encoding="utf-8")
            builder=next(n for n in ast.parse(original).body if isinstance(n,ast.FunctionDef) and n.name=="build_capped_routes")
            with s.file(str(DEST/"cap_seed.py"),"w") as f:
                f.write("import numpy as np\nfrom time import perf_counter\n\n"+ast.get_source_segment(original,builder)+"\n")
            parts=[]
            for relative,names in (("round166_athens/benchmark.py",("AthensTask","run_arm")),("round165/solve.py",("kernel",))):
                original=(HERE.parent/relative).read_text(encoding="utf-8")
                parts.extend(ast.get_source_segment(original,n) for n in ast.parse(original).body
                             if isinstance(n,(ast.ClassDef,ast.FunctionDef)) and n.name in names)
            with s.file(str(DEST/"road_runtime.py"),"w") as f:
                f.write("\n\n".join(parts)+"\n")
            print(host.transport.remote_exec(c,f"cd {DEST} && "
                      "curl -fsS https://repo.maven.apache.org/maven2/org/eclipse/jdt/ecj/3.41.0/ecj-3.41.0.jar -o ecj.jar && "
                      "cp=$(printf '%s:' java_deps/*.jar); java -jar ecj.jar -17 -proc:none -classpath \"$cp\" RichRouting.java && "
                      "g++ -O3 -std=c++17 -shared -fPIC athens.cpp -o athens.so"),flush=True)
        elif a.action=="refresh":
            for name in ("external.py","RichRouting.java","driver.py","compact.py"):
                fresh=DEST/(name+".incoming")
                s.put(str(HERE/name),str(fresh))
                s.posix_rename(str(fresh),str(DEST/name))
            print(host.transport.remote_exec(c,f"cd {DEST} && cp=$(printf '%s:' java_deps/*.jar); "
                      "java -jar ecj.jar -17 -proc:none -classpath \"$cp\" RichRouting.java"),flush=True)
        elif a.action=="patch-vroom":
            for name in ("external.py","driver.py","compact.py"):
                fresh=DEST/(name+".incoming")
                s.put(str(HERE/name),str(fresh))
                s.posix_rename(str(fresh),str(DEST/name))
        elif a.action=="run":
            if a.name=="bootstrap":
                raise ValueError("Choose a qualified run name")
            if a.name=="main60":
                gate=observe(c,"qual03")
                if str(gate["exit"]).strip()!="0" or gate["cells"]!=60 or gate["failures"]:
                    raise RuntimeError(f"Complete the 60-cell qualification first: {gate}")
            r=json.loads(host.remote_python(c,host.RESOURCE))
            limit=16 if a.name.startswith("qual") else (20 if a.name=="road60" else 36)
            busy=set()
            for path in HERE.glob("resources_*.json"):
                name=path.stem.removeprefix("resources_")
                if observe(c,name)["exit"] is None:
                    busy.update(json.loads(path.read_text())["cores"])
            cores=[x["cpu"] for x in r["cores"] if x["cpu"] not in busy and x["max_sibling_load"]<35][:
                   min(limit,int((r["available_ram_GiB"]-12)//3))]
            if not cores or r["free_disk_GiB"]<4:
                raise RuntimeError("CPU, RAM or disk unavailable for run")
            queue(c,s,a.name,["timeout","-k","15","12000","env",f"PYTHONPATH={host.VENDOR}",
                  "CUDA_VISIBLE_DEVICES=","OMP_NUM_THREADS=1","OPENBLAS_NUM_THREADS=1","MKL_NUM_THREADS=1",
                  "NUMBA_NUM_THREADS=1","JAX_PLATFORMS=cpu",host.PYTHON,"-B",DEST/"driver.py",a.name,
                  ",".join(map(str,cores))])
            print(f"Submitted {a.name}: cores {cores}",flush=True)
            (HERE/f"resources_{a.name}.json").write_text(json.dumps(dict(cores=cores,resource=r),indent=2))
        else:
            while True:
                state=observe(c,a.name)
                print(json.dumps(state,ensure_ascii=False),flush=True)
                if a.action!="watch" or state["exit"] is not None:
                    break
                time.sleep(45)
            if a.action in ("watch","collect") and state["exit"] is not None:
                folder=DEST/a.name
                print(host.transport.remote_exec(c,shlex.join([host.PYTHON,"-B",str(DEST/"compact.py"),str(folder)])),flush=True)
                s.get(str(folder/"compact.json.gz"),str(HERE/f"{a.name}_compact.json.gz"))


if __name__=="__main__":
    main()
