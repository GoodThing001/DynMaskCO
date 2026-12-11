"""Observe actual C++ reconstructions on the two experimental arms' online clock."""
import ctypes
from pathlib import Path
import subprocess
from time import perf_counter
import numpy as np

HERE=Path(__file__).resolve().parent

def once(text,old,new):
    if text.count(old)!=1:
        raise ValueError(f"Unexpected source anchor: {old}")
    return text.replace(old,new)

def stage(original):
    cpp=(original/"masked_repair.cpp").read_text()
    anchor="EXPORTED void repair_batch("
    cpp=once(cpp,anchor,"static int* capture_target = nullptr;\n"
             "EXPORTED void capture_first(int* target) { capture_target=target; }\n"+anchor)
    anchor="double new_u = economy.total(next);"
    cpp=once(cpp,anchor,anchor+"\n        if (capture_target) { pack(next,capture_target); capture_target=nullptr; }")
    file=HERE/"observed_repair.cpp"
    file.write_text(cpp)
    subprocess.run(["g++","-std=c++17","-O3","-fPIC","-shared",str(file),"-o",str(HERE/"observed.so")],check=True)
    source=(original/"pool_search.py").read_text()
    anchor="        epoch_start = time.perf_counter()"
    source=once(source,anchor,anchor+"\n        _tap.begin(task,epoch_start,clock.deadline,negative_dist)")
    anchor="        if selected:\n            split_blocks+=1"
    source=once(source,anchor,"        _tap.rounds[-1].update(provider.last)\n"+anchor)
    (HERE/"observed_pool.py").write_text(source)

class Tap:
    def __init__(self,native):
        self.pool=native.pool
        self.lib=ctypes.CDLL(str(HERE/"observed.so"))
        self.lib.repair_batch.argtypes=native.library.repair_batch.argtypes
        self.lib.repair_batch.restype=None
        self.lib.capture_first.argtypes=[ctypes.c_void_p]
        self.lib.capture_first.restype=None
        self.buffer=np.empty(2001,dtype=np.int32)
        self.rounds=[]

    def begin(self,task,start,deadline,distance):
        self.task,self.start,self.deadline,self.distance=task,start,deadline,distance
        self.rounds.append(dict(window_s=min(1.6,deadline-start),first=None,learned=None))

    def repair_batch(self,*args):
        row=self.rounds[-1]
        learned=not np.shares_memory(args[3],self.distance)
        capture=row["first"] is None or (learned and row["learned"] is None)
        if capture:
            self.buffer[0]=-2
            self.lib.capture_first(self.buffer.ctypes.data)
        self.lib.repair_batch(*args)
        if capture:
            self.lib.capture_first(None)
            if self.buffer[0]!=-2:
                routes=self.pool.unpack(self.buffer)
                score=self.task.evaluate(routes,audit=True)
                elapsed=perf_counter()-self.start
                event=dict(elapsed_s=elapsed,U=score["net_benefit_U"],routes=routes,
                           timely=elapsed<=row["window_s"])
                if row["first"] is None:
                    row["first"]=event
                if learned and row["learned"] is None:
                    row["learned"]=event

    def __getattr__(self,name):
        return getattr(self.lib,name)
